"""Tests for each rule, firing and not firing, with edge cases, starting from clean claim B."""

import pytest
from helpers import change, hand_facts, without

from claim_crosscheck.models import Fact
from claim_crosscheck.rules import INVOICE, check
from claim_crosscheck.values import parse_cents, parse_date

CLEAN = hand_facts("b")


def result(facts, rule):
    checks = check("b", facts)
    flags = [flag for flag in checks.flags if flag.rule == rule]
    skipped = [item for item in checks.not_checked if item.rule == rule]
    return flags, rule in checks.passed, skipped


def fires(facts, rule):
    flags, _, _ = result(facts, rule)
    assert len(flags) == 1
    return flags[0]


def passes(facts, rule):
    _, passed, _ = result(facts, rule)
    assert passed


@pytest.mark.parametrize(
    "rule",
    [
        "photo_before_loss",
        "total_mismatch",
        "scope_mismatch",
        "invoice_before_approval",
        "license_mismatch",
        "loss_outside_policy",
    ],
)
def test_each_rule_passes_on_clean_claim(rule):
    passes(CLEAN, rule)


def test_photo_before_loss_fires():
    flag = fires(change(CLEAN, "photo_date", "2026-02-02"), "photo_before_loss")
    assert flag.reason == "The photo is dated 1 day before the damage reported on the claim form."


def test_total_mismatch_fires():
    flag = fires(change(CLEAN, "invoice_total", "$2,100.00"), "total_mismatch")
    assert flag.reason == "The lines add up to $1,600.00, but the total says $2,100.00."
    assert flag.sources[0].lines == [6, 7]
    assert flag.sources[1].lines == [8]


def test_total_off_by_one_dollar_does_not_fire():
    passes(change(CLEAN, "invoice_total", "$1,601.00"), "total_mismatch")
    passes(change(CLEAN, "invoice_total", "$1,599.00"), "total_mismatch")


def test_total_off_by_one_dollar_one_cent_fires():
    fires(change(CLEAN, "invoice_total", "$1,601.01"), "total_mismatch")
    fires(change(CLEAN, "invoice_total", "$1,598.99"), "total_mismatch")


def test_scope_mismatch_fires():
    room = Fact(field="billed_room", value="Garage", document=INVOICE, line=9, quote="Garage: x, $1.00")
    amount = room.model_copy(update={"field": "line_amount", "value": "$1.00"})
    facts = [*change(CLEAN, "invoice_total", "$1,601.00"), room, amount]
    passes(facts, "total_mismatch")
    flag = fires(facts, "scope_mismatch")
    assert flag.reason == "The invoice bills Garage. The estimate and its signed change orders do not cover it."
    assert flag.sources[1].lines == [9]


def test_scope_compares_rooms_ignoring_case_and_spaces():
    passes(change(CLEAN, "billed_room", "  UTILITY ROOM "), "scope_mismatch")


def test_invoice_before_approval_fires():
    flag = fires(change(CLEAN, "invoice_date", "February 4, 2026"), "invoice_before_approval")
    assert flag.reason == "The invoice is dated 1 day before the estimate was approved."


def test_license_mismatch_fires():
    flag = fires(change(CLEAN, "contractor_license", "SX-305519", INVOICE), "license_mismatch")
    assert flag.reason == "The estimate gives SX-305518 and the invoice gives SX-305519."


def test_license_ignores_spaces_dashes_and_case():
    passes(change(CLEAN, "contractor_license", "sx 305518", INVOICE), "license_mismatch")


def test_loss_before_coverage_fires():
    flag = fires(change(CLEAN, "date_of_loss", "August 29, 2025"), "loss_outside_policy")
    assert flag.reason == "The damage happened 3 days before coverage started."
    assert flag.sources[0].lines == [5]


def test_loss_after_coverage_fires():
    flag = fires(change(CLEAN, "date_of_loss", "September 1, 2026"), "loss_outside_policy")
    assert flag.reason == "The damage happened 1 day after coverage ended."
    assert flag.sources[0].lines == [6]


@pytest.mark.parametrize("day", ["September 1, 2025", "August 31, 2026"])
def test_loss_on_first_or_last_day_of_coverage_does_not_fire(day):
    passes(change(CLEAN, "date_of_loss", day), "loss_outside_policy")


def test_missing_fact_is_not_checked():
    _, passed, skipped = result(without(CLEAN, "coverage_start"), "loss_outside_policy")
    assert not passed
    assert skipped[0].missing[0].model_dump() == {
        "field": "coverage_start",
        "document": "policy_page.txt",
        "problem": "missing",
    }


def test_amount_without_its_room_is_not_checked():
    skipped_rooms = ("Hallway", "Bathroom")
    facts = [fact for fact in hand_facts("a") if not (fact.field == "billed_room" and fact.value in skipped_rooms)]
    checks = check("a", facts)
    skipped = {item.rule: [missing.field for missing in item.missing] for item in checks.not_checked}
    assert skipped == {"total_mismatch": ["billed_room"], "scope_mismatch": ["billed_room"]}
    assert not {"total_mismatch", "scope_mismatch"} & set(checks.passed)


def test_room_without_its_amount_is_not_checked():
    facts = [fact for fact in CLEAN if not (fact.field == "line_amount" and fact.line == 7)]
    checks = check("b", facts)
    skipped = {item.rule: [missing.field for missing in item.missing] for item in checks.not_checked}
    assert skipped == {"total_mismatch": ["line_amount"], "scope_mismatch": ["line_amount"]}
    assert checks.flags == []


def test_unreadable_date_is_not_checked():
    _, passed, skipped = result(change(CLEAN, "photo_date", "03/02/2026"), "photo_before_loss")
    assert not passed
    assert skipped[0].missing[0].problem == "unreadable"


def test_two_different_values_are_not_checked():
    other = Fact(field="coverage_end", value="May 1, 2026", document="policy_page.txt", line=7, quote="May 1, 2026")
    _, passed, skipped = result([*CLEAN, other], "loss_outside_policy")
    assert not passed
    assert skipped[0].missing[0].problem == "conflicting"


def test_three_date_formats_are_read():
    assert parse_date("2026-03-14") == parse_date("March 14, 2026") == parse_date("14 March 2026")
    assert parse_date("14/03/2026") is None
    assert parse_date("2026-3-14") is None


def test_money_is_read_in_cents():
    assert parse_cents("$1,450.00") == 145000
    assert parse_cents("180") == 18000
    assert parse_cents("$1,45.00") is None
