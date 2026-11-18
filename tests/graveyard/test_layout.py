"""Layout at scale in the browser (spec-graveyard Requirements 3.3 to 3.5, 20.1 and 20.2).

The report with 25 untraced IDs is the scale case. It is opened at a laptop width (1280 px) and a
phone width (390 px). The page must never scroll sideways at either width.
"""

import pytest

from revenant.models import Report

pytestmark = pytest.mark.browser

UNTRACED_IDS = tuple(f"candy-ledger/REQ-{number}" for number in range(100, 125))
WIDTHS = [1280, 390]


def with_untraced(report: Report, identifiers: tuple[str, ...]) -> Report:
    summary = report.summary.model_copy(update={"untraced": len(identifiers), "untraced_requirements": identifiers})
    return report.model_copy(update={"summary": summary})


def fits_the_viewport(page) -> bool:  # type: ignore[no-untyped-def]
    return page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")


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
