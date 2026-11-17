"""Build findings from pairings and requirements (Requirements 6, 8 and 10).

ALIVE when a paired declaration matches its code, and HAUNTED when it differs. DEAD when no
code pairs with a declaration. ALIVE for a traced requirement that has no declaration.
Untraced requirements are only counted, never reported. GHOST findings come in task 3.4.
"""

from revenant.drift.comparison import compare_shapes
from revenant.drift.linking import candidate_specs, covers, requirement_sort_key, traced_requirement_numbers
from revenant.drift.kinds import shape_kind
from revenant.models import (
    CodeElement,
    Difference,
    DifferenceKind,
    Finding,
    FindingKind,
    InterfaceDeclaration,
    Pairing,
    Requirement,
    ScanWarning,
    Severity,
    Spec,
    Status,
)
from revenant.runtime import implements

_SEVERITY: dict[DifferenceKind, Severity] = {
    DifferenceKind.NAME: Severity.HIGH,
    DifferenceKind.PARAMETER_MISSING_IN_CODE: Severity.HIGH,
    DifferenceKind.PARAMETER_EXTRA_IN_CODE: Severity.HIGH,
    DifferenceKind.PARAMETER_NAME: Severity.HIGH,
    DifferenceKind.PARAMETER_KIND: Severity.HIGH,
    DifferenceKind.PARAMETER_OPTIONALITY: Severity.HIGH,
    DifferenceKind.PARAMETER_ANNOTATION: Severity.MEDIUM,
    DifferenceKind.PARAMETER_DEFAULT: Severity.LOW,
    DifferenceKind.RETURN_ANNOTATION: Severity.MEDIUM,
    DifferenceKind.FIELD_MISSING_IN_CODE: Severity.HIGH,
    DifferenceKind.FIELD_EXTRA_IN_CODE: Severity.HIGH,
    DifferenceKind.FIELD_OPTIONALITY: Severity.HIGH,
    DifferenceKind.FIELD_ANNOTATION: Severity.MEDIUM,
    DifferenceKind.FIELD_DEFAULT: Severity.LOW,
    DifferenceKind.FIELD_DEFAULT_FACTORY: Severity.LOW,
}
_RANK = {Severity.NONE: 0, Severity.LOW: 1, Severity.MEDIUM: 2, Severity.HIGH: 3}


@implements("drift-detector-core/REQ-10.4", "drift-detector-core/REQ-10.5")
def severity_of(kind: DifferenceKind) -> Severity:
    """Return the severity of one kind of difference, as the table in product.md and design.md gives it."""
    return _SEVERITY[kind]


@implements("drift-detector-core/REQ-10.6")
def highest_severity(differences: list[Difference]) -> Severity:
    """Return the highest severity among the differences, or `none` when there are none."""
    return max((severity_of(difference.kind) for difference in differences), key=_RANK.__getitem__, default=Severity.NONE)


@implements("drift-detector-core/REQ-10.1", "drift-detector-core/REQ-10.3")
def finding_id(declaration: InterfaceDeclaration) -> str:
    """Return `<spec>/<first ID>/<qualified name>`. It holds no line numbers, so it survives edits elsewhere."""
    first = min(declaration.requirement_ids, key=requirement_sort_key)
    return f"{declaration.spec}/{first}/{declaration.qualified_name}"


@implements("drift-detector-core/REQ-6.1", "drift-detector-core/REQ-6.4", "drift-detector-core/REQ-10.1")
def paired_finding(pairing: Pairing) -> Finding:
    """Return the ALIVE or HAUNTED finding for a declaration that has a paired code element.

    Raises:
        ValueError: if the pairing has no element. Use `dead_findings` for unpaired declarations.
    """
    if pairing.element is None:
        raise ValueError("paired_finding needs a paired code element")
    declaration, element = pairing.declaration, pairing.element
    differences = compare_shapes(declaration.shape, element.shape)
    return Finding(
        id=finding_id(declaration),
        status=Status.HAUNTED if differences else Status.ALIVE,
        severity=highest_severity(differences),
        spec=declaration.spec,
        requirement_ids=declaration.requirement_ids,
        subject=declaration.qualified_name,
        kind=shape_kind(declaration.qualified_name, declaration.shape),
        spec_location=declaration.location,
        code_location=element.location,
        differences=tuple(differences),
        hint=None,
        fixes=(),
    )


@implements("drift-detector-core/REQ-8.1", "drift-detector-core/REQ-8.2", "drift-detector-core/REQ-10.2", "drift-detector-core/REQ-10.7")
def dead_findings(pairings: list[Pairing]) -> list[Finding]:
    """Return a DEAD finding for each declaration that no code pairs with, in the order given.

    A declared method is reported only when its class has code. When the class is DEAD, the
    class finding already names the cause, so its methods get no finding of their own (8.2).
    """
    classes = {pairing.declaration.qualified_name: pairing for pairing in pairings if "." not in pairing.declaration.qualified_name}
    findings: list[Finding] = []
    for pairing in pairings:
        if pairing.element is not None:
            continue
        class_name, separator, _ = pairing.declaration.qualified_name.rpartition(".")
        class_pairing = classes.get(class_name)
        if separator and (class_pairing is None or class_pairing.element is None):
            continue
        findings.append(_dead_finding(pairing.declaration))
    return findings


@implements("drift-detector-core/REQ-8.3", "drift-detector-core/REQ-8.4", "drift-detector-core/REQ-10.1")
def requirement_findings(spec: Spec, elements: list[CodeElement], index: dict[str, frozenset[str]]) -> tuple[list[Finding], list[str]]:
    """Return the ALIVE finding of each traced requirement without declarations, and the untraced requirements.

    A requirement has declarations when a declaration names it or one of its criteria, and it
    then gets no finding here. Without declarations, a requirement is traced when a tag names it
    or one of its criteria. The untraced requirements come back as qualified IDs, in numeric
    order, and get no finding (8.3).
    """
    traced = traced_requirement_numbers(spec.name, elements, index)
    findings: list[Finding] = []
    untraced: list[str] = []
    for requirement in sorted(spec.requirements, key=lambda item: item.number):
        requirement_id = f"REQ-{requirement.number}"
        if any(covers(requirement_id, declared) for interface in spec.interfaces for declared in interface.requirement_ids):
            continue
        if requirement.number in traced:
            findings.append(_traced_requirement_finding(spec.name, requirement, elements, index))
        else:
            untraced.append(f"{spec.name}/{requirement_id}")
    return findings, untraced


def _dead_finding(declaration: InterfaceDeclaration) -> Finding:
    lowest = min(declaration.requirement_ids, key=requirement_sort_key)
    return Finding(
        id=finding_id(declaration),
        status=Status.DEAD,
        severity=Severity.HIGH,
        spec=declaration.spec,
        requirement_ids=declaration.requirement_ids,
        subject=declaration.qualified_name,
        kind=shape_kind(declaration.qualified_name, declaration.shape),
        spec_location=declaration.location,
        code_location=None,
        differences=(),
        hint=(
            f"No code is linked to `{declaration.qualified_name}`. "
            f'Tag its implementation with `@implements("{declaration.spec}/{lowest}")`, or remove the declaration from design.md.'
        ),
        fixes=(),
    )


def _traced_requirement_finding(spec_name: str, requirement: Requirement, elements: list[CodeElement], index: dict[str, frozenset[str]]) -> Finding:
    """Return the ALIVE finding of a requirement that tags reach. Its code location is the first tagging element."""
    requirement_id = f"REQ-{requirement.number}"
    tracing = [
        element
        for element in elements
        if any(candidate_specs(reference, index) == (spec_name,) and covers(requirement_id, reference.requirement_id) for reference in element.references)
    ]
    first = min(tracing, key=lambda element: (element.file, element.location.line))
    return Finding(
        id=f"{spec_name}/{requirement_id}",
        status=Status.ALIVE,
        severity=Severity.NONE,
        spec=spec_name,
        requirement_ids=(requirement_id,),
        subject=requirement_id,
        kind=FindingKind.REQUIREMENT,
        spec_location=requirement.location,
        code_location=first.location,
        differences=(),
        hint=None,
        fixes=(),
    )


@implements("drift-detector-core/REQ-19.3")
def mention_unattached_comments(findings: list[Finding], warnings: list[ScanWarning]) -> list[Finding]:
    """Return the findings, with one sentence added to the hint of each DEAD finding that a warned comment points at.

    A warned comment points at a DEAD finding when the definition that follows the comment has the
    finding's qualified name. The first such warning, in the order given, is the one named.
    """
    result: list[Finding] = []
    for finding in findings:
        match = next((warning for warning in warnings if finding.status is Status.DEAD and warning.definition == finding.subject), None)
        if match is None or finding.hint is None:
            result.append(finding)
            continue
        sentence = (
            f" A `# spec:` comment at {match.location.file}:{match.location.line} is not attached to it: "
            "a blank line or other code separates it from the definition."
        )
        result.append(finding.model_copy(update={"hint": finding.hint + sentence}))
    return result
