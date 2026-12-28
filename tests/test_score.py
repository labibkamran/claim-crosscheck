"""Tests for the score and for site/data.json matching what build produces."""

import json

import pytest
from helpers import ROOT, expected, hand_facts

from claim_crosscheck import cli
from claim_crosscheck.rules import check


def test_hand_typed_facts_score_six_caught_and_a7_missed():
    pairs = [(expected(claim), check(claim, hand_facts(claim))) for claim in "abc"]
    result = cli.score(pairs)
    assert result.model_dump() == {"planted": 7, "caught": 6, "missed": ["A7"], "false_alarms": 0}


def test_flag_with_other_sources_is_missed_and_a_false_alarm():
    checks = check("a", hand_facts("a"))
    checks.flags[0].sources[0].lines = [5]
    result = cli.score([(expected("a"), checks)])
    assert result.caught == 5
    assert result.missed == ["A1", "A7"]
    assert result.false_alarms == 1


@pytest.mark.skipif(not (ROOT / "results" / "score.json").exists(), reason="no saved results yet")
def test_saved_data_json_equals_what_build_produces(monkeypatch):
    monkeypatch.chdir(ROOT)
    assert json.loads((ROOT / "site" / "data.json").read_text()) == cli.build_data()


@pytest.mark.skipif(not (ROOT / "results" / "score.json").exists(), reason="no saved results yet")
def test_saved_checks_equal_a_fresh_check():
    for claim in "abc":
        saved_checks = json.loads((ROOT / "results" / claim / "checks.json").read_text())
        facts = cli.load(ROOT / "results" / claim / "facts.json", cli.FactsFile).facts
        assert check(claim, facts).model_dump() == saved_checks
