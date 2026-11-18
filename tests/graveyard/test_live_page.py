"""The live page: polling, updates on change, and errors (spec-graveyard Requirements 11.1, 11.2, 11.5 and 11.6, task 3.5).

The server is stubbed with Playwright routes. `Server` holds what the stub answers, so a test can
change the project "on disk" and watch the page follow.
"""

import json

import pytest
from playwright.sync_api import Page

from revenant.graveyard.page import render_live_page
from revenant.models import Location, Report, ScanError, Severity, Status, Summary

pytestmark = pytest.mark.browser

ORIGIN = "http://127.0.0.1:8666/"
EAT_HIGH = "candy-ledger/REQ-3.1/eat_high"
HIDDEN_SWITCH = """
window.__hidden = false;
Object.defineProperty(document, "hidden", { configurable: true, get: function () { return window.__hidden; } });
Object.defineProperty(document, "visibilityState", { configurable: true, get: function () { return window.__hidden ? "hidden" : "visible"; } });
"""


class Server:
    def __init__(self, report: Report) -> None:
        self.report, self.version, self.stamp = report, "v1", "s1"
        self.layout_calls = 0
        self.report_calls = 0

    def change(self, report: Report) -> None:
        self.report, self.version, self.stamp = report, "v2", "s2"

    def handle(self, route) -> None:  # type: ignore[no-untyped-def]
        path = route.request.url.removeprefix(ORIGIN.rstrip("/"))
        if path == "/api/layout":
            self.layout_calls += 1
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"stamp": self.stamp}))
        elif path == "/api/report":
            self.report_calls += 1
            body = {"version": self.version, "report": self.report.model_dump(mode="json"), "messages": {}}
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body))
        else:
            route.fulfill(status=200, content_type="text/html", body=render_live_page(self.report, "token-1", "v1"))


def open_live(edge, server: Server) -> tuple[Page, object]:  # type: ignore[no-untyped-def]
    context = edge.new_context()
    context.add_init_script(HIDDEN_SWITCH)
    page = context.new_page()
    page.route(f"{ORIGIN}**", server.handle)
    page.goto(ORIGIN)
    page.wait_for_function("() => document.getElementById('epitaph').textContent.length > 0")
    return page, context


def fixed(report: Report) -> Report:
    findings = tuple(
        item.model_copy(update={"status": Status.ALIVE, "severity": Severity.NONE, "differences": (), "fixes": ()}) if item.id == EAT_HIGH else item
        for item in report.findings
    )
    return report.model_copy(update={"findings": findings, "summary": report.summary.model_copy(update={"alive": 5, "haunted": 2})})


def test_a_changed_project_updates_the_page_and_animates_only_the_changed_stone(edge, report: Report) -> None:  # type: ignore[no-untyped-def]
    server = Server(report)
    page, context = open_live(edge, server)
    try:
        page.wait_for_timeout(300)
        reports_before = server.report_calls
        server.change(fixed(report))

        page.wait_for_selector(f'[data-id="{EAT_HIGH}"].status-alive', timeout=4000)

        assert server.report_calls == reports_before + 1
        assert page.locator("#epitaph").inner_text() == "Two interfaces are haunted, one is dead, and one ghost wanders outside the fence."
        assert page.locator(".grave.rising, .grave.changed").count() <= 1
    finally:
        context.close()  # type: ignore[attr-defined]


def test_no_report_is_fetched_while_nothing_changed(edge, report: Report) -> None:  # type: ignore[no-untyped-def]
    server = Server(report)
    page, context = open_live(edge, server)
    try:
        page.wait_for_timeout(4500)

        assert server.layout_calls >= 2
        assert server.report_calls == 1  # the first poll only; the stamp never changed
    finally:
        context.close()  # type: ignore[attr-defined]


def test_polling_stops_while_hidden_and_asks_once_when_visible_again(edge, report: Report) -> None:  # type: ignore[no-untyped-def]
    server = Server(report)
    page, context = open_live(edge, server)
    try:
        page.evaluate("() => { window.__hidden = true; document.dispatchEvent(new Event('visibilitychange')); }")
        page.wait_for_timeout(300)
        hidden_from = server.layout_calls
        page.wait_for_timeout(4500)
        assert server.layout_calls == hidden_from

        page.evaluate("() => { window.__hidden = false; document.dispatchEvent(new Event('visibilitychange')); }")
        page.wait_for_timeout(300)
        assert server.layout_calls == hidden_from + 1
    finally:
        context.close()  # type: ignore[attr-defined]


def test_a_scan_with_errors_replaces_the_findings(edge, report: Report) -> None:  # type: ignore[no-untyped-def]
    server = Server(report)
    page, context = open_live(edge, server)
    try:
        error = ScanError(kind="python_syntax", message="invalid syntax", location=Location(file="candy_ledger/routes.py", line=12))
        server.change(Report(tool_version="0.1.0", summary=Summary(), errors=(error,)))

        page.wait_for_selector(".scan-errors", timeout=4000)

        assert page.locator(".grave").count() == 0
        assert "candy_ledger/routes.py:12" in page.locator(".scan-errors").inner_text()
        assert page.locator("#epitaph").inner_text() == "The scan has errors, so no findings are shown."
    finally:
        context.close()  # type: ignore[attr-defined]
