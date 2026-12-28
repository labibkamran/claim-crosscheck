"""Shared helpers for the tests: load hand-typed facts and change one of them."""

import json
from pathlib import Path

from claim_crosscheck.models import Expected, FactsFile

ROOT = Path(__file__).resolve().parent.parent


def hand_facts(claim):
    """Load the facts typed by hand for one claim."""
    return FactsFile.model_validate_json((ROOT / "tests" / "facts" / f"{claim}.json").read_text()).facts


def expected(claim):
    """Load a claim's expected.json."""
    return Expected.model_validate(json.loads((ROOT / "claims" / claim / "expected.json").read_text()))


def change(facts, field, value, document=None):
    """Return a copy of facts with every value of one field replaced."""
    return [
        fact.model_copy(update={"value": value})
        if fact.field == field and document in (None, fact.document)
        else fact
        for fact in facts
    ]


def without(facts, field, document=None):
    """Return a copy of facts with one field removed."""
    return [fact for fact in facts if not (fact.field == field and document in (None, fact.document))]
