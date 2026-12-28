"""Tests that the hand-typed facts of the three claims give exactly the expected flags."""

from helpers import expected, hand_facts, without

from claim_crosscheck.rules import ESTIMATE, RULES, check


def test_claim_a_gives_six_flags_with_expected_sources():
    checks = check("a", hand_facts("a"))
    planted = [item for item in expected("a").planted if item.rule]
    assert [flag.rule for flag in checks.flags] == [rule.__name__ for rule in RULES]
    assert [flag.rule for flag in checks.flags] == [item.rule for item in planted]
    assert [flag.sources for flag in checks.flags] == [item.sources for item in planted]
    assert checks.passed == []
    assert checks.not_checked == []


def test_claim_a_reasons_use_the_exact_wording():
    reasons = [flag.reason for flag in check("a", hand_facts("a")).flags]
    assert reasons == [
        "The photo is dated 2 days before the damage reported on the claim form.",
        "The lines add up to $4,150.00, but the total says $4,650.00.",
        "The invoice bills Hallway and Bathroom. The estimate and its signed change orders do not cover them.",
        "The invoice is dated 2 days before the estimate was approved.",
        "The estimate gives SX-482917 and the invoice gives SX-482977.",
        "The damage happened 1 day before coverage started.",
    ]


def test_claims_b_and_c_give_no_flags_and_six_passed_rules():
    for claim in "bc":
        checks = check(claim, hand_facts(claim))
        assert checks.flags == []
        assert checks.passed == [rule.__name__ for rule in RULES]
        assert checks.not_checked == []


def test_claim_c_without_its_change_order_gives_scope_mismatch():
    facts = [fact for fact in hand_facts("c") if not (fact.field == "covered_room" and fact.value == "Hallway")]
    checks = check("c", facts)
    assert [flag.rule for flag in checks.flags] == ["scope_mismatch"]
    assert checks.flags[0].sources[1].lines == [8]


def test_claim_without_facts_is_not_checked_rather_than_passed():
    checks = check("a", without(hand_facts("a"), "date_of_loss"))
    assert {item.rule for item in checks.not_checked} == {"photo_before_loss", "loss_outside_policy"}
    assert ESTIMATE in {missing.document for item in check("a", []).not_checked for missing in item.missing}
