"""Tests for the MCP server (mcp-server spec): packaging, tools, server and configuration."""

import re
import tomllib
from pathlib import Path

from revenant.runtime import implements

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPOSITORY_ROOT / "pyproject.toml"


def _extras() -> dict[str, list[str]]:
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    return project["optional-dependencies"]


def _core_dependencies() -> list[str]:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["dependencies"]


def _distribution_name(requirement: str) -> str:
    return re.split(r"[<>=!~\[ ;]", requirement, maxsplit=1)[0]


@implements("mcp-server/REQ-2.1")
def test_the_mcp_library_is_an_optional_extra_and_not_a_core_dependency() -> None:
    assert any(requirement.startswith("mcp>=1.30") for requirement in _extras()["mcp"])
    assert "mcp" not in [_distribution_name(requirement) for requirement in _core_dependencies()]


@implements("mcp-server/REQ-2.2")
def test_the_dev_extra_includes_the_mcp_library_so_the_server_can_be_tested() -> None:
    assert "mcp>=1.30,<2" in _extras()["dev"]
