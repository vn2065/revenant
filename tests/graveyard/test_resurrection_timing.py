"""Resurrection timing against a real live server on a copy of the haunted example (spec-graveyard Requirements 2.1 and 15.2, task 3.6)."""

import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn

from revenant.graveyard.server import create_app

pytestmark = pytest.mark.browser

EAT_CANDY = "candy-ledger/REQ-3.1/eat_candy"
BUDGET_SECONDS = 3.0


def free_port() -> int:
    with socket.socket() as finder:
        finder.bind(("127.0.0.1", 0))
        return int(finder.getsockname()[1])


@pytest.fixture
def live_server(haunted_project: Path) -> Iterator[str]:
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(haunted_project, port, "timing-token"), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            pytest.fail("the live server did not start within 10 s")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/"
    server.should_exit = True
    thread.join(timeout=10)


def test_resurrect_reaches_alive_and_ends_its_animation_in_under_3_seconds(edge, live_server: str, haunted_project: Path) -> None:  # type: ignore[no-untyped-def]
    context = edge.new_context()
    page = context.new_page()
    try:
        page.goto(live_server)
        stone = f'.grave[data-id="{EAT_CANDY}"]'
        page.click(stone)
        page.wait_for_selector("#d-resurrect")

        started = time.perf_counter()
        page.click("#d-resurrect")
        page.wait_for_function(
            "(selector) => { const stone = document.querySelector(selector);"
            " return stone && stone.classList.contains('status-alive') && !stone.classList.contains('rising'); }",
            arg=stone,
            timeout=int(BUDGET_SECONDS * 1000) + 2000,
        )
        elapsed = time.perf_counter() - started

        assert elapsed < BUDGET_SECONDS, f"the resurrection took {elapsed:.2f} s"
        assert "amount: int = 1" in (haunted_project / "candy_ledger" / "routes.py").read_text(encoding="utf-8")
        assert "alive again" in page.locator("#toast").inner_text()
    finally:
        context.close()
