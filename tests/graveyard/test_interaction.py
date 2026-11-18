"""Browser checks of the graveyard's layout and behaviour (spec-graveyard Requirements 2 to 7, 8.4, 10.1 and 18).

Each test opens the page in the installed Microsoft Edge. The live test stubs the fix endpoint with
Playwright routes, so no server runs.
"""

import json

import pytest

from revenant.graveyard.page import render_static_page
from revenant.models import Finding, FindingKind, Report, Severity, Status, Summary

pytestmark = pytest.mark.browser

EAT_HIGH = "candy-ledger/REQ-3.1/eat_high"
ADD_CANDY = "candy-ledger/REQ-1.1/add_candy"
CANDY_ITEM = "candy-ledger/REQ-2.1/CandyItem"
LIVE_ORIGIN = "http://127.0.0.1:8666/"


def visible_stones(page) -> int:  # type: ignore[no-untyped-def]
    return page.locator(".grave:not(.filtered)").count()


def test_plots_follow_spec_and_requirement_order_and_put_problems_first(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    plots = page.locator(".plot").evaluate_all("elements => elements.map(element => element.dataset.plot)")
    assert plots == ["candy-ledger/REQ-4", "candy-ledger/REQ-3", "candy-ledger/REQ-1", "candy-ledger/REQ-2", "candy-ledger/REQ-5"]
    high_medium_low = page.locator('.plot[data-plot="candy-ledger/REQ-3"] .grave').evaluate_all("elements => elements.map(element => element.dataset.id)")
    assert high_medium_low == [EAT_HIGH, "candy-ledger/REQ-3.1/eat_medium", "candy-ledger/REQ-3.1/eat_low"]
    dead_then_alive = page.locator('.plot[data-plot="candy-ledger/REQ-4"] .grave').evaluate_all("elements => elements.map(element => element.dataset.id)")
    assert dead_then_alive == ["candy-ledger/REQ-4.1/stock_summary", "candy-ledger/REQ-4.2/Ledger"]


def test_each_sign_shows_its_requirement_and_its_title(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    assert page.locator('.plot[data-plot="candy-ledger/REQ-3"] .sign').inner_text() == "REQ-3\nEat candy"
    assert page.locator('.plot[data-plot="candy-ledger/REQ-5"] .sign').inner_text() == "REQ-5\nReject small amounts"
    assert page.locator('.plot[data-plot="candy-ledger/REQ-5"] .status-alive[aria-label*="requirement"]').count() == 1


def test_the_headline_and_tally_come_from_the_counts(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    assert page.locator("#epitaph").inner_text() == "Three interfaces are haunted, one is dead, and one ghost wanders outside the fence."
    counts = {status: page.locator(f'[data-count="{status}"]').inner_text() for status in ("ALIVE", "HAUNTED", "DEAD", "GHOST", "UNTRACED")}
    assert counts == {"ALIVE": "4", "HAUNTED": "3", "DEAD": "1", "GHOST": "1", "UNTRACED": "1"}
    assert "candy-ledger/REQ-6" in page.locator("#untraced-list").text_content()
    assert page.locator("#brand-spec").inner_text() == "watching candy-ledger"


def test_a_scan_with_only_alive_findings_reads_rest_easy(open_page) -> None:  # type: ignore[no-untyped-def]
    alone = Report(
        tool_version="0.1.0",
        summary=Summary(alive=1),
        findings=(
            Finding(
                id=ADD_CANDY,
                status=Status.ALIVE,
                severity=Severity.NONE,
                spec="candy-ledger",
                requirement_ids=("REQ-1.1",),
                subject="add_candy",
                kind=FindingKind.FUNCTION,
            ),
        ),
    )
    page = open_page(alone)

    assert page.locator("#epitaph").inner_text() == "Everything is alive. Rest easy."


def test_hide_alive_removes_the_alive_stones_and_restores_them(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)
    assert visible_stones(page) == 9

    page.click("#toggle-alive")
    assert page.get_attribute("#toggle-alive", "aria-pressed") == "true"
    assert page.locator(".grave.status-alive:not(.filtered)").count() == 0
    assert visible_stones(page) == 5

    page.click("#toggle-alive")
    assert page.get_attribute("#toggle-alive", "aria-pressed") == "false"
    assert visible_stones(page) == 9


def test_the_filters_and_the_search_narrow_the_list_and_the_count(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    page.select_option("#status-filter", "HAUNTED")
    assert visible_stones(page) == 3
    assert page.locator("#count").inner_text() == "3 of 9 findings shown"

    page.select_option("#status-filter", "")
    page.select_option("#spec-filter", "candy-ledger")
    assert visible_stones(page) == 8
    page.select_option("#spec-filter", "")

    page.fill("#search", "EAT")
    assert visible_stones(page) == 3
    page.fill("#search", "eat_high")
    assert visible_stones(page) == 1
    assert page.locator("#count").inner_text() == "1 of 9 findings shown"


def test_slash_focuses_the_search_and_the_arrows_move_through_the_stones(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    page.focus(f'[data-id="{ADD_CANDY}"]')
    page.keyboard.press("ArrowDown")
    assert page.evaluate("() => document.activeElement.dataset.id") == CANDY_ITEM
    assert page.locator(".grave[tabindex='0']").count() == 1

    page.evaluate("() => document.activeElement.blur()")
    page.keyboard.press("/")
    assert page.evaluate("() => document.activeElement.id") == "search"


def test_enter_opens_the_drawer_and_escape_returns_focus_to_the_stone(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    page.focus(f'[data-id="{EAT_HIGH}"]')
    page.keyboard.press("Enter")
    assert page.locator("#drawer").get_attribute("class") == "drawer open"

    page.keyboard.press("Escape")
    assert page.locator("#drawer").get_attribute("class") == "drawer"
    assert page.evaluate("() => document.activeElement.dataset.id") == EAT_HIGH


def test_a_haunted_drawer_shows_what_drifted_and_switches_between_the_two_diffs(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)
    page.click(f'[data-id="{EAT_HIGH}"]')

    assert page.locator("#drawer h3").all_inner_texts() == ["What drifted", "Where", "Bring it back"]
    assert page.locator("#drawer .changes li").count() == 1
    assert page.get_attribute('#drawer [data-direction="code"]', "aria-pressed") == "true"
    assert "candy_ledger/routes.py" in page.locator("#d-diff").inner_text()
    assert "Callers may still use the old default." in page.locator("#d-notes").inner_text()

    page.click('#drawer [data-direction="spec"]')
    assert page.get_attribute('#drawer [data-direction="spec"]', "aria-pressed") == "true"
    assert "design.md" in page.locator("#d-diff").inner_text()
    assert page.locator("#d-command").inner_text() == f"revenant fix {EAT_HIGH} --direction spec --apply"


def test_the_static_drawer_copies_the_command_and_the_diff_and_has_no_apply_button(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)
    page.click(f'[data-id="{EAT_HIGH}"]')
    page.evaluate("() => { window.copied = []; navigator.clipboard.writeText = text => { window.copied.push(text); return Promise.resolve(); }; }")

    assert page.locator("#drawer button", has_text="Resurrect").count() == 0
    page.click("#d-copy-command")
    page.click('#drawer [data-direction="spec"]')
    page.click("#d-copy-diff")

    copied = page.evaluate("() => window.copied")
    assert copied[0] == f"revenant fix {EAT_HIGH} --direction code --apply"
    assert "design.md" in copied[1]


def test_a_dead_drawer_and_a_ghost_drawer_show_a_hint_and_no_diff(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    page.click('[data-id="candy-ledger/REQ-4.1/stock_summary"]')
    assert "No code is linked" in page.locator("#drawer .hint").inner_text()
    assert page.locator("#d-diff").count() == 0
    page.keyboard.press("Escape")

    page.click('.outside [data-id="ghost/routes.py/_require/candy-ledger/REQ-9"]')
    assert "does not define" in page.locator("#drawer .hint").inner_text()
    assert page.locator("#d-diff").count() == 0


def test_reduced_motion_runs_no_animation_and_still_shows_every_word(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report, reduced_motion=True)

    assert page.evaluate("() => document.getAnimations().length") == 0
    assert page.locator('[data-count="ALIVE"]').inner_text() == "4"
    for item in report.findings:
        word = page.locator(f'[data-id="{item.id}"] .status-word')
        assert word.text_content() == {"ALIVE": "Alive", "HAUNTED": "Haunted", "DEAD": "Dead", "GHOST": "Ghost"}[item.status.value], item.id
        if item.status is not Status.ALIVE:  # an ALIVE word is hidden from sight, but read by screen readers
            assert word.is_visible(), item.id


def live_page(edge, report: Report, fix_reply):  # type: ignore[no-untyped-def]
    html = render_static_page(report).replace('"live":false', '"live":true,"token":"token-1","version":"v1"')
    assert '"token":"token-1"' in html
    calls: list[dict] = []

    def handle(route) -> None:  # type: ignore[no-untyped-def]
        request = route.request
        if request.method == "POST":
            calls.append({"token": request.headers.get("x-revenant-token"), "body": request.post_data_json})
            status, body = fix_reply(report)
            route.fulfill(status=status, content_type="application/json", body=json.dumps(body))
        else:
            route.fulfill(status=200, content_type="text/html", body=html)

    context = edge.new_context()
    page = context.new_page()
    page.route(f"{LIVE_ORIGIN}**", handle)
    page.goto(LIVE_ORIGIN)
    return page, context, calls


def rescanned_after_fix(report: Report) -> tuple[int, dict]:
    findings = tuple(
        item.model_copy(update={"status": Status.ALIVE, "severity": Severity.NONE, "differences": (), "fixes": ()}) if item.id == EAT_HIGH else item
        for item in report.findings
    )
    summary = Summary(alive=5, haunted=2, dead=1, ghost=1, untraced=1, untraced_requirements=("candy-ledger/REQ-6",))
    new_report = report.model_copy(update={"findings": findings, "summary": summary})
    return 200, {"status": 200, "message": "Applied.", "version": "v2", "report": new_report.model_dump(mode="json"), "messages": {}}


def test_live_resurrect_posts_the_fix_with_the_token_and_shows_the_rescanned_stone(edge, report: Report) -> None:  # type: ignore[no-untyped-def]
    page, context, calls = live_page(edge, report, rescanned_after_fix)
    try:
        page.click(f'[data-id="{EAT_HIGH}"]')
        page.click("#d-resurrect")
        page.wait_for_selector(f'[data-id="{EAT_HIGH}"].status-alive')

        assert calls == [{"token": "token-1", "body": {"finding_id": EAT_HIGH, "direction": "code", "version": "v1"}}]
        assert page.locator("#epitaph").inner_text() == "Two interfaces are haunted, one is dead, and one ghost wanders outside the fence."
        assert page.locator("#drawer").get_attribute("class") == "drawer"
    finally:
        context.close()


def test_live_resurrect_on_a_changed_file_says_so_and_changes_no_stone(edge, report: Report) -> None:  # type: ignore[no-untyped-def]
    def stale(_report: Report) -> tuple[int, dict]:
        return 409, {"status": 409, "message": "stale", "version": "v2", "report": None}

    page, context, _ = live_page(edge, report, stale)
    try:
        page.click(f'[data-id="{EAT_HIGH}"]')
        page.click("#d-resurrect")
        page.wait_for_selector("#toast.show")

        assert "The files changed since this page last scanned" in page.locator("#toast").inner_text()
        assert page.locator(f'[data-id="{EAT_HIGH}"]').get_attribute("class") == "grave status-haunted sev-high"
    finally:
        context.close()

