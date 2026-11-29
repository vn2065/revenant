"""Tests for the MCP server (mcp-server spec): packaging, tools, server and configuration."""

import ast
import asyncio
import importlib
import json
import re
import sys
import tomllib
from pathlib import Path, PureWindowsPath

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from revenant.engine import FixRefused, scan_project
from revenant.mcp_server import build_server, revenant_fix, revenant_scan
from revenant.report.json_report import render_json
from revenant.runtime import REQUIREMENTS_ATTRIBUTE, implements

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPOSITORY_ROOT / "pyproject.toml"
DRIFTED_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 10) -> None:\n    pass\n'
BROKEN_DESIGN = "## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(:\n```\n"


def digests(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def _project_table(key: str) -> object:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"][key]


def _distribution_name(requirement: str) -> str:
    return re.split(r"[<>=!~\[ ;]", requirement, maxsplit=1)[0]


@implements("mcp-server/REQ-2.1")
def test_the_mcp_library_is_an_optional_extra_and_not_a_core_dependency() -> None:
    assert any(requirement.startswith("mcp>=1.30") for requirement in _project_table("optional-dependencies")["mcp"])
    assert "mcp" not in [_distribution_name(requirement) for requirement in _project_table("dependencies")]


@implements("mcp-server/REQ-2.2")
def test_the_dev_extra_includes_the_mcp_library_so_the_server_can_be_tested() -> None:
    assert "mcp>=1.30,<2" in _project_table("optional-dependencies")["dev"]


def test_revenant_scan_returns_the_json_report_of_the_project(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project()
    assert revenant_scan(str(root)) == render_json(scan_project(root).report)


def test_revenant_scan_returns_identical_text_for_identical_files(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)
    assert revenant_scan(str(root)) == revenant_scan(str(root))


def test_a_scan_error_stays_in_the_report_and_the_call_succeeds(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(design=BROKEN_DESIGN)
    report = json.loads(revenant_scan(str(root)))
    assert report["errors"] != []
    assert report["findings"] == []


def test_a_path_that_is_not_a_folder_fails_and_names_the_path_as_given(tmp_path: Path) -> None:
    missing = tmp_path / "not-here"
    with pytest.raises(ValueError, match=re.escape(f"`{missing}` is not a folder.")):
        revenant_scan(str(missing))


def test_a_file_is_not_a_folder_either(tmp_path: Path) -> None:
    file = tmp_path / "notes.txt"
    file.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="is not a folder"):
        revenant_scan(str(file))


def test_the_scan_writes_no_file(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)
    before = digests(root)
    revenant_scan(str(root))
    assert digests(root) == before


FIX_ID = "candy-ledger/REQ-2.1/add_candy"
MATCHING_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 1) -> None:\n    pass\n'


def test_revenant_fix_without_apply_returns_the_diff_and_writes_nothing(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)
    before = digests(root)
    payload = json.loads(revenant_fix(FIX_ID, "code", path=str(root)))
    assert payload["applied"] is False
    assert payload["finding_id"] == FIX_ID
    assert payload["direction"] == "code"
    assert payload["target_file"] == "candy_ledger/routes.py"
    assert "+def add_candy(name: str, count: int = 1) -> None:" in payload["diff"]
    assert digests(root) == before


def test_revenant_fix_with_apply_writes_the_fix_and_a_rescan_is_alive(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)
    payload = json.loads(revenant_fix(FIX_ID, "code", apply=True, path=str(root)))
    assert payload["applied"] is True
    assert (root / "candy_ledger/routes.py").read_text(encoding="utf-8") == MATCHING_CODE
    assert json.loads(revenant_scan(str(root)))["summary"]["haunted"] == 0


def test_revenant_fix_defaults_to_the_current_folder_and_to_no_apply(candy_project, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)
    monkeypatch.chdir(root)
    before = digests(root)
    payload = json.loads(revenant_fix(FIX_ID, "spec"))
    assert payload["applied"] is False
    assert payload["target_file"] == ".kiro/specs/candy-ledger/design.md"
    assert digests(root) == before


def test_a_refused_fix_fails_the_call_with_the_reason_and_writes_nothing(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)
    before = digests(root)
    with pytest.raises(FixRefused, match="no finding has the ID `candy-ledger/REQ-9/nothing`"):
        revenant_fix("candy-ledger/REQ-9/nothing", "code", apply=True, path=str(root))
    assert digests(root) == before


def test_a_finding_that_is_not_haunted_is_refused(candy_project) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(FixRefused, match="is ALIVE, and only HAUNTED findings have a fix"):
        revenant_fix(FIX_ID, "code", apply=True, path=str(candy_project()))


def test_a_scan_with_errors_refuses_the_fix(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE, design=BROKEN_DESIGN)
    with pytest.raises(FixRefused, match="the scan reports errors"):
        revenant_fix(FIX_ID, "code", apply=True, path=str(root))


@pytest.mark.parametrize("direction", ["sideways", "CODE", ""])
def test_a_direction_other_than_code_or_spec_fails_before_any_scan(direction: str, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="direction must be `code` or `spec`"):
        revenant_fix(FIX_ID, direction, path=str(tmp_path / "not-here"))


def test_a_path_that_is_not_a_folder_fails_for_the_fix_too(tmp_path: Path) -> None:
    missing = tmp_path / "not-here"
    with pytest.raises(ValueError, match=re.escape(f"`{missing}` is not a folder.")):
        revenant_fix(FIX_ID, "code", path=str(missing))


def test_the_server_offers_exactly_the_two_tools() -> None:
    tools = asyncio.run(build_server().list_tools())
    assert sorted(tool.name for tool in tools) == ["revenant_fix", "revenant_scan"]


STDIO_SERVER = "from revenant.mcp_server import run_stdio; run_stdio()"


async def _talk_to_server(project: Path, missing: Path, arguments: list[str]) -> dict[str, object]:
    """Start the server as a subprocess and make each call a client would make. Return the results."""
    parameters = StdioServerParameters(command=sys.executable, args=arguments)
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            scan = await session.call_tool("revenant_scan", {"path": str(project)})
            preview = await session.call_tool("revenant_fix", {"finding_id": FIX_ID, "direction": "code", "path": str(project)})
            applied = await session.call_tool("revenant_fix", {"finding_id": FIX_ID, "direction": "code", "apply": True, "path": str(project)})
            unknown = await session.call_tool("revenant_fix", {"finding_id": "candy-ledger/REQ-9/nothing", "direction": "code", "apply": True, "path": str(project)})
            not_a_folder = await session.call_tool("revenant_scan", {"path": str(missing)})
    return {
        "names": sorted(tool.name for tool in listed.tools),
        "scan": (scan.isError, scan.content[0].text),  # type: ignore[union-attr]
        "preview": (preview.isError, preview.content[0].text),  # type: ignore[union-attr]
        "applied": (applied.isError, applied.content[0].text),  # type: ignore[union-attr]
        "unknown": (unknown.isError, unknown.content[0].text),  # type: ignore[union-attr]
        "not_a_folder": (not_a_folder.isError, not_a_folder.content[0].text),  # type: ignore[union-attr]
    }


MCP_CONFIG = REPOSITORY_ROOT / ".kiro" / "settings" / "mcp.json"


def _revenant_server() -> dict[str, object]:
    servers = json.loads(MCP_CONFIG.read_text(encoding="utf-8"))["mcpServers"]
    return servers["revenant"]


@implements("mcp-server/REQ-6.1")
def test_the_workspace_config_runs_revenant_mcp_as_the_revenant_server() -> None:
    server = _revenant_server()
    assert PureWindowsPath(str(server["command"])).stem == "revenant"  # the config names a Windows .exe, so read it as a Windows path on every OS
    assert server["args"] == ["mcp"]
    assert server["disabled"] is False


@implements("mcp-server/REQ-6.2")
def test_only_the_scan_tool_is_auto_approved() -> None:
    assert _revenant_server()["autoApprove"] == ["revenant_scan"]


@pytest.mark.parametrize("arguments", [["-c", STDIO_SERVER], ["-m", "revenant", "mcp"]], ids=["run_stdio", "revenant-mcp-command"])
def test_a_client_drives_the_stdio_server_through_every_tool(candy_project, tmp_path: Path, arguments: list[str]) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)
    expected_scan = revenant_scan(str(root))
    outcome = asyncio.run(asyncio.wait_for(_talk_to_server(root, tmp_path / "not-here", arguments), timeout=120))
    assert outcome["names"] == ["revenant_fix", "revenant_scan"]
    assert outcome["scan"] == (False, expected_scan)
    preview_error, preview_text = outcome["preview"]  # type: ignore[misc]
    assert preview_error is False and json.loads(preview_text)["applied"] is False
    applied_error, applied_text = outcome["applied"]  # type: ignore[misc]
    assert applied_error is False and json.loads(applied_text)["applied"] is True
    assert (root / "candy_ledger/routes.py").read_text(encoding="utf-8") == MATCHING_CODE
    unknown_error, unknown_text = outcome["unknown"]  # type: ignore[misc]
    assert unknown_error is True and "no finding has the ID" in unknown_text
    missing_error, missing_text = outcome["not_a_folder"]  # type: ignore[misc]
    assert missing_error is True and "is not a folder" in missing_text


@implements("mcp-server/REQ-7.1", "mcp-server/REQ-7.2")
def test_the_repository_scan_has_no_drift_and_no_untraced_mcp_server_requirement() -> None:
    report = json.loads(revenant_scan(str(REPOSITORY_ROOT)))
    assert report["errors"] == []
    assert [finding["id"] for finding in report["findings"] if finding["status"] != "ALIVE"] == []
    assert [requirement for requirement in report["summary"]["untraced_requirements"] if requirement.startswith("mcp-server/")] == []


@pytest.mark.parametrize(("name", "module_file"), [("build_server", "mcp_server.py"), ("run_stdio", "mcp_server.py"), ("revenant_scan", "mcp_server.py"), ("revenant_fix", "mcp_server.py"), ("mcp_command", "cli.py")])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, module_file: str, mcp_server_design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = mcp_server_design_interfaces[name]
    tree = ast.parse((REPOSITORY_ROOT / "src" / "revenant" / module_file).read_text(encoding="utf-8"))
    implemented = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    function = getattr(importlib.import_module(f"revenant.{module_file.removesuffix('.py')}"), name)
    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"mcp-server/{requirement_id}" for requirement_id in design_ids)
