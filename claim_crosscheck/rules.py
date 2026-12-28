"""The six rules that compare a claim's facts and give flags, passed rules and rules not checked."""

from claim_crosscheck.models import ChecksFile, Flag, MissingField, NotChecked, Source
from claim_crosscheck.values import (
    days,
    license_key,
    money,
    names,
    parse_cents,
    parse_date,
    room_key,
)

CLAIM_FORM = "claim_form.txt"
PHOTO = "photo_details.txt"
ESTIMATE = "repair_estimate.txt"
INVOICE = "contractor_invoice.txt"
POLICY = "policy_page.txt"

TITLES = {
    "photo_before_loss": "Photo taken before the damage",
    "total_mismatch": "Invoice total does not add up",
    "scope_mismatch": "Rooms billed but not estimated",
    "invoice_before_approval": "Invoice dated before approval",
    "license_mismatch": "License numbers differ",
    "loss_outside_policy": "Damage outside the coverage dates",
}

def source(facts):
    """Point to the lines of facts that all come from one document."""
    return Source(document=facts[0].document, lines=sorted({fact.line for fact in facts}))


class Need:
    """Looks up the facts one rule needs and records each one it cannot use."""

    def __init__(self, facts):
        self.facts = facts
        self.problems = []

    def problem(self, field, document, kind):
        self.problems.append(MissingField(field=field, document=document, problem=kind))

    def many(self, field, document):
        found = [fact for fact in self.facts if fact.field == field and fact.document == document]
        if not found:
            self.problem(field, document, "missing")
        unique = {}
        for fact in found:
            unique.setdefault((fact.line, fact.value.strip()), fact)
        return list(unique.values())

    def one(self, field, document):
        found = self.many(field, document)
        if len({fact.value.strip() for fact in found}) > 1:
            self.problem(field, document, "conflicting")
            return None
        return found[0] if found else None

    def parsed(self, field, document, parse):
        fact = self.one(field, document)
        value = parse(fact.value) if fact else None
        if fact and value is None:
            self.problem(field, document, "unreadable")
        return fact, value


def invoice_lines(need):
    """Look up the room and amount of every priced invoice line and record a line that lacks one of them."""
    rooms = need.many("billed_room", INVOICE)
    amounts = need.many("line_amount", INVOICE)
    named = {fact.line for fact in rooms}
    priced = {fact.line for fact in amounts}
    if rooms and priced - named:
        need.problem("billed_room", INVOICE, "missing")
    if amounts and named - priced:
        need.problem("line_amount", INVOICE, "missing")
    return rooms, amounts


def photo_before_loss(need):
    photo, taken = need.parsed("photo_date", PHOTO, parse_date)
    loss, lost = need.parsed("date_of_loss", CLAIM_FORM, parse_date)
    if need.problems or taken >= lost:
        return None
    gap = days((lost - taken).days)
    return f"The photo is dated {gap} before the damage reported on the claim form.", [photo], [loss]


def total_mismatch(need):
    _, lines = invoice_lines(need)
    total, printed = need.parsed("invoice_total", INVOICE, parse_cents)
    amounts = [parse_cents(fact.value) for fact in lines]
    if None in amounts:
        need.problem("line_amount", INVOICE, "unreadable")
    if need.problems or abs(sum(amounts) - printed) <= 100:
        return None
    reason = f"The lines add up to {money(sum(amounts))}, but the total says {money(printed)}."
    return reason, lines, [total]


def scope_mismatch(need):
    covered = need.many("covered_room", ESTIMATE)
    billed, _ = invoice_lines(need)
    if need.problems:
        return None
    rooms = {}
    for fact in covered:
        rooms.setdefault(room_key(fact.value), fact)
    extra = [fact for fact in billed if room_key(fact.value) not in rooms]
    if not extra:
        return None
    shown = list({room_key(fact.value): fact.value.strip() for fact in extra}.values())
    them = "it" if len(shown) == 1 else "them"
    reason = f"The invoice bills {names(shown)}. The estimate and its signed change orders do not cover {them}."
    return reason, list(rooms.values()), extra


def invoice_before_approval(need):
    invoice, billed_on = need.parsed("invoice_date", INVOICE, parse_date)
    approval, approved_on = need.parsed("approval_date", ESTIMATE, parse_date)
    if need.problems or billed_on >= approved_on:
        return None
    gap = days((approved_on - billed_on).days)
    return f"The invoice is dated {gap} before the estimate was approved.", [invoice], [approval]


def license_mismatch(need):
    estimate = need.one("contractor_license", ESTIMATE)
    invoice = need.one("contractor_license", INVOICE)
    if need.problems or license_key(estimate.value) == license_key(invoice.value):
        return None
    reason = f"The estimate gives {estimate.value.strip()} and the invoice gives {invoice.value.strip()}."
    return reason, [estimate], [invoice]


def loss_outside_policy(need):
    start, starts_on = need.parsed("coverage_start", POLICY, parse_date)
    end, ends_on = need.parsed("coverage_end", POLICY, parse_date)
    loss, lost = need.parsed("date_of_loss", CLAIM_FORM, parse_date)
    if need.problems:
        return None
    if lost < starts_on:
        return f"The damage happened {days((starts_on - lost).days)} before coverage started.", [start], [loss]
    if lost > ends_on:
        return f"The damage happened {days((lost - ends_on).days)} after coverage ended.", [end], [loss]
    return None


RULES = [
    photo_before_loss,
    total_mismatch,
    scope_mismatch,
    invoice_before_approval,
    license_mismatch,
    loss_outside_policy,
]


def check(claim, facts):
    """Run the six rules in order on one claim's facts."""
    result = ChecksFile(claim=claim, flags=[], passed=[], not_checked=[])
    for rule in RULES:
        need = Need(facts)
        found = rule(need)
        if need.problems:
            result.not_checked.append(NotChecked(rule=rule.__name__, missing=need.problems))
        elif found:
            reason, first, second = found
            result.flags.append(Flag(rule=rule.__name__, reason=reason, sources=[source(first), source(second)]))
        else:
            result.passed.append(rule.__name__)
    return result
