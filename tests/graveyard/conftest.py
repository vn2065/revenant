"""Shared fixtures for the browser tests of the graveyard (spec-graveyard Requirements 1 to 7 and 17 to 19).

The pages open in the installed Microsoft Edge through Playwright (Requirement 14.5). Each test
builds its report in this file, so the tests read the same findings.
"""

import os
import subprocess
import tarfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

from revenant.graveyard.page import render_static_page
from revenant.models import Difference, DifferenceKind, Direction, Finding, FindingKind, FixProposal, Location, Report, Severity, Status, Summary

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.browser

OpenPage = Callable[..., Page]


def finding(
    identifier: str,
    status: Status,
    severity: Severity,
    subject: str,
    kind: FindingKind,
    requirement_ids: tuple[str, ...],
    **extra: object,
) -> Finding:
    return Finding(
        id=identifier,
        status=status,
        severity=severity,
        spec=extra.pop("spec", "candy-ledger"),  # type: ignore[arg-type]
        requirement_ids=requirement_ids,
        subject=subject,
        kind=kind,
        **extra,  # type: ignore[arg-type]
    )


def drift_for(subject: str, severity: Severity) -> tuple[Difference, ...]:
    return (Difference(kind=DifferenceKind.PARAMETER_DEFAULT, subject="amount", spec_value="1", code_value="2"),)


def proposals(identifier: str, subject: str) -> tuple[FixProposal, ...]:
    code_diff = f"--- a/candy_ledger/routes.py\n+++ b/candy_ledger/routes.py\n@@ -1 +1 @@\n-def {subject}(amount: int = 1): ...\n+def {subject}(amount: int = 2): ...\n"
    spec_diff = f"--- a/.kiro/specs/candy-ledger/design.md\n+++ b/.kiro/specs/candy-ledger/design.md\n@@ -1 +1 @@\n-def {subject}(amount: int = 2): ...\n+def {subject}(amount: int = 1): ...\n"
    return (
        FixProposal(finding_id=identifier, direction=Direction.CODE, target_file="candy_ledger/routes.py", diff=code_diff, notes=("Callers may still use the old default.",)),
        FixProposal(finding_id=identifier, direction=Direction.SPEC, target_file=".kiro/specs/candy-ledger/design.md", diff=spec_diff),
    )


def sample_report() -> Report:
    eat = "candy-ledger/REQ-3.1"
    findings = (
        finding("candy-ledger/REQ-1.1/add_candy", Status.ALIVE, Severity.NONE, "add_candy", FindingKind.FUNCTION, ("REQ-1.1",)),
        finding("candy-ledger/REQ-2.1/CandyItem", Status.ALIVE, Severity.NONE, "CandyItem", FindingKind.MODEL, ("REQ-2.1",)),
        finding(f"{eat}/eat_high", Status.HAUNTED, Severity.HIGH, "eat_high", FindingKind.FUNCTION, ("REQ-3.1",), differences=drift_for("eat_high", Severity.HIGH), fixes=proposals(f"{eat}/eat_high", "eat_high"), spec_location=Location(file=".kiro/specs/candy-ledger/design.md", line=44), code_location=Location(file="candy_ledger/routes.py", line=39)),
        finding(f"{eat}/eat_medium", Status.HAUNTED, Severity.MEDIUM, "eat_medium", FindingKind.FUNCTION, ("REQ-3.1",), differences=drift_for("eat_medium", Severity.MEDIUM), fixes=proposals(f"{eat}/eat_medium", "eat_medium")),
        finding(f"{eat}/eat_low", Status.HAUNTED, Severity.LOW, "eat_low", FindingKind.FUNCTION, ("REQ-3.1",), differences=drift_for("eat_low", Severity.LOW), fixes=proposals(f"{eat}/eat_low", "eat_low")),
        finding("candy-ledger/REQ-4.1/stock_summary", Status.DEAD, Severity.HIGH, "stock_summary", FindingKind.FUNCTION, ("REQ-4.1",), hint="No code is linked to `stock_summary`."),
        finding("candy-ledger/REQ-4.2/Ledger", Status.ALIVE, Severity.NONE, "Ledger", FindingKind.CLASS, ("REQ-4.2",)),
        finding("candy-ledger/REQ-5", Status.ALIVE, Severity.NONE, "REQ-5", FindingKind.REQUIREMENT, ("REQ-5",)),
        finding("ghost/routes.py/_require/candy-ledger/REQ-9", Status.GHOST, Severity.MEDIUM, "_require", FindingKind.FUNCTION, ("REQ-9",), spec=None, hint="The spec `candy-ledger` does not define `REQ-9`."),
    )
    titles = {
        "candy-ledger/REQ-1": "Add candy",
        "candy-ledger/REQ-2": "Read candy",
        "candy-ledger/REQ-3": "Eat candy",
        "candy-ledger/REQ-4": "Count stock",
        "candy-ledger/REQ-5": "Reject small amounts",
    }
    summary = Summary(alive=4, haunted=3, dead=1, ghost=1, untraced=1, untraced_requirements=("candy-ledger/REQ-6",))
    return Report(tool_version="0.1.0", summary=summary, findings=findings, requirement_titles=titles)


@pytest.fixture(scope="module")
def edge() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        # The installed Edge by default; REVENANT_BROWSER_CHANNEL=chromium uses Playwright's own Chromium (CI).
        channel = os.environ.get("REVENANT_BROWSER_CHANNEL", "msedge")
        if channel == "chromium":
            browser = playwright.chromium.launch(headless=True)
        else:
            browser = playwright.chromium.launch(channel=channel, headless=True)
        yield browser
        browser.close()


@pytest.fixture
def open_page(edge: Browser, tmp_path: Path) -> Iterator[OpenPage]:
    contexts: list[BrowserContext] = []

    def open_report(report: Report, reduced_motion: bool = False, width: int = 1280) -> Page:
        context = edge.new_context(
            reduced_motion="reduce" if reduced_motion else "no-preference",
            viewport={"width": width, "height": 800},
        )
        contexts.append(context)
        path = tmp_path / f"graveyard_{len(contexts)}.html"
        path.write_text(render_static_page(report), encoding="utf-8")
        page = context.new_page()
        page.goto(path.as_uri())
        return page

    yield open_report
    for context in contexts:
        context.close()


@pytest.fixture
def report() -> Report:
    return sample_report()


def extract_haunted(destination: Path) -> Path:
    """Extract examples/candy_ledger from the haunted branch with git archive, without switching branches."""
    archive = destination / "haunted.tar"
    completed = subprocess.run(
        ["git", "archive", "--format=tar", f"--output={archive}", "haunted", "examples/candy_ledger"],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        pytest.fail(f"the haunted branch is missing; fetch it with `git fetch origin haunted:haunted`. git said: {completed.stderr.strip()}")
    extract_options = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
    with tarfile.open(archive) as tar:
        tar.extractall(destination / "extracted", **extract_options)
    return destination / "extracted" / "examples" / "candy_ledger"


@pytest.fixture
def haunted_project(tmp_path: Path) -> Path:
    """A temporary copy of the haunted example, safe to fix."""
    return extract_haunted(tmp_path)
