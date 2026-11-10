"""Build findings from pairings (Requirements 6.1, 6.4 and 10.1 to 10.6).

Task 1.10 builds the paired rows of the findings table in design.md: ALIVE when a paired
declaration matches its code, HAUNTED when it differs. DEAD and UNTRACED come in task 3.3,
and GHOST in task 3.4.
"""

from revenant.drift.comparison import compare_shapes
from revenant.drift.linking import requirement_sort_key
from revenant.models import Difference, DifferenceKind, Finding, InterfaceDeclaration, Pairing, Severity, Status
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
        ValueError: if the pairing has no element. Unpaired declarations are task 3.3.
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
        spec_location=declaration.location,
        code_location=element.location,
        differences=tuple(differences),
        hint=None,
        fixes=(),
    )
