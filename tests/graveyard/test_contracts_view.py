"""Enforced criteria in the graveyard: the seal, the tally and the drawer (contracts Requirement 7)."""

import pytest

from revenant.models import ContractKind, EnforcedCriterion, Location, Report

pytestmark = pytest.mark.browser

EAT_HIGH = "candy-ledger/REQ-3.1/eat_high"


def with_contract(report: Report) -> Report:
    contract = EnforcedCriterion(
        requirement_id="candy-ledger/REQ-3.1",
        kind=ContractKind.ENSURES,
        subject="eat_high",
        location=Location(file="candy_ledger/routes.py", line=38),
    )
    return report.model_copy(update={"enforced": (contract,)})


def test_the_enforced_requirement_gets_a_seal_and_the_tally_counts_it(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(with_contract(report))

    seals = page.locator(".sign .seal")
    assert seals.count() == 1
    assert seals.first.inner_text() == "Enforced"
    assert page.locator('.plot[data-plot="candy-ledger/REQ-3"] .seal').count() == 1
    assert page.locator("#enforced-tally").is_visible()
    assert page.locator("#enforced-tally").inner_text() == "1 enforced"


def test_without_contracts_there_is_no_seal_and_no_enforced_tally(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(report)

    assert page.locator(".seal").count() == 0
    assert page.locator("#enforced-tally").is_hidden()


def test_the_drawer_lists_the_contracts_on_the_findings_code(open_page, report: Report) -> None:  # type: ignore[no-untyped-def]
    page = open_page(with_contract(report))

    page.click(f'[data-id="{EAT_HIGH}"]')

    assert page.locator("#drawer .contracts li").all_inner_texts() == ["Postcondition enforces candy-ledger/REQ-3.1"]
