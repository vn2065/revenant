import ast
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.code_scanner.tags import (
    DefinitionTags,
    attached_comment_tag,
    definition_tags,
    read_comment_tags,
    read_implements_imports,
    read_implements_tags,
)
from revenant.models import ErrorKind, Location, SpecReference
from revenant.runtime import REQUIREMENTS_ATTRIBUTE, implements

FILE = "candy_ledger/routes.py"
TAGS_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "code_scanner" / "tags.py"
HEADER = "from revenant.runtime import implements"


def source(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def tags_by_name(text: str) -> dict[str, DefinitionTags]:
    module = ast.parse(text)
    imports = read_implements_imports(module)
    return {
        node.name: read_implements_tags(node.decorator_list, imports, FILE)
        for node in ast.walk(module)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }


def tags_of(text: str, name: str = "f") -> DefinitionTags:
    return tags_by_name(text)[name]


def reference(spec: str | None, requirement_id: str, line: int) -> SpecReference:
    return SpecReference(spec=spec, requirement_id=requirement_id, location=Location(file=FILE, line=line))


def error_lines(tags: DefinitionTags) -> list[int]:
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


@pytest.mark.parametrize("name", ["read_implements_imports", "read_implements_tags", "read_comment_tags", "attached_comment_tag", "definition_tags"])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(TAGS_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)
    function = {
        "read_implements_imports": read_implements_imports,
        "read_implements_tags": read_implements_tags,
        "read_comment_tags": read_comment_tags,
        "attached_comment_tag": attached_comment_tag,
        "definition_tags": definition_tags,
    }[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


# Comment tags (3.6, 3.7, 3.8, 3.12)


def merged_tags_by_name(text: str) -> dict[str, DefinitionTags]:
    module = ast.parse(text)
    imports = read_implements_imports(module)
    comments = read_comment_tags(text, FILE)
    return {
        node.name: definition_tags(node, imports, comments, FILE)
        for node in ast.walk(module)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }


def merged_tags_of(text: str, name: str = "f") -> DefinitionTags:
    return merged_tags_by_name(text)[name]


def test_a_comment_directly_above_the_def_links_its_ids_at_the_comment_line() -> None:
    tags = merged_tags_of(source(HEADER, "# spec: candy-ledger/REQ-2.1", "def f(): ..."))

    assert tags.tagged
    assert tags.references == (reference("candy-ledger", "REQ-2.1", 2),)
    assert tags.errors == ()


def test_a_comment_directly_above_the_first_decorator_links_the_definition() -> None:
    tags = merged_tags_of(source(HEADER, "# spec: REQ-1", "@staticmethod", '@implements("REQ-2")', "def f(): ..."))

    assert tags.references == (reference(None, "REQ-1", 2), reference(None, "REQ-2", 4))


def test_a_comment_between_the_decorators_and_the_def_links_the_definition() -> None:
    tags = merged_tags_of(source(HEADER, "@staticmethod", '@implements("REQ-2")', "# spec: REQ-1", "def f(): ..."))

    assert tags.references == (reference(None, "REQ-2", 3), reference(None, "REQ-1", 4))


def test_a_comment_between_two_decorators_does_not_link_and_the_decorator_tag_still_counts() -> None:
    tags = merged_tags_of(source(HEADER, '@implements("REQ-2")', "# spec: REQ-1", "@staticmethod", "def f(): ..."))

    assert tags.tagged
    assert tags.references == (reference(None, "REQ-2", 2),)


def test_a_multi_line_decorator_is_skipped_as_one_block() -> None:
    tags = merged_tags_of(source(HEADER, "# spec: REQ-3", "@implements(", '    "REQ-1",', ")", "def f(): ..."))

    assert tags.references == (reference(None, "REQ-3", 2), reference(None, "REQ-1", 4))


def test_a_comment_above_an_async_function_or_a_class_links_it() -> None:
    assert merged_tags_of(source(HEADER, "# spec: REQ-1", "async def f(): ...")).references == (reference(None, "REQ-1", 2),)
    assert merged_tags_by_name(source(HEADER, "# spec: REQ-2.1", "class Ledger: ..."))["Ledger"].references == (reference(None, "REQ-2.1", 2),)


@pytest.mark.parametrize(
    "between",
    [["", "# spec-free note"], ["", ""], ["VALUE = 1"], ["# another comment"]],
    ids=["blank-and-comment", "two-blank-lines", "code", "comment"],
)
def test_a_blank_line_code_or_another_comment_breaks_the_link(between: list[str]) -> None:
    tags = merged_tags_of(source(HEADER, "# spec: REQ-1", *between, "def f(): ..."))

    assert not tags.tagged
    assert tags.references == ()


def test_a_blank_line_between_a_comment_and_a_decorator_breaks_the_link() -> None:
    tags = merged_tags_of(source(HEADER, "# spec: REQ-1", "", "@staticmethod", "def f(): ..."))

    assert tags.references == ()


def test_a_spec_comment_after_code_on_a_line_that_is_not_a_def_line_is_read_as_trailing_and_is_not_a_tag() -> None:
    text = source(HEADER, "VALUE = 1  # spec: REQ-1", "def f(): ...")

    assert not merged_tags_of(text).tagged
    comments = read_comment_tags("VALUE = 1  # spec: REQ-1\n", FILE)
    assert [(line, comment.trailing, comment.references) for line, comment in comments.items()] == [(1, True, (reference(None, "REQ-1", 1),))]


def test_spec_text_inside_a_string_is_not_a_comment() -> None:
    text = source(HEADER, 'SAMPLE = """', "# spec: REQ-1", '"""', "def f(): ...")

    assert not merged_tags_of(text).tagged
    assert read_comment_tags(text, FILE) == {}


def test_a_comment_without_a_requirement_id_is_not_a_tag_and_raises_nothing() -> None:
    tags = merged_tags_of(source(HEADER, "# spec: none for now", "def f(): ..."))

    assert not tags.tagged
    assert tags.errors == ()


def test_comma_separated_ids_on_one_comment_all_link_at_the_comment_line() -> None:
    tags = merged_tags_of(source(HEADER, "# spec: REQ-1,REQ-2.3 , candy-ledger/REQ-4", "def f(): ..."))

    assert tags.references == (reference(None, "REQ-1", 2), reference(None, "REQ-2.3", 2), reference("candy-ledger", "REQ-4", 2))
    assert tags.errors == ()


def test_a_repeated_id_across_both_forms_is_kept_once_at_its_first_occurrence() -> None:
    tags = merged_tags_of(source(HEADER, "# spec: REQ-1, REQ-1", '@implements("REQ-1")', "def f(): ..."))

    assert tags.references == (reference(None, "REQ-1", 2),)


def test_both_tag_forms_on_one_element_link_all_their_ids_in_source_order() -> None:
    tags = merged_tags_of(source(HEADER, "# spec: REQ-2, candy-ledger/REQ-3", '@implements("REQ-1")', "def f(): ..."))

    assert tags.references == (reference(None, "REQ-2", 2), reference("candy-ledger", "REQ-3", 2), reference(None, "REQ-1", 3))


@pytest.mark.parametrize("comment", ["# spec: REQ-x", "# spec: see REQ-1", "# spec: REQ-1,", "# spec: REQ-1,,REQ-2", "# spec: REQ-"])
def test_malformed_ids_in_a_comment_are_tag_errors_at_the_comment_line(comment: str) -> None:
    tags = merged_tags_of(source(HEADER, comment, "def f(): ..."))

    assert tags.tagged
    assert error_lines(tags) == [2]


def test_valid_ids_in_a_comment_are_kept_beside_an_invalid_one() -> None:
    tags = merged_tags_of(source(HEADER, "# spec: REQ-1, REQ-x, REQ-2", "def f(): ..."))

    assert tags.references == (reference(None, "REQ-1", 2), reference(None, "REQ-2", 2))
    assert error_lines(tags) == [2]


def test_read_comment_tags_keys_each_comment_by_its_line() -> None:
    comments = read_comment_tags(source(HEADER, "# spec: REQ-1", "x = 1", "# spec: REQ-2, REQ-3"), FILE)

    assert sorted(comments) == [2, 4]
    assert comments[4].references == (reference(None, "REQ-2", 4), reference(None, "REQ-3", 4))


def test_an_unattached_comment_with_a_malformed_id_gives_no_error() -> None:
    tags = merged_tags_by_name(source(HEADER, "# spec: REQ-x", "", "def f(): ..."))

    assert tags["f"].errors == ()


@given(st.lists(VALID_REFERENCE_PAIRS, min_size=1, max_size=6), st.sampled_from([",", ", ", " ,  ", ",\t"]))
def test_generated_comment_ids_are_read_in_order_with_duplicates_dropped(pairs: list[tuple[str | None, str]], separator: str) -> None:
    texts = [requirement if spec is None else f"{spec}/{requirement}" for spec, requirement in pairs]
    expected: list[tuple[str | None, str]] = []
    for pair in pairs:
        if pair not in expected:
            expected.append(pair)

    tags = merged_tags_of(source(HEADER, "# spec: " + separator.join(texts), "def f(): ..."))

    assert [(reference.spec, reference.requirement_id) for reference in tags.references] == expected
    assert tags.errors == ()


# Trailing comments (3.13, 3.14, task 3.10)


def test_a_trailing_comment_on_the_def_line_links_the_definition() -> None:
    tags = merged_tags_of(source(HEADER, "def f(): ...  # spec: candy-ledger/REQ-2.1"))

    assert tags.tagged
    assert tags.references == (reference("candy-ledger", "REQ-2.1", 2),)


def test_a_trailing_comment_on_the_first_line_of_a_multi_line_signature_links_the_definition() -> None:
    tags = merged_tags_of(source(HEADER, "def f(  # spec: REQ-2.1", "    name: str,", ") -> None: ..."))

    assert tags.references == (reference(None, "REQ-2.1", 2),)


def test_trailing_comments_on_async_def_and_class_lines_link_their_definitions() -> None:
    assert merged_tags_of(source(HEADER, "async def f(): ...  # spec: REQ-1")).references == (reference(None, "REQ-1", 2),)
    assert merged_tags_by_name(source(HEADER, "class Ledger:  # spec: REQ-2.1", "    pass"))["Ledger"].references == (reference(None, "REQ-2.1", 2),)


def test_a_trailing_comment_joins_the_decorator_tags_in_source_order() -> None:
    tags = merged_tags_of(source(HEADER, '@implements("REQ-1")', "def f(): ...  # spec: REQ-2"))

    assert tags.references == (reference(None, "REQ-1", 2), reference(None, "REQ-2", 3))


def test_a_trailing_comment_and_a_comment_above_both_count_and_repeats_are_kept_once() -> None:
    tags = merged_tags_of(source(HEADER, "# spec: REQ-1", '@implements("REQ-1")', "def f(): ...  # spec: REQ-2, REQ-1"))

    assert tags.references == (reference(None, "REQ-1", 2), reference(None, "REQ-2", 4))


def test_a_trailing_comment_on_a_body_line_is_read_as_trailing_and_is_not_a_tag() -> None:
    text = source(HEADER, "def f():", "    return 1  # spec: REQ-2.1")

    assert not merged_tags_of(text).tagged
    assert read_comment_tags(text, FILE)[3].trailing is True


def test_a_trailing_comment_on_a_decorator_line_is_not_a_tag_but_the_decorator_argument_is() -> None:
    tags = merged_tags_of(source(HEADER, '@implements("REQ-1")  # spec: REQ-2', "def f(): ..."))

    assert tags.references == (reference(None, "REQ-1", 2),)


def test_a_trailing_comment_on_the_line_above_a_definition_does_not_attach_to_it() -> None:
    assert not merged_tags_of(source(HEADER, "VALUE = 1  # spec: REQ-2.1", "def f(): ...")).tagged


@pytest.mark.parametrize(
    "line",
    ["def f(): ...  # spec: candy-ledger", "def f(): ...  # spec: req-1", "def f(): ...  # spec: REQ1"],
    ids=["spec-name-only", "lower-case", "missing-dash"],
)
def test_a_trailing_comment_without_a_requirement_id_is_not_a_tag(line: str) -> None:
    assert not merged_tags_of(source(HEADER, line)).tagged


def test_spec_text_after_code_inside_a_string_is_not_a_comment() -> None:
    text = source(HEADER, 'NOTE = "def f(): ...  # spec: REQ-2"', "def f(): ...")

    assert not merged_tags_of(text).tagged
    assert read_comment_tags(text, FILE) == {}


def test_a_trailing_comment_after_a_multi_line_string_is_read_on_its_physical_line() -> None:
    comments = read_comment_tags('LABEL = """first\nsecond"""  # spec: REQ-1\n', FILE)

    assert [(line, comment.trailing) for line, comment in comments.items()] == [(2, True)]


def test_a_malformed_id_in_a_trailing_tag_on_a_def_line_is_a_tag_error_at_its_line() -> None:
    tags = merged_tags_of(source(HEADER, "def f(): ...  # spec: REQ-x"))

    assert error_lines(tags) == [2]
    assert tags.references == ()


def test_a_trailing_tag_on_a_nested_def_line_is_read_for_that_definition() -> None:
    tags = merged_tags_of(source(HEADER, "def outer():", "    def inner(): ...  # spec: REQ-2", "    return inner"), "inner")

    assert tags.references == (reference(None, "REQ-2", 3),)


TRAILING_IDS = st.none() | st.lists(st.sampled_from(["REQ-1", "REQ-2.1", "candy-ledger/REQ-3"]), min_size=1, max_size=3)


@settings(deadline=None)
@given(st.lists(st.tuples(TRAILING_IDS, st.booleans()), min_size=1, max_size=4))
def test_generated_definitions_get_exactly_their_def_line_trailing_tags(items: list[tuple[list[str] | None, bool]]) -> None:
    lines = [HEADER]
    expected: dict[str, tuple[tuple[str | None, str, int], ...]] = {}
    for index, (ids, body_comment) in enumerate(items):
        def_line = len(lines) + 1
        suffix = "" if ids is None else f"  # spec: {', '.join(ids)}"
        lines.append(f"def f{index}():{suffix}")
        lines.append("    pass  # spec: REQ-9" if body_comment else "    pass")
        pairs = [] if ids is None else [tuple(item.split("/")) if "/" in item else (None, item) for item in ids]
        expected[f"f{index}"] = tuple(dict.fromkeys((spec, requirement, def_line) for spec, requirement in pairs))
    tags = merged_tags_by_name("\n".join(lines) + "\n")

    for name, references in expected.items():
        assert tuple((reference.spec, reference.requirement_id, reference.location.line) for reference in tags[name].references) == references


# Contracts as tags (contracts Requirement 6)

CONTRACT_HEADER = "from revenant.runtime import ensures, requires"


def contract_tags_of(text: str, name: str = "f") -> DefinitionTags:
    from revenant.code_scanner.tags import read_contract_tags

    module = ast.parse(text)
    imports = read_implements_imports(module)
    node = next(node for node in ast.walk(module) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
    return read_contract_tags(node.decorator_list, imports, FILE)


@pytest.mark.parametrize(
    "header, decorator",
    [
        (CONTRACT_HEADER, '@ensures("candy-ledger/REQ-3.1", lambda result, **_: result.count >= 0)'),
        ("from revenant.runtime import ensures as post", '@post("candy-ledger/REQ-3.1", lambda result, **_: True)'),
        ("from revenant.runtime import *", '@ensures("candy-ledger/REQ-3.1", lambda result, **_: True)'),
        ("import revenant.runtime as rt", '@rt.ensures("candy-ledger/REQ-3.1", lambda result, **_: True)'),
        ("from revenant import runtime", '@runtime.ensures("candy-ledger/REQ-3.1", lambda result, **_: True)'),
    ],
)
def test_every_import_form_reads_the_contract_and_its_id(header: str, decorator: str) -> None:
    tags = contract_tags_of(source(header, "", decorator, "def f(): pass"))

    assert tags.tagged and tags.errors == ()
    assert [(contract.kind.value, contract.reference.spec, contract.reference.requirement_id) for contract in tags.contracts] == [
        ("ensures", "candy-ledger", "REQ-3.1")
    ]
    assert tags.references == (SpecReference(spec="candy-ledger", requirement_id="REQ-3.1", location=Location(file=FILE, line=3)),)


def test_a_requires_contract_is_read_with_its_kind() -> None:
    tags = contract_tags_of(source(CONTRACT_HEADER, "", '@requires("REQ-5.1", lambda amount, **_: amount >= 1)', "def f(amount): pass"))

    assert [contract.kind.value for contract in tags.contracts] == ["requires"]


def test_another_packages_ensures_is_not_a_contract() -> None:
    tags = contract_tags_of(source("from icontract import ensure as ensures", "", '@ensures("REQ-1", lambda result: True)', "def f(): pass"))

    assert not tags.tagged and tags.contracts == ()


@pytest.mark.parametrize(
    "decorator, message",
    [
        ("@ensures", "needs a requirement ID and a predicate"),
        ("@ensures()", "needs a requirement ID and a predicate"),
        ("@ensures(ID, lambda result, **_: True)", "string literal first"),
        ('@ensures("REQ-x", lambda result, **_: True)', "is not a valid requirement ID"),
    ],
)
def test_malformed_contracts_are_tag_errors(decorator: str, message: str) -> None:
    tags = contract_tags_of(source(CONTRACT_HEADER, "", decorator, "def f(): pass"))

    assert tags.contracts == ()
    assert len(tags.errors) == 1
    assert tags.errors[0].kind is ErrorKind.TAG
    assert message in tags.errors[0].message


def test_definition_tags_merge_implements_and_contract_references() -> None:
    text = source(
        "from revenant.runtime import ensures, implements",
        "",
        '@implements("REQ-3")',
        '@ensures("REQ-3.1", lambda result, **_: True)',
        "def f(): pass",
    )
    module = ast.parse(text)
    node = module.body[-1]

    tags = definition_tags(node, read_implements_imports(module), {}, FILE)  # type: ignore[arg-type]

    assert [reference.requirement_id for reference in tags.references] == ["REQ-3", "REQ-3.1"]
    assert [contract.reference.requirement_id for contract in tags.contracts] == ["REQ-3.1"]
