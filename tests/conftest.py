"""Shared test fixtures."""

import ast
from pathlib import Path

import pytest
from hypothesis import settings

# `pytest --hypothesis-profile=thorough` runs every property test with 2,000 examples.
settings.register_profile("thorough", max_examples=2000, deadline=None)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DESIGN_FILE = REPOSITORY_ROOT / ".kiro" / "specs" / "drift-detector-core" / "design.md"

Declaration = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


CANDY_REQUIREMENTS = "# Requirements Document\n\n### Requirement 2: Add candy\n\n**User Story:** As a parent, I want to add candy.\n\n#### Acceptance Criteria\n\n1. WHEN candy is added, THE ledger SHALL store it.\n"
CANDY_DESIGN = "# Design Document\n\n## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(name: str, count: int = 1) -> None: ...\n```\n"
CANDY_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 1) -> None:\n    pass\n'


@pytest.fixture
def candy_project(tmp_path: Path):  # type: ignore[no-untyped-def]
    """Return a factory that writes a small project with one spec and one tagged function."""

    def make(code: str = CANDY_CODE, design: str = CANDY_DESIGN, requirements: str = CANDY_REQUIREMENTS) -> Path:
        (tmp_path / ".kiro/specs/candy-ledger").mkdir(parents=True)
        (tmp_path / ".kiro/specs/candy-ledger/requirements.md").write_text(requirements, encoding="utf-8")
        (tmp_path / ".kiro/specs/candy-ledger/design.md").write_text(design, encoding="utf-8")
        (tmp_path / "candy_ledger").mkdir()
        (tmp_path / "candy_ledger/routes.py").write_text(code, encoding="utf-8")
        return tmp_path

    return make


def read_interfaces(design_file: Path) -> dict[str, tuple[Declaration, tuple[str, ...]]]:
    """Return each top-level declaration in a design's Interfaces section, with its `Implements:` IDs."""
    lines = design_file.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    index = lines.index("## Interfaces") + 1
    pending: tuple[str, ...] = ()
    declarations: dict[str, tuple[Declaration, tuple[str, ...]]] = {}
    while not lines[index].startswith("## "):
        line = lines[index]
        if line.startswith("Implements:"):
            pending = tuple(part.strip() for part in line.removeprefix("Implements:").split(","))
        elif line == "```python":
            end = lines.index("```", index + 1)
            for node in ast.parse("\n".join(lines[index + 1 : end])).body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    assert node.name not in declarations, f"{node.name} is declared twice in design.md"
                    declarations[node.name] = (node, pending)
            index = end
        index += 1
    return declarations


@pytest.fixture(scope="session")
def design_interfaces() -> dict[str, tuple[Declaration, tuple[str, ...]]]:
    """Each top-level declaration in the drift-detector-core design's Interfaces section."""
    return read_interfaces(DESIGN_FILE)


@pytest.fixture(scope="session")
def mcp_server_design_interfaces() -> dict[str, tuple[Declaration, tuple[str, ...]]]:
    """Each top-level declaration in the mcp-server design's Interfaces section."""
    return read_interfaces(REPOSITORY_ROOT / ".kiro" / "specs" / "mcp-server" / "design.md")
