"""Layout at scale in the browser (spec-graveyard Requirements 3.3 to 3.5, 20.1 and 20.2).

The report with 25 untraced IDs is the scale case. It is opened at a laptop width (1280 px) and a
phone width (390 px). The page must never scroll sideways at either width.
"""

import pytest

from revenant.models import Finding, FindingKind, Report, Severity, Status

pytestmark = pytest.mark.browser

UNTRACED_IDS = tuple(f"candy-ledger/REQ-{number}" for number in range(100, 125))
WIDTHS = [1280, 390]


def with_untraced(report: Report, identifiers: tuple[str, ...]) -> Report:
    summary = report.summary.model_copy(update={"untraced": len(identifiers), "untraced_requirements": identifiers})
    return report.model_copy(update={"summary": summary})


def fits_the_viewport(page) -> bool:  # type: ignore[no-untyped-def]
    return page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")


def test_the_fence_says_no_ghosts_tonight_and_narrows_when_there_are_none(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    without_ghosts = report.model_copy(
        update={
            "findings": tuple(item for item in report.findings if item.status is not Status.GHOST),
            "summary": report.summary.model_copy(update={"ghost": 0}),
        }
    )
    empty = open_page(without_ghosts)

    assert empty.locator(".outside .empty-fence").inner_text() == "No ghosts tonight."
    assert empty.locator(".outside .wisp").count() == 0
    empty_width = empty.locator(".outside").bounding_box()["width"]

    with_ghost = open_page(report)

    assert with_ghost.locator(".outside .wisp").count() == 1
    assert with_ghost.locator(".outside .empty-fence").count() == 0
    assert empty_width < with_ghost.locator(".outside").bounding_box()["width"]


def test_a_long_name_without_an_underscore_shrinks_and_is_not_clipped(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    long_name = Finding(
        id="candy-ledger/REQ-1.1/reconcilecandyinventory",
        status=Status.ALIVE,
        severity=Severity.NONE,
        spec="candy-ledger",
        requirement_ids=("REQ-1.1",),
        subject="reconcilecandyinventory",
        kind=FindingKind.FUNCTION,
    )
    page = open_page(report.model_copy(update={"findings": report.findings + (long_name,)}))

    name = page.locator('[data-id="candy-ledger/REQ-1.1/reconcilecandyinventory"] .name')
    font_size = name.evaluate("name => parseFloat(getComputedStyle(name).fontSize)")
    assert font_size < 13
    assert name.evaluate("name => name.scrollWidth <= name.clientWidth") is True


def test_every_stone_name_is_two_lines_high_and_the_signs_align_across_plots(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    heights = page.locator(".plot .grave .name").evaluate_all("names => names.map(name => Math.round(name.getBoundingClientRect().height * 10) / 10)")
    assert len(set(heights)) == 1
    line_height = page.locator(".plot .grave .name").first.evaluate("name => parseFloat(getComputedStyle(name).lineHeight)")
    assert heights[0] == pytest.approx(2 * line_height, abs=0.5)

    offsets = page.locator(".plot").evaluate_all(
        "plots => plots.map(plot => Math.round((plot.querySelector('.sign').getBoundingClientRect().top - plot.getBoundingClientRect().top) * 10) / 10)"
    )
    assert len(offsets) == 5
    assert len(set(offsets)) == 1


@pytest.mark.parametrize("width", WIDTHS)
def test_the_fix_command_stays_on_one_line_and_never_splits_the_apply_flag(open_page, report: Report, width: int) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report, width=width)
    page.click('[data-id="candy-ledger/REQ-3.1/eat_high"]')

    command = page.locator("#d-command code")
    assert command.inner_text() == "revenant fix candy-ledger/REQ-3.1/eat_high --direction code --apply"
    assert command.bounding_box()["height"] < 30  # one line of 12 to 14 px type
    assert fits_the_viewport(page)


@pytest.mark.parametrize("width", WIDTHS)
def test_the_untraced_count_opens_a_wrapping_list_and_the_page_never_scrolls_sideways(open_page, report: Report, width: int) -> None:  # type: ignore[no-untyped-def]
    page = open_page(with_untraced(report, UNTRACED_IDS), width=width)
    toggle = page.locator("#untraced-toggle")

    assert toggle.inner_text() == "Untraced: 25 requirements"
    assert toggle.get_attribute("aria-expanded") == "false"
    assert toggle.get_attribute("aria-controls") == "untraced-list"
    assert page.locator("#untraced-list").is_hidden()
    assert fits_the_viewport(page)

    page.click("#untraced-toggle")

    assert toggle.get_attribute("aria-expanded") == "true"
    assert page.locator("#untraced-list li").count() == 25
    assert page.locator("#untraced-list").is_visible()
    rightmost = page.locator("#untraced-list li").evaluate_all("items => Math.max(...items.map(item => item.getBoundingClientRect().right))")
    assert rightmost <= width
    assert fits_the_viewport(page)

    page.click("#untraced-toggle")

    assert toggle.get_attribute("aria-expanded") == "false"
    assert page.locator("#untraced-list").is_hidden()


@pytest.mark.parametrize("width", WIDTHS)
def test_the_sample_report_fits_the_viewport_at_both_widths(open_page, report: Report, width: int) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report, width=width)

    assert fits_the_viewport(page)
