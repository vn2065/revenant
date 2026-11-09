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


@pytest.fixture(scope="session")
def design_interfaces() -> dict[str, tuple[Declaration, tuple[str, ...]]]:
    """Each top-level declaration in the design's Interfaces section, with its `Implements:` IDs."""
    lines = DESIGN_FILE.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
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
