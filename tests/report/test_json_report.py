import ast
import json
import re
from pathlib import Path

from revenant.engine import scan_project
from revenant.models import (
    Difference,
    DifferenceKind,
    Direction,
    ErrorKind,
    Finding,
    FindingKind,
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
from revenant.report.json_report import render_json
from revenant.report.wording import describe_difference
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

REPORT_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "report" / "json_report.py"
CHANGED_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 10) -> None:\n    pass\n'
DEFAULT_DIFFERENCE = Difference(kind=DifferenceKind.PARAMETER_DEFAULT, subject="count", spec_value="1", code_value="10")
RENAME_DIFFERENCE = Difference(kind=DifferenceKind.PARAMETER_NAME, subject="count", spec_value="count", code_value="amount")


def haunted_finding() -> Finding:
    return Finding(
        id="candy-ledger/REQ-2.1/add_candy",
        status=Status.HAUNTED,
        kind=FindingKind.FUNCTION,
        severity=Severity.HIGH,
        spec="candy-ledger",
        requirement_ids=("REQ-2.1",),
        subject="add_candy",
        spec_location=Location(file=".kiro/specs/candy-ledger/design.md", line=41),
        code_location=Location(file="candy_ledger/routes.py", line=18),
        differences=(DEFAULT_DIFFERENCE, RENAME_DIFFERENCE),
        fixes=(
            FixProposal(
                finding_id="candy-ledger/REQ-2.1/add_candy",
                direction=Direction.SPEC,
                target_file=".kiro/specs/candy-ledger/design.md",
                diff="--- a/design.md\n+++ b/design.md\n",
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


def report_with(
    *findings: Finding,
    counts: Summary | None = None,
    errors: tuple[ScanError, ...] = (),
    warnings: tuple[ScanWarning, ...] = (),
) -> Report:
    return Report(tool_version="0.1.0", summary=counts or Summary(), findings=tuple(findings), errors=errors, warnings=warnings)


def document_of(report: Report) -> dict[str, object]:
    return json.loads(render_json(report))


# Structure (14.1, 14.2)


def test_the_top_level_keys_follow_the_report_model() -> None:
    document = document_of(report_with())

    assert list(document) == ["schema_version", "tool_version", "summary", "requirement_titles", "findings", "errors", "warnings", "enforced"]
    assert document["schema_version"] == "1"
    assert document["tool_version"] == "0.1.0"


def test_the_summary_holds_every_status_count_and_the_untraced_requirements() -> None:
    counts = Summary(alive=3, haunted=1, dead=2, ghost=1, untraced=1, untraced_requirements=("candy-ledger/REQ-5",))

    assert document_of(report_with(counts=counts))["summary"] == {
        "alive": 3,
        "haunted": 1,
        "dead": 2,
        "ghost": 1,
        "untraced": 1,
        "untraced_requirements": ["candy-ledger/REQ-5"],
    }


def test_every_finding_holds_the_fields_of_requirement_ten_in_model_order() -> None:
    (finding,) = document_of(report_with(haunted_finding()))["findings"]

    assert list(finding) == list(Finding.model_fields)
    assert finding["status"] == "HAUNTED"
    assert finding["severity"] == "high"
    assert finding["spec_location"] == {"file": ".kiro/specs/candy-ledger/design.md", "line": 41}
    assert finding["code_location"] == {"file": "candy_ledger/routes.py", "line": 18}


def test_both_fix_proposals_of_a_haunted_finding_are_present_with_their_notes() -> None:
    (finding,) = document_of(report_with(haunted_finding()))["findings"]

    assert [(fix["direction"], fix["target_file"], fix["notes"]) for fix in finding["fixes"]] == [
        ("spec", ".kiro/specs/candy-ledger/design.md", ["Callers may still use the old name."]),
        ("code", "candy_ledger/routes.py", []),
    ]
    assert all(list(fix) == list(FixProposal.model_fields) for fix in finding["fixes"])


def test_errors_and_warnings_follow_the_findings_in_that_order() -> None:
    report = report_with(
        errors=(ScanError(kind=ErrorKind.TAG, message="Bad tag.", location=Location(file="candy_ledger/routes.py", line=4)),),
        warnings=(
            ScanWarning(
                kind=WarningKind.UNATTACHED_COMMENT,
                message="Unattached spec comment at candy_ledger/routes.py:9: no definition follows it",
                location=Location(file="candy_ledger/routes.py", line=9),
            ),
        ),
    )

    document = document_of(report)

    assert list(document)[-4:] == ["findings", "errors", "warnings", "enforced"]
    assert document["errors"] == [{"kind": "tag", "message": "Bad tag.", "location": {"file": "candy_ledger/routes.py", "line": 4}}]
    assert list(document["warnings"][0]) == ["kind", "message", "location", "definition"]
    assert document["warnings"][0]["kind"] == "unattached_comment"
    assert document["warnings"][0]["definition"] is None


# Messages (18.4)


def test_each_difference_has_its_message_right_after_its_kind() -> None:
    (finding,) = document_of(report_with(haunted_finding()))["findings"]

    for difference in finding["differences"]:
        assert list(difference) == ["kind", "message", "subject", "spec_value", "code_value"]
    assert [item["kind"] for item in finding["differences"]] == ["parameter_default", "parameter_name"]
    assert finding["differences"][0]["message"] == "Default changed: `count` 1 → 10"
    assert [item["message"] for item in finding["differences"]] == [describe_difference(DEFAULT_DIFFERENCE), describe_difference(RENAME_DIFFERENCE)]


def test_without_the_messages_the_json_is_the_models_own_json() -> None:
    report = report_with(haunted_finding())
    document = document_of(report)
    for finding in document["findings"]:
        for difference in finding["differences"]:
            del difference["message"]

    assert document == json.loads(report.model_dump_json())


# Text (15.4)


def test_the_text_is_two_space_indented_with_lf_endings_and_raw_unicode() -> None:
    text = render_json(report_with(haunted_finding()))

    assert text.endswith("}\n")
    assert "\r" not in text
    assert text == json.dumps(json.loads(text), indent=2, ensure_ascii=False) + "\n"
    assert "→" in text


# Determinism and privacy (15.1, 15.2)


def test_scanning_the_same_project_twice_gives_identical_json(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)

    assert render_json(scan_project(root).report) == render_json(scan_project(root).report)


def test_a_crlf_copy_of_the_project_gives_identical_json(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)
    before = render_json(scan_project(root).report)
    for path in root.rglob("*"):
        if path.is_file():
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))

    assert render_json(scan_project(root).report) == before


def test_the_json_holds_no_absolute_path_or_timestamp(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)
    text = render_json(scan_project(root).report)

    assert str(root) not in text
    assert root.as_posix() not in text
    assert re.search(r"\d{4}-\d{2}-\d{2}|\d{2}:\d{2}:\d{2}", text) is None


# Design conformance (14.1, 14.2, 18.4)


def test_render_json_matches_its_design_declaration_and_carries_its_design_ids(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces["render_json"]
    implemented = next(node for node in ast.parse(REPORT_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "render_json")

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(render_json)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)
