import json
import re
from importlib import resources
from pathlib import Path

from revenant.graveyard.page import render_static_page
from revenant.models import Difference, DifferenceKind, Finding, FindingKind, Location, Report, Severity, Status, Summary
from revenant.report.markdown_report import render_markdown

DATA_ELEMENT = re.compile(r'<script type="application/json" id="revenant-data">(.*?)</script>', re.DOTALL)
OUTSIDE_REFERENCES = ["http", "https", "//", "src=", "href=", "url(", "@import"]
PLACEHOLDERS = ["__REVENANT_DATA__", "__REVENANT_CSS__", "__REVENANT_JS__"]


def haunted(subject: str = "eat_candy") -> Finding:
    return Finding(
        id=f"candy-ledger/REQ-3.1/{subject}",
        status=Status.HAUNTED,
        severity=Severity.LOW,
        spec="candy-ledger",
        requirement_ids=("REQ-3.1",),
        subject=subject,
        kind=FindingKind.FUNCTION,
        spec_location=Location(file=".kiro/specs/candy-ledger/design.md", line=44),
        code_location=Location(file="candy_ledger/routes.py", line=39),
    )


def report_with(*findings: Finding) -> Report:
    return Report(tool_version="0.1.0", summary=Summary(haunted=len(findings)), findings=tuple(findings))


def data_of(page: str) -> tuple[str, dict]:  # type: ignore[type-arg]
    content = DATA_ELEMENT.search(page)
    assert content is not None, "the page has no data element"
    return content.group(1), json.loads(content.group(1))


def test_two_renderings_of_the_same_report_give_identical_bytes() -> None:
    report = report_with(haunted(), haunted("list_candies"))

    assert render_static_page(report) == render_static_page(report)


def test_a_subject_that_closes_the_script_element_stays_inside_the_data() -> None:
    subject = "x</script><script>alert(1)</script>\u2028\u2029"
    page = render_static_page(report_with(haunted(subject)))

    content, payload = data_of(page)

    assert "</script" not in content
    assert "\u2028" not in content and "\u2029" not in content
    assert payload["report"]["findings"][0]["subject"] == subject
    assert page.count('id="revenant-data"') == 1


def test_angle_brackets_and_ampersands_are_written_as_escapes() -> None:
    content, _ = data_of(render_static_page(report_with(haunted("a<b>&c"))))

    assert "\\u003c" in content
    assert "\\u003e" in content
    assert "\\u0026" in content


def test_the_data_holds_the_report_and_no_live_token() -> None:
    report = report_with(haunted())

    _, payload = data_of(render_static_page(report))

    assert payload == {"live": False, "messages": {"candy-ledger/REQ-3.1/eat_candy": []}, "report": report.model_dump(mode="json")}
    assert '"token"' not in render_static_page(report)


def test_the_static_page_has_no_timestamp_no_absolute_path_and_no_host_name() -> None:
    page = render_static_page(report_with(haunted()))

    assert not re.search(r"\d{4}-\d{2}-\d{2}", page)
    assert not re.search(r"[A-Za-z]:[\\/]", page)
    assert str(Path.cwd()) not in page


def test_the_page_refers_to_nothing_outside_itself() -> None:
    page = render_static_page(report_with(haunted()))

    for reference in OUTSIDE_REFERENCES:
        assert reference not in page, reference


def test_each_placeholder_is_replaced_exactly_once() -> None:
    template = (resources.files("revenant.graveyard") / "assets" / "graveyard.html").read_text(encoding="utf-8")

    for placeholder in PLACEHOLDERS:
        assert template.count(placeholder) == 1, placeholder
    assert "__REVENANT_" not in render_static_page(report_with(haunted()))


def test_the_page_starts_with_the_html_doctype() -> None:
    assert render_static_page(report_with(haunted())).startswith("<!doctype html>")

def differing(subject: str = "eat_candy") -> Finding:
    return Finding(
        id=f"candy-ledger/REQ-3.1/{subject}",
        status=Status.HAUNTED,
        severity=Severity.LOW,
        spec="candy-ledger",
        requirement_ids=("REQ-3.1",),
        subject=subject,
        kind=FindingKind.FUNCTION,
        differences=(
            Difference(kind=DifferenceKind.PARAMETER_DEFAULT, subject="amount", spec_value="1", code_value="2"),
            Difference(kind=DifferenceKind.NAME, subject=subject, spec_value=subject, code_value="eat"),
        ),
    )


def test_each_message_is_the_sentence_the_markdown_report_gives_for_the_same_difference() -> None:
    report = report_with(differing())

    _, payload = data_of(render_static_page(report))
    markdown = render_markdown(report)

    messages = payload["messages"]["candy-ledger/REQ-3.1/eat_candy"]
    assert len(messages) == 2
    for sentence in messages:
        assert f"- {sentence}" in markdown


def test_a_finding_without_differences_has_an_empty_message_list() -> None:
    _, payload = data_of(render_static_page(report_with(haunted())))

    assert payload["messages"] == {"candy-ledger/REQ-3.1/eat_candy": []}


def test_two_hundred_findings_fit_in_the_size_budget() -> None:
    report = report_with(*(differing(f"candy_{index}") for index in range(200)))

    page = render_static_page(report)

    assert len(page.encode("utf-8")) < 300 * 1024
