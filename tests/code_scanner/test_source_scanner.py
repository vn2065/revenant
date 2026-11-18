import ast
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.code_scanner.declarations import extract_class, extract_signature
from revenant.code_scanner.source_scanner import scan_source, unattached_comment_warnings
from revenant.models import ClassShape, ErrorKind, FunctionSignature, Location, Parameter, ParameterKind, ScanWarning, SourceFile, WarningKind
from revenant.project import discover_python_files, read_source_file
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

FILE = "candy_ledger/routes.py"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SCANNER_FILE = REPOSITORY_ROOT / "src" / "revenant" / "code_scanner" / "source_scanner.py"
HEADER = "from revenant.runtime import implements"


def source(*lines: str, path: str = FILE):  # type: ignore[no-untyped-def]
    return scan_source(SourceFile(path=path, text="\n".join(lines) + "\n"))


def refs(element) -> list[tuple[str | None, str, int]]:  # type: ignore[no-untyped-def]
    return [(reference.spec, reference.requirement_id, reference.location.line) for reference in element.references]


def names(elements) -> list[str]:  # type: ignore[no-untyped-def]
    return [element.qualified_name for element in elements]


# Functions and classes (4.4)


def test_a_tagged_function_becomes_one_element_located_at_its_def_line() -> None:
    elements, errors = source(HEADER, '@implements("candy-ledger/REQ-2.1")', "def add_candy(name: str, count: int = 1) -> int: ...")

    assert errors == []
    assert names(elements) == ["add_candy"]
    element = elements[0]
    assert element.location.line == 3
    assert element.location.file == FILE
    assert refs(element) == [("candy-ledger", "REQ-2.1", 2)]
    assert element.shape == FunctionSignature(
        name="add_candy",
        parameters=(
            Parameter(name="name", kind=ParameterKind.POSITIONAL_OR_KEYWORD, annotation="str"),
            Parameter(name="count", kind=ParameterKind.POSITIONAL_OR_KEYWORD, annotation="int", default="1"),
        ),
        return_annotation="int",
    )


def test_an_async_function_keeps_its_async_shape() -> None:
    elements, _ = source(HEADER, '@implements("REQ-1")', "async def fetch(limit: int) -> None: ...")

    assert isinstance(elements[0].shape, FunctionSignature)
    assert elements[0].shape.is_async is True


def test_a_tagged_class_has_a_class_element_with_all_its_methods() -> None:
    elements, errors = source(HEADER, '@implements("REQ-1.2", "REQ-3")', "class Ledger:", "    def add(self, item: str) -> None: ...", "    async def total(self) -> int: ...")

    assert errors == []
    assert names(elements) == ["Ledger", "Ledger.add", "Ledger.total"]
    class_element = elements[0]
    assert isinstance(class_element.shape, ClassShape)
    assert [method.name for method in class_element.shape.methods] == ["add", "total"]
    assert class_element.location.line == 3
    assert refs(class_element) == [(None, "REQ-1.2", 2), (None, "REQ-3", 2)]
    assert class_element.shape == extract_class(ast.parse("class Ledger:\n    def add(self, item: str) -> None: ...\n    async def total(self) -> int: ...\n").body[0])  # type: ignore[arg-type]


def test_methods_of_a_tagged_class_get_elements_and_carry_only_their_own_tags() -> None:
    elements, errors = source(
        HEADER,
        '@implements("REQ-1")',  # 2
        "class Ledger:",  # 3
        '    @implements("REQ-2")',  # 4
        "    def tagged(self): ...",  # 5
        "    def untagged(self): ...",  # 6
    )

    assert errors == []
    assert names(elements) == ["Ledger", "Ledger.tagged", "Ledger.untagged"]
    by_name = {element.qualified_name: element for element in elements}
    assert refs(by_name["Ledger"]) == [(None, "REQ-1", 2)]
    assert refs(by_name["Ledger.tagged"]) == [(None, "REQ-2", 4)]
    assert by_name["Ledger.tagged"].location.line == 5
    assert refs(by_name["Ledger.untagged"]) == []
    assert by_name["Ledger.untagged"].location.line == 6


def test_a_tagged_method_of_an_untagged_class_is_an_element_but_the_class_is_not() -> None:
    elements, errors = source(HEADER, "class Plain:", '    @implements("REQ-4")', "    async def fetch(self) -> bytes: ...", "    def other(self): ...")

    assert errors == []
    assert names(elements) == ["Plain.fetch"]
    assert refs(elements[0]) == [(None, "REQ-4", 3)]
    assert elements[0].location.line == 4
    assert isinstance(elements[0].shape, FunctionSignature) and elements[0].shape.is_async


def test_stacked_decorators_on_a_definition_are_all_read() -> None:
    elements, _ = source(HEADER, "@staticmethod", '@implements("REQ-1")', "def f(): ...")

    assert refs(elements[0]) == [(None, "REQ-1", 3)]
    assert elements[0].location.line == 4


def test_elements_appear_in_source_order() -> None:
    elements, _ = source(HEADER, '@implements("REQ-3")', "def third(): ...", '@implements("REQ-1")', "class First: ...", '@implements("REQ-2")', "def second(): ...")

    assert names(elements) == ["third", "First", "second"]


# What is not an element


def test_untagged_code_produces_no_elements() -> None:
    elements, errors = source(
        HEADER,
        "LIMIT = 10",
        "def plain(x: int) -> int:",
        "    return x",
        "class Plain:",
        "    def method(self) -> None: ...",
        "print('module-level code is never run')",
    )

    assert (elements, errors) == ([], [])


@pytest.mark.parametrize(
    "lines",
    [
        ["def outer():", '    @implements("REQ-9")', "    def inner(): ..."],
        ["class Outer:", '    @implements("REQ-9")', "    class Nested:", "        def method(self): ..."],
        ["if True:", '    @implements("REQ-9")', "    def conditional(): ..."],
        ["try:", '    @implements("REQ-9")', "    def guarded(): ...", "except ImportError:", "    pass"],
        ["with open(__file__) as handle:", '    @implements("REQ-9")', "    def in_with(): ..."],
    ],
    ids=["function-nested-in-function", "class-nested-in-class", "if-block", "try-block", "with-block"],
)
def test_definitions_outside_the_module_body_are_not_elements_but_their_valid_tags_raise_no_error(lines: list[str]) -> None:
    elements, errors = source(HEADER, *lines)

    assert (elements, errors) == ([], [])


# Errors (3.12)


def test_a_tag_error_is_reported_at_its_line_and_the_element_is_still_produced() -> None:
    elements, errors = source(HEADER, "@implements(name_from_variable)", "def broken_tag(): ...")

    assert names(elements) == ["broken_tag"]
    assert refs(elements[0]) == []
    assert [(error.kind, error.location.line) for error in errors] == [(ErrorKind.TAG, 2)]  # type: ignore[union-attr]
    assert error_message_starts(errors[0], "@implements arguments must be string literals")


def error_message_starts(error, text: str) -> bool:  # type: ignore[no-untyped-def]
    return error.message.startswith(text)


def test_tag_errors_are_reported_for_definitions_outside_the_scope() -> None:
    elements, errors = source(HEADER, "def outer():", "    @implements(BAD)", "    def inner(): ...", "if True:", '    @implements("REQ-x")', "    def conditional(): ...")

    assert elements == []
    assert [(error.kind, error.location.line) for error in errors] == [(ErrorKind.TAG, 3), (ErrorKind.TAG, 6)]  # type: ignore[union-attr]


def test_errors_are_sorted_by_line_even_when_the_reading_order_differs() -> None:
    # ast.walk visits the top-level function before the method of the class above it, so the
    # method's error (line 3) is found after the function's error (line 5) and must be sorted.
    _, errors = source(HEADER, "class Holder:", "    @implements(bad_method)", "    def method(self): ...", "@implements(bad_function)", "def top(): ...")

    assert [error.location.line for error in errors] == [3, 5]  # type: ignore[union-attr]


def test_a_python_syntax_error_gives_no_elements_and_one_error_at_its_line() -> None:
    elements, errors = source("# REQ-1 is mentioned in a comment", "def ok(): ...", "def broken(:", "    pass")

    assert elements == []
    assert [(error.kind, error.location.line) for error in errors] == [(ErrorKind.PYTHON_SYNTAX, 3)]  # type: ignore[union-attr]
    assert errors[0].message.startswith("This file is not valid Python:")


def test_a_null_character_is_a_python_syntax_error_at_its_line() -> None:
    elements, errors = scan_source(SourceFile(path=FILE, text="x = 1\ny = 'REQ-1\x00'\n"))

    assert elements == []
    assert [(error.kind, error.location.line) for error in errors] == [(ErrorKind.PYTHON_SYNTAX, 2)]  # type: ignore[union-attr]


def test_a_broken_file_without_the_marker_never_reaches_the_scanner(tmp_path: Path) -> None:
    (tmp_path / "template.py").write_text("print 'python 2 template'\n", encoding="utf-8")
    (tmp_path / "broken.py").write_text("# REQ-1\ndef broken(:\n", encoding="utf-8")
    (tmp_path / "tagged.py").write_text(f"{HEADER}\n@implements('REQ-1')\ndef ok(): ...\n", encoding="utf-8")

    all_errors = []
    all_elements = []
    for relative_path in discover_python_files(tmp_path):
        source_file = read_source_file(tmp_path, relative_path)
        if source_file is None:
            continue
        elements, errors = scan_source(source_file)  # type: ignore[arg-type]
        all_elements.extend(elements)
        all_errors.extend(errors)

    assert [element.file for element in all_elements] == ["tagged.py"]
    assert [(error.location.file, error.kind) for error in all_errors] == [("broken.py", ErrorKind.PYTHON_SYNTAX)]  # type: ignore[union-attr]


# Safety and determinism (4.3)


def test_scanning_never_runs_the_code(tmp_path: Path) -> None:
    marker = tmp_path / "ran.txt"
    elements, errors = source(
        HEADER,
        "from pathlib import Path",
        f"Path({str(marker)!r}).write_text('ran', encoding='utf-8')",
        "raise SystemExit(3)",
        '@implements("REQ-1")',
        "def tagged(): ...",
    )

    assert names(elements) == ["tagged"]
    assert errors == []
    assert not marker.exists()


def test_invalid_escape_sequences_in_scanned_code_raise_no_warning() -> None:
    # pytest turns warnings into errors, so a warning from the scanned text would fail this test.
    elements, errors = source(HEADER, '@implements("REQ-1")', 'def f(pattern: str = "\\d+"): ...')

    assert errors == []
    assert names(elements) == ["f"]


def test_scanning_the_same_source_twice_gives_equal_results() -> None:
    text = [HEADER, '@implements("REQ-2", "REQ-1")', "class Ledger:", '    @implements("REQ-3")', "    def add(self): ..."]

    assert source(*text) == source(*text)


# Generated modules (4.4)

ID_CHOICES = ["REQ-1", "REQ-1.2", "candy-ledger/REQ-2.1", "REQ-3", "REQ-1"]
TAG_LISTS = st.none() | st.lists(st.sampled_from(ID_CHOICES), min_size=1, max_size=3)
ITEMS = st.one_of(
    st.tuples(st.just("function"), TAG_LISTS, st.just(())),
    st.tuples(st.just("class"), TAG_LISTS, st.lists(TAG_LISTS, max_size=3)),
)
NOISE = [
    "def outer():",
    '    @implements("REQ-9")',
    "    def inner(): ...",
    "if True:",
    '    @implements("REQ-9")',
    "    def conditional(): ...",
]


def decorator_lines(tags: list[str] | None) -> list[str]:
    return [] if tags is None else [f"@implements({', '.join(repr(tag) for tag in tags)})"]


def expected_references(tags: list[str]) -> tuple[tuple[str | None, str], ...]:
    pairs = [(None if spec == "" else spec, requirement) for spec, _, requirement in (tag.rpartition("/") for tag in tags)]
    return tuple(dict.fromkeys(pairs))


def render(items) -> tuple[str, list[tuple[str, int, tuple[tuple[str | None, str], ...]]]]:  # type: ignore[no-untyped-def]
    lines = [HEADER]
    expected: list[tuple[str, int, tuple[tuple[str | None, str], ...]]] = []
    for index, (kind, tags, methods) in enumerate(items):
        name = f"item{index}"
        lines += decorator_lines(tags)
        if kind == "function":
            def_line = len(lines) + 1
            lines.append(f"def {name}(x: int) -> None: ...")
            if tags is not None:
                expected.append((name, def_line, expected_references(tags)))
            continue
        class_line = len(lines) + 1
        lines.append(f"class {name}:")
        if tags is not None:
            expected.append((name, class_line, expected_references(tags)))
        for method_index, method_tags in enumerate(methods):
            method_name = f"m{method_index}"
            lines += ["    " + line for line in decorator_lines(method_tags)]
            method_line = len(lines) + 1
            lines.append(f"    def {method_name}(self) -> None: ...")
            if tags is not None or method_tags is not None:
                expected.append((f"{name}.{method_name}", method_line, expected_references(method_tags) if method_tags is not None else ()))
        if not methods:
            lines.append("    pass")
    lines += NOISE
    return "\n".join(lines) + "\n", expected


@settings(deadline=None)
@given(st.lists(ITEMS, max_size=5))
def test_generated_modules_yield_exactly_the_tagged_declarations_in_source_order(items) -> None:  # type: ignore[no-untyped-def]
    text, expected = render(items)

    elements, errors = scan_source(SourceFile(path=FILE, text=text))

    assert errors == []
    assert [
        (element.qualified_name, element.location.line, tuple((reference.spec, reference.requirement_id) for reference in element.references))
        for element in elements
    ] == expected


# This repository


def test_the_models_module_yields_one_element_per_declared_class(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    source_file = read_source_file(REPOSITORY_ROOT, "src/revenant/models.py")
    assert isinstance(source_file, SourceFile)

    elements, errors = scan_source(source_file)

    declared_classes = {name: ids for name, (node, ids) in design_interfaces.items() if isinstance(node, ast.ClassDef)}
    # models.py also holds the contracts spec's models; this test covers the drift-detector-core ones.
    elements = [element for element in elements if any(reference.spec == "drift-detector-core" for reference in element.references)]
    assert errors == []
    assert sorted(names(elements)) == sorted(declared_classes)
    for element in elements:
        expected = tuple(("drift-detector-core", requirement_id) for requirement_id in declared_classes[element.qualified_name])
        assert tuple((reference.spec, reference.requirement_id) for reference in element.references) == expected


def test_every_tagged_definition_in_the_source_tree_agrees_with_the_design(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    source_root = REPOSITORY_ROOT / "src"
    checked = 0
    for relative_path in discover_python_files(source_root):
        source_file = read_source_file(source_root, relative_path)
        if source_file is None:
            continue
        elements, errors = scan_source(source_file)  # type: ignore[arg-type]
        assert errors == [], relative_path
        for element in elements:
            if element.qualified_name in design_interfaces:
                _, design_ids = design_interfaces[element.qualified_name]
                assert tuple((reference.spec, reference.requirement_id) for reference in element.references) == tuple(
                    ("drift-detector-core", requirement_id) for requirement_id in design_ids
                ), element.qualified_name
                checked += 1
    assert checked >= 40


def test_scan_source_matches_its_design_declaration_and_carries_its_design_ids(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces["scan_source"]
    implemented = next(node for node in ast.parse(SCANNER_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "scan_source")

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(scan_source)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


def test_a_comment_tag_makes_a_function_an_element_at_its_def_line() -> None:
    elements, errors = source(HEADER, "# spec: candy-ledger/REQ-2.1", "def add_candy(name: str) -> None: ...")

    assert errors == []
    assert names(elements) == ["add_candy"]
    assert elements[0].location.line == 3
    assert refs(elements[0]) == [("candy-ledger", "REQ-2.1", 2)]


def test_a_comment_tag_on_a_method_belongs_to_that_method_only() -> None:
    elements, errors = source(HEADER, '@implements("REQ-1")', "class Ledger:", "    # spec: REQ-2", "    def add(self) -> None: ...", "    def other(self) -> None: ...")

    assert errors == []
    assert names(elements) == ["Ledger", "Ledger.add", "Ledger.other"]
    by_name = {element.qualified_name: element for element in elements}
    assert refs(by_name["Ledger"]) == [(None, "REQ-1", 2)]
    assert refs(by_name["Ledger.add"]) == [(None, "REQ-2", 4)]
    assert refs(by_name["Ledger.other"]) == []


def test_the_runtime_module_tags_implements_with_its_comment() -> None:
    runtime_file = Path(__file__).resolve().parents[2] / "src" / "revenant" / "runtime.py"
    elements, errors = scan_source(SourceFile(path="src/revenant/runtime.py", text=runtime_file.read_text(encoding="utf-8")))

    assert errors == []
    (element,) = [element for element in elements if element.qualified_name == "implements"]
    assert [(spec, requirement_id) for spec, requirement_id, _ in refs(element)] == [
        ("drift-detector-core", "REQ-3.1"),
        ("drift-detector-core", "REQ-3.2"),
        ("drift-detector-core", "REQ-3.3"),
    ]


# Unattached spec comments (3.8, Requirement 19)

SEPARATED = "a blank line or other code separates it from the definition"
NO_DEFINITION = "no definition follows it"


def warnings_for(*lines: str) -> list[ScanWarning]:
    return unattached_comment_warnings(SourceFile(path=FILE, text="\n".join(lines) + "\n"))


def describe_warnings(warnings: list[ScanWarning]) -> list[tuple[str, int, str | None]]:
    return [(warning.message, warning.location.line, warning.definition) for warning in warnings]


def test_a_comment_after_a_blank_line_warns_and_names_the_definition_after_it() -> None:
    warnings = warnings_for(HEADER, "# spec: candy-ledger/REQ-2.1", "", "def add_candy() -> None: ...")

    assert warnings == [
        ScanWarning(
            kind=WarningKind.UNATTACHED_COMMENT,
            message=f"Unattached spec comment at {FILE}:2: {SEPARATED}",
            location=Location(file=FILE, line=2),
            definition="add_candy",
        )
    ]


def test_a_comment_after_other_code_warns_with_the_same_message() -> None:
    warnings = warnings_for(HEADER, "# spec: REQ-2.1", "LIMIT = 10", "def add_candy() -> None: ...")

    assert describe_warnings(warnings) == [(f"Unattached spec comment at {FILE}:2: {SEPARATED}", 2, "add_candy")]


def test_a_comment_at_the_end_of_the_file_warns_that_no_definition_follows_it() -> None:
    warnings = warnings_for(HEADER, "def add_candy() -> None: ...", "# spec: REQ-2.1")

    assert describe_warnings(warnings) == [(f"Unattached spec comment at {FILE}:3: {NO_DEFINITION}", 3, None)]


def test_a_malformed_id_in_an_unattached_comment_still_warns() -> None:
    warnings = warnings_for(HEADER, "# spec: REQ-2.", "", "def add_candy() -> None: ...")

    assert describe_warnings(warnings) == [(f"Unattached spec comment at {FILE}:2: {SEPARATED}", 2, "add_candy")]


def test_a_comment_between_two_decorators_warns_and_names_the_decorated_definition() -> None:
    warnings = warnings_for(HEADER, "@staticmethod", "# spec: REQ-2.1", '@implements("REQ-1")', "def add_candy() -> None: ...")

    assert describe_warnings(warnings) == [(f"Unattached spec comment at {FILE}:3: {SEPARATED}", 3, "add_candy")]


def test_an_attached_comment_above_a_definition_gives_no_warning() -> None:
    assert warnings_for(HEADER, "# spec: candy-ledger/REQ-2.1", "def add_candy() -> None: ...") == []


def test_an_attached_comment_above_the_first_decorator_gives_no_warning() -> None:
    assert warnings_for(HEADER, "# spec: REQ-2.1", '@implements("REQ-1")', "def add_candy() -> None: ...") == []


@pytest.mark.parametrize(
    "comment",
    ["# spec: candy-ledger", "# spec: req-1", "# spec: REQ1", "# spec:", "# REQ-2.1 is mentioned in a note"],
    ids=["spec-name-only", "lower-case-id", "missing-dash", "empty", "not-a-spec-comment"],
)
def test_a_comment_that_names_no_req_id_gives_no_warning(comment: str) -> None:
    assert warnings_for(HEADER, comment, "", "def add_candy() -> None: ...") == []


def test_spec_text_inside_a_string_gives_no_warning() -> None:
    assert warnings_for(HEADER, 'NOTE = "# spec: REQ-2.1"', "", "def add_candy() -> None: ...") == []


def test_spec_text_inside_a_multi_line_string_gives_no_warning() -> None:
    assert warnings_for(HEADER, 'TEMPLATE = """', "# spec: REQ-2.1", '"""', "", "def add_candy() -> None: ...") == []


def test_a_comment_above_a_method_names_the_method_by_its_qualified_name() -> None:
    warnings = warnings_for(HEADER, "class Ledger:", "    # spec: REQ-2.1", "", "    def add(self) -> None: ...")

    assert describe_warnings(warnings) == [(f"Unattached spec comment at {FILE}:3: {SEPARATED}", 3, "Ledger.add")]


def test_a_comment_above_a_nested_definition_warns_without_a_qualified_name() -> None:
    warnings = warnings_for(HEADER, "def outer() -> None:", "    # spec: REQ-2.1", "", "    def inner() -> None: ...", "    return None")

    assert describe_warnings(warnings) == [(f"Unattached spec comment at {FILE}:3: {SEPARATED}", 3, None)]


def test_each_unattached_comment_gets_its_own_warning_in_line_order() -> None:
    warnings = warnings_for(
        HEADER,
        "# spec: REQ-1",
        "",
        "def first() -> None: ...",
        "# spec: REQ-2",
        "",
        "def second() -> None: ...",
        "# spec: REQ-3",
    )

    assert [(warning.location.line, warning.definition) for warning in warnings] == [(2, "first"), (5, "second"), (8, None)]


def test_a_file_that_is_not_valid_python_gives_no_warnings() -> None:
    assert warnings_for("# spec: REQ-2.1", "def broken(:", "    pass") == []
    assert warnings_for("# spec: REQ-2.1", "x = 1\x00") == []


def test_unattached_comment_warnings_matches_its_design_declaration_and_carries_its_design_ids(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces["unattached_comment_warnings"]
    implemented = next(node for node in ast.parse(SCANNER_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "unattached_comment_warnings")

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(unattached_comment_warnings)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


# Trailing comments (3.13, 3.14, 19.6, task 3.10)

TRAILING_MESSAGE = "Spec comment at the end of a code line is not a tag. Put it on the def/class line or on its own line above the definition."


def trailing_message(line: int) -> str:
    return f"{FILE}:{line}: {TRAILING_MESSAGE}"


def module_text(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def test_a_trailing_comment_on_a_body_line_warns_with_the_decided_message() -> None:
    warnings = warnings_for(HEADER, "def add_candy() -> None:", "    pass  # spec: REQ-2.1")

    assert [warning.kind for warning in warnings] == [WarningKind.TRAILING_COMMENT]
    assert describe_warnings(warnings) == [(trailing_message(3), 3, None)]


@pytest.mark.parametrize(
    ("lines", "trailing_line"),
    [
        pytest.param([HEADER, '@implements("REQ-1")  # spec: REQ-2', "def add_candy() -> None: ..."], 2, id="decorator-line"),
        pytest.param([HEADER, "def add_candy(", "    name: str,  # spec: REQ-2.1", ") -> None: ..."], 3, id="later-signature-line"),
        pytest.param([HEADER, "def add_candy(", "    name: str,", ") -> None:  # spec: REQ-2.1", "    pass"], 4, id="closing-line"),
        pytest.param([HEADER, "VALUE = 1  # spec: REQ-2.1", "def add_candy() -> None: ..."], 2, id="line-above-the-def"),
    ],
)
def test_a_trailing_comment_on_any_other_code_line_warns(lines: list[str], trailing_line: int) -> None:
    warnings = warnings_for(*lines)

    assert [(warning.kind, warning.message, warning.location.line, warning.definition) for warning in warnings] == [
        (WarningKind.TRAILING_COMMENT, trailing_message(trailing_line), trailing_line, None)
    ]


def test_a_trailing_comment_on_a_def_or_class_line_gives_no_warning_and_links_the_definition() -> None:
    text = module_text(HEADER, "def add_candy(name: str) -> None:  # spec: candy-ledger/REQ-2.1", "    pass", "class Ledger:  # spec: REQ-3", "    pass")

    assert unattached_comment_warnings(SourceFile(path=FILE, text=text)) == []
    elements, errors = scan_source(SourceFile(path=FILE, text=text))
    assert errors == []
    assert [(element.qualified_name, refs(element)) for element in elements] == [
        ("add_candy", [("candy-ledger", "REQ-2.1", 2)]),
        ("Ledger", [(None, "REQ-3", 4)]),
    ]


def test_a_trailing_tag_on_a_nested_definition_gives_no_warning_and_no_element() -> None:
    text = module_text(HEADER, "def outer() -> None:", "    def inner() -> None:  # spec: REQ-2", "        pass")

    assert unattached_comment_warnings(SourceFile(path=FILE, text=text)) == []
    assert scan_source(SourceFile(path=FILE, text=text)) == ([], [])


def test_a_malformed_id_in_a_trailing_tag_on_a_def_line_is_a_tag_error_and_no_warning() -> None:
    text = module_text(HEADER, "def add_candy() -> None:  # spec: REQ-x", "    pass")

    _, errors = scan_source(SourceFile(path=FILE, text=text))

    assert [(error.kind, error.location.line) for error in errors] == [(ErrorKind.TAG, 2)]
    assert unattached_comment_warnings(SourceFile(path=FILE, text=text)) == []


def test_a_trailing_comment_after_a_multi_line_string_warns_on_the_line_where_the_string_ends() -> None:
    warnings = warnings_for(HEADER, 'NOTE = """first', 'second"""  # spec: REQ-2.1', "def add_candy() -> None: ...")

    assert describe_warnings(warnings) == [(trailing_message(3), 3, None)]


def test_a_trailing_comment_without_a_requirement_id_or_inside_a_string_gives_no_warning() -> None:
    assert warnings_for(HEADER, "x = 1  # spec: candy-ledger", "def f() -> None: ...") == []
    assert warnings_for(HEADER, 'NOTE = "x  # spec: REQ-2.1"', "def f() -> None: ...") == []


def test_standalone_and_trailing_warnings_come_in_line_order() -> None:
    warnings = warnings_for(
        HEADER,
        "# spec: REQ-1",
        "",
        "def first() -> None:  # spec: REQ-2",
        "    pass",
        "x = 1  # spec: REQ-3",
        "def second() -> None: ...",
    )

    assert describe_warnings(warnings) == [
        (f"Unattached spec comment at {FILE}:2: {SEPARATED}", 2, "first"),
        (trailing_message(6), 6, None),
    ]
