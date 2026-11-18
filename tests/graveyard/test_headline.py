"""The headline names interfaces or requirements, with agreeing numbers and verbs (spec-graveyard Requirements 19.1 to 19.5)."""

import pytest

from revenant.models import Finding, FindingKind, Report, Severity, Status, Summary

pytestmark = pytest.mark.browser


def item(number: int, status: Status, kind: FindingKind) -> Finding:
    severity = {Status.HAUNTED: Severity.LOW, Status.DEAD: Severity.HIGH, Status.ALIVE: Severity.NONE, Status.GHOST: Severity.MEDIUM}[status]
    spec = None if status is Status.GHOST else "candy-ledger"
    return Finding(
        id=f"candy-ledger/REQ-{number}/item_{number}",
        status=status,
        severity=severity,
        spec=spec,
        requirement_ids=(f"REQ-{number}",),
        subject=f"item_{number}",
        kind=kind,
    )


def report_of(*findings: Finding) -> Report:
    return Report(tool_version="0.1.0", summary=Summary(), findings=tuple(findings))


CASES = [
    pytest.param(
        lambda: report_of(*(item(number, Status.DEAD, FindingKind.FUNCTION) for number in range(1, 8))),
        "Seven interfaces are dead.",
        id="seven-dead-interfaces",
    ),
    pytest.param(
        lambda: report_of(item(1, Status.HAUNTED, FindingKind.REQUIREMENT)),
        "One requirement is haunted.",
        id="one-haunted-requirement",
    ),
    pytest.param(
        lambda: report_of(
            item(1, Status.HAUNTED, FindingKind.REQUIREMENT),
            item(2, Status.HAUNTED, FindingKind.REQUIREMENT),
            item(3, Status.DEAD, FindingKind.METHOD),
        ),
        "Two requirements are haunted and one interface is dead.",
        id="requirements-and-an-interface",
    ),
    pytest.param(
        lambda: report_of(item(1, Status.HAUNTED, FindingKind.CLASS), item(2, Status.HAUNTED, FindingKind.MODEL)),
        "Two interfaces are haunted.",
        id="class-and-model-are-interfaces",
    ),
    pytest.param(
        lambda: report_of(
            item(1, Status.HAUNTED, FindingKind.FUNCTION),
            item(2, Status.HAUNTED, FindingKind.FUNCTION),
            item(3, Status.DEAD, FindingKind.FUNCTION),
        ),
        "Two interfaces are haunted and one is dead.",
        id="repeated-noun-is-dropped",
    ),
    pytest.param(
        lambda: report_of(item(1, Status.GHOST, FindingKind.FUNCTION)),
        "One ghost wanders outside the fence.",
        id="one-ghost",
    ),
    pytest.param(
        lambda: report_of(item(1, Status.ALIVE, FindingKind.FUNCTION)),
        "Everything is alive. Rest easy.",
        id="all-alive",
    ),
]


@pytest.mark.parametrize(("build", "sentence"), CASES)
def test_the_headline_names_the_noun_and_agrees_with_the_number(open_page, build, sentence: str) -> None:  # type: ignore[no-untyped-def]
    page = open_page(build())

    assert page.locator("#epitaph").inner_text() == sentence
