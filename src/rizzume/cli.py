"""Root command line interface: `uv run rizzume ...`.

Components register their own subcommands here in later specs (F-005).
"""

from importlib.metadata import version
from typing import Annotated

import typer

app = typer.Typer(
    no_args_is_help=True,
    help="Rizzume: personal AI job-hunting copilot.",
)


def _print_version(value: bool) -> None:
    """Print the installed package version and stop, when `--version` is given."""
    if value:
        typer.echo(f"rizzume {version('rizzume')}")
        raise typer.Exit()


@app.callback()
def main(
    show_version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_print_version,
            is_eager=True,
            help="Show the Rizzume version and exit.",
        ),
    ] = False,
) -> None:
    """Rizzume: personal AI job-hunting copilot."""
