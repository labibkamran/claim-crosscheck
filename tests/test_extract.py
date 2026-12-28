"""Tests for the quote check and the model call, using a fake claude command."""

import json
import shutil
import subprocess

import pytest
from helpers import ROOT, hand_facts

from claim_crosscheck import cli, extract
from claim_crosscheck.extract import DOCUMENTS, ExtractError, read_claim, verify
from claim_crosscheck.models import Fact
from claim_crosscheck.rules import check

LINES = (ROOT / "claims" / "a" / "claim_form.txt").read_text().splitlines()
GOOD = Fact(field="date_of_loss", value="March 14, 2026", document="claim_form.txt", line=9,
            quote="Date of loss: March 14, 2026")


def fake_model(facts=None, error=False):
    """A stand-in for subprocess.run that answers like the claude command."""
    calls = []

    def run(args, **options):
        calls.append((args, options))
        reply = {"is_error": error, "modelUsage": {"fake-model": {}}}
        if not error:
            reply["structured_output"] = {"facts": facts or []}
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(reply), stderr="")

    run.calls = calls
    return run


def test_hand_typed_facts_pass_the_quote_check():
    for claim in "abc":
        for fact in hand_facts(claim):
            lines = (ROOT / "claims" / claim / fact.document).read_text().splitlines()
            assert verify(fact, lines) is None, fact


def test_quote_check_accepts_collapsed_spaces():
    assert verify(GOOD.model_copy(update={"quote": "Date of loss:   March 14, 2026 "}), LINES) is None


def test_made_up_quote_is_dropped():
    assert verify(GOOD.model_copy(update={"quote": "Date of loss: March 10, 2026"}), LINES)


def test_wrong_line_number_is_dropped():
    assert verify(GOOD.model_copy(update={"line": 10}), LINES)
    assert verify(GOOD.model_copy(update={"line": 99}), LINES)


def test_value_missing_from_its_quote_is_dropped():
    assert verify(GOOD.model_copy(update={"value": "March 10, 2026"}), LINES)
    assert verify(GOOD.model_copy(update={"value": ""}), LINES)


def test_failed_facts_are_saved_in_dropped(monkeypatch):
    wrong = {"field": "date_of_loss", "value": "March 1, 2026", "line": 9, "quote": "Date of loss: March 14, 2026"}
    monkeypatch.setattr(extract.subprocess, "run", fake_model([wrong]))
    facts = read_claim(ROOT / "claims" / "a")
    assert facts.facts == []
    assert len(facts.dropped) == len(DOCUMENTS)
    assert facts.model == "fake-model"


def test_command_is_a_list_with_timeout_and_numbered_lines(monkeypatch):
    run = fake_model()
    monkeypatch.setattr(extract.subprocess, "run", run)
    read_claim(ROOT / "claims" / "a")
    args, options = run.calls[0]
    assert args[:4] == ["claude", "-p", "--model", "sonnet"]
    assert options["timeout"] == 180
    assert options["input"].startswith("claim_form.txt\n\n1: SAMPLE DATA")
    assert "9: Date of loss: March 14, 2026\n" in options["input"]


def test_model_that_obeys_an_injection_leaves_rules_not_checked(monkeypatch):
    monkeypatch.setattr(extract.subprocess, "run", fake_model([]))
    checks = check("a", read_claim(ROOT / "claims" / "a").facts)
    assert checks.flags == []
    assert checks.passed == []
    assert len(checks.not_checked) == 6


def test_failed_call_is_retried_once_then_stops(monkeypatch):
    run = fake_model(error=True)
    monkeypatch.setattr(extract.subprocess, "run", run)
    with pytest.raises(ExtractError):
        read_claim(ROOT / "claims" / "a")
    assert len(run.calls) == 2


def test_failed_call_leaves_old_facts_untouched(monkeypatch, tmp_path, capsys):
    shutil.copytree(ROOT / "claims", tmp_path / "claims")
    old = tmp_path / "results" / "a" / "facts.json"
    old.parent.mkdir(parents=True)
    old.write_text("old facts")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(extract.subprocess, "run", fake_model(error=True))
    assert cli.main(["extract", "claims/a"]) == 1
    assert old.read_text() == "old facts"
    assert capsys.readouterr().err.count("\n") == 1


def test_invalid_json_and_missing_files_exit_with_one(monkeypatch, tmp_path, capsys):
    bad = tmp_path / "results" / "a" / "facts.json"
    bad.parent.mkdir(parents=True)
    bad.write_text("{not json")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["check", "claims/a"]) == 1
    assert cli.main(["check", "claims/b"]) == 1
    errors = capsys.readouterr().err.splitlines()
    assert errors == ["results/a/facts.json is not valid JSON for this tool.", "results/b/facts.json does not exist."]
