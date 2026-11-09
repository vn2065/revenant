import ast
import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.code_scanner.annotations import canonical_annotation, canonical_default
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

ANNOTATIONS_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "code_scanner" / "annotations.py"


def canonical(text: str) -> str:
    return canonical_annotation(ast.parse(text, mode="eval").body)


def default(text: str) -> str:
    return canonical_default(ast.parse(text, mode="eval").body)


# The listed equivalences (6.2)


@pytest.mark.parametrize(
    "spellings, expected",
    [
        (["Optional[int]", "typing.Optional[int]", "int | None", "Union[int, None]", "typing.Union[int, None]"], "int | None"),
        (["Union[int, str]", "typing.Union[int, str]", "int | str", "(int | str)", "(int) | (str)"], "int | str"),
        (["List[int]", "typing.List[int]", "list[int]"], "list[int]"),
        (["Dict[str, int]", "typing.Dict[str, int]", "dict[str, int]"], "dict[str, int]"),
        (["Set[int]", "typing.Set[int]", "set[int]"], "set[int]"),
        (["FrozenSet[int]", "typing.FrozenSet[int]", "frozenset[int]"], "frozenset[int]"),
        (["Tuple[int, ...]", "typing.Tuple[int, ...]", "tuple[int, ...]"], "tuple[int, ...]"),
        (["Type[Candy]", "typing.Type[Candy]", "type[Candy]"], "type[Candy]"),
        (["typing.Any", "Any"], "Any"),
        (["typing.Sequence[int]", "Sequence[int]"], "Sequence[int]"),
        (["List", "typing.List", "list"], "list"),
        (["typing.Literal['a', \"b\"]", 'Literal["a", "b"]', "Literal['a','b']"], "Literal['a', 'b']"),
    ],
)
def test_each_listed_equivalent_spelling_has_the_same_canonical_text(spellings: list[str], expected: str) -> None:
    assert [canonical(spelling) for spelling in spellings] == [expected] * len(spellings)


@pytest.mark.parametrize(
    "spellings, expected",
    [
        (["Union[int, Union[str, bytes]]", "Union[Union[int, str], bytes]", "int | (str | bytes)", "(int | str) | bytes", "Union[int, str | bytes]"], "int | str | bytes"),
        (["Optional[Union[int, str]]", "Optional[int | str]", "Union[int, str, None]", "int | str | None", "Union[int, Optional[str]]"], "int | str | None"),
        (["Optional[List[Dict[str, Optional[int]]]]", "list[dict[str, int | None]] | None", "typing.Union[typing.List[typing.Dict[str, int | None]], None]"], "list[dict[str, int | None]] | None"),
        (["Dict[str, List[Optional[Candy]]]", "dict[str, list[Candy | None]]"], "dict[str, list[Candy | None]]"),
        (["Annotated[Optional[int], Field(gt=0)]", "Annotated[int | None, Field(gt=0)]"], "Annotated[int | None, Field(gt=0)]"),
        (["Callable[[List[int]], Optional[str]]", "Callable[[list[int]], str | None]"], "Callable[[list[int]], str | None]"),
    ],
)
def test_nested_and_combined_spellings(spellings: list[str], expected: str) -> None:
    assert [canonical(spelling) for spelling in spellings] == [expected] * len(spellings)


@pytest.mark.parametrize("spelling", ["list[int]", "list [ int ] ", "list[\n    int\n]", "(list[int])", "((list[(int)]))"])
def test_formatting_differences_disappear(spelling: str) -> None:
    assert canonical(spelling) == "list[int]"


# Edge cases


@pytest.mark.parametrize(
    "spelling, expected",
    [
        ("Union[int]", "int"),
        ("Union[()]", "Union[()]"),
        ("Optional[int, str]", "Optional[int, str]"),
        ("Optional", "Optional"),
        ("Union", "Union"),
        ("Tuple[()]", "tuple[()]"),
        ("None", "None"),
        ("'Candy'", "'Candy'"),
        ('"Candy"', "'Candy'"),
        ("typing.Optional", "Optional"),
    ],
)
def test_degenerate_and_bare_forms(spelling: str, expected: str) -> None:
    assert canonical(spelling) == expected


@pytest.mark.parametrize(
    "first, second",
    [
        ("None | int", "int | None"),
        ("Union[str, int]", "Union[int, str]"),
        ("'Candy'", "Candy"),
        ("Optional['Candy']", "Optional[Candy]"),
        ("t.List[int]", "list[int]"),
        ("collections.abc.Sequence[int]", "Sequence[int]"),
        ("typing_extensions.Literal['a']", "Literal['a']"),
        ("int | int", "int"),
        ("Optional[Optional[int]]", "Optional[int]"),
        ("Sequence[int]", "list[int]"),
        ("list[int]", "list[str]"),
        ("dict[str, int]", "dict[int, str]"),
        ("int", "float"),
    ],
)
def test_spellings_outside_the_listed_equivalences_stay_different(first: str, second: str) -> None:
    assert canonical(first) != canonical(second)


def test_union_members_are_kept_as_written_including_duplicates() -> None:
    assert canonical("Optional[Optional[int]]") == "int | None | None"
    assert canonical("Union[int, int]") == "int | int"


def test_the_input_node_is_not_changed() -> None:
    node = ast.parse("typing.Optional[typing.List[Union[int, str]]]", mode="eval").body
    before = ast.dump(node)

    canonical_annotation(node)

    assert ast.dump(node) == before


def test_annotations_taken_from_a_parsed_function() -> None:
    function = ast.parse("def add(name: 'str', count: Optional[int] = None, *tags: List[str]) -> typing.Dict[str, int]: ...").body[0]
    assert isinstance(function, ast.FunctionDef)
    arguments = function.args

    assert [canonical_annotation(argument.annotation) for argument in arguments.args] == ["'str'", "int | None"]  # type: ignore[arg-type]
    assert canonical_annotation(arguments.vararg.annotation) == "list[str]"  # type: ignore[union-attr,arg-type]
    assert canonical_annotation(function.returns) == "dict[str, int]"  # type: ignore[arg-type]


@pytest.mark.parametrize("spelling", ["int | None", "list[dict[str, int | None]] | None", "Literal['a']", "Callable[..., Any]", "tuple[()]"])
def test_canonical_text_is_a_fixed_point(spelling: str) -> None:
    assert canonical(spelling) == spelling
    assert canonical(canonical(spelling)) == spelling


# Defaults (6.2: equal when they differ only in formatting)


@pytest.mark.parametrize(
    "spellings, expected",
    [
        (["'a'", '"a"', "'''a'''", "('a')"], "'a'"),
        (["1000", "1_000", "0x3e8", "0o1750", "0b1111101000"], "1000"),
        (["1.0", "1.00", "1.", "10e-1"], "1.0"),
        (["(1, 2)", "( 1 , 2 )", "(1,2)"], "(1, 2)"),
        (["-1", "- 1", "(-1)"], "-1"),
        (["None", "(None)"], "None"),
        (["Field(default=1)", "Field( default = 1 )"], "Field(default=1)"),
        (["[]", "[ ]"], "[]"),
    ],
)
def test_defaults_that_differ_only_in_formatting_are_equal(spellings: list[str], expected: str) -> None:
    assert [default(spelling) for spelling in spellings] == [expected] * len(spellings)


@pytest.mark.parametrize("first, second", [("1", "1.0"), ("'1'", "1"), ("True", "1"), ("[]", "()"), ("None", "'None'"), ("list", "[]")])
def test_different_defaults_stay_different(first: str, second: str) -> None:
    assert default(first) != default(second)


def test_defaults_are_not_rewritten_as_annotations() -> None:
    assert default("Optional[int]") == "Optional[int]"
    assert default("List") == "List"


# Design conformance and tags


@pytest.mark.parametrize("name", ["canonical_annotation", "canonical_default"])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(
        node for node in ast.parse(ANNOTATIONS_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name
    )
    function = {"canonical_annotation": canonical_annotation, "canonical_default": canonical_default}[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


# Property tests over generated types.
#
# A type is a small tree in canonical form: unions are flat and have at least two members.
# `expected_text` prints a tree the way canonicalisation must; it is written independently
# of the code under test. `spell` writes the same tree in a random equivalent spelling.

TYPING_LEAVES = ["Any", "Sequence", "Mapping", "Iterable"]
LEAVES = ["int", "str", "bool", "float", "bytes", "Candy", "Ledger", *TYPING_LEAVES]
BUILTIN_GENERICS = {"list": "List", "dict": "Dict", "set": "Set", "frozenset": "FrozenSet", "tuple": "Tuple", "type": "Type"}
OTHER_GENERICS = ["Sequence", "Mapping", "Iterable"]
NONE = ("none",)


def flatten_union(members: list[tuple]) -> tuple:
    flat: list[tuple] = []
    for member in members:
        flat.extend(member[1] if member[0] == "union" else [member])
    return ("union", tuple(flat))


leaf_trees = st.one_of(
    st.sampled_from(LEAVES).map(lambda name: ("name", name)),
    st.just(NONE),
    st.lists(st.from_regex(r"[a-z]{1,5}", fullmatch=True), min_size=1, max_size=3).map(lambda values: ("literal", tuple(values))),
)
type_trees = st.recursive(
    leaf_trees,
    lambda children: st.one_of(
        st.tuples(st.just("generic"), st.sampled_from(sorted(BUILTIN_GENERICS) + OTHER_GENERICS), st.lists(children, min_size=1, max_size=3).map(tuple)),
        st.lists(children, min_size=2, max_size=4).map(flatten_union),
    ),
    max_leaves=10,
)


def expected_text(tree: tuple) -> str:
    kind = tree[0]
    if kind == "name":
        return tree[1]
    if kind == "none":
        return "None"
    if kind == "literal":
        return "Literal[" + ", ".join(f"'{value}'" for value in tree[1]) + "]"
    if kind == "generic":
        return f"{tree[1]}[{', '.join(expected_text(argument) for argument in tree[2])}]"
    return " | ".join(expected_text(member) for member in tree[1])


def spell(draw: st.DrawFn, tree: tuple) -> str:
    def space() -> str:
        return draw(st.sampled_from(["", " ", "  "]))

    def maybe_parenthesised(text: str) -> str:
        return f"({space()}{text}{space()})" if draw(st.booleans()) else text

    def join(parts: list[str]) -> str:
        return ("," + space()).join(parts)

    kind = tree[0]
    if kind == "name":
        prefix = "typing." if tree[1] in TYPING_LEAVES and draw(st.booleans()) else ""
        return prefix + tree[1]
    if kind == "none":
        return "None"
    if kind == "literal":
        values = [draw(st.sampled_from(["'", '"'])).join(["", value, ""]) for value in tree[1]]
        return f"{draw(st.sampled_from(['Literal', 'typing.Literal']))}[{space()}{join(values)}{space()}]"
    if kind == "generic":
        base = tree[1]
        options = [base, BUILTIN_GENERICS[base], f"typing.{BUILTIN_GENERICS[base]}"] if base in BUILTIN_GENERICS else [base, f"typing.{base}"]
        arguments = [maybe_parenthesised(spell(draw, argument)) for argument in tree[2]]
        return f"{draw(st.sampled_from(options))}[{space()}{join(arguments)}{space()}]"
    return spell_union(draw, list(tree[1]), space, maybe_parenthesised, join)


def spell_union(draw: st.DrawFn, members: list[tuple], space, maybe_parenthesised, join) -> str:  # type: ignore[no-untyped-def]
    styles = ["bar", "union", "nested-union"]
    if members[-1] == NONE and NONE not in members[:-1]:
        styles.append("optional")
    style = draw(st.sampled_from(styles))
    if style == "optional":
        rest = members[:-1]
        inner = spell(draw, rest[0]) if len(rest) == 1 else spell_union(draw, rest, space, maybe_parenthesised, join)
        return f"{draw(st.sampled_from(['Optional', 'typing.Optional']))}[{space()}{inner}{space()}]"
    if style in ("union", "nested-union"):
        base = draw(st.sampled_from(["Union", "typing.Union"]))
        if style == "nested-union" and len(members) > 2:
            split = draw(st.integers(min_value=1, max_value=len(members) - 2))
            head = [spell(draw, member) for member in members[:split]]
            tail = spell_union(draw, members[split:], space, maybe_parenthesised, join)
            return f"{base}[{join([*head, tail])}]"
        return f"{base}[{space()}{join([spell(draw, member) for member in members])}{space()}]"
    if len(members) == 1:
        return spell(draw, members[0])
    split = draw(st.integers(min_value=1, max_value=len(members) - 1))
    left = spell_union(draw, members[:split], space, maybe_parenthesised, join) if split > 1 else spell(draw, members[0])
    right = spell_union(draw, members[split:], space, maybe_parenthesised, join) if len(members) - split > 1 else spell(draw, members[split])
    if split > 1:
        left = maybe_parenthesised(left)
    if len(members) - split > 1:
        right = maybe_parenthesised(right)
    return f"{left}{space()}|{space()}{right}"


# Recursive strategies are passed to @given directly, never drawn through `st.data()` or a
# composite strategy: with Hypothesis 6.170 on Windows, that makes the process hang at exit.


@settings(deadline=None)
@given(tree=type_trees, data=st.data())
def test_every_equivalent_spelling_canonicalises_to_the_expected_text(tree: tuple, data: st.DataObject) -> None:
    for _ in range(3):
        spelling = spell(data.draw, tree)
        assert canonical(spelling) == expected_text(tree), spelling


@settings(deadline=None)
@given(tree=type_trees, data=st.data())
def test_canonicalisation_is_idempotent(tree: tuple, data: st.DataObject) -> None:
    text = canonical(spell(data.draw, tree))

    assert canonical(text) == text


@settings(deadline=None)
@given(first=type_trees, second=type_trees, data=st.data())
def test_different_types_never_share_canonical_text(first: tuple, second: tuple, data: st.DataObject) -> None:
    assert (canonical(spell(data.draw, first)) == canonical(spell(data.draw, second))) == (first == second)


@settings(deadline=None)
@given(tree=type_trees, data=st.data())
def test_canonicalisation_never_changes_its_input(tree: tuple, data: st.DataObject) -> None:
    node = ast.parse(spell(data.draw, tree), mode="eval").body
    before = ast.dump(node, include_attributes=True)

    canonical_annotation(node)

    assert ast.dump(node, include_attributes=True) == before


default_values = st.recursive(
    st.one_of(st.none(), st.booleans(), st.integers(min_value=-(10**12), max_value=10**12), st.text(max_size=12)),
    lambda children: st.lists(children, max_size=3).map(tuple),
    max_leaves=6,
)


def spell_value(draw: st.DrawFn, value: object) -> str:
    if isinstance(value, bool) or value is None:
        return repr(value)
    if isinstance(value, int):
        magnitude = abs(value)
        written = draw(st.sampled_from([str(magnitude), f"{magnitude:_}", hex(magnitude), oct(magnitude), bin(magnitude)]))
        return f"-{draw(st.sampled_from(['', ' ']))}{written}" if value < 0 else written
    if isinstance(value, str):
        return draw(st.sampled_from([repr(value), json.dumps(value, ensure_ascii=False)]))
    assert isinstance(value, tuple)
    items = [spell_value(draw, item) for item in value]
    if len(items) == 1:
        return f"({items[0]},)"
    return "(" + draw(st.sampled_from([",", ", ", " , "])).join(items) + ")"


@settings(deadline=None)
@given(value=default_values, data=st.data())
def test_defaults_spelled_differently_have_the_same_canonical_text(value: object, data: st.DataObject) -> None:
    reference = default(repr(value))

    for _ in range(3):
        spelling = spell_value(data.draw, value)
        assert default(spelling) == reference, spelling
    assert ast.literal_eval(reference) == value
    assert default(reference) == reference
