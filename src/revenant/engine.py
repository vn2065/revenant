"""Run a scan from start to finish (Requirements 11.1, 11.7, 12.2, 13.1, 13.3, 13.4, 13.8 and 15.3).

The engine reads the specs and the Python files, scans the code for tags, and reports
ambiguous references. If any error exists, the result holds the errors and nothing else:
partial findings could mislead, since a spec that failed to parse would turn every tag
pointing at it into a GHOST. Otherwise each spec is paired with the code. Paired declarations
get ALIVE or HAUNTED findings, unpaired declarations get DEAD findings, and traced requirements
that have no declaration get ALIVE findings. Requirements that nothing reaches are counted as
UNTRACED. Each HAUNTED finding gets its code and spec proposals, which the fix modules check
before they are attached. If a proposal fails its own check, the scan reports an internal error
instead. Findings are sorted by spec, requirement number, name and place.
"""

from pathlib import Path

from revenant import __version__
from revenant.code_scanner.source_scanner import scan_source, unattached_comment_warnings
from revenant.drift.findings import dead_findings, mention_unattached_comments, paired_finding, requirement_findings
from revenant.drift.linking import ambiguous_reference_errors, candidate_specs, ghost_findings, requirement_sort_key, spec_index
from revenant.drift.pairing import pair_declarations
from revenant.fixes.applying import ApplyError, apply_fix_plan
from revenant.fixes.proposals import FixError, FixUnavailable, propose_fixes
from revenant.models import (
    CodeElement,
    Direction,
    EnforcedCriterion,
    ErrorKind,
    Finding,
    FixPlan,
    Pairing,
    Report,
    ScanError,
    ScanResult,
    ScanWarning,
    SourceFile,
    Spec,
    Status,
    Summary,
)
from revenant.project import discover_python_files, read_source_file, read_spec_file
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
    warnings: list[ScanWarning] = []
    sources: dict[str, SourceFile] = {}
    for relative_path in discover_python_files(project_root):
        source = read_source_file(project_root, relative_path)
        if isinstance(source, ScanError):
            errors.append(source)
            continue
        if source is None:
            continue
        sources[source.path] = source
        found, scan_errors = scan_source(source)
        elements.extend(found)
        errors.extend(scan_errors)
        warnings.extend(unattached_comment_warnings(source))
    index = spec_index(specs)
    errors.extend(ambiguous_reference_errors(elements, index))
    if errors:
        return _errors_only(errors, warnings)

    findings: list[Finding] = []
    paired: list[tuple[Finding, Pairing]] = []
    untraced: list[str] = []
    for spec in specs:
        pairings = pair_declarations(spec, elements)
        paired.extend((paired_finding(pairing), pairing) for pairing in pairings if pairing.element is not None)
        findings.extend(dead_findings(pairings))
        traced, spec_untraced = requirement_findings(spec, elements, index)
        findings.extend(traced)
        untraced.extend(spec_untraced)
    findings.extend(finding for finding, _ in paired)
    findings.extend(ghost_findings(elements, index))
    findings = mention_unattached_comments(findings, sorted(warnings, key=_warning_order))
    findings.sort(key=_finding_order)
    haunted = {finding.id: pairing for finding, pairing in paired if finding.status is Status.HAUNTED}
    findings, plans, problems = _attach_proposals(findings, haunted, sources, project_root)
    if problems:
        return _errors_only(problems, warnings)
    summary = Summary(
        alive=_count(findings, Status.ALIVE),
        haunted=_count(findings, Status.HAUNTED),
        dead=_count(findings, Status.DEAD),
        ghost=_count(findings, Status.GHOST),
        untraced=len(untraced),
        untraced_requirements=tuple(untraced),
    )
    return ScanResult(
        report=Report(
            tool_version=__version__,
            summary=summary,
            findings=tuple(findings),
            warnings=tuple(sorted(warnings, key=_warning_order)),
            requirement_titles=requirement_titles(specs),
            enforced=enforced_criteria(elements, index),
        ),
        fix_plans=tuple(plans),
    )


@implements("drift-detector-core/REQ-22.2")
def enforced_criteria(elements: list[CodeElement], index: dict[str, frozenset[str]]) -> tuple[EnforcedCriterion, ...]:
    """Return one entry per contract whose reference resolves to exactly one spec, in a fixed order."""
    enforced = []
    for element in elements:
        for contract in element.contracts:
            specs = candidate_specs(contract.reference, index)
            if len(specs) == 1:
                enforced.append(
                    EnforcedCriterion(
                        requirement_id=f"{specs[0]}/{contract.reference.requirement_id}",
                        kind=contract.kind,
                        subject=element.qualified_name,
                        location=contract.reference.location,
                    )
                )
    enforced.sort(
        key=lambda item: (item.requirement_id.rpartition("/")[0], requirement_sort_key(item.requirement_id), item.subject, item.location.file, item.location.line)
    )
    return tuple(enforced)


@implements("drift-detector-core/REQ-21.2", "drift-detector-core/REQ-21.3")
def requirement_titles(specs: list[Spec]) -> dict[str, str]:
    """Return the title of each titled requirement, keyed by its qualified ID (`spec/REQ-N`), with the keys sorted."""
    titles = {f"{spec.name}/REQ-{requirement.number}": requirement.title for spec in specs for requirement in spec.requirements if requirement.title}
    return dict(sorted(titles.items()))


@implements("drift-detector-core/REQ-12.2", "drift-detector-core/REQ-12.5")
def find_fix_plan(result: ScanResult, finding_id: str, direction: Direction) -> FixPlan | None:
    """Return the fix plan for a finding and direction, or None if the scan has none."""
    for plan in result.fix_plans:
        if plan.proposal.finding_id == finding_id and plan.proposal.direction is direction:
            return plan
    return None


class FixRefused(Exception):
    """A fix cannot be given or written. `errors` holds the scan's errors when the scan itself failed."""

    def __init__(self, message: str, errors: tuple[ScanError, ...] = ()) -> None:
        super().__init__(message)
        self.errors = errors


@implements("mcp-server/REQ-4.2", "mcp-server/REQ-4.4", "mcp-server/REQ-4.5", "mcp-server/REQ-5.2")
def fix_finding(project_root: Path, finding_id: str, direction: Direction, apply: bool) -> FixPlan:
    """Return the fix for one HAUNTED finding in one direction. With `apply`, write it to its file first.

    This is the only fix path: `revenant fix` and the MCP fix tool both call it, so they cannot disagree.
    A fresh scan runs on every call. Without `apply`, nothing is written.

    Raises:
        FixRefused: the scan has errors, the ID is unknown, the finding is not HAUNTED, the direction has no
            proposal, or the file changed since the scan or cannot be written. Nothing is written in any case.
    """
    result = scan_project(project_root)
    if result.report.errors:
        raise FixRefused("the scan reports errors, so no fix is offered.", result.report.errors)
    finding = next((item for item in result.report.findings if item.id == finding_id), None)
    if finding is None:
        raise FixRefused(f"no finding has the ID `{finding_id}`. Run `revenant scan` to list the IDs.")
    if finding.status is not Status.HAUNTED:
        raise FixRefused(f"`{finding_id}` is {finding.status.value}, and only HAUNTED findings have a fix.")
    plan = find_fix_plan(result, finding_id, direction)
    if plan is None:
        raise FixRefused(f"no {direction.value} fix is available for `{finding_id}`. {finding.hint or ''}".rstrip())
    if apply:
        try:
            apply_fix_plan(project_root, plan)
        except ApplyError as error:
            raise FixRefused(str(error)) from error
    return plan


def _attach_proposals(
    findings: list[Finding],
    haunted: dict[str, Pairing],
    sources: dict[str, SourceFile],
    project_root: Path,
) -> tuple[list[Finding], list[FixPlan], list[ScanError]]:
    """Return the findings with the proposals of each HAUNTED finding, the plans, and any internal errors.

    Only HAUNTED findings get proposals (Requirement 11.7). A layout that a proposal does not
    rewrite gets a hint in place of its proposals. A proposal that fails its own check is an internal
    error, and the caller then reports errors only.
    """
    attached: list[Finding] = []
    plans: list[FixPlan] = []
    problems: list[ScanError] = []
    designs: dict[str, SourceFile] = {}
    for finding in findings:
        pairing = haunted.get(finding.id)
        if pairing is None or pairing.element is None:
            attached.append(finding)
            continue
        try:
            design = _design_source(project_root, pairing.declaration.location.file, designs)
            code_plan, spec_plan = propose_fixes(finding, pairing, design, sources[pairing.element.file])
        except FixUnavailable as unavailable:
            attached.append(finding.model_copy(update={"hint": str(unavailable)}))
        except FixError as error:
            problems.append(
                ScanError(
                    kind=ErrorKind.INTERNAL,
                    message=f"The proposals for `{finding.id}` failed their own check, so they are not offered. This is a Revenant bug: {error}",
                    location=pairing.element.location,
                )
            )
            attached.append(finding)
        else:
            plans.extend((code_plan, spec_plan))
            attached.append(finding.model_copy(update={"fixes": (code_plan.proposal, spec_plan.proposal)}))
    return attached, plans, problems


def _design_source(project_root: Path, relative_path: str, cache: dict[str, SourceFile]) -> SourceFile:
    """Return the spec file that holds a declaration, read once per scan."""
    if relative_path not in cache:
        source = read_spec_file(project_root, relative_path)
        if isinstance(source, ScanError):
            raise FixError(f"the spec file {relative_path} could not be read again: {source.message}")
        cache[relative_path] = source
    return cache[relative_path]


def _errors_only(errors: list[ScanError], warnings: list[ScanWarning]) -> ScanResult:
    report = Report(
        tool_version=__version__,
        summary=Summary(),
        findings=(),
        errors=tuple(sorted(errors, key=_error_order)),
        warnings=tuple(sorted(warnings, key=_warning_order)),
    )
    return ScanResult(report=report)


def _count(findings: list[Finding], status: Status) -> int:
    return sum(1 for finding in findings if finding.status is status)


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


def _warning_order(warning: ScanWarning) -> tuple[str, int]:
    return (warning.location.file, warning.location.line)
