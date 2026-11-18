"""Browser checks of the status appearance: stones by kind, ectoplasm, wisps and the palette.

They cover spec-graveyard Requirements 1.1 to 1.7, 12.2, 17.1 to 17.5 and 18.2 (the redesign).
"""

import re

import pytest
from playwright.sync_api import Page

from revenant.models import Finding, FindingKind, Report, Severity, Status, Summary

pytestmark = pytest.mark.browser

FLICKER_PERIOD_MS = {"low": 2000, "medium": 1000, "high": 500}
FLICKER_DIP = {"low": 0.85, "medium": 0.7, "high": 0.5}
GLYPHS = {"function": "\u0192", "method": "\u0192", "class": "C", "model": "{ }", "requirement": "\u00a7"}
SENTENCE_CASE = {"ALIVE": "Alive", "HAUNTED": "Haunted", "DEAD": "Dead", "GHOST": "Ghost"}
SHAPE_PREFIX = {"function": "M6 92 V30", "method": "M6 92 V30", "class": "M4 92 V18", "model": "M4 92 V18", "requirement": "M14 92 V58"}
PALETTE = {
    "--night": "#161b2e",
    "--bone": "#eae4d3",
    "--mist": "#9097ad",
    "--lichen": "#9db59a",
    "--ecto": "#7fe3d4",
    "--oxblood": "#c0645a",
    "--wisp": "#e7b65c",
}
TEXT_SELECTOR = ".epitaph, .tally span, .brand, .sign b, .sign span, .grave .name, .grave .status-word, .wisp small, .count, .outside p, .outside h2"
MINIMUM_PERIOD_MS = 500  # two cycles per second, the fastest the graveyard may run

ANIMATIONS_OF_ELEMENT = """element => element.ownerDocument.getAnimations().filter(animation => animation.effect && animation.effect.target === element).map(animation => {
    const timing = animation.effect.getComputedTiming();
    return {
        name: animation.animationName || "",
        pseudo: animation.effect.pseudoElement,
        period: timing.duration,
        infinite: timing.iterations === Infinity,
        opacities: animation.effect.getKeyframes().map(frame => Number(frame.opacity))
    };
})"""


def fnv1a_offset(identifier: str) -> float:
    """The offset the page should give a stone: FNV-1a over the UTF-8 bytes, modulo 1000, divided by 1000."""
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


def offset_of(page: Page, identifier: str) -> float:
    value = page.locator(f'[data-id="{identifier}"]').evaluate("element => element.style.getPropertyValue('--offset')")
    return float(value)


def test_each_finding_has_its_status_word_visible_and_its_kind_glyph(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    for item in report.findings:
        grave = page.locator(f'[data-id="{item.id}"]')
        word = grave.locator(".status-word")
        assert word.text_content() == SENTENCE_CASE[item.status.value], item.id
        if item.status is Status.ALIVE:
            assert "visually-hidden" in (word.get_attribute("class") or ""), item.id
            assert word.bounding_box()["width"] <= 1, item.id
        else:
            assert word.is_visible(), item.id
        if item.status is not Status.GHOST:  # a wisp has no stone, so no glyph and no kind in its label
            assert grave.locator("text.glyph").text_content() == GLYPHS[item.kind.value], item.id
            assert item.kind.value in (grave.get_attribute("aria-label") or ""), item.id


def test_stone_outlines_follow_the_kind_of_each_finding(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    for item in report.findings:
        if item.status is Status.GHOST:
            continue
        outline = page.locator(f'[data-id="{item.id}"] .slab').get_attribute("d") or ""
        assert outline.startswith(SHAPE_PREFIX[item.kind.value]), item.id


def test_only_haunted_stones_carry_ectoplasm_and_only_dead_ones_crack(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    assert page.locator(".status-haunted .ecto").count() == 3
    assert page.locator(".status-alive .ecto").count() == 0
    assert page.locator(".status-dead .crack").count() == 1
    assert page.locator(".status-dead .pit").count() == 1


@pytest.mark.parametrize("severity", [Severity.LOW, Severity.MEDIUM, Severity.HIGH])
def test_ectoplasm_cycles_and_dips_at_the_period_of_its_severity(open_page, report: Report, severity: Severity) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)
    ecto = page.locator(f".status-haunted.sev-{severity.value} .ecto")

    animations = ecto.evaluate(ANIMATIONS_OF_ELEMENT)

    assert len(animations) == 2
    for animation in animations:
        assert animation["period"] == FLICKER_PERIOD_MS[severity.value], animation
        assert animation["infinite"] is True
        assert min(animation["opacities"]) == pytest.approx(FLICKER_DIP[severity.value])


def test_no_animation_on_the_page_runs_faster_than_two_cycles_per_second(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    periods = page.evaluate(
        "() => document.getAnimations().map(animation => animation.effect ? animation.effect.getComputedTiming().duration : null).filter(period => period !== null)"
    )

    assert len(periods) >= 8
    assert min(periods) >= MINIMUM_PERIOD_MS


def test_a_wisp_bobs_on_a_nine_second_loop_outside_the_fence(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)
    ghost = next(item for item in report.findings if item.status is Status.GHOST)

    orb = page.locator(f'[data-id="{ghost.id}"] .orb').evaluate(ANIMATIONS_OF_ELEMENT)

    assert [(animation["name"], animation["period"], animation["infinite"]) for animation in orb] == [("wander", 9000, True)]
    assert page.locator(".outside .wisp").count() == 1
    assert page.locator(".plot .status-ghost").count() == 0


def test_each_stone_and_wisp_starts_at_the_fnv1a_offset_of_its_id(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    for item in report.findings:
        assert offset_of(page, item.id) == pytest.approx(fnv1a_offset(item.id)), item.id


def test_the_fnv1a_offset_of_a_is_point_two_two(open_page) -> None:  # type: ignore[no-untyped-def]
    # FNV-1a 32-bit of "a" is 0xe40c292c, and 3826002220 modulo 1000 is 220.
    lone = Report(
        tool_version="0.1.0",
        summary=Summary(ghost=1),
        findings=(Finding(id="a", status=Status.GHOST, severity=Severity.MEDIUM, subject="a", kind=FindingKind.FUNCTION),),
    )
    page = open_page(lone)

    assert offset_of(page, "a") == pytest.approx(0.22)


def test_the_palette_tokens_are_the_reference_colours(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    for token, colour in PALETTE.items():
        value = page.evaluate(f"() => getComputedStyle(document.documentElement).getPropertyValue('{token}').trim()")
        assert value == colour, token


def test_every_text_element_meets_a_contrast_of_4_5(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    pairs = page.evaluate(
        """selector => Array.from(document.querySelectorAll(selector)).filter(element => element.getClientRects().length > 0).map(element => {
            let node = element;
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
            return { text: getComputedStyle(element).color, background: background, label: element.textContent.trim().slice(0, 40) };
        })""",
        TEXT_SELECTOR,
    )

    assert len(pairs) >= 20
    for pair in pairs:
        assert contrast_ratio(rgb_of(pair["text"]), rgb_of(pair["background"])) >= 4.5, pair


def test_names_break_only_after_an_underscore(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    markups = page.locator(".grave .name, .wisp .name").evaluate_all("elements => elements.map(element => element.innerHTML)")

    assert len(markups) >= 8
    for markup in markups:
        without_underscore_breaks = re.sub(r"_<wbr>", "", markup)
        assert "<wbr>" not in without_underscore_breaks, markup
