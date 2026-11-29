import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from revenant.cli import app

runner = CliRunner()
CHANGED_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 10) -> None:\n    pass\n'
RENAMED_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add(name: str, count: int = 1) -> None:\n    pass\n'
MATCHING_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 1) -> None:\n    pass\n'
FIX_ID = "candy-ledger/REQ-2.1/add_candy"


ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")


def plain(text: str) -> str:
    """Return `text` without ANSI colour codes. Typer colours its error box when it detects a CI runner."""
    return ANSI_ESCAPE.sub("", text)


def digests(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def test_help_lists_scan_and_fix() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "scan" in result.output
    assert "fix" in result.output


def test_the_mcp_command_is_listed_in_help_and_explains_its_two_tools() -> None:
    assert "mcp" in runner.invoke(app, ["--help"]).output
    result = runner.invoke(app, ["mcp", "--help"])
    assert result.exit_code == 0
    assert "revenant_scan" in result.output and "revenant_fix" in result.output


def test_without_the_mcp_package_the_command_names_the_extra_and_exits_two() -> None:
    code = "import sys; sys.modules['mcp'] = None; from revenant.cli import app; app(['mcp'], prog_name='revenant')"
    completed = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert completed.returncode == 2
    assert completed.stdout == ""
    assert 'the MCP server needs the mcp extra. Install it with: pip install "revenant[mcp]"' in completed.stderr


def test_the_core_commands_run_without_the_mcp_package() -> None:
    code = "import sys; sys.modules['mcp'] = None; from revenant.cli import app; app(['--help'], prog_name='revenant')"
    completed = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert completed.returncode == 0
    assert "scan" in completed.stdout


def test_module_entry_point_runs_the_cli() -> None:
    completed = subprocess.run([sys.executable, "-m", "revenant", "--help"], capture_output=True, text=True, check=False)

    assert completed.returncode == 0
    assert "scan" in completed.stdout
    assert "fix" in completed.stdout


def test_a_matching_project_prints_the_report_and_exits_zero(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project())])

    assert result.exit_code == 0
    assert result.stdout.startswith("# Revenant report")
    assert "1 ALIVE (hidden; use --show-alive)" in result.stdout
    assert result.stderr == ""


def test_drift_exits_one(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project(code=CHANGED_CODE))])

    assert result.exit_code == 1
    assert "#### HAUNTED add_candy" in result.stdout


def test_fail_on_limits_which_statuses_fail(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)

    assert runner.invoke(app, ["scan", str(root), "--fail-on", "DEAD,GHOST"]).exit_code == 0
    assert runner.invoke(app, ["scan", str(root), "--fail-on", "HAUNTED"]).exit_code == 1


def test_fail_on_accepts_lower_case_and_spaces(candy_project) -> None:  # type: ignore[no-untyped-def]
    assert runner.invoke(app, ["scan", str(candy_project(code=CHANGED_CODE)), "--fail-on", " haunted , dead "]).exit_code == 1


@pytest.mark.parametrize("value", ["UNDEAD", "HAUNTED,SOMETHING", "", " , "])
def test_unknown_or_empty_fail_on_values_are_usage_errors(candy_project, value: str) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project()), "--fail-on", value])

    assert result.exit_code == 2
    assert "--fail-on" in plain(result.output)


def test_format_json_prints_the_json_report_and_exits_zero_for_a_matching_project(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project()), "--format", "json"])

    assert result.exit_code == 0
    assert json.loads(result.stdout)["summary"]["alive"] == 1
    assert result.stderr == ""


def test_format_json_exits_one_for_drift_and_carries_the_difference_message(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project(code=CHANGED_CODE)), "--format", "json"])

    assert result.exit_code == 1
    (finding,) = json.loads(result.stdout)["findings"]
    assert finding["status"] == "HAUNTED"
    assert finding["differences"][0]["message"] == "Default changed: `count` 1 → 10"


def test_format_json_exits_two_with_the_errors_for_a_tool_error(candy_project) -> None:  # type: ignore[no-untyped-def]
    broken_design = "## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(:\n```\n"

    result = runner.invoke(app, ["scan", str(candy_project(design=broken_design)), "--format", "json"])

    assert result.exit_code == 2
    assert [error["kind"] for error in json.loads(result.stdout)["errors"]] == ["design_syntax"]


def test_format_json_lists_a_warning_and_keeps_the_exit_code(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project(code=WARNED_CODE)), "--format", "json"])

    assert result.exit_code == 0
    (warning,) = json.loads(result.stdout)["warnings"]
    assert warning["location"] == {"file": "candy_ledger/routes.py", "line": 9}
    assert warning["definition"] == "helper"


def test_show_alive_does_not_change_the_json(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project()

    plain = runner.invoke(app, ["scan", str(root), "--format", "json"])
    shown = runner.invoke(app, ["scan", str(root), "--format", "json", "--show-alive"])

    assert plain.exit_code == shown.exit_code == 0
    assert plain.stdout == shown.stdout


def test_a_redirected_json_report_is_utf8_and_parses(candy_project, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)
    output = tmp_path / "report.json"

    with output.open("wb") as handle:
        completed = subprocess.run([sys.executable, "-m", "revenant", "scan", str(root), "--format", "json"], stdout=handle, stderr=subprocess.PIPE, check=False)

    assert completed.returncode == 1
    assert completed.stderr == b""
    document = json.loads(output.read_bytes().decode("utf-8"))
    assert document["findings"][0]["differences"][0]["message"] == "Default changed: `count` 1 → 10"


def test_an_unknown_format_is_a_usage_error(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project()), "--format", "xml"])

    assert result.exit_code == 2
    assert "choose md, json or html" in result.output


def test_tool_errors_exit_two_with_no_findings_and_are_reported_on_stderr(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(tmp_path)])

    assert result.exit_code == 2
    assert "## Errors" in result.stdout
    assert "#### " not in result.stdout
    assert "revenant: " in result.stderr
    assert "No .kiro/specs/ folder" in result.stderr


def test_a_missing_project_folder_is_a_tool_error(tmp_path: Path) -> None:
    assert runner.invoke(app, ["scan", str(tmp_path / "missing")]).exit_code == 2


def test_the_default_path_is_the_current_folder(candy_project, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)
    monkeypatch.chdir(root)

    result = runner.invoke(app, ["scan"])

    assert result.exit_code == 1
    assert "#### HAUNTED add_candy" in result.stdout


def test_scan_never_changes_a_file(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)
    before = digests(root)

    runner.invoke(app, ["scan", str(root)])

    assert digests(root) == before


def test_a_dead_declaration_fails_by_default_and_prints_its_hint(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code="x = 1\n")

    result = runner.invoke(app, ["scan", str(root)])

    assert result.exit_code == 1
    assert "#### DEAD add_candy" in result.stdout
    assert 'Tag its implementation with `@implements("candy-ledger/REQ-2.1")`' in result.stdout
    assert runner.invoke(app, ["scan", str(root), "--fail-on", "HAUNTED"]).exit_code == 0


def test_a_ghost_tag_fails_by_default_and_is_listed_under_ghosts(candy_project) -> None:  # type: ignore[no-untyped-def]
    code = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 1) -> None:\n    pass\n\n\n@implements("REQ-7")\ndef helper() -> None:\n    pass\n'
    root = candy_project(code=code)

    result = runner.invoke(app, ["scan", str(root)])

    assert result.exit_code == 1
    assert "## Ghosts" in result.stdout
    assert "\n### GHOST helper\n" in result.stdout
    assert "No spec defines `REQ-7`" in result.stdout
    assert runner.invoke(app, ["scan", str(root), "--fail-on", "HAUNTED,DEAD"]).exit_code == 0


def test_a_redirected_report_is_utf8_even_though_its_sentences_contain_an_arrow(candy_project, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)
    output = tmp_path / "report.md"

    with output.open("wb") as handle:
        completed = subprocess.run([sys.executable, "-m", "revenant", "scan", str(root)], stdout=handle, stderr=subprocess.PIPE, check=False)

    assert completed.returncode == 1
    assert completed.stderr == b""
    assert "- Default changed: `count` 1 → 10" in output.read_bytes().decode("utf-8")


def test_alive_findings_are_hidden_by_default_and_listed_with_show_alive(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project()

    hidden = runner.invoke(app, ["scan", str(root)])
    shown = runner.invoke(app, ["scan", str(root), "--show-alive"])

    assert hidden.exit_code == 0 and shown.exit_code == 0
    assert "1 ALIVE (hidden; use --show-alive)" in hidden.stdout
    assert "#### ALIVE add_candy" not in hidden.stdout
    assert "#### ALIVE add_candy" in shown.stdout
    assert "(hidden" not in shown.stdout


def test_show_alive_does_not_change_the_exit_code_of_a_haunted_project(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)

    assert runner.invoke(app, ["scan", str(root)]).exit_code == 1
    assert runner.invoke(app, ["scan", str(root), "--show-alive"]).exit_code == 1


# Warnings (19.5)

WARNED_CODE = (
    'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 1) -> None:\n    pass\n\n\n'
    "# spec: REQ-2.1\n\ndef helper() -> None:\n    pass\n"
)


def test_an_unattached_comment_is_listed_as_a_warning_and_the_exit_code_stays_zero(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project(code=WARNED_CODE))])

    assert result.exit_code == 0
    assert "## Warnings" in result.stdout
    assert "- Unattached spec comment at candy_ledger/routes.py:9: a blank line or other code separates it from the definition" in result.stdout
    assert result.stderr == ""


def test_a_warning_does_not_change_the_exit_code_of_a_drifting_project(candy_project) -> None:  # type: ignore[no-untyped-def]
    drifting = CHANGED_CODE + "\n# spec: REQ-2.1\n\ndef helper() -> None:\n    pass\n"

    result = runner.invoke(app, ["scan", str(candy_project(code=drifting))])

    assert result.exit_code == 1
    assert "#### HAUNTED add_candy" in result.stdout
    assert "## Warnings" in result.stdout


def test_a_tool_error_still_lists_the_warnings_and_exits_two(candy_project) -> None:  # type: ignore[no-untyped-def]
    broken_design = "## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(:\n```\n"

    result = runner.invoke(app, ["scan", str(candy_project(code=WARNED_CODE, design=broken_design))])

    assert result.exit_code == 2
    assert result.stdout.index("## Errors") < result.stdout.index("## Warnings")
    assert "- Unattached spec comment at candy_ledger/routes.py:9" in result.stdout


# Trailing comments (19.5, 19.6, task 3.10)

TRAILING_CODE = (
    'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 1) -> None:\n    pass  # spec: REQ-2.1\n'
)


def test_a_trailing_warning_keeps_the_exit_code_and_is_listed(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project(code=TRAILING_CODE))])

    assert result.exit_code == 0
    assert (
        "- candy_ledger/routes.py:6: Spec comment at the end of a code line is not a tag. "
        "Put it on the def/class line or on its own line above the definition."
    ) in result.stdout


# revenant fix --direction code (Requirements 12.1, 12.2 and 12.5)


def test_fix_prints_a_header_and_the_diff_and_exits_zero(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)

    result = runner.invoke(app, ["fix", FIX_ID, "--direction", "code", "--path", str(root)])

    assert result.exit_code == 0
    assert result.stdout.startswith(
        f"Fix for {FIX_ID}, direction code, changing candy_ledger/routes.py:\n\n--- a/candy_ledger/routes.py\n+++ b/candy_ledger/routes.py\n"
    )
    assert "+def add_candy(name: str, count: int = 1) -> None:\n" in result.stdout
    assert result.stderr == ""


def test_fix_prints_the_notes_between_the_header_and_the_diff(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=RENAMED_CODE)

    result = runner.invoke(app, ["fix", FIX_ID, "--direction", "code", "--path", str(root)])

    assert result.exit_code == 0
    assert result.stdout.startswith(
        f"Fix for {FIX_ID}, direction code, changing candy_ledger/routes.py:\n"
        "Note: The function body and callers may still use the old name.\n\n--- a/candy_ledger/routes.py\n"
    )


def test_fix_changes_no_file(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)
    before = digests(root)

    runner.invoke(app, ["fix", FIX_ID, "--direction", "code", "--path", str(root)])

    assert digests(root) == before


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_the_printed_fix_applies_with_git_to_a_crlf_file(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)
    printed = runner.invoke(app, ["fix", FIX_ID, "--direction", "code", "--path", str(root)]).stdout
    (root / "fix.diff").write_bytes(printed.encode("utf-8"))
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)

    completed = subprocess.run(["git", "apply", "fix.diff"], cwd=root, capture_output=True, text=True, check=False)

    assert completed.returncode == 0, completed.stderr
    assert (root / "candy_ledger" / "routes.py").read_text(encoding="utf-8").replace("\r\n", "\n") == MATCHING_CODE


def test_an_unknown_id_exits_two_with_the_reason_on_stderr(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)

    result = runner.invoke(app, ["fix", "candy-ledger/REQ-9/nothing", "--direction", "code", "--path", str(root)])

    assert result.exit_code == 2
    assert result.stdout == ""
    assert "no finding has the ID `candy-ledger/REQ-9/nothing`" in result.stderr


def test_a_finding_that_is_not_haunted_exits_two_with_the_reason_on_stderr(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["fix", FIX_ID, "--direction", "code", "--path", str(candy_project())])

    assert result.exit_code == 2
    assert result.stdout == ""
    assert "`candy-ledger/REQ-2.1/add_candy` is ALIVE, and only HAUNTED findings have a fix." in result.stderr


def test_a_haunted_finding_without_a_code_proposal_exits_two_with_the_hint(candy_project) -> None:  # type: ignore[no-untyped-def]
    design = "# Design Document\n\n## Interfaces\n\nImplements: REQ-2.1\n\n```python\nclass Candy(BaseModel):\n    name: str\n```\n"
    code = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\nclass Candy:\n    pass\n'

    result = runner.invoke(app, ["fix", "candy-ledger/REQ-2.1/Candy", "--direction", "code", "--path", str(candy_project(code=code, design=design))])

    assert result.exit_code == 2
    assert "no code fix is available for `candy-ledger/REQ-2.1/Candy`. No code proposal: `Candy` is not a model" in result.stderr


def test_the_spec_direction_prints_a_fix_for_the_design_file_and_exits_zero(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["fix", FIX_ID, "--direction", "spec", "--path", str(candy_project(code=CHANGED_CODE))])

    assert result.exit_code == 0
    assert result.stdout.startswith(
        f"Fix for {FIX_ID}, direction spec, changing .kiro/specs/candy-ledger/design.md:\n\n--- a/.kiro/specs/candy-ledger/design.md\n"
    )
    assert "+def add_candy(name: str, count: int = 10) -> None: ...\n" in result.stdout


def test_without_apply_neither_direction_changes_a_file(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)
    before = digests(root)

    for direction in ("code", "spec"):
        runner.invoke(app, ["fix", FIX_ID, "--direction", direction, "--path", str(root)])

    assert digests(root) == before


@pytest.mark.parametrize(("direction", "written"), [("code", "candy_ledger/routes.py"), ("spec", ".kiro/specs/candy-ledger/design.md")])
def test_apply_writes_the_fix_prints_the_changed_path_and_a_fresh_scan_is_alive(candy_project, direction: str, written: str) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)

    result = runner.invoke(app, ["fix", FIX_ID, "--direction", direction, "--path", str(root), "--apply"])

    assert result.exit_code == 0
    assert result.stdout == f"{written}\n"
    rescanned = runner.invoke(app, ["scan", str(root)])
    assert rescanned.exit_code == 0
    assert "1 ALIVE (hidden; use --show-alive)" in rescanned.stdout


def test_apply_with_an_unknown_id_exits_two_and_changes_nothing(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)
    before = digests(root)

    result = runner.invoke(app, ["fix", "candy-ledger/REQ-9/nothing", "--direction", "code", "--path", str(root), "--apply"])

    assert result.exit_code == 2
    assert digests(root) == before


@pytest.mark.parametrize("arguments", [["--direction", "sideways"], []])
def test_a_missing_or_unknown_direction_is_a_usage_error(candy_project, arguments: list[str]) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["fix", FIX_ID, *arguments, "--path", str(candy_project(code=CHANGED_CODE))])

    assert result.exit_code == 2
    assert "--direction" in plain(result.output)


def test_scan_errors_stop_the_fix_with_exit_two(candy_project) -> None:  # type: ignore[no-untyped-def]
    broken = candy_project(design="## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(:\n```\n")

    result = runner.invoke(app, ["fix", FIX_ID, "--direction", "code", "--path", str(broken)])

    assert result.exit_code == 2
    assert result.stdout == ""
    assert "revenant:" in result.stderr


def test_the_scan_report_gives_fix_commands_that_name_the_scanned_folder(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_CODE)

    result = runner.invoke(app, ["scan", str(root)])

    assert result.exit_code == 1
    assert f"- Code fix: `revenant fix {FIX_ID} --direction code --path {root} --apply`" in result.stdout
    assert f"- Spec fix: `revenant fix {FIX_ID} --direction spec --path {root} --apply`" in result.stdout


# revenant scan --format html (spec-graveyard Requirements 8.1, 8.6, 13.1 and 14.1)


def test_format_html_writes_one_static_page_and_exits_zero_for_a_matching_project(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project()), "--format", "html"])

    assert result.exit_code == 0
    assert result.stdout.startswith("<!doctype html>")
    assert result.stderr == ""


def test_format_html_exits_one_for_drift(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(app, ["scan", str(candy_project(code=CHANGED_CODE)), "--format", "html"])

    assert result.exit_code == 1
    assert result.stdout.startswith("<!doctype html>")


def test_format_html_exits_two_for_a_tool_error(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = runner.invoke(
        app,
        ["scan", str(candy_project(design="## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(:\n```\n")), "--format", "html"],
    )

    assert result.exit_code == 2


def test_the_cli_imports_neither_fastapi_nor_uvicorn() -> None:
    code = "import sys, revenant.cli; print('fastapi' in sys.modules, 'uvicorn' in sys.modules)"

    completed = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)

    assert completed.stdout.strip() == "False False"
