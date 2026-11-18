"""Runtime contracts: @requires, @ensures and ContractViolation (contracts Requirements 1 to 5)."""

import asyncio
import inspect
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from revenant import runtime
from revenant.runtime import CONTRACTS_ATTRIBUTE, ContractViolation, ensures, requires

REQUIREMENTS = """# Requirements Document

## Requirements

### Requirement 3: Eat candy

#### Acceptance Criteria

1. WHEN candy is eaten, THE ledger SHALL reduce the count of that item by the amount given,
   and SHALL never reduce it below zero.
2. WHEN candy is eaten, THE ledger SHALL keep the name.
"""


def write_project(root: Path, body: str) -> Path:
    """A project with a candy-ledger spec and one module, importable from `root`."""
    spec = root / ".kiro" / "specs" / "candy-ledger"
    spec.mkdir(parents=True)
    (spec / "requirements.md").write_text(REQUIREMENTS, encoding="utf-8")
    package = root / "app"
    package.mkdir()
    module = package / f"module_{abs(hash(body))}.py"
    module.write_text("from revenant.runtime import ensures, requires\n\n" + textwrap.dedent(body), encoding="utf-8")
    return module


def load(module: Path) -> dict[str, object]:
    namespace: dict[str, object] = {"__file__": str(module)}
    exec(compile(module.read_text(encoding="utf-8"), str(module), "exec"), namespace)
    return namespace


# Requirement 1: decorators


def test_the_decorated_function_keeps_its_name_docstring_and_signature() -> None:
    @ensures("REQ-1", lambda result, **_: True)
    @requires("REQ-1", lambda **_: True)
    def eat(name: str, amount: int = 1) -> int:
        """Eat candy."""
        return amount

    assert eat.__name__ == "eat"
    assert eat.__doc__ == "Eat candy."
    assert str(inspect.signature(eat)) == "(name: str, amount: int = 1) -> int"
    assert getattr(eat, CONTRACTS_ATTRIBUTE) == (("precondition", "REQ-1"), ("postcondition", "REQ-1"))  # stacked contracts all show on the outermost function


@pytest.mark.parametrize("bad", ["REQ-", "req-1", "REQ-1.", "REQ-١", 7])
def test_a_malformed_id_raises_value_error(bad: object) -> None:
    with pytest.raises(ValueError, match="malformed requirement ID"):
        ensures(bad, lambda result, **_: True)  # type: ignore[arg-type]


def test_a_predicate_that_is_not_callable_raises_type_error() -> None:
    with pytest.raises(TypeError, match="needs a predicate"):
        requires("REQ-1", "amount >= 1")  # type: ignore[arg-type]


def test_fastapi_sees_the_original_parameters() -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()

    @app.get("/eat/{name}")
    @ensures("REQ-1", lambda result, **_: result["left"] >= 0)
    def eat(name: str, amount: int = 1) -> dict[str, int]:
        return {"left": 5 - amount}

    client = TestClient(app)
    assert client.get("/eat/toffee", params={"amount": 2}).json() == {"left": 3}
    with pytest.raises(ContractViolation):
        client.get("/eat/toffee", params={"amount": 9})


# Requirement 2: predicate arguments


def test_requires_sees_the_arguments_by_name_with_defaults_before_the_call() -> None:
    seen: list[dict[str, object]] = []
    calls: list[str] = []

    @requires("REQ-1", lambda **arguments: seen.append(arguments) or True)
    def eat(name: str, amount: int = 1, *rest: int, **options: str) -> None:
        calls.append(name)

    eat("toffee", 2, 3, colour="red")
    eat(name="fudge")

    assert seen == [
        {"name": "toffee", "amount": 2, "rest": (3,), "options": {"colour": "red"}},
        {"name": "fudge", "amount": 1, "rest": (), "options": {}},
    ]
    assert calls == ["toffee", "fudge"]


def test_requires_fails_before_the_function_runs() -> None:
    calls: list[int] = []

    @requires("REQ-5.1", lambda amount, **_: amount >= 1)
    def eat(amount: int) -> None:
        calls.append(amount)

    with pytest.raises(ContractViolation) as caught:
        eat(0)

    assert calls == []
    assert caught.value.kind == "precondition"
    assert caught.value.requirement_id == "REQ-5.1"


def test_ensures_gets_the_result_first_then_the_arguments() -> None:
    seen: list[tuple[object, dict[str, object]]] = []

    @ensures("REQ-1", lambda result, **arguments: seen.append((result, arguments)) or True)
    def eat(name: str, amount: int = 1) -> int:
        return 10 - amount

    assert eat("toffee", amount=3) == 7
    assert seen == [(7, {"name": "toffee", "amount": 3})]


def test_async_functions_are_checked_after_they_are_awaited() -> None:
    @ensures("REQ-1", lambda result, **_: result >= 0)
    async def eat(amount: int) -> int:
        await asyncio.sleep(0)
        return 5 - amount

    assert inspect.iscoroutinefunction(eat)
    assert asyncio.run(eat(2)) == 3
    with pytest.raises(ContractViolation):
        asyncio.run(eat(9))


# Requirement 3: violations


def test_the_violation_is_an_assertion_error_naming_the_requirement_and_quoting_the_criterion(tmp_path: Path) -> None:
    module = write_project(
        tmp_path,
        """
        @ensures("candy-ledger/REQ-3.1", lambda result, **_: result >= 0)
        def eat_candy(count: int, amount: int) -> int:
            return count - amount
        """,
    )
    eat_candy = load(module)["eat_candy"]

    with pytest.raises(AssertionError) as caught:
        eat_candy(1, 3)  # type: ignore[operator]

    violation = caught.value
    assert isinstance(violation, ContractViolation)
    assert violation.function == "eat_candy"
    assert str(violation) == (
        "candy-ledger/REQ-3.1 (postcondition of eat_candy): WHEN candy is eaten, THE ledger SHALL reduce the count "
        "of that item by the amount given, and SHALL never reduce it below zero."
    )


def test_an_unqualified_id_finds_its_text_when_one_spec_defines_it(tmp_path: Path) -> None:
    module = write_project(
        tmp_path,
        """
        @requires("REQ-3.2", lambda name, **_: bool(name))
        def rename(name: str) -> str:
            return name
        """,
    )

    with pytest.raises(ContractViolation, match=r"REQ-3.2 \(precondition of rename\): WHEN candy is eaten, THE ledger SHALL keep the name\."):
        load(module)["rename"]("")  # type: ignore[operator]


def test_without_a_spec_the_message_names_the_id_only() -> None:
    @ensures("candy-ledger/REQ-3.1", lambda result, **_: False)
    def eat() -> None:
        return None

    with pytest.raises(ContractViolation) as caught:
        eat()

    assert caught.value.criterion is None
    assert str(caught.value).startswith("candy-ledger/REQ-3.1 (postcondition of test_without_a_spec_the_message_names_the_id_only.<locals>.eat) failed.")


def test_a_predicate_exception_propagates_unchanged() -> None:
    @requires("REQ-1", lambda amount, **_: 1 / amount > 0)
    def eat(amount: int) -> None:
        return None

    with pytest.raises(ZeroDivisionError):
        eat(0)


def test_the_lookup_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: object) -> str:
        raise OSError("disk on fire")

    monkeypatch.setattr(runtime.inspect, "getsourcefile", broken)

    @ensures("REQ-1", lambda result, **_: False)
    def eat() -> None:
        return None

    with pytest.raises(ContractViolation, match="criterion text was not found"):
        eat()


def test_a_passing_call_reads_no_file(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> str:
        raise AssertionError("a passing contract must not read the spec")

    monkeypatch.setattr(runtime.Path, "read_text", forbidden)

    @ensures("REQ-1", lambda result, **_: result == 1)
    def one() -> int:
        return 1

    assert [one() for _ in range(3)] == [1, 1, 1]


# Requirement 4: the switch


def test_revenant_contracts_off_returns_the_original_function(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REVENANT_CONTRACTS", "off")

    def eat(amount: int) -> int:
        return -amount

    decorated = ensures("REQ-1", lambda result, **_: result >= 0)(eat)

    assert decorated is eat
    assert decorated(5) == -5
    assert getattr(eat, CONTRACTS_ATTRIBUTE) == (("postcondition", "REQ-1"),)


# Requirement 5.3: standard library only


def test_using_contracts_loads_no_third_party_module() -> None:
    code = (
        "import sys\n"
        "from revenant.runtime import ensures\n"
        "f = ensures('REQ-1', lambda result, **_: True)(lambda: 1)\n"
        "f()\n"
        "print(sorted(name for name in ('pydantic', 'typer', 'fastapi') if name in sys.modules))\n"
    )
    completed = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)

    assert completed.stdout.strip() == "[]"
