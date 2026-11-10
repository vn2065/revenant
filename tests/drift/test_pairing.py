import ast
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.drift.pairing import pair_declarations
from revenant.models import ClassShape, CodeElement, Criterion, FunctionSignature, InterfaceDeclaration, Location, Pairing, Requirement, Spec, SpecReference
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

PAIRING_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "drift" / "pairing.py"
SPEC = "candy-ledger"
DESIGN = ".kiro/specs/candy-ledger/design.md"
CODE = "candy_ledger/routes.py"


def spec_for(*declarations: InterfaceDeclaration) -> Spec:
    location = Location(file=DESIGN, line=1)
    requirements = (
        Requirement(number=1, criteria=(Criterion(number=1, text="t", location=location), Criterion(number=2, text="t", location=location)), location=location),
        Requirement(number=2, criteria=(Criterion(number=1, text="t", location=location), Criterion(number=2, text="t", location=location)), location=location),
        Requirement(number=3, criteria=(Criterion(number=1, text="t", location=location),), location=location),
    )
    return Spec(name=SPEC, requirements=requirements, interfaces=tuple(declarations))


def decl(qualified_name: str, ids: list[str], shape, line: int = 10) -> InterfaceDeclaration:  # type: ignore[no-untyped-def]
    return InterfaceDeclaration(
        spec=SPEC,
        requirement_ids=tuple(ids),
        qualified_name=qualified_name,
        shape=shape,
        location=Location(file=DESIGN, line=line),
        block_first_line=line - 1,
        block_last_line=line + 3,
    )


def elem(qualified_name: str, refs: list[str], shape, line: int = 3) -> CodeElement:  # type: ignore[no-untyped-def]
    references = []
    for text in refs:
        spec, separator, requirement_id = text.rpartition("/")
        references.append(SpecReference(spec=spec if separator else None, requirement_id=requirement_id, location=Location(file=CODE, line=line)))
    return CodeElement(file=CODE, qualified_name=qualified_name, shape=shape, references=tuple(references), location=Location(file=CODE, line=line))


def sig(name: str) -> FunctionSignature:
    return FunctionSignature(name=name)


def cls(name: str, *methods: str) -> ClassShape:
    return ClassShape(name=name, methods=tuple(sig(method) for method in methods))


def paired_element(pairings: list[Pairing], qualified_name: str) -> str | None:
    pairing = next(pairing for pairing in pairings if pairing.declaration.qualified_name == qualified_name)
    return None if pairing.element is None else pairing.element.qualified_name


def paired_line(pairings: list[Pairing], qualified_name: str) -> int | None:
    pairing = next(pairing for pairing in pairings if pairing.declaration.qualified_name == qualified_name)
    return None if pairing.element is None else pairing.element.location.line


# Name pass (5.2)


def test_a_declaration_pairs_with_the_element_of_the_same_name_that_covers_it() -> None:
    declaration = decl("add_candy", ["REQ-2.1"], sig("add_candy"))
    element = elem("add_candy", ["candy-ledger/REQ-2.1"], sig("add_candy"))

    assert pair_declarations(spec_for(declaration), [element]) == [Pairing(declaration=declaration, element=element)]


def test_a_plain_reference_belongs_to_the_spec_that_defines_it() -> None:
    assert paired_element(pair_declarations(spec_for(decl("add", ["REQ-2.1"], sig("add"))), [elem("add", ["REQ-2.1"], sig("add"))]), "add") == "add"


def test_a_name_match_is_preferred_and_the_other_element_stays_unpaired() -> None:
    declaration = decl("add", ["REQ-2.1"], sig("add"))
    pairings = pair_declarations(spec_for(declaration), [elem("insert", ["REQ-2.1"], sig("insert")), elem("add", ["REQ-2.1"], sig("add"))])

    assert paired_element(pairings, "add") == "add"


def test_when_two_elements_share_a_name_the_first_in_sort_order_pairs() -> None:
    declaration = decl("add", ["REQ-2.1"], sig("add"))
    pairings = pair_declarations(spec_for(declaration), [elem("add", ["REQ-2.1"], sig("add"), line=9), elem("add", ["REQ-2.1"], sig("add"), line=3)])

    assert paired_line(pairings, "add") == 3


# Coverage (5.1, 5.6, 5.7)


def test_a_tag_naming_a_requirement_covers_its_criteria() -> None:
    pairings = pair_declarations(spec_for(decl("f", ["REQ-1.2"], sig("f"))), [elem("f", ["REQ-1"], sig("f"))])

    assert paired_element(pairings, "f") == "f"


def test_a_tag_naming_a_criterion_does_not_cover_its_requirement() -> None:
    pairings = pair_declarations(spec_for(decl("f", ["REQ-1"], sig("f"))), [elem("f", ["REQ-1.2"], sig("f"))])

    assert paired_element(pairings, "f") is None


def test_a_tag_on_requirement_one_does_not_cover_requirement_ten() -> None:
    pairings = pair_declarations(spec_for(decl("f", ["REQ-10"], sig("f"))), [elem("f", ["REQ-1"], sig("f"))])

    assert paired_element(pairings, "f") is None


def test_a_tag_for_another_spec_never_pairs_here() -> None:
    pairings = pair_declarations(spec_for(decl("f", ["REQ-1"], sig("f"))), [elem("f", ["archive/REQ-1"], sig("f"))])

    assert paired_element(pairings, "f") is None


def test_an_element_with_several_references_pairs_when_one_of_them_covers() -> None:
    pairings = pair_declarations(spec_for(decl("f", ["REQ-3"], sig("f"))), [elem("f", ["REQ-1", "REQ-3"], sig("f"))])

    assert paired_element(pairings, "f") == "f"


def test_kinds_must_match_for_a_pair() -> None:
    pairings = pair_declarations(spec_for(decl("Ledger", ["REQ-3"], cls("Ledger"))), [elem("Ledger", ["REQ-3"], sig("Ledger"))])

    assert paired_element(pairings, "Ledger") is None


def test_a_top_level_declaration_never_pairs_with_a_method_element() -> None:
    pairings = pair_declarations(spec_for(decl("add", ["REQ-2.1"], sig("add"))), [elem("Ledger.add", ["REQ-2.1"], sig("add"), line=4)])

    assert paired_element(pairings, "add") is None


# Rename pass (5.3)


def test_a_single_unpaired_candidate_pairs_even_when_the_name_differs() -> None:
    declaration = decl("add", ["REQ-2.1"], sig("add"))
    pairings = pair_declarations(spec_for(declaration), [elem("insert", ["REQ-2.1"], sig("insert"))])

    assert paired_element(pairings, "add") == "insert"


def test_an_element_that_could_match_two_leftover_declarations_pairs_with_neither() -> None:
    # The design's example: an element tagged REQ-2 could stand for REQ-2.1 or REQ-2.2.
    pairings = pair_declarations(
        spec_for(decl("first", ["REQ-2.1"], sig("first")), decl("second", ["REQ-2.2"], sig("second"))),
        [elem("renamed", ["REQ-2"], sig("renamed"))],
    )

    assert [paired_element(pairings, name) for name in ("first", "second")] == [None, None]


def test_a_declaration_with_two_possible_elements_is_not_renamed() -> None:
    pairings = pair_declarations(
        spec_for(decl("add", ["REQ-2.1"], sig("add"))),
        [elem("insert", ["REQ-2.1"], sig("insert")), elem("remove", ["REQ-2.1"], sig("remove"), line=5)],
    )

    assert paired_element(pairings, "add") is None


def test_a_renamed_pairing_leaves_the_other_candidates_alone() -> None:
    pairings = pair_declarations(
        spec_for(decl("add", ["REQ-2.1"], sig("add")), decl("list", ["REQ-2.2"], sig("list"))),
        [elem("insert", ["REQ-2.1"], sig("insert")), elem("show", ["REQ-2.2"], sig("show"), line=5)],
    )

    assert [paired_element(pairings, name) for name in ("add", "list")] == ["insert", "show"]


# Methods (5.4)


def class_scenario(class_element_line: int = 3, method_line: int = 4) -> tuple[Spec, list[CodeElement]]:
    spec = spec_for(decl("Ledger", ["REQ-3"], cls("Ledger", "add")), decl("Ledger.add", ["REQ-3"], sig("add")), decl("Ledger.remove", ["REQ-3"], sig("remove")))
    elements = [
        elem("Ledger", ["REQ-3"], cls("Ledger", "add"), line=class_element_line),
        elem("Ledger.add", [], sig("add"), line=method_line),
    ]
    return spec, elements


def test_a_method_pairs_with_the_method_element_of_the_paired_class() -> None:
    spec, elements = class_scenario()

    pairings = pair_declarations(spec, elements)

    assert paired_element(pairings, "Ledger") == "Ledger"
    assert paired_line(pairings, "Ledger.add") == 4


def test_a_declared_method_missing_from_the_code_class_is_unpaired() -> None:
    spec, elements = class_scenario()

    assert paired_element(pair_declarations(spec, elements), "Ledger.remove") is None


def test_methods_of_an_unpaired_class_are_not_paired() -> None:
    spec = spec_for(decl("Ghost", ["REQ-3"], cls("Ghost")), decl("Ghost.add", ["REQ-3"], sig("add")))

    assert paired_element(pair_declarations(spec, [elem("Ledger.add", [], sig("add"))]), "Ghost.add") is None


def test_a_method_comes_from_its_own_class_when_two_classes_share_a_name() -> None:
    spec = spec_for(decl("Ledger", ["REQ-3"], cls("Ledger", "add")), decl("Ledger.add", ["REQ-3"], sig("add")))
    elements = [
        elem("Ledger", ["REQ-3"], cls("Ledger", "add"), line=3),
        elem("Ledger.add", [], sig("add"), line=4),
        elem("Ledger", ["REQ-3"], cls("Ledger", "add"), line=20),
        elem("Ledger.add", [], sig("add"), line=21),
    ]

    pairings = pair_declarations(spec, elements)

    assert paired_line(pairings, "Ledger") == 3
    assert paired_line(pairings, "Ledger.add") == 4


# Output, order and determinism


def test_one_pairing_per_declaration_in_declaration_order() -> None:
    declarations = [decl("zeta", ["REQ-1"], sig("zeta")), decl("alpha", ["REQ-2"], sig("alpha"))]

    pairings = pair_declarations(spec_for(*declarations), [elem("alpha", ["REQ-2"], sig("alpha"))])

    assert [pairing.declaration for pairing in pairings] == declarations
    assert [pairing.element is None for pairing in pairings] == [True, False]


def test_no_element_is_paired_twice() -> None:
    declarations = [decl("a", ["REQ-2.1"], sig("a")), decl("b", ["REQ-2.1"], sig("b"))]
    pairings = pair_declarations(spec_for(*declarations), [elem("a", ["REQ-2.1"], sig("a")), elem("c", ["REQ-2.1"], sig("c"))])

    paired = [pairing.element.qualified_name for pairing in pairings if pairing.element is not None]
    assert len(paired) == len(set(paired))


SCENARIO_ELEMENTS = [
    elem("add", ["REQ-2.1"], sig("add"), line=3),
    elem("insert", ["REQ-2.2"], sig("insert"), line=5),
    elem("Ledger", ["REQ-3"], cls("Ledger", "total"), line=7),
    elem("Ledger.total", [], sig("total"), line=8),
    elem("orphan", ["REQ-1.1"], sig("orphan"), line=12),
]
SCENARIO_SPEC = spec_for(
    decl("add", ["REQ-2.1"], sig("add"), line=20),
    decl("list", ["REQ-2.2"], sig("list"), line=21),
    decl("Ledger", ["REQ-3"], cls("Ledger", "total"), line=22),
    decl("Ledger.total", ["REQ-3"], sig("total"), line=23),
)


@settings(deadline=None)
@given(st.permutations(range(len(SCENARIO_ELEMENTS))))
def test_the_input_order_of_elements_never_changes_the_pairings(order: list[int]) -> None:
    expected = pair_declarations(SCENARIO_SPEC, SCENARIO_ELEMENTS)

    assert pair_declarations(SCENARIO_SPEC, [SCENARIO_ELEMENTS[index] for index in order]) == expected


def test_the_scenario_pairs_as_the_design_describes() -> None:
    pairings = pair_declarations(SCENARIO_SPEC, SCENARIO_ELEMENTS)

    assert [paired_element(pairings, name) for name in ("add", "list", "Ledger", "Ledger.total")] == ["add", "insert", "Ledger", "Ledger.total"]


# Design conformance and tags


def test_pair_declarations_matches_its_design_declaration_and_carries_its_design_ids(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces["pair_declarations"]
    implemented = next(node for node in ast.parse(PAIRING_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "pair_declarations")

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(pair_declarations)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)
