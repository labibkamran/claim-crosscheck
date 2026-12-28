"""Pydantic models for the facts, checks, expected results and score that the commands save as JSON."""

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

FieldName = Literal[
    "date_of_loss",
    "photo_date",
    "approval_date",
    "invoice_date",
    "coverage_start",
    "coverage_end",
    "contractor_license",
    "covered_room",
    "billed_room",
    "line_amount",
    "invoice_total",
]
FIELD_NAMES = list(get_args(FieldName))


class Strict(BaseModel):
    """Base model that refuses unknown keys."""

    model_config = ConfigDict(extra="forbid")


class Fact(Strict):
    """One value stated in a document, with the line it came from."""

    field: FieldName
    value: str
    document: str
    line: int
    quote: str


class DroppedFact(Fact):
    """A fact that failed the quote check, with the reason."""

    reason: str


class FactsFile(Strict):
    """Everything read from one claim's documents."""

    claim: str
    model: str
    read_on: str
    facts: list[Fact]
    dropped: list[DroppedFact] = []


class Source(Strict):
    """One document and the lines in it that a flag points to."""

    document: str
    lines: list[int]


class Flag(Strict):
    """A contradiction found by one rule, with exactly two sources."""

    rule: str
    reason: str
    sources: list[Source] = Field(min_length=2, max_length=2)


class MissingField(Strict):
    """A field a rule needed but could not use."""

    field: str
    document: str
    problem: Literal["missing", "unreadable", "conflicting"] = "missing"


class NotChecked(Strict):
    """A rule that could not run, and why."""

    rule: str
    missing: list[MissingField]


class ChecksFile(Strict):
    """The result of running the six rules on one claim."""

    claim: str
    flags: list[Flag]
    passed: list[str]
    not_checked: list[NotChecked]


class Planted(Strict):
    """A problem planted in a claim on purpose."""

    id: str
    rule: str | None
    note: str
    sources: list[Source]


class Expected(Strict):
    """A claim's title, note and planted problems."""

    claim: str
    title: str
    note: str
    planted: list[Planted]


class Score(Strict):
    """How the flags of all claims compare with the planted problems."""

    planted: int
    caught: int
    missed: list[str]
    false_alarms: int
