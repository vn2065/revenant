"""Resolve tag references to specs, decide coverage, trace requirements, and report unknown references.

A reference is qualified (`candy-ledger/REQ-1.2`) or plain (`REQ-1.2`). A qualified reference
names one spec, and it resolves only if that spec defines the ID. A plain reference resolves
to the one spec that defines the ID; when several do, it is an `ambiguous_reference` error.
A reference that no spec defines is unknown, and it is reported as a GHOST finding.

Coverage: a tag naming `REQ-N` covers `REQ-N` and every `REQ-N.M`. A tag naming `REQ-N.M`
covers only itself. Coverage compares dot-separated numbers, so `REQ-1` does not cover
`REQ-10`.
"""

from revenant.drift.kinds import shape_kind
from revenant.models import CodeElement, ErrorKind, Finding, ScanError, Severity, Spec, SpecReference, Status
from revenant.runtime import implements
from revenant.spec_parser.requirements_parser import requirement_ids


@implements("drift-detector-core/REQ-5.6", "drift-detector-core/REQ-5.7")
def covers(reference_id: str, target_id: str) -> bool:
    """Return true when a tag naming `reference_id` covers the requirement `target_id`."""
    return reference_id == target_id or target_id.startswith(reference_id + ".")


@implements("drift-detector-core/REQ-3.9")
def spec_index(specs: list[Spec]) -> dict[str, frozenset[str]]:
    """Map each spec name to the IDs it defines: `REQ-N` and every `REQ-N.M`."""
    return {spec.name: requirement_ids(spec.requirements) for spec in specs}


@implements("drift-detector-core/REQ-3.9", "drift-detector-core/REQ-3.10")
def candidate_specs(reference: SpecReference, index: dict[str, frozenset[str]]) -> tuple[str, ...]:
    """Return the specs a reference could mean, sorted by name.

    One entry means the reference resolves. No entry means it is unknown. Several entries
    mean an unqualified reference is ambiguous.
    """
    if reference.spec is not None:
        defined = index.get(reference.spec, frozenset())
        return (reference.spec,) if reference.requirement_id in defined else ()
    return tuple(name for name in sorted(index) if reference.requirement_id in index[name])


@implements("drift-detector-core/REQ-3.11")
def ambiguous_reference_errors(elements: list[CodeElement], index: dict[str, frozenset[str]]) -> list[ScanError]:
    """Report each unqualified reference that more than one spec defines, at the tag's line."""
    errors: list[ScanError] = []
    for element in elements:
        for reference in element.references:
            if reference.spec is not None:
                continue
            specs = candidate_specs(reference, index)
            if len(specs) > 1:
                errors.append(
                    ScanError(
                        kind=ErrorKind.AMBIGUOUS_REFERENCE,
                        message=(
                            f"{reference.requirement_id} is defined by more than one spec: {', '.join(specs)}. "
                            f"Qualify the tag with its spec, for example '{specs[0]}/{reference.requirement_id}'."
                        ),
                        location=reference.location,
                    )
                )
    return errors


@implements("drift-detector-core/REQ-8.3", "drift-detector-core/REQ-8.4")
def traced_requirement_numbers(spec_name: str, elements: list[CodeElement], index: dict[str, frozenset[str]]) -> frozenset[int]:
    """Return the numbers N of requirements that some tag names, as `REQ-N` or `REQ-N.M`."""
    numbers: set[int] = set()
    for element in elements:
        for reference in element.references:
            if candidate_specs(reference, index) == (spec_name,):
                numbers.add(requirement_sort_key(reference.requirement_id)[0])
    return frozenset(numbers)


@implements("drift-detector-core/REQ-9.1", "drift-detector-core/REQ-9.2", "drift-detector-core/REQ-10.2", "drift-detector-core/REQ-10.7")
def ghost_findings(elements: list[CodeElement], index: dict[str, frozenset[str]]) -> list[Finding]:
    """Return one GHOST finding for each reference that no spec defines, at the line of its tag."""
    return [_ghost_finding(element, reference, index) for element in elements for reference in element.references if not candidate_specs(reference, index)]


def _ghost_finding(element: CodeElement, reference: SpecReference, index: dict[str, frozenset[str]]) -> Finding:
    written = reference.requirement_id if reference.spec is None else f"{reference.spec}/{reference.requirement_id}"
    return Finding(
        id=f"ghost/{element.file}/{element.qualified_name}/{written}",
        status=Status.GHOST,
        severity=Severity.MEDIUM,
        spec=reference.spec,
        requirement_ids=(reference.requirement_id,),
        subject=element.qualified_name,
        kind=shape_kind(element.qualified_name, element.shape),
        spec_location=None,
        code_location=reference.location,
        differences=(),
        hint=_ghost_hint(reference, index),
        fixes=(),
    )


def _ghost_hint(reference: SpecReference, index: dict[str, frozenset[str]]) -> str:
    if reference.spec is None:
        return f"No spec defines `{reference.requirement_id}`. Correct the tag, or add the requirement to requirements.md."
    if reference.spec not in index:
        return f"There is no spec named `{reference.spec}`. Correct the spec name in the tag."
    return f"The spec `{reference.spec}` does not define `{reference.requirement_id}`. Correct the tag, or add the requirement to requirements.md."


@implements("drift-detector-core/REQ-15.3")
def requirement_sort_key(requirement_id: str) -> tuple[int, ...]:
    """Sort key that orders IDs by their numbers: `REQ-2` < `REQ-2.1` < `REQ-10`.

    Accepts qualified IDs too; the spec name is ignored.
    """
    plain = requirement_id.rpartition("/")[2]
    return tuple(int(part) for part in plain.removeprefix("REQ-").split("."))
