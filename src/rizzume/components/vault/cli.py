"""`rizzume vault ...`: ingest files and see what the vault proposed."""

from typing import Annotated

import typer

from rizzume.components.vault.api import ingest
from rizzume.components.vault.evals.spec import SPEC
from rizzume.config import ConfigError, StorageSettings
from rizzume.connectors import ConnectorError
from rizzume.contracts import Fact, IngestReport
from rizzume.evals import add_eval_command
from rizzume.storage import connect, get_contact, load_facts, open_store

app = typer.Typer(help="Profile vault: what Rizzume knows about you.", no_args_is_help=True)


def _report_lines(report: IngestReport) -> list[str]:
    """One line per document (calls model/tool, tokens in/out), skipped files, then tokens."""
    lines = []
    for d in report.documents:
        lines.append(
            f"{d.name}  {d.document_type or '-'}  {d.status}  "
            f"proposed {len(d.facts_proposed)}  unchanged {len(d.facts_unchanged)}  "
            f"questions {len(d.questions)}  ignored {len(d.ignored)}  contact {d.contact}  "
            f"calls {d.model_calls}/{d.tool_calls}  tokens {d.input_tokens}/{d.output_tokens}"
        )
        if d.reason:
            lines.append(f"  {d.reason}")
        if d.contact_differs:
            lines.append(f"  stored contact differs: {', '.join(d.contact_differs)}")
    lines += [f"skipped: {s.uri}: {s.reason}" for s in report.skipped_files]
    tokens = ", ".join(f"{model} {count}" for model, count in report.tokens.items())
    lines.append(f"tokens: {tokens or '0'}")
    return lines


@app.command("ingest")
def ingest_command(
    path: Annotated[str, typer.Argument(help="A file or a folder to read.")],
    force: Annotated[bool, typer.Option(help="Read files again even if already ingested.")] = False,
) -> None:
    """Read files into proposed facts. Review them later; nothing is confirmed here."""
    try:
        report = ingest(path, force=force)
    except (ConnectorError, ConfigError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo("\n".join(_report_lines(report)))
    if any(d.status == "incomplete" for d in report.documents):
        raise typer.Exit(1)


def _fact_lines(facts: list[Fact]) -> list[str]:
    """`id | kind | status | text`, bullets indented under their parent."""
    ids = {fact.id for fact in facts}
    children: dict[str, list[Fact]] = {}
    for fact in facts:
        if fact.part_of in ids:
            children.setdefault(fact.part_of, []).append(fact)
    lines = []
    for fact in facts:
        if fact.part_of not in ids:
            lines.append(f"{fact.id} | {fact.kind} | {fact.status} | {fact.text}")
            lines += [f"    {c.id} | {c.text}" for c in children.get(fact.id, [])]
    return lines


@app.command("show")
def show(
    status: Annotated[
        str | None, typer.Option(help="Only facts with this status: proposed, confirmed, rejected.")
    ] = None,
    kind: Annotated[str | None, typer.Option(help="Only facts of this kind, e.g. project.")] = None,
) -> None:
    """List what the vault holds: facts, then the contact."""
    store = open_store(connect(StorageSettings().db_path))
    facts = [f for f in load_facts(store, status=status) if kind is None or f.kind == kind]
    typer.echo("\n".join(_fact_lines(facts)) or "No facts.")
    contact = get_contact(store)
    typer.echo(f"\ncontact: {contact.model_dump_json(exclude_none=True) if contact else 'none'}")


add_eval_command(app, SPEC)
