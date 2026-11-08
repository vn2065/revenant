import ast
import asyncio
import inspect
import json
import re
import string
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from revenant.runtime import QUALIFIED_ID_PATTERN, REQUIREMENT_ID_PATTERN, REQUIREMENTS_ATTRIBUTE, implements

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
RUNTIME_FILE = REPOSITORY_ROOT / "src" / "revenant" / "runtime.py"
DESIGN_FILE = REPOSITORY_ROOT / ".kiro" / "specs" / "drift-detector-core" / "design.md"

VALID_IDS = [
    "REQ-1",
    "REQ-1.2",
    "REQ-1.2.3",
    "REQ-10",
    "REQ-10.11",
    "candy-ledger/REQ-1.2",
    "a/REQ-1",
    "drift-detector-core/REQ-16.2",
    "spec2/REQ-3",
    "2026-specs/REQ-4",
]
MALFORMED_IDS = [
    "",
    "REQ-",
    "REQ-1.",
    "REQ-.1",
    "REQ-1..2",
    "req-1",
    "REQ1",
    "REQ-1a",
    "REQ-a",
    " REQ-1",
    "REQ-1 ",
    "REQ-1\n",
    "REQ-1.2\x00",
    "REQ-\u0663",  # ARABIC-INDIC DIGIT THREE: \d would match it without re.ASCII.
    "REQ-\uff11",  # FULLWIDTH DIGIT ONE.
    "REQ-+1",
    "REQ--1",
    "REQ-1.-2",
    "REQ-1,REQ-2",
    "REQ-1, REQ-2",
    "Candy/REQ-1",
    "CANDY/REQ-1",
    "candy_ledger/REQ-1",
    "candy ledger/REQ-1",
    "candy-/REQ-1",
    "-candy/REQ-1",
    "candy--ledger/REQ-1",
    "r\u00e9q/REQ-1",
    "/REQ-1",
    "a//REQ-1",
    "candy-ledger/",
    "candy-ledger/REQ-1/REQ-2",
]
NON_STRINGS = [12, None, b"REQ-1", ("REQ-1",), ["REQ-1"]]


def is_valid_reference(text: str) -> bool:
    """An oracle for tag references, written without regular expressions."""
    spec, separator, requirement = text.rpartition("/")
    if separator:
        allowed = set(string.ascii_lowercase + string.digits)
        if not spec or any(not part or not set(part) <= allowed for part in spec.split("-")):
            return False
    if not requirement.startswith("REQ-"):
        return False
    numbers = requirement.removeprefix("REQ-").split(".")
    return all(number and set(number) <= set(string.digits) for number in numbers)


# Returns the decorated object itself (3.2).


def test_returns_the_same_function_with_signature_and_behaviour_unchanged() -> None:
    def add_candy(name: str, count: int = 1) -> str:
        """Add candy to the ledger."""
        return f"{name}:{count}"

    signature_before = inspect.signature(add_candy)

    tagged = implements("REQ-1.2")(add_candy)

    assert tagged is add_candy
    assert inspect.signature(tagged) == signature_before
    assert tagged("taffy", count=3) == "taffy:3"
    assert tagged.__doc__ == "Add candy to the ledger."
    assert tagged.__name__ == "add_candy"
    assert not hasattr(tagged, "__wrapped__")


def test_decorator_syntax_tags_functions_and_classes() -> None:
    @implements("REQ-1")
    def count_candies() -> int:
        return 42

    @implements("candy-ledger/REQ-2.1", "REQ-3")
    class Ledger:
        def __init__(self) -> None:
            self.items: list[str] = []

        def add(self, item: str) -> int:
            self.items.append(item)
            return len(self.items)

    assert count_candies() == 42
    assert Ledger().add("taffy") == 1
    assert Ledger.__name__ == "Ledger"
    assert vars(count_candies)[REQUIREMENTS_ATTRIBUTE] == ("REQ-1",)
    assert vars(Ledger)[REQUIREMENTS_ATTRIBUTE] == ("candy-ledger/REQ-2.1", "REQ-3")


def test_async_and_generator_functions_keep_their_kind() -> None:
    @implements("REQ-1")
    async def fetch() -> int:
        return 1

    @implements("REQ-1")
    def numbers():  # type: ignore[no-untyped-def]
        yield 1
        yield 2

    assert inspect.iscoroutinefunction(fetch)
    assert asyncio.run(fetch()) == 1
    assert inspect.isgeneratorfunction(numbers)
    assert list(numbers()) == [1, 2]


def test_methods_static_methods_and_class_methods_keep_working() -> None:
    class Box:
        @implements("REQ-1")
        def size(self) -> int:
            return 3

        @implements("REQ-2")
        @staticmethod
        def make() -> str:
            return "made"

        @implements("REQ-3")
        @classmethod
        def kind(cls) -> str:
            return cls.__name__

    assert Box().size() == 3
    assert Box.make() == "made"
    assert Box.kind() == "Box"
    assert vars(Box)["make"].__revenant_requirements__ == ("REQ-2",)


def test_dataclasses_keep_their_generated_methods() -> None:
    @implements("REQ-4")
    @dataclass(frozen=True)
    class Candy:
        name: str
        count: int = 0

    assert Candy("taffy") == Candy("taffy", 0)
    assert vars(Candy)[REQUIREMENTS_ATTRIBUTE] == ("REQ-4",)


# Records the IDs on the object.


def test_stacked_decorators_add_ids_in_application_order_without_duplicates() -> None:
    @implements("REQ-3", "REQ-1")
    @implements("REQ-1", "REQ-2")
    def tagged() -> None: ...

    assert vars(tagged)[REQUIREMENTS_ATTRIBUTE] == ("REQ-1", "REQ-2", "REQ-3")


def test_repeated_ids_in_one_call_are_recorded_once() -> None:
    @implements("REQ-1", "REQ-1", "candy-ledger/REQ-1")
    def tagged() -> None: ...

    assert vars(tagged)[REQUIREMENTS_ATTRIBUTE] == ("REQ-1", "candy-ledger/REQ-1")


def test_a_subclass_records_only_its_own_ids() -> None:
    @implements("REQ-1")
    class Base: ...

    @implements("REQ-2")
    class Child(Base): ...

    class Untagged(Base): ...

    assert vars(Base)[REQUIREMENTS_ATTRIBUTE] == ("REQ-1",)
    assert vars(Child)[REQUIREMENTS_ATTRIBUTE] == ("REQ-2",)
    assert REQUIREMENTS_ATTRIBUTE not in vars(Untagged)


def test_objects_that_cannot_take_attributes_are_returned_unchanged() -> None:
    class Locked:
        def __setattr__(self, name: str, value: object) -> None:
            raise AttributeError("locked")

    @dataclass(frozen=True)
    class Frozen:
        value: int = 0

    read_only_property = property(lambda self: 1)
    locked = Locked()
    frozen = Frozen()

    for target in (len, read_only_property, 5, locked, frozen):
        assert implements("REQ-1")(target) is target
    assert REQUIREMENTS_ATTRIBUTE not in vars(locked)
    assert REQUIREMENTS_ATTRIBUTE not in vars(frozen)


# Validates IDs when the decorator is applied (3.1, 3.3).


@pytest.mark.parametrize("requirement_id", VALID_IDS)
def test_valid_ids_are_accepted(requirement_id: str) -> None:
    def tagged() -> None: ...

    implements(requirement_id)(tagged)

    assert vars(tagged)[REQUIREMENTS_ATTRIBUTE] == (requirement_id,)


@pytest.mark.parametrize("requirement_id", MALFORMED_IDS)
def test_malformed_ids_raise_value_error(requirement_id: str) -> None:
    with pytest.raises(ValueError, match=re.escape(repr(requirement_id))) as raised:
        implements(requirement_id)

    assert "candy-ledger/REQ-1.2" in str(raised.value)


@pytest.mark.parametrize("value", NON_STRINGS, ids=repr)
def test_non_string_ids_raise_value_error(value: object) -> None:
    with pytest.raises(ValueError, match="malformed requirement ID"):
        implements(value)  # type: ignore[arg-type]


def test_no_ids_raise_value_error() -> None:
    with pytest.raises(ValueError, match="at least one requirement ID"):
        implements()


def test_one_malformed_id_among_valid_ones_raises() -> None:
    with pytest.raises(ValueError, match="'REQ-2.x'"):
        implements("REQ-1", "REQ-2.x", "REQ-3")


def test_a_malformed_id_fails_while_the_definition_runs() -> None:
    source = '@implements("REQ-one")\ndef tagged():\n    pass\n'
    namespace: dict[str, object] = {"implements": implements}

    with pytest.raises(ValueError, match="'REQ-one'"):
        exec(source, namespace)

    assert "tagged" not in namespace


def test_both_patterns_are_ascii_only() -> None:
    assert REQUIREMENT_ID_PATTERN.flags & re.ASCII
    assert QUALIFIED_ID_PATTERN.flags & re.ASCII


def test_plain_pattern_rejects_qualified_ids() -> None:
    assert REQUIREMENT_ID_PATTERN.fullmatch("REQ-1.2")
    assert not REQUIREMENT_ID_PATTERN.fullmatch("candy-ledger/REQ-1.2")
    assert QUALIFIED_ID_PATTERN.fullmatch("candy-ledger/REQ-1.2")


# Property tests: acceptance agrees with an independent oracle.

reference_pieces = st.sampled_from(["REQ-", "REQ", "req-", "-", ".", "/", "0", "1", "42", "a", "z", "Z", "_", " ", "\u0663", "\uff11", "\u00e9"])


@given(st.one_of(st.text(max_size=30), st.lists(reference_pieces, max_size=8).map("".join)))
@example("candy-ledger/REQ-1.2")
@example("REQ-\u0663")
def test_implements_accepts_exactly_the_oracle_references(text: str) -> None:
    try:
        implements(text)
        accepted = True
    except ValueError:
        accepted = False

    assert accepted == is_valid_reference(text)


@given(st.lists(st.from_regex(r"([a-z0-9]{1,5}(-[a-z0-9]{1,5}){0,2}/)?REQ-[0-9]{1,3}(\.[0-9]{1,3}){0,3}", fullmatch=True), min_size=1, max_size=5))
def test_generated_valid_ids_are_recorded_in_order_once_each(requirement_ids: list[str]) -> None:
    def tagged() -> None: ...

    implements(*requirement_ids)(tagged)

    assert vars(tagged)[REQUIREMENTS_ATTRIBUTE] == tuple(dict.fromkeys(requirement_ids))


# Imports only the standard library (3.4).


def test_importing_the_runtime_loads_only_the_standard_library() -> None:
    probe = (
        "import json, sys\n"
        "before = set(sys.modules)\n"
        "import revenant.runtime\n"
        "print(json.dumps(sorted({name.split('.')[0] for name in set(sys.modules) - before})))\n"
    )
    completed = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True)

    loaded = set(json.loads(completed.stdout))

    assert "revenant" in loaded
    assert "pydantic" not in loaded
    assert "typer" not in loaded
    assert loaded - {"revenant"} <= sys.stdlib_module_names


def test_runtime_source_imports_only_the_standard_library() -> None:
    tree = ast.parse(RUNTIME_FILE.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module
            imported.add(node.module.split(".")[0])

    assert imported
    assert imported <= sys.stdlib_module_names


# Matches its design declaration and carries the matching comment tag.


def design_block_declaring(name: str) -> tuple[ast.FunctionDef, tuple[str, ...]]:
    lines = DESIGN_FILE.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    pending: tuple[str, ...] = ()
    for index, line in enumerate(lines):
        if line.startswith("Implements:"):
            pending = tuple(part.strip() for part in line.removeprefix("Implements:").split(","))
        elif line == "```python":
            end = lines.index("```", index + 1)
            for node in ast.parse("\n".join(lines[index + 1 : end])).body:
                if isinstance(node, ast.FunctionDef) and node.name == name:
                    return node, pending
    raise AssertionError(f"{name} is not declared in design.md")


def test_implements_matches_its_design_declaration() -> None:
    declared, _ = design_block_declaring("implements")
    implemented = next(
        node for node in ast.parse(RUNTIME_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "implements"
    )

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert not implemented.decorator_list


def test_implements_carries_a_comment_tag_with_its_design_ids() -> None:
    _, design_ids = design_block_declaring("implements")
    lines = RUNTIME_FILE.read_text(encoding="utf-8").splitlines()
    definition = lines.index("def implements(*requirement_ids: str) -> Callable[[T], T]:")

    assert lines[definition - 1] == "# spec: " + ", ".join(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


# Works with FastAPI in either decorator order (3.2).


def test_fastapi_routes_keep_the_original_endpoints() -> None:
    from fastapi import FastAPI

    app = FastAPI()

    @app.get("/candies")
    @implements("candy-ledger/REQ-1.1")
    def list_candies(limit: int = 10) -> list[str]:
        return []

    @implements("candy-ledger/REQ-2.1")
    @app.post("/candies")
    def add_candy(name: str, count: int = 1) -> str:
        return name

    endpoints = {route.name: route.endpoint for route in app.routes if getattr(route, "path", None) == "/candies"}  # type: ignore[attr-defined]
    paths = app.openapi()["paths"]["/candies"]

    assert endpoints["list_candies"] is list_candies
    assert endpoints["add_candy"] is add_candy
    assert [parameter["name"] for parameter in paths["get"]["parameters"]] == ["limit"]
    assert [parameter["name"] for parameter in paths["post"]["parameters"]] == ["name", "count"]
    assert vars(list_candies)[REQUIREMENTS_ATTRIBUTE] == ("candy-ledger/REQ-1.1",)
    assert vars(add_candy)[REQUIREMENTS_ATTRIBUTE] == ("candy-ledger/REQ-2.1",)
