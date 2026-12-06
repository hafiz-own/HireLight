"""Root command line interface: `uv run hirelight ...`.

Built-in commands live here; each enabled component adds its own command group through its
manifest (`hirelight.registry`). A component's CLI module is imported only when its command
runs, so `--help` stays fast and a broken component cannot break it.
"""

import logging
import sys
from importlib.metadata import version
from typing import Annotated, Any

import typer
import typer.main
from typer.core import TyperCommand, TyperGroup

from hirelight.approvals import ApprovalError, ApprovalStore, prompt_decision
from hirelight.config import AppSettings, ConfigError, ConnectorSettings, StorageSettings
from hirelight.connectors import ConnectorError, discover_connectors, get_connector
from hirelight.doctor import format_result, run_checks
from hirelight.log import apply_langsmith_settings, setup_logging
from hirelight.privacy import delete_contents, unsafe_reason
from hirelight.registry import ComponentManifest, EntryPointError, discover, load_entry
from hirelight.storage import connect

logger = logging.getLogger(__name__)

CONFIRM_PHRASE = "delete my data"
PREVIEW_CHARS = 300


class ComponentGroup(TyperGroup):
    """Root group that adds one lazily loaded subcommand group per enabled component."""

    def _components(self, ctx: Any) -> tuple[dict[str, ComponentManifest], set[str]]:
        """Return (enabled manifests by name, disabled names), read once per invocation.

        `hirelight.toml` is read on every invocation, so a toggle needs no code change.
        """
        if "hirelight.components" not in ctx.meta:
            try:
                settings = AppSettings.load()
            except ConfigError as error:
                typer.echo(f"Invalid config: {error}", err=True)
                raise typer.Exit(1) from error
            enabled, disabled = {}, set()
            for manifest in discover():
                component = settings.components.get(manifest.name)
                if component is None or component.enabled:
                    enabled[manifest.name] = manifest
                else:
                    disabled.add(manifest.name)
            ctx.meta["hirelight.components"] = (enabled, disabled)
        return ctx.meta["hirelight.components"]

    def list_commands(self, ctx: Any) -> list[str]:
        """Built-in commands, then enabled components."""
        return [*super().list_commands(ctx), *sorted(self._components(ctx)[0])]

    def get_command(self, ctx: Any, cmd_name: str) -> Any:
        """For help listings: a placeholder carrying the manifest description."""
        if cmd_name in self.commands:
            return super().get_command(ctx, cmd_name)
        enabled, _ = self._components(ctx)
        if cmd_name in enabled:
            return TyperCommand(cmd_name, help=enabled[cmd_name].description)
        return super().get_command(ctx, cmd_name)

    def resolve_command(self, ctx: Any, args: list[str]) -> tuple[str | None, Any, list[str]]:
        """When a component command actually runs, import and return its real group."""
        name = args[0] if args else None
        # Built-ins never read the config (here or in `get_command`), so `doctor` and
        # `delete-my-data` still work, and can report the problem, when hirelight.toml is broken.
        if name is None or name in self.commands:
            return super().resolve_command(ctx, args)
        enabled, disabled = self._components(ctx)
        if name in enabled:
            return name, _load_component_group(enabled[name]), args[1:]
        if name in disabled:
            typer.echo(
                f"Component '{name}' is disabled in hirelight.toml. "
                f"Set enabled = true under [components.{name}] to use it.",
                err=True,
            )
            raise typer.Exit(2)
        return super().resolve_command(ctx, args)


def _load_component_group(manifest: ComponentManifest) -> Any:
    """Import a component's Typer app and turn it into a command group named after it."""
    try:
        component_app = load_entry(manifest.cli)
    except EntryPointError as error:
        typer.echo(f"Component '{manifest.name}': {error}", err=True)
        raise typer.Exit(1) from error
    # Wrapping through `add_typer` keeps a one-command app a group (`hirelight x hello`);
    # converting it directly would collapse it into a single command.
    wrapper = typer.Typer()
    wrapper.add_typer(component_app, name=manifest.name, help=manifest.description)
    return typer.main.get_command(wrapper).commands[manifest.name]


def _print_version(value: bool) -> None:
    """Print the installed package version and stop, when `--version` is given."""
    if value:
        typer.echo(f"hirelight {version('hirelight')}")
        raise typer.Exit()


def main(
    show_version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_print_version,
            is_eager=True,
            help="Show the HireLight version and exit.",
        ),
    ] = False,
) -> None:
    """HireLight: personal AI job-hunting copilot."""
    setup_logging()
    try:
        apply_langsmith_settings()
    except ConfigError as error:  # tracing stays off; `doctor` shows the problem
        logger.warning("LangSmith tracing off: %s", error)


def doctor() -> None:
    """Check the environment: Python, uv, .env keys, OmniRoute, Ollama, TeX, data folder."""
    results = run_checks()
    for result in results:
        typer.echo(format_result(result))
    if any(result.status == "fail" for result in results):
        raise typer.Exit(1)


def delete_my_data(
    yes: Annotated[bool, typer.Option("--yes", help="Skip the confirmation prompt.")] = False,
) -> None:
    """Delete everything in the data folder (HIRELIGHT_DATA_DIR), after confirmation."""
    path = StorageSettings().hirelight_data_dir
    if reason := unsafe_reason(path):
        typer.echo(f"Refusing to delete {path}: {reason}.", err=True)
        raise typer.Exit(1)
    entries = sorted(path.iterdir()) if path.is_dir() else []
    if not entries:
        typer.echo(f"Nothing to delete in {path}.")
        return
    typer.echo(f"This deletes everything in {path.resolve()}:")
    for entry in entries:
        typer.echo(f"  {entry.name}{'/' if entry.is_dir() and not entry.is_symlink() else ''}")
    if not yes and typer.prompt(f"Type '{CONFIRM_PHRASE}' to confirm") != CONFIRM_PHRASE:
        typer.echo("Cancelled. Nothing was deleted.")
        raise typer.Exit(1)
    deleted = delete_contents(path)
    typer.echo(f"Deleted {len(deleted)} item(s) from {path}.")
    typer.echo("Note: LangSmith traces are not deleted; remove them in LangSmith.")
    typer.echo("Note: .env, hirelight.toml and the committed fixtures/ are not touched.")


def _load_settings() -> AppSettings:
    """Load `hirelight.toml`, or print the problem and exit 1."""
    try:
        return AppSettings.load()
    except ConfigError as error:
        typer.echo(f"Invalid config: {error}", err=True)
        raise typer.Exit(1) from error


connectors_app = typer.Typer(
    help="List connectors and preview what they extract.", no_args_is_help=True
)


@connectors_app.command("list")
def list_connectors() -> None:
    """Show every connector with its state, capabilities and description."""
    settings = _load_settings()
    for connector in discover_connectors():
        enabled = settings.connectors.get(connector.name, ConnectorSettings()).enabled
        state = "enabled" if enabled else "disabled"
        capabilities = ",".join(sorted(connector.capabilities))
        typer.echo(f"{connector.name:<12}{state:<10}{capabilities:<16}{connector.description}")


@connectors_app.command("fetch")
def fetch(
    name: Annotated[str, typer.Argument(help="Connector name, e.g. files.")],
    target: Annotated[str, typer.Argument(help="What to read, e.g. a file or folder path.")],
    full: Annotated[bool, typer.Option("--full", help="Print the whole text.")] = False,
) -> None:
    """Run a connector and preview the documents it extracts."""
    try:
        result = get_connector(name, _load_settings()).fetch(target)
    except ConnectorError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    for document in result.documents:
        typer.echo(f"{document.name}  {document.media_type}  {len(document.text)} chars")
        for key, value in sorted(document.metadata.items()):
            typer.echo(f"  {key}={value}")
        typer.echo(document.text if full else document.text[:PREVIEW_CHARS])
        typer.echo("")
    for item in result.skipped:
        typer.echo(f"skipped: {item.uri}: {item.reason}")


approvals_app = typer.Typer(
    help="Review what is waiting to leave the machine.", no_args_is_help=True
)


def _approval_store() -> ApprovalStore:
    """The approvals table in the user's database."""
    return ApprovalStore(connect(StorageSettings().db_path))


def _is_interactive() -> bool:
    """True when a person can answer prompts (stdin is a terminal)."""
    return sys.stdin.isatty()


@approvals_app.command("list")
def list_approvals(
    show_all: Annotated[bool, typer.Option("--all", help="Include decided requests.")] = False,
) -> None:
    """List pending approval requests (or all with --all)."""
    requests = _approval_store().list(None if show_all else "pending")
    if not requests:
        typer.echo("No approvals." if show_all else "No pending approvals.")
        return
    for r in requests:
        typer.echo(
            f"{r.id}  {r.status:<10}{r.component:<10}{r.action:<16}{r.target:<28}{r.summary}"
        )


@approvals_app.command("review")
def review_approvals(
    request_id: Annotated[
        str | None, typer.Argument(help="One request id; default: every pending one.")
    ] = None,
) -> None:
    """Approve, edit or reject pending requests. Never decides without a person at a terminal."""
    if not _is_interactive():
        typer.echo("Not a terminal: nothing was decided.", err=True)
        raise typer.Exit(1)
    store = _approval_store()
    if request_id is None:
        requests = store.list("pending")
    else:
        request = store.get(request_id)
        if request is None or request.status != "pending":
            state = request.status if request else "unknown"
            typer.echo(f"{request_id} is {state}, not pending.", err=True)
            raise typer.Exit(1)
        requests = [request]
    if not requests:
        typer.echo("No pending approvals.")
        return
    for request in requests:
        decision = prompt_decision(request)
        if decision is None:
            typer.echo(f"{request.id} skipped (still pending)")
            continue
        try:
            decided = store.decide(request.id, decision)
        except ApprovalError as error:
            typer.echo(f"{request.id}: {error}", err=True)
            continue
        edited = " (edited)" if decision.type == "edit" else ""
        typer.echo(f"{request.id} {decided.status}{edited}")


def build_app() -> typer.Typer:
    """Build the root CLI app with the built-in commands and the component groups."""
    root = typer.Typer(
        cls=ComponentGroup,
        no_args_is_help=True,
        help="HireLight: personal AI job-hunting copilot.",
    )
    root.callback()(main)
    root.command()(doctor)
    root.command("delete-my-data")(delete_my_data)
    root.add_typer(connectors_app, name="connectors")
    root.add_typer(approvals_app, name="approvals")
    return root


app = build_app()
