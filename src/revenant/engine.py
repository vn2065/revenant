"""Run a scan from start to finish (Requirements 12.2, 13.1, 13.3, 13.4, 13.8 and 15.3).

The engine reads the specs and the Python files, scans the code for tags, and reports
ambiguous references. If any error exists, the result holds the errors and nothing else:
partial findings could mislead, since a spec that failed to parse would turn every tag
pointing at it into a GHOST. Otherwise each spec is paired with the code and every paired
declaration gets a finding. Findings are sorted by spec, requirement number, name and place.
"""

from pathlib import Path

from revenant import __version__
from revenant.code_scanner.source_scanner import scan_source
from revenant.drift.findings import paired_finding
from revenant.drift.linking import ambiguous_reference_errors, requirement_sort_key, spec_index
from revenant.drift.pairing import pair_declarations
from revenant.models import Direction, Finding, FixPlan, Report, ScanError, ScanResult, Status, Summary
from revenant.project import discover_python_files, read_source_file
from revenant.runtime import implements
from revenant.spec_parser.spec_loader import load_specs


@implements(
    "drift-detector-core/REQ-13.1",
    "drift-detector-core/REQ-13.3",
    "drift-detector-core/REQ-13.4",
    "drift-detector-core/REQ-13.8",
    "drift-detector-core/REQ-15.3",
)
def scan_project(project_root: Path) -> ScanResult:
    """Scan a project and return its report. The project is read but never written."""
    specs, spec_errors = load_specs(project_root)
    errors: list[ScanError] = list(spec_errors)
    elements = []
    for relative_path in discover_python_files(project_root):
        source = read_source_file(project_root, relative_path)
        if isinstance(source, ScanError):
            errors.append(source)
            continue
        if source is None:
            continue
        found, scan_errors = scan_source(source)
        elements.extend(found)
        errors.extend(scan_errors)
    errors.extend(ambiguous_reference_errors(elements, spec_index(specs)))
    if errors:
        report = Report(tool_version=__version__, summary=Summary(), findings=(), errors=tuple(sorted(errors, key=_error_order)))
        return ScanResult(report=report)

    findings: list[Finding] = []
    for spec in specs:
        for pairing in pair_declarations(spec, elements):
            if pairing.element is not None:
                findings.append(paired_finding(pairing))
    findings.sort(key=_finding_order)
    summary = Summary(
        alive=sum(1 for finding in findings if finding.status is Status.ALIVE),
        haunted=sum(1 for finding in findings if finding.status is Status.HAUNTED),
    )
    return ScanResult(report=Report(tool_version=__version__, summary=summary, findings=tuple(findings)))


@implements("drift-detector-core/REQ-12.2", "drift-detector-core/REQ-12.5")
def find_fix_plan(result: ScanResult, finding_id: str, direction: Direction) -> FixPlan | None:
    """Return the fix plan for a finding and direction, or None if the scan has none."""
    for plan in result.fix_plans:
        if plan.proposal.finding_id == finding_id and plan.proposal.direction is direction:
            return plan
    return None


def _finding_order(finding: Finding) -> tuple[str, tuple[int, ...], str, str, int, str]:
    first = min((requirement_sort_key(requirement_id) for requirement_id in finding.requirement_ids), default=())
    location = finding.code_location or finding.spec_location
    return (
        finding.spec or "",
        first,
        finding.subject,
        location.file if location is not None else "",
        location.line if location is not None else 0,
        finding.id,
    )


def _error_order(error: ScanError) -> tuple[str, int, str, str]:
    location = error.location
    return (location.file if location is not None else "", location.line if location is not None else 0, error.kind.value, error.message)
