"""Spec sections and problems-first plot order in the browser (spec-graveyard Requirements 4.1 and 4.2)."""

import pytest

from revenant.models import Finding, FindingKind, Report, Severity, Status

pytestmark = pytest.mark.browser


def function_finding(identifier: str, status: Status, severity: Severity, subject: str, requirement: str, spec: str = "candy-ledger") -> Finding:
    return Finding(
        id=identifier,
        status=status,
        severity=severity,
        spec=spec,
        requirement_ids=(requirement,),
        subject=subject,
        kind=FindingKind.FUNCTION,
    )


def plots_of(page) -> list[str]:  # type: ignore[no-untyped-def]
    return page.locator(".plot").evaluate_all("plots => plots.map(plot => plot.dataset.plot)")


def test_each_spec_has_a_section_headed_by_its_name_even_when_both_specs_have_req_1(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    book = function_finding("archive/REQ-1/Book", Status.ALIVE, Severity.NONE, "Book", "REQ-1", spec="archive")
    page = open_page(report.model_copy(update={"findings": report.findings + (book,)}))

    assert page.locator("#plots > section.spec h2").all_inner_texts() == ["candy-ledger", "archive"]
    assert page.locator("section.spec").nth(1).locator(".plot").evaluate_all("plots => plots.map(plot => plot.dataset.plot)") == ["archive/REQ-1"]
    assert "candy-ledger/REQ-1" in page.locator("section.spec").nth(0).locator(".plot").evaluate_all("plots => plots.map(plot => plot.dataset.plot)")


def test_a_spec_with_only_alive_plots_sorts_after_a_spec_with_a_dead_plot(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    # The sample's candy-ledger has a DEAD plot. The archive spec has only an ALIVE plot, so it comes second,
    # even though its name would sort first.
    calm = function_finding("aardvark/REQ-1/Calm", Status.ALIVE, Severity.NONE, "Calm", "REQ-1", spec="aardvark")
    page = open_page(report.model_copy(update={"findings": report.findings + (calm,)}))

    assert page.locator("#plots > section.spec h2").all_inner_texts() == ["candy-ledger", "aardvark"]


def test_a_single_spec_report_still_shows_its_section(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    assert page.locator("#plots > section.spec h2").all_inner_texts() == ["candy-ledger"]


def test_plots_are_ordered_by_worst_status_then_severity_then_numeric_requirement_id(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    more = (
        function_finding("candy-ledger/REQ-10.1/add_bulk", Status.ALIVE, Severity.NONE, "add_bulk", "REQ-10.1"),
        function_finding("candy-ledger/REQ-6.1/bulk_low", Status.HAUNTED, Severity.LOW, "bulk_low", "REQ-6.1"),
    )
    page = open_page(report.model_copy(update={"findings": report.findings + more}))

    assert plots_of(page) == [
        "candy-ledger/REQ-4",  # worst status DEAD
        "candy-ledger/REQ-3",  # HAUNTED, high severity
        "candy-ledger/REQ-6",  # HAUNTED, low severity
        "candy-ledger/REQ-1",  # ALIVE, numeric order from here on
        "candy-ledger/REQ-2",
        "candy-ledger/REQ-5",
        "candy-ledger/REQ-10",  # 10 comes after 5, not after 1
    ]
