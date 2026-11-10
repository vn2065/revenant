import ast
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from revenant.code_scanner.tags import DecoratorTags, read_implements_imports, read_implements_tags
from revenant.models import ErrorKind, Location, SpecReference
from revenant.runtime import REQUIREMENTS_ATTRIBUTE, implements

FILE = "candy_ledger/routes.py"
TAGS_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "code_scanner" / "tags.py"
HEADER = "from revenant.runtime import implements"


def source(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def tags_by_name(text: str) -> dict[str, DecoratorTags]:
    module = ast.parse(text)
    imports = read_implements_imports(module)
    return {
        node.name: read_implements_tags(node.decorator_list, imports, FILE)
        for node in ast.walk(module)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }


def tags_of(text: str, name: str = "f") -> DecoratorTags:
    return tags_by_name(text)[name]


def reference(spec: str | None, requirement_id: str, line: int) -> SpecReference:
    return SpecReference(spec=spec, requirement_id=requirement_id, location=Location(file=FILE, line=line))


def error_lines(tags: DecoratorTags) -> list[int]:
    assert all(error.kind is ErrorKind.TAG for error in tags.errors)
    return [error.location.line for error in tags.errors if error.location is not None]


# Import forms that make a decorator a tag (3.5)

IMPORT_FORMS = [
    pytest.param("from revenant.runtime import implements", "implements", id="from-import"),
    pytest.param("from revenant.runtime import implements as tag", "tag", id="from-import-alias"),
    pytest.param("from revenant.runtime import *", "implements", id="star-import"),
    pytest.param("import revenant.runtime", "revenant.runtime.implements", id="module-import"),
    pytest.param("import revenant.runtime as rt", "rt.implements", id="module-import-alias"),
    pytest.param("from revenant import runtime", "runtime.implements", id="package-import"),
    pytest.param("from revenant import runtime as rt", "rt.implements", id="package-import-alias"),
]


@pytest.mark.parametrize(("import_line", "usage"), IMPORT_FORMS)
def test_each_import_form_makes_its_decorator_a_tag(import_line: str, usage: str) -> None:
    tags = tags_of(source(import_line, f'@{usage}("REQ-1.2")', "def f(): ..."))

    assert tags.tagged is True
    assert tags.errors == ()
    assert tags.references == (reference(None, "REQ-1.2", 2),)


def test_an_import_inside_a_function_or_a_try_block_counts() -> None:
    text = source(
        "def setup():",
        "    from revenant.runtime import implements",
        '    @implements("REQ-1")',
        "    def inner(): ...",
        "try:",
        "    import revenant.runtime as rt",
        "except ImportError:",
        "    rt = None",
        '@rt.implements("REQ-2")',
        "def f(): ...",
    )

    assert tags_of(text, "inner").references == (reference(None, "REQ-1", 3),)
    assert tags_of(text, "f").references == (reference(None, "REQ-2", 9),)


def test_stacked_tags_and_other_decorators_all_count() -> None:
    text = source(HEADER, "@staticmethod", '@implements("REQ-1")', "@implements('REQ-2', 'candy-ledger/REQ-3.1')", "def f(): ...")

    tags = tags_of(text)

    assert tags.tagged is True
    assert tags.references == (reference(None, "REQ-1", 3), reference(None, "REQ-2", 4), reference("candy-ledger", "REQ-3.1", 4))


# Things that are not tags


NOT_TAGS = [
    pytest.param("from other.runtime import implements", "implements", id="other-package"),
    pytest.param("from .runtime import implements", "implements", id="relative-import"),
    pytest.param("from ..revenant.runtime import implements", "implements", id="relative-import-with-the-same-path"),
    pytest.param("from revenant.runtime import REQUIREMENT_ID_PATTERN", "implements", id="other-name"),
    pytest.param("from revenant import models", "models.implements", id="other-module"),
    pytest.param("import revenant", "revenant.runtime.implements", id="package-without-submodule"),
    pytest.param("import revenant.models as rt", "rt.implements", id="other-module-alias"),
    pytest.param("from revenant import runtime", "implements", id="module-used-as-function"),
]


@pytest.mark.parametrize(("import_line", "usage"), NOT_TAGS)
def test_other_imports_and_uses_are_not_tags(import_line: str, usage: str) -> None:
    tags = tags_of(source(import_line, f'@{usage}("REQ-1.2")', "def f(): ..."))

    assert tags.tagged is False
    assert tags.references == ()
    assert tags.errors == ()


def test_a_local_function_named_implements_is_not_a_tag() -> None:
    tags = tags_of(source("def implements(*ids):", "    return lambda function: function", '@implements("REQ-1")', "def f(): ..."))

    assert tags.tagged is False


@pytest.mark.parametrize("decorator", ["@staticmethod", "@app.get('/candies')", "@functools.cache", "@property", "@dataclass(frozen=True)"])
def test_other_decorators_are_ignored(decorator: str) -> None:
    tags = tags_of(source(HEADER, decorator, "def f(): ..."))

    assert tags.tagged is False


# Arguments: valid IDs (3.12)

VALID_IDS = [
    pytest.param("REQ-1", None, "REQ-1", id="plain"),
    pytest.param("REQ-1.2", None, "REQ-1.2", id="criterion"),
    pytest.param("REQ-1.2.3", None, "REQ-1.2.3", id="three-levels"),
    pytest.param("REQ-10.11", None, "REQ-10.11", id="two-digit"),
    pytest.param("candy-ledger/REQ-1.2", "candy-ledger", "REQ-1.2", id="qualified"),
    pytest.param("a/REQ-1", "a", "REQ-1", id="single-letter-spec"),
    pytest.param("spec2/REQ-3", "spec2", "REQ-3", id="digit-in-spec"),
    pytest.param("2026-specs/REQ-4", "2026-specs", "REQ-4", id="digits-first-spec"),
]


@pytest.mark.parametrize(("text", "spec", "requirement_id"), VALID_IDS)
def test_valid_ids_split_into_spec_and_requirement(text: str, spec: str | None, requirement_id: str) -> None:
    tags = tags_of(source(HEADER, f'@implements("{text}")', "def f(): ..."))

    assert tags.errors == ()
    assert tags.references == (reference(spec, requirement_id, 2),)


# Arguments: malformed IDs and non-literals (3.12)

MALFORMED_IDS = [
    "",
    "REQ-",
    "REQ-1.",
    "REQ-.1",
    "REQ-1..2",
    "req-1",
    "REQ1",
    "REQ-1a",
    " REQ-1",
    "REQ-1 ",
    "REQ-1\n",
    "REQ-\u0663",
    "REQ-\uff11",
    "REQ-1,REQ-2",
    "Candy/REQ-1",
    "candy_ledger/REQ-1",
    "candy-/REQ-1",
    "/REQ-1",
    "candy-ledger/",
    "candy-ledger/REQ-1/REQ-2",
]


@pytest.mark.parametrize("text", MALFORMED_IDS, ids=repr)
def test_malformed_ids_are_tag_errors_at_the_argument_line(text: str) -> None:
    tags = tags_of(source(HEADER, f"@implements({text!r})", "def f(): ..."))

    assert tags.tagged is True
    assert tags.references == ()
    assert error_lines(tags) == [2]
    assert repr(text) in tags.errors[0].message


NON_LITERALS = [
    "ids_variable",
    'f"REQ-{number}"',
    'b"REQ-1"',
    "1",
    "None",
    '"REQ-" + "1"',
    "*ids",
    '("REQ-1",)',
    "['REQ-1']",
]


@pytest.mark.parametrize("argument", NON_LITERALS)
def test_non_literal_arguments_are_tag_errors(argument: str) -> None:
    tags = tags_of(source(HEADER, f"@implements({argument})", "def f(): ..."))

    assert tags.tagged is True
    assert tags.references == ()
    assert error_lines(tags) == [2]
    assert "must be string literals" in tags.errors[0].message


def test_keyword_arguments_are_tag_errors_and_positional_ones_are_kept() -> None:
    tags = tags_of(source(HEADER, '@implements("REQ-1", id="REQ-2")', "def f(): ..."))

    assert tags.references == (reference(None, "REQ-1", 2),)
    assert error_lines(tags) == [2]
    assert "keyword arguments" in tags.errors[0].message


def test_double_star_arguments_are_tag_errors() -> None:
    tags = tags_of(source(HEADER, "@implements(**ids)", "def f(): ..."))

    assert error_lines(tags) == [2]
    assert "keyword arguments" in tags.errors[0].message


def test_a_call_without_ids_is_a_tag_error() -> None:
    tags = tags_of(source(HEADER, "@implements()", "def f(): ..."))

    assert tags.tagged is True
    assert error_lines(tags) == [2]
    assert "at least one requirement ID" in tags.errors[0].message


def test_a_bare_decorator_is_a_tag_error() -> None:
    tags = tags_of(source(HEADER, "@implements", "def f(): ..."))

    assert tags.tagged is True
    assert tags.references == ()
    assert error_lines(tags) == [2]
    assert "must be called" in tags.errors[0].message


def test_a_bare_module_attribute_decorator_is_a_tag_error() -> None:
    tags = tags_of(source("import revenant.runtime", "@revenant.runtime.implements", "def f(): ..."))

    assert error_lines(tags) == [2]
    assert "must be called" in tags.errors[0].message


def test_an_argument_on_a_later_line_is_reported_on_its_own_line() -> None:
    tags = tags_of(source(HEADER, "@implements(", '    "REQ-1",', '    "REQ-x",', ")", "def f(): ..."))

    assert tags.references == (reference(None, "REQ-1", 3),)
    assert error_lines(tags) == [4]


def test_implicit_string_concatenation_is_one_literal() -> None:
    tags = tags_of(source(HEADER, '@implements("candy-ledger/" "REQ-1.2")', "def f(): ..."))

    assert tags.errors == ()
    assert tags.references == (reference("candy-ledger", "REQ-1.2", 2),)


def test_valid_references_are_kept_beside_an_invalid_one() -> None:
    tags = tags_of(source(HEADER, '@implements("REQ-1", "REQ-x", "REQ-2")', "def f(): ..."))

    assert [reference_.requirement_id for reference_ in tags.references] == ["REQ-1", "REQ-2"]
    assert error_lines(tags) == [2]


# References: duplicates and order


def test_repeated_references_are_kept_once_at_their_first_occurrence_in_source_order() -> None:
    text = source(HEADER, '@implements("REQ-3", "REQ-1", "REQ-3")', '@implements("REQ-1", "candy-ledger/REQ-1")', "def f(): ...")

    tags = tags_of(text)

    assert [(reference_.spec, reference_.requirement_id, reference_.location.line) for reference_ in tags.references] == [
        (None, "REQ-3", 2),
        (None, "REQ-1", 2),
        ("candy-ledger", "REQ-1", 3),
    ]


def test_a_plain_and_a_qualified_reference_to_the_same_ID_are_different_references() -> None:
    tags = tags_of(source(HEADER, '@implements("REQ-1", "candy-ledger/REQ-1")', "def f(): ..."))

    assert len(tags.references) == 2


# Class decorators and the design


def test_classes_are_read_like_functions() -> None:
    tags = tags_by_name(source(HEADER, '@implements("REQ-2.1")', "class Ledger: ..."))["Ledger"]

    assert tags.references == (reference(None, "REQ-2.1", 2),)


def test_the_scanner_accepts_exactly_the_ids_the_runtime_accepts_for_generated_text() -> None:
    # Property test: the oracle is the runtime's own `implements`. Each generated string is
    # written as a Python literal, so the test also covers escaping.
    @given(
        st.one_of(
            st.text(max_size=20),
            st.lists(st.sampled_from(["REQ-", "REQ", "/", "-", ".", "0", "1", "12", "a", "candy", "\u0663", "\uff11", " ", "\x00", "\n", "\u00e9", "'", '"', "\\"]), max_size=8).map("".join),
        )
    )
    def check(text: str) -> None:
        try:
            implements(text)
            accepted = True
        except ValueError:
            accepted = False

        tags = tags_of(source(HEADER, f"@implements({text!r})", "def f(): ..."))

        assert tags.tagged is True
        assert (tags.errors == ()) is accepted
        assert (len(tags.references) == 1) is accepted

    check()


VALID_REFERENCE_PAIRS = st.tuples(
    st.none() | st.from_regex(r"[a-z0-9]{1,4}(-[a-z0-9]{1,4}){0,2}", fullmatch=True),
    st.from_regex(r"REQ-[0-9]{1,3}(\.[0-9]{1,3}){0,2}", fullmatch=True),
)


@given(st.lists(VALID_REFERENCE_PAIRS, min_size=1, max_size=5))
def test_generated_valid_references_are_read_in_order_with_duplicates_dropped(pairs: list[tuple[str | None, str]]) -> None:
    arguments = ", ".join(repr(requirement if spec is None else f"{spec}/{requirement}") for spec, requirement in pairs)

    tags = tags_of(source(HEADER, f"@implements({arguments})", "def f(): ..."))

    assert tags.errors == ()
    assert [(reference_.spec, reference_.requirement_id) for reference_ in tags.references] == list(dict.fromkeys(pairs))


@pytest.mark.parametrize("name", ["read_implements_imports", "read_implements_tags"])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(TAGS_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)
    function = {"read_implements_imports": read_implements_imports, "read_implements_tags": read_implements_tags}[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)
