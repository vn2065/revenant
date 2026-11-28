import ast
from pathlib import Path

import pytest

from revenant.models import ErrorKind, ScanError
from revenant.runtime import REQUIREMENTS_ATTRIBUTE
from revenant.spec_parser.spec_loader import load_specs

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
LOADER_FILE = REPOSITORY_ROOT / "src" / "revenant" / "spec_parser" / "spec_loader.py"

REQUIREMENTS = "\n".join(
    [
        "# Requirements Document",
        "",
        "### Requirement 1: Add candy",
        "",
        "#### Acceptance Criteria",
        "",
        "1. WHEN candy is added, THE ledger SHALL store it.",
        "2. WHEN candy is removed, THE ledger SHALL delete it.",
        "",
        "### Requirement 2: List candy",
        "",
    ]
)
DESIGN = "\n".join(["# Design Document", "", "## Interfaces", "", "Implements: REQ-1.1", "", "```python", "def add_candy(name: str) -> None: ...", "```", ""])


def write(root: Path, relative_path: str, content: str | bytes) -> None:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)


def test_every_spec_is_loaded_in_sorted_order_with_requirements_and_interfaces(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs/candy-ledger/requirements.md", REQUIREMENTS)
    write(tmp_path, ".kiro/specs/candy-ledger/design.md", DESIGN)
    write(tmp_path, ".kiro/specs/archive/requirements.md", REQUIREMENTS)

    specs, errors = load_specs(tmp_path)

    assert errors == []
    assert [spec.name for spec in specs] == ["archive", "candy-ledger"]
    archive, candy_ledger = specs
    assert [requirement.number for requirement in candy_ledger.requirements] == [1, 2]
    assert [(declaration.qualified_name, declaration.requirement_ids, declaration.spec) for declaration in candy_ledger.interfaces] == [
        ("add_candy", ("REQ-1.1",), "candy-ledger")
    ]
    assert candy_ledger.interfaces[0].location.file == ".kiro/specs/candy-ledger/design.md"
    assert candy_ledger.requirements[0].location.file == ".kiro/specs/candy-ledger/requirements.md"
    assert archive.interfaces == ()


def test_a_spec_without_design_md_has_no_interfaces(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs/candy-ledger/requirements.md", REQUIREMENTS)

    specs, errors = load_specs(tmp_path)

    assert errors == []
    assert specs[0].interfaces == ()
    assert len(specs[0].requirements) == 2


def test_a_design_without_an_interfaces_section_gives_no_interfaces(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs/candy-ledger/requirements.md", REQUIREMENTS)
    write(tmp_path, ".kiro/specs/candy-ledger/design.md", "# Design Document\n\n## Overview\n\nProse only.\n")

    specs, errors = load_specs(tmp_path)

    assert errors == []
    assert specs[0].interfaces == ()


def test_implements_ids_are_checked_against_the_same_specs_requirements(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs/a-spec/requirements.md", REQUIREMENTS)
    write(tmp_path, ".kiro/specs/b-spec/requirements.md", "### Requirement 1\n")
    write(tmp_path, ".kiro/specs/b-spec/design.md", DESIGN)

    _, errors = load_specs(tmp_path)

    assert [(error.kind, error.location.file, error.location.line) for error in errors] == [(ErrorKind.DESIGN_SYNTAX, ".kiro/specs/b-spec/design.md", 5)]  # type: ignore[union-attr]
    assert "REQ-1.1" in errors[0].message


def test_discovery_errors_are_returned_alone(tmp_path: Path) -> None:
    specs, errors = load_specs(tmp_path)

    assert specs == []
    assert [error.kind for error in errors] == [ErrorKind.DISCOVERY]


def test_errors_from_every_spec_are_collected_spec_by_spec_in_line_order(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs/a-spec/requirements.md", "### Requirement 1\n### Requirement 1\n")
    write(tmp_path, ".kiro/specs/a-spec/design.md", "## Interfaces\n\n```python\ndef f(): ...\n```\n")
    write(tmp_path, ".kiro/specs/b-spec/requirements.md", "### Requirement One\n")

    specs, errors = load_specs(tmp_path)

    assert [spec.name for spec in specs] == ["a-spec", "b-spec"]
    assert [(error.location.file, error.location.line) for error in errors] == [  # type: ignore[union-attr]
        (".kiro/specs/a-spec/requirements.md", 2),
        (".kiro/specs/a-spec/design.md", 3),
        (".kiro/specs/b-spec/requirements.md", 1),
    ]


def test_an_unreadable_requirements_file_skips_the_design(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs/candy-ledger/requirements.md", b"### Requirement 1\n\xff\n")
    write(tmp_path, ".kiro/specs/candy-ledger/design.md", DESIGN)

    specs, errors = load_specs(tmp_path)

    assert [error.kind for error in errors] == [ErrorKind.ENCODING]
    assert specs[0].name == "candy-ledger"
    assert specs[0].requirements == () and specs[0].interfaces == ()


@pytest.mark.parametrize("problem", ["folder", "not-utf-8"])
def test_an_unreadable_design_file_is_an_error(tmp_path: Path, problem: str) -> None:
    write(tmp_path, ".kiro/specs/candy-ledger/requirements.md", REQUIREMENTS)
    if problem == "folder":
        (tmp_path / ".kiro/specs/candy-ledger/design.md").mkdir()
    else:
        write(tmp_path, ".kiro/specs/candy-ledger/design.md", b"## Interfaces\n\xff\n")

    specs, errors = load_specs(tmp_path)

    assert [error.kind for error in errors] == [ErrorKind.DISCOVERY if problem == "folder" else ErrorKind.ENCODING]
    assert specs[0].interfaces == ()
    assert len(specs[0].requirements) == 2


def test_crlf_specs_load_the_same_as_lf_specs(tmp_path: Path) -> None:
    lf, crlf = tmp_path / "lf", tmp_path / "crlf"
    for root, newline in ((lf, "\n"), (crlf, "\r\n")):
        write(root, ".kiro/specs/candy-ledger/requirements.md", REQUIREMENTS.replace("\n", newline))
        write(root, ".kiro/specs/candy-ledger/design.md", DESIGN.replace("\n", newline))

    assert load_specs(lf) == load_specs(crlf)


def test_this_repositorys_specs_load_without_errors(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    specs, errors = load_specs(REPOSITORY_ROOT)

    assert errors == []
    assert [(spec.name, len(spec.requirements), len(spec.interfaces)) for spec in specs] == [
        ("contracts", 8, 4),
        ("drift-detector-core", 22, len(design_interfaces)),
        ("drift-detector-hardening", 4, 0),
        ("mcp-server", 7, 6),
        ("spec-graveyard", 21, 8),
    ]


def test_load_specs_matches_its_design_declaration_and_carries_its_design_ids(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces["load_specs"]
    implemented = next(node for node in ast.parse(LOADER_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "load_specs")

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(load_specs)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


def test_errors_never_contain_absolute_paths(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs/candy-ledger/requirements.md", b"\xff")
    (tmp_path / ".kiro/specs/other").mkdir(parents=True)
    write(tmp_path, ".kiro/specs/other/requirements.md", REQUIREMENTS)
    (tmp_path / ".kiro/specs/other/design.md").mkdir()

    _, errors = load_specs(tmp_path)

    assert len(errors) == 2
    for error in errors:
        assert isinstance(error, ScanError)
        assert str(tmp_path) not in error.message and tmp_path.as_posix() not in error.message
