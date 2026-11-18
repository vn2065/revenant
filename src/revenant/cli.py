"""Command-line interface for Revenant.

`scan` is implemented here (Requirements 13.1 to 13.8). `fix` prints a proposal for one HAUNTED
finding, in either direction, and writes it with `--apply` (Requirements 12.1 to 12.5). `graveyard`
serves the live page; it imports the server only when it runs, so the core needs no web stack
(spec-graveyard Requirements 9 and 14).
Exit codes: 0 when no failing finding exists, 1 when one does, and 2 for a tool error.
"""

import sys
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from revenant.engine import find_fix_plan, scan_project
from revenant.fixes.applying import ApplyError, apply_fix_plan
from revenant.graveyard.page import render_static_page
from revenant.models import Direction, FixProposal, ScanError, Status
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
REPORT_FORMATS = ("md", "json", "html")


@app.command()
def scan(
    path: Annotated[Path, typer.Argument(help="The project to scan. Defaults to the current folder.")] = Path("."),
    report_format: Annotated[str, typer.Option("--format", help="Report format: md (Markdown), json, or html (one static page).")] = "md",
    fail_on: Annotated[
        str,
        typer.Option("--fail-on", help="Comma-separated statuses that make the exit code 1: HAUNTED, DEAD, GHOST."),
    ] = ",".join(FAILING_STATUSES),
    show_alive: Annotated[bool, typer.Option("--show-alive", help="List the ALIVE findings in the Markdown report too.")] = False,
) -> None:
    """Scan a project and report drift between its Kiro specs and its code."""
    if report_format not in REPORT_FORMATS:
        raise typer.BadParameter("choose md, json or html.", param_hint="--format")
    failing = _parse_fail_on(fail_on)
    report = scan_project(path).report
    project_path = None if path == Path(".") else str(path)
    if report_format == "json":
        text = render_json(report)
    elif report_format == "html":
        text = render_static_page(report)
    else:
        text = render_markdown(report, show_alive=show_alive, project_path=project_path)
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.flush()
    if report.errors:
        _print_errors(report.errors)
        raise typer.Exit(EXIT_TOOL_ERROR)
    if any(finding.status.value in failing for finding in report.findings):
        raise typer.Exit(EXIT_DRIFT)
    raise typer.Exit(EXIT_NO_DRIFT)


@app.command()
def fix(
    finding_id: Annotated[str, typer.Argument(help="The ID of a HAUNTED finding, as the report lists it.")],
    direction: Annotated[str, typer.Option("--direction", help="Which side changes: code or spec.")],
    path: Annotated[Path, typer.Option("--path", help="The project to fix. Defaults to the current folder.")] = Path("."),
    apply: Annotated[bool, typer.Option("--apply", help="Write the fix to its file. Without it, the fix is only printed.")] = False,
) -> None:
    """Print the fix for one HAUNTED finding. With --apply, write it to its file."""
    chosen = _parse_direction(direction)
    result = scan_project(path)
    if result.report.errors:
        _print_errors(result.report.errors)
        raise typer.Exit(EXIT_TOOL_ERROR)
    finding = next((item for item in result.report.findings if item.id == finding_id), None)
    if finding is None:
        _refuse(f"no finding has the ID `{finding_id}`. Run `revenant scan` to list the IDs.")
    if finding.status is not Status.HAUNTED:
        _refuse(f"`{finding_id}` is {finding.status.value}, and only HAUNTED findings have a fix.")
    plan = find_fix_plan(result, finding_id, chosen)
    if plan is None:
        _refuse(f"no {chosen.value} fix is available for `{finding_id}`. {finding.hint or ''}".rstrip())
    if not apply:
        sys.stdout.buffer.write(_fix_text(plan.proposal).encode("utf-8"))
        sys.stdout.flush()
        return
    try:
        apply_fix_plan(path, plan)
    except ApplyError as error:
        _refuse(str(error))
    typer.echo(plan.proposal.target_file)


@app.command()
def graveyard(
    path: Annotated[Path, typer.Argument(help="The project to watch. Defaults to the current folder.")] = Path("."),
    port: Annotated[int, typer.Option("--port", help="The port on 127.0.0.1 to serve the live graveyard on.")] = 8666,
) -> None:
    """Serve the live graveyard on 127.0.0.1. It follows your edits, and Resurrect applies a fix."""
    try:
        from revenant.graveyard.server import PortInUseError, serve
    except ImportError:
        _refuse('the live graveyard needs the graveyard extra. Install it with: pip install "revenant[graveyard]"')
    try:
        serve(path, port)
    except PortInUseError as error:
        _refuse(str(error))


def _parse_direction(text: str) -> Direction:
    name = text.strip().lower()
    if name not in (Direction.CODE.value, Direction.SPEC.value):
        raise typer.BadParameter("choose code or spec.", param_hint="--direction")
    return Direction(name)


def _fix_text(proposal: FixProposal) -> str:
    """Return a header, the notes, and then the unified diff. `git apply` reads the diff from its first `---` line."""
    lines = [f"Fix for {proposal.finding_id}, direction {proposal.direction.value}, changing {proposal.target_file}:"]
    lines += [f"Note: {note}" for note in proposal.notes]
    return "\n".join(lines) + "\n\n" + proposal.diff


def _print_errors(errors: tuple[ScanError, ...] | list[ScanError]) -> None:
    for error in errors:
        where = f"{error.location.file}:{error.location.line}: " if error.location is not None else ""
        typer.echo(f"revenant: {where}{error.message}", err=True)


def _refuse(message: str) -> NoReturn:
    typer.echo(f"revenant: {message}", err=True)
    raise typer.Exit(EXIT_TOOL_ERROR)


def _parse_fail_on(text: str) -> frozenset[str]:
    names = {item.strip().upper() for item in text.split(",") if item.strip()}
    if not names:
        raise typer.BadParameter("give at least one status: HAUNTED, DEAD or GHOST.", param_hint="--fail-on")
    unknown = sorted(names - set(FAILING_STATUSES))
    if unknown:
        raise typer.BadParameter(f"unknown status {', '.join(unknown)}; choose from HAUNTED, DEAD and GHOST.", param_hint="--fail-on")
    return frozenset(names)
