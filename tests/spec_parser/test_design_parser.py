import ast
import textwrap
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.code_scanner.declarations import extract_class, extract_signature
from revenant.models import ClassShape, ErrorKind, FunctionSignature, InterfaceDeclaration, Location, Parameter, ParameterKind, ScanError
from revenant.project import read_spec_file
from revenant.runtime import REQUIREMENTS_ATTRIBUTE
from revenant.spec_parser.design_parser import parse_design
from revenant.spec_parser.requirements_parser import parse_requirements, requirement_ids

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PARSER_FILE = REPOSITORY_ROOT / "src" / "revenant" / "spec_parser" / "design_parser.py"
FILE = ".kiro/specs/candy-ledger/design.md"
SPEC = "candy-ledger"
KNOWN_IDS = frozenset({"REQ-1", "REQ-1.1", "REQ-1.2", "REQ-2", "REQ-2.1", "REQ-3", "REQ-10.2"})


def document(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def parse(text: str, known_ids: frozenset[str] = KNOWN_IDS) -> tuple[list[InterfaceDeclaration], list[ScanError]]:
    return parse_design(text, FILE, SPEC, known_ids)


def names(declarations: list[InterfaceDeclaration]) -> list[str]:
    return [declaration.qualified_name for declaration in declarations]


def error_lines(errors: list[ScanError]) -> list[int]:
    assert all(error.kind is ErrorKind.DESIGN_SYNTAX for error in errors)
    return [error.location.line for error in errors]  # type: ignore[union-attr]


def interfaces(*body: str) -> str:
    return document("# Design Document", "", "## Interfaces", "", *body)


# Blocks, IDs and locations (2.1 to 2.4)


def test_a_block_becomes_declarations_located_in_design_md() -> None:
    text = document(
        "# Design Document",  # 1
        "",
        "## Interfaces",
        "",
        "Adding candy.",  # 5
        "",
        "Implements: REQ-1.1",
        "",
        "```python",
        "def add_candy(name: str, count: int = 1) -> Candy: ...",  # 10
        "```",
    )

    declarations, errors = parse(text)

    assert errors == []
    assert declarations == [
        InterfaceDeclaration(
            spec=SPEC,
            requirement_ids=("REQ-1.1",),
            qualified_name="add_candy",
            shape=FunctionSignature(
                name="add_candy",
                parameters=(
                    Parameter(name="name", kind=ParameterKind.POSITIONAL_OR_KEYWORD, annotation="str"),
                    Parameter(name="count", kind=ParameterKind.POSITIONAL_OR_KEYWORD, annotation="int", default="1"),
                ),
                return_annotation="Candy",
            ),
            location=Location(file=FILE, line=10),
            block_first_line=10,
            block_last_line=10,
        )
    ]


@pytest.mark.parametrize(
    "line, expected",
    [
        ("Implements: REQ-1, REQ-2.1", ("REQ-1", "REQ-2.1")),
        ("Implements:REQ-1,REQ-2.1", ("REQ-1", "REQ-2.1")),
        ("Implements:   REQ-3 ,  REQ-1.2  ", ("REQ-3", "REQ-1.2")),
        ("Implements: REQ-2.1, REQ-1, REQ-2.1", ("REQ-2.1", "REQ-1")),
        ("Implements: REQ-10.2", ("REQ-10.2",)),
    ],
)
def test_one_implements_line_may_list_several_ids(line: str, expected: tuple[str, ...]) -> None:
    declarations, errors = parse(interfaces(line, "```python", "def f(): ...", "```"))

    assert errors == []
    assert declarations[0].requirement_ids == expected


def test_blank_lines_and_comments_may_separate_implements_from_its_block() -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1", "", "", "<!-- a note -->", "", "```python", "def f(): ...", "```"))

    assert errors == []
    assert names(declarations) == ["f"]


def test_classes_and_their_methods_are_declared_with_qualified_names() -> None:
    text = interfaces(
        "Implements: REQ-2",  # 5
        "```python",  # 6
        "from pydantic import BaseModel",  # 7
        "",
        "class CandyLedger:",  # 9
        "    owner: str",
        "",
        "    def add(self, name: str) -> int: ...",  # 12
        "",
        "    async def total(self) -> int: ...",  # 14
        "",
        "@cache",
        "def helper() -> None: ...",  # 17
        "",
        "LIMIT = 10",
        "```",  # 20
    )

    declarations, errors = parse(text)

    assert errors == []
    assert [(declaration.qualified_name, declaration.location.line) for declaration in declarations] == [
        ("CandyLedger", 9),
        ("CandyLedger.add", 12),
        ("CandyLedger.total", 14),
        ("helper", 17),
    ]
    assert isinstance(declarations[0].shape, ClassShape)
    assert [method.name for method in declarations[0].shape.methods] == ["add", "total"]
    assert isinstance(declarations[2].shape, FunctionSignature) and declarations[2].shape.is_async
    assert {(declaration.block_first_line, declaration.block_last_line) for declaration in declarations} == {(7, 19)}


def test_several_blocks_keep_their_own_ids_and_file_order() -> None:
    declarations, errors = parse(
        interfaces(
            "Implements: REQ-1",
            "```python",
            "def first(): ...",
            "```",
            "",
            "Implements: REQ-2, REQ-3",
            "```python",
            "def second(): ...",
            "def third(): ...",
            "```",
        )
    )

    assert errors == []
    assert [(declaration.qualified_name, declaration.requirement_ids) for declaration in declarations] == [
        ("first", ("REQ-1",)),
        ("second", ("REQ-2", "REQ-3")),
        ("third", ("REQ-2", "REQ-3")),
    ]


def test_shapes_match_what_declaration_extraction_builds() -> None:
    source = "class Candy:\n    def eat(self, count: Optional[int] = None) -> List[str]: ...\n\ndef add_candy(*, name: str) -> 'Candy': ...\n"
    declarations, _ = parse(interfaces("Implements: REQ-1", "```python", *source.rstrip("\n").split("\n"), "```"))
    module = ast.parse(source)

    assert declarations[0].shape == extract_class(module.body[0])  # type: ignore[arg-type]
    assert declarations[1].shape == extract_signature(module.body[0].body[0])  # type: ignore[attr-defined]
    assert declarations[2].shape == extract_signature(module.body[1])  # type: ignore[arg-type]


@pytest.mark.parametrize("fence", ["~~~python", "```python title=\"Candy\"", "````python"])
def test_other_python_fence_spellings(fence: str) -> None:
    closing = fence[0] * (4 if fence.startswith("````") else 3)
    declarations, errors = parse(interfaces("Implements: REQ-1", fence, "def f(): ...", closing))

    assert errors == []
    assert names(declarations) == ["f"]


def test_an_indented_fence_has_its_indent_removed_from_the_body() -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1", "  ```python", "  class Candy:", "      def eat(self): ...", "  ```"))

    assert errors == []
    assert names(declarations) == ["Candy", "Candy.eat"]


def test_an_empty_python_block_declares_nothing() -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1", "```python", "```"))

    assert (declarations, errors) == ([], [])


# What is ignored (2.1, 2.8)


def test_code_outside_the_interfaces_section_is_ignored() -> None:
    declarations, errors = parse(
        document(
            "# Design Document",
            "## Overview",
            "```python",
            "def overview_example(): ...",
            "```",
            "## Interfaces",
            "Implements: REQ-1",
            "```python",
            "def declared(): ...",
            "```",
            "## Data Models",
            "```python",
            "class Example: ...",
            "```",
        )
    )

    assert errors == []
    assert names(declarations) == ["declared"]


@pytest.mark.parametrize("fence", ["```mermaid", "```text", "```", "```py", "```Python", "```json"])
def test_non_python_fences_in_the_section_are_ignored(fence: str) -> None:
    declarations, errors = parse(interfaces("A diagram:", fence, "def not_declared(): ...", "### Requirement 9", "```", "", "Implements: REQ-1", "```python", "def f(): ...", "```"))

    assert errors == []
    assert names(declarations) == ["f"]


def test_a_level_three_heading_does_not_end_the_section_but_level_one_and_two_do() -> None:
    declarations, errors = parse(
        document(
            "## Interfaces",
            "### Shapes",
            "Implements: REQ-1",
            "```python",
            "def inside(): ...",
            "```",
            "## Data Models",
            "```python",
            "def after_level_two(): ...",
            "```",
            "## Interfaces",
            "Implements: REQ-2",
            "```python",
            "def second_section(): ...",
            "```",
            "# Appendix",
            "```python",
            "def after_level_one(): ...",
            "```",
        )
    )

    assert errors == []
    assert names(declarations) == ["inside", "second_section"]


@pytest.mark.parametrize("heading", ["## Interface", "## Interfaces:", "### Interfaces", "##Interfaces", "## interfaces", "## Interfaces and modules"])
def test_only_an_exact_interfaces_heading_starts_the_section(heading: str) -> None:
    declarations, errors = parse(document(heading, "```python", "def f(): ...", "```"))

    assert (declarations, errors) == ([], [])


@pytest.mark.parametrize("heading", ["## Interfaces", "## Interfaces   ", "   ## Interfaces"])
def test_the_interfaces_heading_may_have_trailing_spaces_or_a_small_indent(heading: str) -> None:
    declarations, errors = parse(document(heading, "Implements: REQ-1", "```python", "def f(): ...", "```"))

    assert errors == []
    assert names(declarations) == ["f"]


def test_headings_and_markers_inside_code_and_comments_do_not_count() -> None:
    declarations, errors = parse(
        document(
            "## Overview",
            "```markdown",
            "## Interfaces",
            "Implements: REQ-1",
            "```",
            "<!--",
            "## Interfaces",
            "Implements: REQ-1",
            "-->",
            "## Interfaces",
            "```text",
            "## Not a heading",
            "```",
            "Implements: REQ-1",
            "```python",
            "def f(): ...",
            "```",
        )
    )

    assert errors == []
    assert names(declarations) == ["f"]


def test_a_commented_out_block_is_ignored() -> None:
    declarations, errors = parse(interfaces("<!--", "Implements: REQ-1", "```python", "def hidden(): ...", "```", "-->", "Implements: REQ-2", "```python", "def shown(): ...", "```"))

    assert errors == []
    assert names(declarations) == ["shown"]


@pytest.mark.parametrize("text", ["", "# Design Document\n\n## Overview\n\nNo interfaces here.\n", "## Interfaces\n\nNothing declared yet.\n"])
def test_a_design_without_interfaces_declares_nothing(text: str) -> None:
    assert parse(text) == ([], [])


# Errors (2.6, 2.7)


@pytest.mark.parametrize(
    "after",
    [
        ["Some prose."],
        ["```mermaid", "flowchart LR", "```"],
        ["```", "def f(): ...", "```"],
        ["### Subheading"],
        ["## Next section"],
        ["Implements: REQ-2", "```python", "def f(): ...", "```"],
        [],
    ],
    ids=["prose", "mermaid", "untagged-fence", "subheading", "section-end", "second-implements", "end-of-file"],
)
def test_implements_not_followed_by_a_python_block_is_an_error_at_the_implements_line(after: list[str]) -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1", "", *after))

    assert error_lines(errors) == [5]
    assert "must be followed by a ```python block" in errors[0].message
    if after and after[0].startswith("Implements"):
        assert names(declarations) == ["f"]


@pytest.mark.parametrize("fence", ["```mermaid", "```", "~~~text"])
def test_a_non_python_block_between_implements_and_a_python_block_breaks_the_link(fence: str) -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1", fence, "flowchart LR", fence[:3], "```python", "def f(): ...", "```"))

    assert declarations == []
    assert error_lines(errors) == [5, 9]
    assert "must be followed by a ```python block" in errors[0].message
    assert "no `Implements:` line" in errors[1].message


def test_a_python_block_without_implements_is_an_error_at_its_fence_and_declares_nothing() -> None:
    declarations, errors = parse(interfaces("Some prose.", "```python", "def f(): ...", "```"))

    assert declarations == []
    assert error_lines(errors) == [6]
    assert "no `Implements:` line" in errors[0].message


def test_prose_between_implements_and_the_block_breaks_the_link() -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1", "Some prose.", "```python", "def f(): ...", "```"))

    assert declarations == []
    assert error_lines(errors) == [5, 7]


@pytest.mark.parametrize(
    "item",
    ["REQ-1.x", "REQ1", "req-1", "candy-ledger/REQ-1", "REQ-1.", "REQ-\u0663", "REQ-1 REQ-2", "REQ-2.1."],
)
def test_a_malformed_id_is_an_error_at_the_implements_line(item: str) -> None:
    declarations, errors = parse(interfaces(f"Implements: REQ-1, {item}", "```python", "def f(): ...", "```"))

    assert error_lines(errors) == [5]
    assert "malformed requirement ID" in errors[0].message and repr(item) in errors[0].message
    assert [declaration.requirement_ids for declaration in declarations] == [("REQ-1",)]


def test_an_id_that_requirements_md_does_not_define_is_an_error() -> None:
    _, errors = parse(interfaces("Implements: REQ-9.9", "```python", "def f(): ...", "```"))

    assert error_lines(errors) == [5]
    assert errors[0].message == "`Implements:` names REQ-9.9, which this spec's requirements.md does not define."


@pytest.mark.parametrize("line", ["Implements:", "Implements:   ", "Implements: ,", "Implements: , ,"])
def test_an_implements_line_without_ids_is_an_error(line: str) -> None:
    declarations, errors = parse(interfaces(line, "```python", "def f(): ...", "```"))

    assert declarations == []
    assert error_lines(errors) == [5]
    assert errors[0].message == "This `Implements:` line lists no requirement IDs."


def test_an_empty_item_among_ids_is_a_malformed_id() -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1, , REQ-2", "```python", "def f(): ...", "```"))

    assert error_lines(errors) == [5]
    assert "malformed requirement ID ''" in errors[0].message
    assert [declaration.requirement_ids for declaration in declarations] == [("REQ-1", "REQ-2")]


def test_an_implements_line_outside_the_section_is_an_error() -> None:
    declarations, errors = parse(document("## Overview", "Implements: REQ-1", "```python", "def f(): ...", "```"))

    assert declarations == []
    assert error_lines(errors) == [2]
    assert "belong in the `## Interfaces` section" in errors[0].message


def test_an_indented_or_bold_implements_label_is_not_an_implements_line() -> None:
    _, errors = parse(interfaces("  Implements: REQ-1", "```python", "def f(): ...", "```", "**Implements:** REQ-1", "```python", "def g(): ...", "```"))

    assert error_lines(errors) == [6, 10]
    assert all("no `Implements:` line" in error.message for error in errors)


@pytest.mark.parametrize(
    "body, bad_line",
    [
        (["def f(:"], 7),
        (["def ok(): ...", "", "def broken(:"], 9),
        (["class Candy:", "    def eat(self)", "        ..."], 8),
        (["  def indented(): ..."], 7),
        (["def f(): ...", "x = (1,"], 8),
    ],
)
def test_invalid_python_is_an_error_at_the_line_in_design_md(body: list[str], bad_line: int) -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1", "```python", *body, "```"))

    assert declarations == []
    assert error_lines(errors) == [bad_line]
    assert errors[0].message.startswith("Invalid Python in this interface block:")


def test_a_null_character_in_a_block_is_an_error() -> None:
    _, errors = parse(interfaces("Implements: REQ-1", "```python", "def f(): ...\x00", "```"))

    assert error_lines(errors) == [7]


def test_python_warnings_in_a_block_are_not_errors() -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1", "```python", 'def f(pattern: str = "\\d+") -> None: ...', "```"))

    assert errors == []
    assert names(declarations) == ["f"]


def test_an_unclosed_python_block_is_an_error_at_its_fence_and_declares_nothing() -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1", "```python", "def f(): ..."))

    assert declarations == []
    assert error_lines(errors) == [6]
    assert "never closed" in errors[0].message


@pytest.mark.parametrize(
    "second",
    [["Implements: REQ-1", "```python", "def add(): ...", "```"], ["Implements: REQ-2", "```python", "def add(): ...", "```"]],
    ids=["same-ids", "different-ids"],
)
def test_a_name_declared_twice_is_an_error_naming_both_lines(second: list[str]) -> None:
    declarations, errors = parse(interfaces("Implements: REQ-1", "```python", "def add(): ...", "```", *second))

    assert names(declarations) == ["add"]
    assert error_lines(errors) == [11]
    assert errors[0].message == "`add` is declared twice in this design, on lines 7 and 11."


def test_methods_with_the_same_name_in_different_classes_are_fine_but_a_repeated_method_is_not() -> None:
    declarations, errors = parse(
        interfaces("Implements: REQ-1", "```python", "class A:", "    def save(self): ...", "class B:", "    def save(self): ...", "    def save(self, x): ...", "```")
    )

    assert names(declarations) == ["A", "A.save", "B", "B.save"]
    assert error_lines(errors) == [11]
    assert errors[0].message == "`B.save` is declared twice in this design, on lines 10 and 11."


def test_errors_are_sorted_by_line() -> None:
    _, errors = parse(
        document(
            "## Overview",
            "Implements: REQ-1",  # 2
            "## Interfaces",
            "Implements: REQ-1",  # 4: not followed by a python block (reported later)
            "Prose.",
            "```python",  # 6: no Implements
            "def f(:",  # 7: invalid Python
            "```",
            "```python",  # 9: no Implements, and never closed
        )
    )

    assert error_lines(errors) == sorted(error_lines(errors))
    assert error_lines(errors) == [2, 4, 6, 7, 9, 9]


def test_stray_carriage_returns_are_ignored() -> None:
    text = interfaces("Implements: REQ-1", "```python", "class Candy:", "    def eat(self): ...", "```")

    assert parse(text.replace("\n", "\r\n")) == parse(text)


# This repository's own design


def test_this_repositorys_design_parses_with_every_declaration_and_no_errors(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    requirements_source = read_spec_file(REPOSITORY_ROOT, ".kiro/specs/drift-detector-core/requirements.md")
    design_source = read_spec_file(REPOSITORY_ROOT, ".kiro/specs/drift-detector-core/design.md")
    assert not isinstance(requirements_source, ScanError) and not isinstance(design_source, ScanError)
    requirements, _ = parse_requirements(requirements_source.text, requirements_source.path)

    declarations, errors = parse_design(design_source.text, design_source.path, "drift-detector-core", requirement_ids(requirements))

    assert errors == []
    assert set(names(declarations)) == set(design_interfaces)
    assert len(declarations) == len(design_interfaces)
    lines = design_source.text.split("\n")
    for declaration in declarations:
        source_line = lines[declaration.location.line - 1]
        assert source_line.split("(")[0].split(":")[0].split()[-1] == declaration.qualified_name
        assert lines[declaration.block_first_line - 2] == "```python"
        assert lines[declaration.block_last_line] == "```"
        assert declaration.requirement_ids == design_interfaces[declaration.qualified_name][1]


# Design conformance and tag


def test_parse_design_matches_its_design_declaration_and_carries_its_design_ids(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces["parse_design"]
    implemented = next(node for node in ast.parse(PARSER_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "parse_design")

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(parse_design)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


# Property tests: generated designs with noise, and syntax errors at random lines.

ITEM_KINDS = ["function", "async", "decorated", "class", "import"]
NOISE = [["A caption for the next block."], ["### A subheading"], ["<!-- a comment -->"], ["```mermaid", "flowchart LR", "  A --> B", "```"]]


@st.composite
def design_documents(draw: st.DrawFn) -> tuple[str, list[tuple[str, tuple[str, ...], int, int, int, FunctionSignature | ClassShape]]]:
    """A design.md with noise, and its expected (name, ids, line, first, last, shape) declarations."""
    lines = ["# Design Document", "", "## Overview", "", "Text.", ""]
    if draw(st.booleans()):
        lines += ["```python", "def example_outside(): ...", "```", ""]
    lines += ["## Interfaces", ""]
    expected = []
    counter = 0
    for _ in range(draw(st.integers(min_value=0, max_value=4))):
        for noise in draw(st.lists(st.sampled_from(NOISE), max_size=2)):
            lines += [*noise, ""]
        ids = draw(st.lists(st.sampled_from(sorted(KNOWN_IDS)), min_size=1, max_size=3))
        lines.append("Implements: " + ", ".join(ids))
        lines += [""] * draw(st.integers(min_value=0, max_value=2))
        lines.append("```python")
        first_line = len(lines) + 1
        declared: list[tuple[str, int, str]] = []
        for kind in draw(st.lists(st.sampled_from(ITEM_KINDS), max_size=3)):
            counter += 1
            name = f"declared_{counter}"
            if kind == "function":
                declared.append((name, len(lines) + 1, f"def {name}(x: int) -> str: ..."))
                lines.append(declared[-1][2])
            elif kind == "async":
                declared.append((name, len(lines) + 1, f"async def {name}() -> None: ..."))
                lines.append(declared[-1][2])
            elif kind == "decorated":
                lines.append("@cache")
                declared.append((name, len(lines) + 1, f"def {name}(a, b=1): ..."))
                lines.append(declared[-1][2])
            elif kind == "class":
                class_line = len(lines) + 1
                source = f"class {name}:\n    def method_a(self) -> int: ...\n    def method_b(self, x: str) -> None: ..."
                lines += source.split("\n")
                declared.append((name, class_line, source))
                declared.append((f"{name}.method_a", class_line + 1, "    def method_a(self) -> int: ..."))
                declared.append((f"{name}.method_b", class_line + 2, "    def method_b(self, x: str) -> None: ..."))
            else:
                lines.append("from typing import Optional")
            lines.append("")
        last_line = len(lines)
        lines += ["```", ""]
        for qualified_name, line, source in declared:
            node = ast.parse(textwrap.dedent(source)).body[0]
            shape = extract_class(node) if isinstance(node, ast.ClassDef) else extract_signature(node)  # type: ignore[arg-type]
            expected.append((qualified_name, tuple(dict.fromkeys(ids)), line, first_line, last_line, shape))
    lines += ["## Data Models", "", "```python", "class Ignored: ...", "```", ""]
    return "\n".join(lines) + "\n", expected


def summary(declarations: list[InterfaceDeclaration]) -> list[tuple[str, tuple[str, ...], int, int, int, FunctionSignature | ClassShape]]:
    return [
        (declaration.qualified_name, declaration.requirement_ids, declaration.location.line, declaration.block_first_line, declaration.block_last_line, declaration.shape)
        for declaration in declarations
    ]


@settings(deadline=None)
@given(design_documents())
def test_generated_designs_parse_to_exactly_their_declarations(generated: tuple[str, list]) -> None:  # type: ignore[type-arg]
    text, expected = generated

    declarations, errors = parse(text)

    assert errors == []
    assert summary(declarations) == expected
    assert all(declaration.spec == SPEC and declaration.location.file == FILE for declaration in declarations)
    assert parse(text.replace("\n", "\r\n")) == (declarations, errors)


LINE_PIECES = [
    "## Interfaces",
    "## Overview",
    "### Sub",
    "# Title",
    "Implements: REQ-1",
    "Implements: REQ-1, REQ-2",
    "Implements: REQ-9",
    "Implements: REQ-x",
    "Implements:",
    "```python",
    "```mermaid",
    "```",
    "~~~python",
    "~~~",
    "def f(): ...",
    "def g(x: int) -> str: ...",
    "class C:",
    "    def m(self): ...",
    "def broken(:",
    "<!--",
    "-->",
    "prose",
    "",
]


@settings(deadline=None)
@given(st.lists(st.sampled_from(LINE_PIECES), max_size=30))
def test_any_line_soup_parses_without_crashing_and_keeps_its_invariants(lines: list[str]) -> None:
    text = "\n".join(lines)

    declarations, errors = parse(text)

    assert parse(text) == (declarations, errors)
    assert error_lines(errors) == sorted(error_lines(errors))
    assert all(1 <= line <= len(lines) for line in error_lines(errors))
    assert len({declaration.qualified_name for declaration in declarations}) == len(declarations)
    for declaration in declarations:
        source_line = lines[declaration.location.line - 1]
        assert source_line.lstrip().startswith(("def ", "class ", "async def ")), source_line
        assert declaration.block_first_line <= declaration.location.line <= declaration.block_last_line
        assert set(declaration.requirement_ids) <= KNOWN_IDS and declaration.requirement_ids


@settings(deadline=None)
@given(generated=design_documents(), data=st.data())
def test_a_syntax_error_is_reported_at_its_exact_design_md_line(generated: tuple[str, list], data: st.DataObject) -> None:  # type: ignore[type-arg]
    text, expected = generated
    lines = text.split("\n")
    block_lines = [index for index, line in enumerate(lines) if line.startswith("```python")]
    interface_blocks = block_lines[1:] if lines[6] == "```python" else block_lines
    interface_blocks = [index for index in interface_blocks if index < lines.index("## Data Models")]
    if not interface_blocks:
        return
    fence_index = data.draw(st.sampled_from(interface_blocks))
    lines.insert(fence_index + 1, "def broken(:")

    _, errors = parse("\n".join(lines))

    assert error_lines(errors) == [fence_index + 2]
