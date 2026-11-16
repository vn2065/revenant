"""Command-line interface for Revenant.

`scan` is implemented here (Requirements 13.1 to 13.8). `fix` is a placeholder until task 4.6.
Exit codes: 0 when no failing finding exists, 1 when one does, and 2 for a tool error.
"""

import sys
from pathlib import Path
from typing import Annotated

import typer

from revenant.engine import scan_project
from revenant.report.json_report import render_json
from revenant.report.markdown_report import render_markdown

app = typer.Typer(
    name="revenant",
    help="Revenant: living specs for Kiro. Detects drift between Kiro specs and Python code.",
    no_args_is_help=True,
    add_completion=False,
)

EXIT_NO_DRIFT = 0
EXIT_DRIFT = 1
EXIT_TOOL_ERROR = 2
FAILING_STATUSES = ("HAUNTED", "DEAD", "GHOST")
REPORT_FORMATS = ("md", "json")
NOT_IMPLEMENTED_EXIT_CODE = 2


@app.command()
def scan(
    path: Annotated[Path, typer.Argument(help="The project to scan. Defaults to the current folder.")] = Path("."),
    report_format: Annotated[str, typer.Option("--format", help="Report format: md (Markdown) or json.")] = "md",
    fail_on: Annotated[
        str,
        typer.Option("--fail-on", help="Comma-separated statuses that make the exit code 1: HAUNTED, DEAD, GHOST."),
    ] = ",".join(FAILING_STATUSES),
    show_alive: Annotated[bool, typer.Option("--show-alive", help="List the ALIVE findings in the Markdown report too.")] = False,
) -> None:
    """Scan a project and report drift between its Kiro specs and its code."""
    if report_format not in REPORT_FORMATS:
        raise typer.BadParameter("choose md or json.", param_hint="--format")
    failing = _parse_fail_on(fail_on)
    report = scan_project(path).report
    text = render_json(report) if report_format == "json" else render_markdown(report, show_alive=show_alive)
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.flush()
    if report.errors:
        for error in report.errors:
            where = f"{error.location.file}:{error.location.line}: " if error.location is not None else ""
            typer.echo(f"revenant: {where}{error.message}", err=True)
        raise typer.Exit(EXIT_TOOL_ERROR)
    if any(finding.status.value in failing for finding in report.findings):
        raise typer.Exit(EXIT_DRIFT)
    raise typer.Exit(EXIT_NO_DRIFT)


@app.command()
def fix() -> None:
    """Print a fix for one HAUNTED finding, and write it with --apply."""
    typer.echo("revenant fix is not implemented yet (tasks 4.6 and 5.3).", err=True)
    raise typer.Exit(NOT_IMPLEMENTED_EXIT_CODE)


def _parse_fail_on(text: str) -> frozenset[str]:
    names = {item.strip().upper() for item in text.split(",") if item.strip()}
    if not names:
        raise typer.BadParameter("give at least one status: HAUNTED, DEAD or GHOST.", param_hint="--fail-on")
    unknown = sorted(names - set(FAILING_STATUSES))
    if unknown:
        raise typer.BadParameter(f"unknown status {', '.join(unknown)}; choose from HAUNTED, DEAD and GHOST.", param_hint="--fail-on")
    return frozenset(names)
