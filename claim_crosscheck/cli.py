"""Command-line tool with four commands: extract, check, score and build."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from claim_crosscheck.extract import DOCUMENTS, ExtractError, read_claim
from claim_crosscheck.models import ChecksFile, Expected, FactsFile, Score
from claim_crosscheck.rules import TITLES, check

CLAIMS = Path("claims")
RESULTS = Path("results")
DATA = Path("site") / "data.json"
MISSED_TITLES = {"A7": "Different fittings"}


class CommandError(Exception):
    """A problem that ends a command with one plain sentence."""


def load(path, model):
    """Read a saved JSON file into a model."""
    try:
        return model.model_validate_json(path.read_text())
    except ValidationError as error:
        raise CommandError(f"{path} is not valid JSON for this tool.") from error


def save(path, text):
    """Write a file, creating its folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def claim_folders():
    """The claim folders, in order."""
    return sorted(folder for folder in CLAIMS.iterdir() if (folder / "expected.json").is_file())


def run_extract(folder):
    facts = read_claim(folder)
    save(RESULTS / folder.name / "facts.json", facts.model_dump_json(indent=2) + "\n")
    print(f"Read {len(facts.facts)} facts from {folder} and dropped {len(facts.dropped)}.")


def run_check(folder):
    facts = load(RESULTS / folder.name / "facts.json", FactsFile)
    checks = check(folder.name, facts.facts)
    save(RESULTS / folder.name / "checks.json", checks.model_dump_json(indent=2) + "\n")
    print(f"{len(checks.flags)} flags, {len(checks.passed)} passed, {len(checks.not_checked)} not checked.")


def score(pairs):
    """Compare each claim's flags with its planted problems."""
    planted, caught, missed, false_alarms = 0, 0, [], 0
    for expected, checks in pairs:
        matched = set()
        for problem in expected.planted:
            planted += 1
            hits = [index for index, flag in enumerate(checks.flags)
                    if flag.rule == problem.rule and flag.sources == problem.sources]
            if hits:
                caught += 1
                matched.add(hits[0])
            else:
                missed.append(problem.id)
        false_alarms += len(checks.flags) - len(matched)
    return Score(planted=planted, caught=caught, missed=missed, false_alarms=false_alarms)


def run_score():
    pairs = [
        (load(folder / "expected.json", Expected), load(RESULTS / folder.name / "checks.json", ChecksFile))
        for folder in claim_folders()
    ]
    result = score(pairs)
    save(RESULTS / "score.json", result.model_dump_json(indent=2) + "\n")
    missed = f" ({', '.join(result.missed)})" if result.missed else ""
    print(f"Planted problems: {result.planted}  Caught: {result.caught}  "
          f"Missed: {len(result.missed)}{missed}  False alarms: {result.false_alarms}")


def build_claim(folder, missed):
    expected = load(folder / "expected.json", Expected)
    checks = load(RESULTS / folder.name / "checks.json", ChecksFile)
    documents = [
        {"name": name, "label": label, "lines": (folder / name).read_text().splitlines()}
        for name, label in DOCUMENTS.items()
    ]
    return {
        "claim": expected.claim,
        "title": expected.title,
        "note": expected.note,
        "documents": documents,
        "flags": [flag.model_dump() for flag in checks.flags],
        "passed": checks.passed,
        "not_checked": [item.model_dump() for item in checks.not_checked],
        "missed": [
            {
                "id": problem.id,
                "title": MISSED_TITLES.get(problem.id) or TITLES[problem.rule],
                "note": problem.note,
                "sources": [source.model_dump() for source in problem.sources],
            }
            for problem in expected.planted
            if problem.id in missed
        ],
    }


def build_data():
    """Everything the page shows, collected from the saved files."""
    result = load(RESULTS / "score.json", Score)
    facts = [load(RESULTS / folder.name / "facts.json", FactsFile) for folder in claim_folders()]
    return {
        "model": ", ".join(dict.fromkeys(item.model for item in facts)),
        "read_on": ", ".join(dict.fromkeys(item.read_on for item in facts)),
        "score": result.model_dump(),
        "titles": TITLES,
        "claims": [build_claim(folder, result.missed) for folder in claim_folders()],
    }


def run_build():
    save(DATA, json.dumps(build_data(), indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {DATA}.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="claim-crosscheck", description="Find contradictions in a claim file.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("extract", help="read the documents with the model").add_argument("claim", type=Path)
    commands.add_parser("check", help="compare the saved facts").add_argument("claim", type=Path)
    commands.add_parser("score", help="compare all flags with expected.json")
    commands.add_parser("build", help="write site/data.json")
    args = parser.parse_args(argv)
    try:
        if args.command == "extract":
            run_extract(args.claim)
        elif args.command == "check":
            run_check(args.claim)
        elif args.command == "score":
            run_score()
        else:
            run_build()
    except FileNotFoundError as error:
        print(f"{error.filename} does not exist.", file=sys.stderr)
        return 1
    except (CommandError, ExtractError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0
