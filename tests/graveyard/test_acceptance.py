"""Acceptance of the static report on the candy_ledger example (spec-graveyard task 2.9, Requirement 8.5).

The checks of tasks 2.3 to 2.8 run on the report of the example, on main and on haunted. Fixing and
live updates are left out, as Requirement 8.5 says.
"""

import subprocess
import tarfile
from pathlib import Path

import pytest

from revenant.engine import scan_project

pytestmark = pytest.mark.browser

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = Path("examples") / "candy_ledger"
HAUNTED_EATER = "candy-ledger/REQ-3.1/eat_candy"


def extract_haunted(destination: Path) -> Path:
    """Extract examples/candy_ledger from the haunted branch with git archive, without switching branches."""
    archive = destination / "haunted.tar"
    subprocess.run(
        ["git", "archive", "--format=tar", f"--output={archive}", "haunted", "examples/candy_ledger"],
        cwd=REPOSITORY_ROOT,
        check=True,
        capture_output=True,
    )
    extract_options = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
    with tarfile.open(archive) as tar:
        tar.extractall(destination / "extracted", **extract_options)
    return destination / "extracted" / EXAMPLE


def fits_the_viewport(page) -> bool:  # type: ignore[no-untyped-def]
    return page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")


def test_main_shows_the_example_as_all_alive_with_the_checks_of_the_page(open_page) -> None:  # type: ignore[no-untyped-def]
    report = scan_project(REPOSITORY_ROOT / EXAMPLE).report
    page = open_page(report, width=1280)

    assert page.locator("#epitaph").inner_text() == "Everything is alive. Rest easy."
    assert page.locator("#plots > section.spec h2").all_inner_texts() == ["candy-ledger"]
    assert page.locator(".outside .empty-fence").inner_text() == "No ghosts tonight."
    assert page.locator('[data-count="UNTRACED"]').inner_text() == "0"
    assert fits_the_viewport(page)
    assert page.locator("#toggle-alive").count() == 1
    assert page.locator("button", has_text="Resurrect").count() == 0


def test_haunted_shows_the_seeded_findings_with_copy_actions_and_no_apply_button(open_page, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    project = extract_haunted(tmp_path)
    report = scan_project(project).report
    page = open_page(report, width=390)

    assert page.locator("#epitaph").inner_text() == (
        "Two interfaces are haunted, one interface is dead, and one ghost wanders outside the fence."
    )
    assert page.locator(".status-haunted").count() == 2
    assert page.locator(".status-dead").count() == 1
    assert page.locator(".outside .wisp").count() == 1
    assert fits_the_viewport(page)

    page.click(f'[data-id="{HAUNTED_EATER}"]')

    assert page.locator("#d-command code").inner_text() == f"revenant fix {HAUNTED_EATER} --direction code --apply"
    assert page.locator("#d-copy-command").count() == 1
    assert page.locator("#d-copy-diff").count() == 1
    assert page.locator("#drawer button", has_text="Resurrect").count() == 0
    assert fits_the_viewport(page)


def test_haunted_drawer_and_stones_keep_their_keyboard_and_motion_checks(open_page, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    project = extract_haunted(tmp_path)
    page = open_page(scan_project(project).report)

    page.focus(f'[data-id="{HAUNTED_EATER}"]')
    page.keyboard.press("Enter")
    assert page.locator("#drawer").get_attribute("class") == "drawer open"
    page.keyboard.press("Escape")
    assert page.evaluate("() => document.activeElement.dataset.id") == HAUNTED_EATER
    page.evaluate("() => document.activeElement.blur()")
    page.keyboard.press("/")
    assert page.evaluate("() => document.activeElement.id") == "search"
    assert page.evaluate("() => document.getAnimations().length") > 0
