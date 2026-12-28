"""Reads each claim document with the claude command and keeps only facts whose quote is on the stated line."""

import json
import subprocess
from datetime import date
from importlib.resources import files

from pydantic import ValidationError

from claim_crosscheck.models import FIELD_NAMES, DroppedFact, Fact, FactsFile

DOCUMENTS = {
    "claim_form.txt": "Claim form",
    "photo_details.txt": "Photo details",
    "repair_estimate.txt": "Repair estimate",
    "contractor_invoice.txt": "Contractor invoice",
    "policy_page.txt": "Policy page",
}
TIMEOUT = 180
SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field": {"type": "string", "enum": FIELD_NAMES},
                    "value": {"type": "string"},
                    "line": {"type": "integer"},
                    "quote": {"type": "string"},
                },
                "required": ["field", "value", "line", "quote"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["facts"],
    "additionalProperties": False,
}


class ExtractError(Exception):
    """The model could not read a document."""


def command():
    """The claude command, as a list of arguments, that reads one document."""
    prompt = files("claim_crosscheck").joinpath("prompt.txt").read_text()
    return [
        "claude", "-p", "--model", "sonnet", "--tools", "", "--setting-sources", "",
        "--strict-mcp-config", "--no-session-persistence", "--system-prompt", prompt,
        "--output-format", "json", "--json-schema", json.dumps(SCHEMA),
    ]


def numbered(name, lines):
    """The text sent on stdin: the file name, a blank line, then each line with its number."""
    return f"{name}\n\n" + "".join(f"{number}: {line}\n" for number, line in enumerate(lines, 1))


def call_model(text):
    """Run the model once, retry once, and return its reply."""
    for _ in range(2):
        try:
            done = subprocess.run(command(), check=False, input=text, capture_output=True, text=True, timeout=TIMEOUT)
            reply = json.loads(done.stdout)
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
            continue
        if isinstance(reply, dict) and not reply.get("is_error") and isinstance(reply.get("structured_output"), dict):
            return reply
    raise ExtractError("The claude command failed twice. Check that it is installed and signed in.")


def squash(text):
    """Collapse repeated spaces."""
    return " ".join(text.split())


def verify(fact, lines):
    """Return why a fact fails the quote check, or None if it passes."""
    if not 1 <= fact.line <= len(lines):
        return "The line number is outside the document."
    quote = squash(fact.quote)
    if not quote or quote not in squash(lines[fact.line - 1]):
        return "The quote is not on that line."
    value = squash(fact.value)
    if not value or value not in quote:
        return "The value is not inside the quote."
    return None


def read_document(folder, name):
    """Read one document with the model and split its facts into kept and dropped."""
    lines = (folder / name).read_text().splitlines()
    reply = call_model(numbered(name, lines))
    kept, dropped = [], []
    try:
        for item in reply["structured_output"].get("facts", []):
            fact = Fact(document=name, **item)
            reason = verify(fact, lines)
            if reason:
                dropped.append(DroppedFact(**fact.model_dump(), reason=reason))
            else:
                kept.append(fact)
    except (TypeError, ValidationError) as error:
        raise ExtractError(f"The model gave facts in the wrong shape for {name}.") from error
    return kept, dropped, list(reply.get("modelUsage", {}))


def read_claim(folder):
    """Read all five documents of one claim folder."""
    facts, dropped, models = [], [], []
    for name in DOCUMENTS:
        kept, lost, used = read_document(folder, name)
        facts += kept
        dropped += lost
        models += [model for model in used if model not in models]
    return FactsFile(
        claim=folder.name,
        model=", ".join(models),
        read_on=date.today().isoformat(),
        facts=facts,
        dropped=dropped,
    )
