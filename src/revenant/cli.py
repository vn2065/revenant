"""Command-line interface for Revenant.

The commands are placeholders until task 1.12 (`scan`) and tasks 4.6 and 5.3 (`fix`).
"""

import typer

app = typer.Typer(
    name="revenant",
    help="Revenant: living specs for Kiro. Detects drift between Kiro specs and Python code.",
    no_args_is_help=True,
    add_completion=False,
)

NOT_IMPLEMENTED_EXIT_CODE = 2


@app.command()
def scan() -> None:
    """Scan a project and report drift between its Kiro specs and its code."""
    typer.echo("revenant scan is not implemented yet (task 1.12).", err=True)
    raise typer.Exit(NOT_IMPLEMENTED_EXIT_CODE)


@app.command()
def fix() -> None:
    """Print a fix for one HAUNTED finding, and write it with --apply."""
    typer.echo("revenant fix is not implemented yet (tasks 4.6 and 5.3).", err=True)
    raise typer.Exit(NOT_IMPLEMENTED_EXIT_CODE)
