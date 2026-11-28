"""Tests for the MCP server (mcp-server spec): packaging, tools, server and configuration."""

import ast
import importlib
import json
import re
import tomllib
from pathlib import Path

import pytest

from revenant.engine import scan_project
from revenant.mcp_server import revenant_scan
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


@pytest.mark.parametrize(("name", "module_file"), [("revenant_scan", "mcp_server.py")])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, module_file: str, mcp_server_design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = mcp_server_design_interfaces[name]
    tree = ast.parse((REPOSITORY_ROOT / "src" / "revenant" / module_file).read_text(encoding="utf-8"))
    implemented = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    function = getattr(importlib.import_module(f"revenant.{module_file.removesuffix('.py')}"), name)
    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"mcp-server/{requirement_id}" for requirement_id in design_ids)
