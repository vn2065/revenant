"""Render a report as Markdown for people (Requirements 14.3 to 14.5).

Layout: a title, the summary counts, the errors if there are any, one section per spec with
one subsection per requirement (in numeric order), and a Ghosts section. A finding that names
several requirements appears under its lowest one. Status words are the exact vocabulary,
and the output depends only on the report, so the same report always renders the same text.
"""

import re
from collections import defaultdict

from revenant.drift.linking import requirement_sort_key
from revenant.models import Finding, Report, ScanError, ScanWarning, Status
from revenant.report.wording import describe_difference
from revenant.runtime import implements

NO_REQUIREMENT = "(no requirement)"


@implements(
    "drift-detector-core/REQ-14.3",
    "drift-detector-core/REQ-14.4",
    "drift-detector-core/REQ-14.5",
    "drift-detector-core/REQ-14.6",
    "drift-detector-core/REQ-14.7",
    "drift-detector-core/REQ-14.8",
    "drift-detector-core/REQ-18.3",
    "drift-detector-core/REQ-19.4",
)
def render_markdown(report: Report, show_alive: bool = False, project_path: str | None = None) -> str:
    """Return the Markdown report for `report`, ending with a newline.

    ALIVE findings are left out unless `show_alive` is true. When any are left out, the report
    ends with a line that says how many, so the reader knows they exist (14.6). `project_path` is
    the folder the scan was given when it is not the current folder. The fix commands then name it
    with `--path`, so that they can be copied and run as they are.
    """
    lines = ["# Revenant report", ""]
    lines += _summary(report)
    if report.errors:
        lines += _errors(report.errors)
    if report.warnings:
        lines += _warnings(report.warnings)
    grouped: dict[str, dict[str, list[Finding]]] = defaultdict(lambda: defaultdict(list))
    hidden = 0
    for finding in report.findings:
        if finding.status is Status.GHOST:
            continue
        if finding.status is Status.ALIVE and not show_alive:
            hidden += 1
            continue
        grouped[finding.spec or ""][_first_requirement(finding)].append(finding)
    for spec in sorted(grouped):
        lines += [f"## {spec or '(no spec)'}", ""]
        for requirement in sorted(grouped[spec], key=_requirement_order):
            lines += [f"### {requirement}", ""]
            for finding in sorted(grouped[spec][requirement], key=lambda item: (item.subject, item.id)):
                lines += _finding(finding, level=4, project_path=project_path)
    lines += _ghosts(report.findings, project_path)
    if hidden:
        lines += ["", f"{hidden} ALIVE (hidden; use --show-alive)"]
    return "\n".join(lines).rstrip("\n") + "\n"


def _summary(report: Report) -> list[str]:
    summary = report.summary
    untraced = ", ".join(summary.untraced_requirements) if summary.untraced_requirements else "none"
    return [
        "## Summary",
        "",
        "| Status | Count |",
        "| --- | --- |",
        f"| ALIVE | {summary.alive} |",
        f"| HAUNTED | {summary.haunted} |",
        f"| DEAD | {summary.dead} |",
        f"| GHOST | {summary.ghost} |",
        "",
        f"UNTRACED: {summary.untraced} (not a finding; requirements with no interface and no tag: {untraced})",
        "",
        *_enforced(report),
    ]


def _enforced(report: Report) -> list[str]:
    """The criteria enforced by runtime contracts, when there are any (drift-detector-core Requirement 22.4)."""
    if not report.enforced:
        return []
    criteria = list(dict.fromkeys(item.requirement_id for item in report.enforced))
    return [f"ENFORCED: {len(criteria)} {'criterion' if len(criteria) == 1 else 'criteria'} by contracts ({', '.join(criteria)})", ""]


def _errors(errors: tuple[ScanError, ...]) -> list[str]:
    lines = ["## Errors", ""]
    for error in errors:
        where = f"{error.location.file}:{error.location.line}: " if error.location is not None else ""
        lines.append(f"- {error.kind.value}: {where}{error.message}")
    return [*lines, ""]


def _ghosts(findings: tuple[Finding, ...], project_path: str | None) -> list[str]:
    ghosts = sorted((finding for finding in findings if finding.status is Status.GHOST), key=lambda item: item.id)
    lines = ["## Ghosts", ""]
    if not ghosts:
        return [*lines, "No ghost findings.", ""]
    for finding in ghosts:
        lines += _finding(finding, level=3, project_path=project_path)
    return lines


def _finding(finding: Finding, level: int, project_path: str | None = None) -> list[str]:
    heading = "#" * level
    lines = [f"{heading} {finding.status.value} {finding.subject}", ""]
    lines.append(f"- Severity: {finding.severity.value}")
    if finding.status is not Status.ALIVE:
        lines.append(f"- Finding ID: `{finding.id}`")
    if finding.status is Status.HAUNTED and finding.fixes:
        lines += _fix_commands(finding.id, project_path)
    if finding.spec_location is not None:
        lines.append(f"- Spec location: `{finding.spec_location.file}:{finding.spec_location.line}`")
    if finding.code_location is not None:
        lines.append(f"- Code location: `{finding.code_location.file}:{finding.code_location.line}`")
    lines.append("")
    if finding.differences:
        lines += [f"- {describe_difference(difference)}" for difference in finding.differences]
        lines.append("")
    for proposal in finding.fixes:
        lines += [f"Fix, direction `{proposal.direction.value}`, for `{proposal.target_file}`:", ""]
        lines += [f"- {note}" for note in proposal.notes]
        if proposal.notes:
            lines.append("")
        fence = _fence(proposal.diff)
        lines += [f"{fence}diff", proposal.diff.rstrip("\n"), fence, ""]
    if finding.hint is not None:
        lines += [f"Hint: {finding.hint}", ""]
    return lines


def _fix_commands(finding_id: str, project_path: str | None) -> list[str]:
    """Return one line per direction with the command that applies that fix (Requirement 12.3)."""
    where = f" --path {_quoted(project_path)}" if project_path else ""
    return [
        f"- Code fix: `revenant fix {finding_id} --direction code{where} --apply`",
        f"- Spec fix: `revenant fix {finding_id} --direction spec{where} --apply`",
        "",
    ]


def _quoted(path: str) -> str:
    return f'"{path}"' if " " in path else path


def _first_requirement(finding: Finding) -> str:
    if not finding.requirement_ids:
        return NO_REQUIREMENT
    return f"{min(finding.requirement_ids, key=requirement_sort_key)}"


def _requirement_order(requirement: str) -> tuple[int, tuple[int, ...]]:
    if requirement == NO_REQUIREMENT:
        return (1, ())
    return (0, requirement_sort_key(requirement))


def _fence(text: str) -> str:
    """Return a code fence longer than any run of backticks in `text`, so the diff cannot close it."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def _warnings(warnings: tuple[ScanWarning, ...]) -> list[str]:
    """List the warnings after the errors, one bullet each (Requirement 19.4). They change no finding."""
    return ["## Warnings", "", *[f"- {warning.message}" for warning in warnings], ""]
