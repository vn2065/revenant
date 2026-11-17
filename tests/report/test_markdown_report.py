import ast
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from revenant.engine import scan_project
from revenant.models import (
    Difference,
    DifferenceKind,
    FindingKind,
    Direction,
    ErrorKind,
    Finding,
    FixProposal,
    Location,
    Report,
    ScanError,
    ScanWarning,
    Severity,
    Status,
    Summary,
    WarningKind,
)
from revenant.report.markdown_report import render_markdown
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

REPORT_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "report" / "markdown_report.py"
SPEC_LOCATION = Location(file=".kiro/specs/candy-ledger/design.md", line=41)
CODE_LOCATION = Location(file="candy_ledger/routes.py", line=18)


def finding(
    name: str,
    ids: tuple[str, ...] = ("REQ-2.1",),
    status: Status = Status.ALIVE,
    spec: str | None = "candy-ledger",
    **extra: object,
) -> Finding:
    severity = Severity.LOW if status is Status.HAUNTED else Severity.NONE
    return Finding(
        kind=FindingKind.FUNCTION,
        id=f"{spec}/{ids[0]}/{name}" if spec else f"ghost/{name}",
        status=status,
        severity=severity,
        spec=spec,
        requirement_ids=ids,
        subject=name,
        spec_location=SPEC_LOCATION if spec else None,
        code_location=CODE_LOCATION,
        **extra,
    )


def summary(alive: int = 0, haunted: int = 0, dead: int = 0, ghost: int = 0, untraced: int = 0, ids: tuple[str, ...] = ()) -> Summary:
    return Summary(alive=alive, haunted=haunted, dead=dead, ghost=ghost, untraced=untraced, untraced_requirements=ids)


def report_with(
    *findings: Finding,
    counts: Summary | None = None,
    errors: tuple[ScanError, ...] = (),
    warnings: tuple[ScanWarning, ...] = (),
) -> Report:
    return Report(tool_version="0.1.0", summary=counts or summary(), findings=tuple(findings), errors=errors, warnings=warnings)


def headings(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("#")]


# Summary (14.3, 14.5)


def test_the_report_opens_with_the_summary_counts_and_the_untraced_line() -> None:
    text = render_markdown(report_with(counts=summary(alive=3, haunted=1, dead=2, ghost=1, untraced=1, ids=("candy-ledger/REQ-5",))))

    assert text.startswith("# Revenant report\n\n## Summary\n")
    assert "| ALIVE | 3 |" in text and "| HAUNTED | 1 |" in text and "| DEAD | 2 |" in text and "| GHOST | 1 |" in text
    assert "UNTRACED: 1 (not a finding; requirements with no interface and no tag: candy-ledger/REQ-5)" in text


def test_an_empty_report_says_so_in_every_section() -> None:
    text = render_markdown(report_with())

    assert "UNTRACED: 0 (not a finding; requirements with no interface and no tag: none)" in text
    assert "No ghost findings." in text
    assert text.endswith("\n") and not text.endswith("\n\n")


def test_status_words_are_the_exact_vocabulary() -> None:
    text = render_markdown(report_with(finding("add_candy", status=Status.ALIVE), finding("list_candy", status=Status.HAUNTED)), show_alive=True)

    assert "#### ALIVE add_candy" in text
    assert "#### HAUNTED list_candy" in text


# Grouping and order (14.3)


def test_specs_and_requirements_are_grouped_in_order_and_numbers_sort_numerically() -> None:
    text = render_markdown(
        report_with(
            finding("ten", ids=("REQ-10",)),
            finding("two", ids=("REQ-2",)),
            finding("other", ids=("REQ-1",), spec="archive"),
            finding("two_one", ids=("REQ-2.1",)),
        ),
        show_alive=True,
    )

    assert headings(text) == [
        "# Revenant report",
        "## Summary",
        "## archive",
        "### REQ-1",
        "#### ALIVE other",
        "## candy-ledger",
        "### REQ-2",
        "#### ALIVE two",
        "### REQ-2.1",
        "#### ALIVE two_one",
        "### REQ-10",
        "#### ALIVE ten",
        "## Ghosts",
    ]


def test_a_finding_with_several_requirements_appears_under_its_lowest() -> None:
    text = render_markdown(report_with(finding("shared", ids=("REQ-10", "REQ-2.1", "REQ-2"))), show_alive=True)

    assert "### REQ-2\n\n#### ALIVE shared" in text
    assert text.count("#### ALIVE shared") == 1


def test_findings_within_a_requirement_are_sorted_by_subject() -> None:
    text = render_markdown(report_with(finding("zeta", ids=("REQ-2",)), finding("alpha", ids=("REQ-2",))), show_alive=True)

    assert text.index("#### ALIVE alpha") < text.index("#### ALIVE zeta")


# Details (14.4)


def test_a_haunted_finding_shows_its_differences_and_both_proposals_with_notes() -> None:
    haunted = finding(
        "add_candy",
        status=Status.HAUNTED,
        differences=(Difference(kind=DifferenceKind.PARAMETER_DEFAULT, subject="count", spec_value="1", code_value="10"),),
        fixes=(
            FixProposal(
                finding_id="candy-ledger/REQ-2.1/add_candy",
                direction=Direction.SPEC,
                target_file=".kiro/specs/candy-ledger/design.md",
                diff="--- a/design.md\n+++ b/design.md\n@@ -1 +1 @@\n-x = 1\n+x = 10\n",
                notes=("Callers may still use the old name.",),
            ),
            FixProposal(
                finding_id="candy-ledger/REQ-2.1/add_candy",
                direction=Direction.CODE,
                target_file="candy_ledger/routes.py",
                diff="--- a/routes.py\n+++ b/routes.py\n",
            ),
        ),
    )

    text = render_markdown(report_with(haunted))

    assert "- Default changed: `count` 1 → 10" in text
    assert "parameter_default" not in text
    assert "| Kind |" not in text
    assert "Fix, direction `spec`, for `.kiro/specs/candy-ledger/design.md`:" in text
    assert "- Callers may still use the old name." in text
    assert "```diff\n--- a/design.md\n+++ b/design.md\n@@ -1 +1 @@\n-x = 1\n+x = 10\n```" in text
    assert "Fix, direction `code`, for `candy_ledger/routes.py`:" in text
    assert "- Severity: low" in text


def test_dead_and_ghost_findings_show_hints_and_never_diffs() -> None:
    dead = Finding(
        kind=FindingKind.FUNCTION,
        id="candy-ledger/REQ-2.1/add_candy",
        status=Status.DEAD,
        severity=Severity.HIGH,
        spec="candy-ledger",
        requirement_ids=("REQ-2.1",),
        subject="add_candy",
        spec_location=SPEC_LOCATION,
        hint='No code is linked to `add_candy`. Tag its implementation with `@implements("candy-ledger/REQ-2.1")`.',
    )
    ghost = Finding(
        kind=FindingKind.FUNCTION,
        id="ghost/candy_ledger/routes.py/add_candy/REQ-9",
        status=Status.GHOST,
        severity=Severity.MEDIUM,
        spec=None,
        requirement_ids=("REQ-9",),
        subject="add_candy",
        code_location=CODE_LOCATION,
        hint="No spec defines `REQ-9`. Correct the tag, or add the requirement to requirements.md.",
    )

    text = render_markdown(report_with(dead, ghost))

    assert "Hint: No code is linked to `add_candy`." in text
    assert "## Ghosts" in text and "Hint: No spec defines `REQ-9`." in text
    assert "```diff" not in text


def test_ghosts_are_listed_in_their_own_section_after_the_specs() -> None:
    ghost = Finding(id="ghost/x", status=Status.GHOST, severity=Severity.MEDIUM, subject="x", kind=FindingKind.FUNCTION, code_location=CODE_LOCATION, hint="hint")

    text = render_markdown(report_with(finding("add_candy"), ghost), show_alive=True)

    assert text.index("## candy-ledger") < text.index("## Ghosts") < text.index("### GHOST x")


def test_sentences_keep_pipes_and_arrows_as_plain_text_on_one_bullet_line() -> None:
    haunted = finding(
        "f",
        status=Status.HAUNTED,
        differences=(Difference(kind=DifferenceKind.PARAMETER_ANNOTATION, subject="a|b", spec_value="int | None", code_value="str"),),
    )

    text = render_markdown(report_with(haunted))

    assert "- Parameter type changed: `a|b` int | None → str\n" in text
    assert "| Kind |" not in text


def test_a_diff_containing_a_fence_is_wrapped_in_a_longer_fence() -> None:
    proposal = FixProposal(finding_id="x", direction=Direction.CODE, target_file="a.py", diff="```\ninside\n```\n")
    text = render_markdown(report_with(finding("f", status=Status.HAUNTED, fixes=(proposal,))))

    assert "````diff\n```\ninside\n```\n````" in text


def test_errors_are_listed_with_their_locations() -> None:
    text = render_markdown(
        report_with(errors=(ScanError(kind=ErrorKind.TAG, message="Bad tag.", location=CODE_LOCATION), ScanError(kind=ErrorKind.DISCOVERY, message="No specs."))),
    )

    assert "## Errors" in text
    assert "- tag: candy_ledger/routes.py:18: Bad tag." in text
    assert "- discovery: No specs." in text


# Determinism and structure


@given(st.permutations(range(4)))
def test_the_order_of_findings_in_the_report_never_changes_the_text(order: list[int]) -> None:
    findings = [finding("a", ids=("REQ-1",)), finding("b", ids=("REQ-2",)), finding("c", ids=("REQ-10",)), finding("d", ids=("REQ-2.1",))]

    assert render_markdown(report_with(*[findings[index] for index in order])) == render_markdown(report_with(*findings))


def test_rendering_twice_gives_identical_text() -> None:
    report = report_with(finding("a"), finding("b", ids=("REQ-3",)))

    assert render_markdown(report) == render_markdown(report)


def test_no_absolute_path_or_timestamp_appears() -> None:
    text = render_markdown(report_with(finding("a")))

    assert ":\\" not in text and "/Users/" not in text and "2026" not in text


@pytest.mark.parametrize("name", ["render_markdown"])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(REPORT_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(render_markdown)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


# ALIVE visibility (14.6, 14.7, 14.8)

HAUNTED_DEFAULT = Difference(kind=DifferenceKind.PARAMETER_DEFAULT, subject="count", spec_value="1", code_value="10")


def test_alive_findings_are_left_out_and_counted_on_the_last_line_by_default() -> None:
    alive = finding("add_candy", status=Status.ALIVE)
    haunted = finding("list_candies", ids=("REQ-2.2",), status=Status.HAUNTED, differences=(HAUNTED_DEFAULT,))

    text = render_markdown(report_with(alive, haunted, counts=summary(alive=1, haunted=1)))

    assert "#### ALIVE add_candy" not in text
    assert "#### HAUNTED list_candies" in text
    assert text.rstrip("\n").split("\n")[-1] == "1 ALIVE (hidden; use --show-alive)"
    assert "| ALIVE | 1 |" in text


def test_no_hidden_line_is_printed_when_no_alive_finding_is_left_out() -> None:
    haunted = finding("add_candy", status=Status.HAUNTED, differences=(HAUNTED_DEFAULT,))

    text = render_markdown(report_with(haunted, counts=summary(haunted=1)))

    assert "(hidden" not in text


def test_show_alive_lists_alive_findings_in_the_usual_order_and_prints_no_hidden_line() -> None:
    alive = finding("add_candy", ids=("REQ-2.1",), status=Status.ALIVE)
    haunted = finding("list_candies", ids=("REQ-2.2",), status=Status.HAUNTED, differences=(HAUNTED_DEFAULT,))

    text = render_markdown(report_with(alive, haunted, counts=summary(alive=1, haunted=1)), show_alive=True)

    assert "#### ALIVE add_candy" in text
    assert text.index("### REQ-2.1") < text.index("#### ALIVE add_candy") < text.index("### REQ-2.2") < text.index("#### HAUNTED list_candies")
    assert "(hidden" not in text


def test_a_section_with_only_alive_findings_is_left_out_unless_they_are_shown() -> None:
    alive = finding("add_candy", ids=("REQ-2.1",), status=Status.ALIVE)

    hidden = render_markdown(report_with(alive, counts=summary(alive=1)))
    shown = render_markdown(report_with(alive, counts=summary(alive=1)), show_alive=True)

    assert "## candy-ledger" not in hidden and "### REQ-2.1" not in hidden
    assert "## candy-ledger" in shown and "### REQ-2.1" in shown


def test_the_summary_table_is_the_same_with_and_without_show_alive() -> None:
    alive = finding("add_candy", status=Status.ALIVE)
    haunted = finding("list_candies", ids=("REQ-2.2",), status=Status.HAUNTED, differences=(HAUNTED_DEFAULT,))
    report = report_with(alive, haunted, counts=summary(alive=1, haunted=1))

    def table(text: str) -> list[str]:
        return [line for line in text.splitlines() if line.startswith("| ")]

    assert table(render_markdown(report)) == table(render_markdown(report, show_alive=True))
    assert table(render_markdown(report)) == ["| Status | Count |", "| --- | --- |", "| ALIVE | 1 |", "| HAUNTED | 1 |", "| DEAD | 0 |", "| GHOST | 0 |"]


# Warnings (19.4)


def warning(line: int, message: str | None = None, definition: str | None = "helper") -> ScanWarning:
    return ScanWarning(
        kind=WarningKind.UNATTACHED_COMMENT,
        message=message or f"Unattached spec comment at candy_ledger/routes.py:{line}: a blank line or other code separates it from the definition",
        location=Location(file="candy_ledger/routes.py", line=line),
        definition=definition,
    )


def test_the_warnings_section_comes_after_the_summary_and_before_the_spec_sections() -> None:
    haunted = finding("add_candy", status=Status.HAUNTED, differences=(HAUNTED_DEFAULT,))

    text = render_markdown(report_with(haunted, counts=summary(haunted=1), warnings=(warning(9),)))

    assert text.index("## Summary") < text.index("## Warnings") < text.index("## candy-ledger")


def test_the_warnings_section_comes_after_the_errors() -> None:
    error = ScanError(kind=ErrorKind.TAG, message="Bad tag.", location=CODE_LOCATION)

    text = render_markdown(report_with(errors=(error,), warnings=(warning(9),)))

    assert text.index("## Errors") < text.index("## Warnings")


def test_each_warning_is_one_bullet_with_its_message_in_report_order() -> None:
    first = warning(9)
    second = warning(14, message="Unattached spec comment at candy_ledger/routes.py:14: no definition follows it", definition=None)

    text = render_markdown(report_with(warnings=(first, second)))

    assert f"## Warnings\n\n- {first.message}\n- {second.message}\n" in text


def test_no_warnings_section_appears_without_warnings() -> None:
    assert "## Warnings" not in render_markdown(report_with())
    assert "## Warnings" not in render_markdown(report_with(finding("add_candy"), counts=summary(alive=1)), show_alive=True)


def test_warnings_leave_the_summary_table_unchanged() -> None:
    plain = render_markdown(report_with(counts=summary(alive=1)))
    warned = render_markdown(report_with(counts=summary(alive=1), warnings=(warning(9),)))

    def table(text: str) -> list[str]:
        return [line for line in text.splitlines() if line.startswith("| ")]

    assert table(plain) == table(warned) == ["| Status | Count |", "| --- | --- |", "| ALIVE | 1 |", "| HAUNTED | 0 |", "| DEAD | 0 |", "| GHOST | 0 |"]


# Determinism across scans (15.1)


def test_scanning_twice_and_a_crlf_copy_give_identical_markdown(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code='from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 10) -> None:\n    pass\n')
    first = render_markdown(scan_project(root).report)

    assert render_markdown(scan_project(root).report) == first
    for path in root.rglob("*"):
        if path.is_file():
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert render_markdown(scan_project(root).report) == first
    assert "Default changed: `count` 1 → 10" in first


def test_a_trailing_comment_warning_is_one_bullet_in_the_warnings_section() -> None:
    message = "candy_ledger/routes.py:6: Spec comment at the end of a code line is not a tag. Put it on the def/class line or on its own line above the definition."
    trailing = ScanWarning(kind=WarningKind.TRAILING_COMMENT, message=message, location=Location(file="candy_ledger/routes.py", line=6), definition=None)

    assert f"## Warnings\n\n- {message}\n" in render_markdown(report_with(warnings=(trailing,)))


def haunted_with_proposals(name: str = "eat_candy", ids: tuple[str, ...] = ("REQ-3.1",)) -> Finding:
    finding_id = f"candy-ledger/{ids[0]}/{name}"
    proposals = (
        FixProposal(finding_id=finding_id, direction=Direction.CODE, target_file="candy_ledger/routes.py", diff="--- a/x\n+++ b/x\n"),
        FixProposal(finding_id=finding_id, direction=Direction.SPEC, target_file=".kiro/specs/candy-ledger/design.md", diff="--- a/y\n"),
    )
    return finding(name, ids, status=Status.HAUNTED, fixes=proposals)


def test_a_haunted_finding_shows_its_id_and_both_fix_commands() -> None:
    text = render_markdown(report_with(haunted_with_proposals(), counts=summary(haunted=1)))

    assert "- Finding ID: `candy-ledger/REQ-3.1/eat_candy`" in text
    assert "- Code fix: `revenant fix candy-ledger/REQ-3.1/eat_candy --direction code --apply`" in text
    assert "- Spec fix: `revenant fix candy-ledger/REQ-3.1/eat_candy --direction spec --apply`" in text


def test_the_commands_name_the_folder_when_the_scan_was_not_run_from_the_current_folder() -> None:
    text = render_markdown(report_with(haunted_with_proposals(), counts=summary(haunted=1)), project_path="examples/candy_ledger")

    assert "- Code fix: `revenant fix candy-ledger/REQ-3.1/eat_candy --direction code --path examples/candy_ledger --apply`" in text
    assert "- Spec fix: `revenant fix candy-ledger/REQ-3.1/eat_candy --direction spec --path examples/candy_ledger --apply`" in text


def test_a_folder_name_with_spaces_is_quoted_in_the_commands() -> None:
    text = render_markdown(report_with(haunted_with_proposals(), counts=summary(haunted=1)), project_path="my projects/candy")

    assert '--direction code --path "my projects/candy" --apply`' in text


def test_a_haunted_finding_without_proposals_shows_its_id_but_no_commands() -> None:
    unavailable = finding("Candy", ("REQ-1.1",), status=Status.HAUNTED, hint="No code proposal: `Candy` is not a model in its own text.")

    text = render_markdown(report_with(unavailable, counts=summary(haunted=1)))

    assert "- Finding ID: `candy-ledger/REQ-1.1/Candy`" in text
    assert "revenant fix" not in text


def test_dead_and_ghost_findings_show_their_id_and_no_commands() -> None:
    dead = finding("stock_summary", ("REQ-4.1",), status=Status.DEAD, hint="No code is linked.")
    ghost = finding("helper", (), status=Status.GHOST, spec=None)

    text = render_markdown(report_with(dead, ghost, counts=summary(dead=1, ghost=1)))

    assert "- Finding ID: `candy-ledger/REQ-4.1/stock_summary`" in text
    assert "- Finding ID: `ghost/helper`" in text
    assert "revenant fix" not in text


def test_alive_findings_show_no_id_line_when_they_are_listed() -> None:
    text = render_markdown(report_with(finding("add_candy"), counts=summary(alive=1)), show_alive=True)

    assert "Finding ID" not in text
