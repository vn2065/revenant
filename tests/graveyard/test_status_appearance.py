"""Browser checks of the status appearance (spec-graveyard Requirements 1.1 to 1.7 and 12.2).

The tests open the static page in the Microsoft Edge that is installed on the machine, through
`channel="msedge"` as Requirement 14.5 asks. They run with `pytest -m browser` and need the `dev` extra.
"""

import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, sync_playwright

from revenant.graveyard.page import render_static_page
from revenant.models import Finding, FindingKind, Report, Severity, Status, Summary

pytestmark = pytest.mark.browser

FLICKER_PERIOD_MS = {Severity.LOW: 2000, Severity.MEDIUM: 1000, Severity.HIGH: 500}
FLICKER_DIP = {Severity.LOW: 0.85, Severity.MEDIUM: 0.7, Severity.HIGH: 0.5}
HEADSTONE_COUNTS = {Status.ALIVE: 1, Status.HAUNTED: 3, Status.DEAD: 1, Status.GHOST: 1}
MINIMUM_ANIMATION_PERIOD_MS = 500  # two flickers per second, the fastest the graveyard may run

OpenPage = Callable[[Report], Page]


def finding(identifier: str, status: Status, severity: Severity, subject: str, hint: str | None = None) -> Finding:
    return Finding(
        id=identifier,
        status=status,
        severity=severity,
        spec="candy-ledger",
        requirement_ids=("REQ-3.1",),
        subject=subject,
        kind=FindingKind.FUNCTION,
        hint=hint,
    )


def report_with_single(identifier: str, status: Status, severity: Severity) -> Report:
    item = finding(identifier, status, severity, identifier)
    return Report(tool_version="0.1.0", summary=Summary(ghost=1), findings=(item,))


def sample_report() -> Report:
    findings = (
        finding("candy-ledger/REQ-1.1/alive_one", Status.ALIVE, Severity.LOW, "alive_one"),
        finding("candy-ledger/REQ-3.1/low_one", Status.HAUNTED, Severity.LOW, "low_one"),
        finding("candy-ledger/REQ-3.1/medium_one", Status.HAUNTED, Severity.MEDIUM, "medium_one"),
        finding("candy-ledger/REQ-3.1/high_one", Status.HAUNTED, Severity.HIGH, "high_one"),
        finding("candy-ledger/REQ-4.1/stock_summary", Status.DEAD, Severity.HIGH, "stock_summary", "Add the function."),
        finding("ghost/routes.py/_require/candy-ledger/REQ-9", Status.GHOST, Severity.MEDIUM, "_require", "Unknown ID."),
    )
    return Report(tool_version="0.1.0", summary=Summary(alive=1, haunted=3, dead=1, ghost=1), findings=findings)


def fnv1a_offset(identifier: str) -> float:
    """The offset the page should give a ghost: FNV-1a over the UTF-8 bytes, modulo 1000, divided by 1000."""
    value = 0x811C9DC5
    for byte in identifier.encode("utf-8"):
        value ^= byte
        value = (value * 0x01000193) & 0xFFFFFFFF
    return (value % 1000) / 1000


def luminance(rgb: tuple[float, float, float]) -> float:
    channels = []
    for component in rgb:
        scaled = component / 255
        channels.append(scaled / 12.92 if scaled <= 0.03928 else ((scaled + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(first: tuple[float, float, float], second: tuple[float, float, float]) -> float:
    brighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (brighter + 0.05) / (darker + 0.05)


def rgb_of(css_colour: str) -> tuple[float, float, float]:
    red, green, blue = (float(part) for part in re.findall(r"[\d.]+", css_colour)[:3])
    return red, green, blue


@pytest.fixture(scope="module")
def edge() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        yield browser
        browser.close()


@pytest.fixture
def open_page(edge: Browser, tmp_path: Path) -> Iterator[OpenPage]:
    pages: list[Page] = []

    def open_report(report: Report) -> Page:
        path = tmp_path / f"graveyard_{len(pages)}.html"
        path.write_text(render_static_page(report), encoding="utf-8")
        page = edge.new_page()
        pages.append(page)
        page.goto(path.as_uri())
        return page

    yield open_report
    for page in pages:
        page.close()


def test_each_status_has_its_class_and_its_word(open_page: OpenPage) -> None:
    page = open_page(sample_report())

    for status, count in HEADSTONE_COUNTS.items():
        headstones = page.locator(f".headstone.status-{status.value.lower()}")
        assert headstones.count() == count, status
        for index in range(count):
            word = headstones.nth(index).locator(".status-word")
            assert word.inner_text() == status.value
            assert word.is_visible(), status


def test_only_a_haunted_stone_has_a_ghost_to_flicker(open_page: OpenPage) -> None:
    page = open_page(sample_report())

    assert page.locator(".status-haunted .ghost").count() == 3
    assert page.locator(".status-alive .ghost").count() == 0
    assert page.locator(".status-dead .crack").count() == 1


@pytest.mark.parametrize("severity", [Severity.LOW, Severity.MEDIUM, Severity.HIGH])
def test_a_haunted_ghost_flickers_at_the_period_of_its_severity(open_page: OpenPage, severity: Severity) -> None:
    page = open_page(sample_report())
    ghost = page.locator(f".status-haunted.severity-{severity.value} .ghost")

    animations = ghost.evaluate(
        """element => element.getAnimations().map(animation => {
            const timing = animation.effect.getComputedTiming();
            return {
                name: animation.animationName,
                period: timing.duration,
                infinite: timing.iterations === Infinity,
                opacities: animation.effect.getKeyframes().map(frame => Number(frame.opacity))
            };
        })"""
    )

    assert len(animations) == 1
    assert animations[0]["period"] == FLICKER_PERIOD_MS[severity]
    assert animations[0]["infinite"] is True
    assert min(animations[0]["opacities"]) == pytest.approx(FLICKER_DIP[severity])


def test_no_animation_on_the_page_is_faster_than_two_flickers_per_second(open_page: OpenPage) -> None:
    page = open_page(sample_report())

    periods = page.evaluate(
        """() => document.getAnimations()
            .map(animation => animation.effect ? animation.effect.getComputedTiming().duration : null)
            .filter(period => period !== null)"""
    )

    assert len(periods) >= 4
    assert min(periods) >= MINIMUM_ANIMATION_PERIOD_MS


def test_a_ghost_wanders_on_a_twenty_four_second_loop(open_page: OpenPage) -> None:
    page = open_page(sample_report())

    wander = page.locator(".status-ghost").evaluate(
        """element => element.getAnimations().map(animation => ({
            name: animation.animationName,
            period: animation.effect.getComputedTiming().duration,
            infinite: animation.effect.getComputedTiming().iterations === Infinity
        }))"""
    )

    assert wander == [{"name": "wander", "period": 24000, "infinite": True}]


def test_each_ghost_starts_at_the_fnv1a_offset_of_its_finding_id(open_page: OpenPage) -> None:
    report = sample_report()
    page = open_page(report)

    for item in report.findings:
        headstone = page.locator(f'.headstone[data-id="{item.id}"]')
        offset = headstone.evaluate("element => element.style.getPropertyValue('--wander-offset')")
        assert float(offset) == pytest.approx(fnv1a_offset(item.id)), item.id


def test_the_fnv1a_offset_matches_the_published_vector_for_a(open_page: OpenPage) -> None:
    # FNV-1a 32-bit of "a" is 0xe40c292c, and 3826002220 modulo 1000 is 220.
    page = open_page(report_with_single("a", Status.GHOST, Severity.LOW))

    offset = page.locator('.headstone[data-id="a"]').evaluate("element => element.style.getPropertyValue('--wander-offset')")

    assert float(offset) == pytest.approx(0.22)
    assert fnv1a_offset("a") == pytest.approx(0.22)


def test_each_status_word_meets_a_contrast_of_4_5_against_its_background(open_page: OpenPage) -> None:
    page = open_page(sample_report())

    colours = page.evaluate(
        """() => Array.from(document.querySelectorAll('.status-word')).map(word => {
            let node = word;
            let background = null;
            while (node) {
                const colour = getComputedStyle(node).backgroundColor;
                const parts = colour.match(/[\\d.]+/g).map(Number);
                if (parts.length === 3 || parts[3] > 0) {
                    background = colour;
                    break;
                }
                node = node.parentElement;
            }
            return { text: getComputedStyle(word).color, background: background };
        })"""
    )

    assert len(colours) == 6
    for colour in colours:
        ratio = contrast_ratio(rgb_of(colour["text"]), rgb_of(colour["background"]))
        assert ratio >= 4.5, colour
