"""Reads dates, money, license numbers and rooms from fact values, and writes them back for reasons."""

import re
from datetime import datetime
from decimal import Decimal

DATE_FORMATS = [
    (re.compile(r"\d{4}-\d{2}-\d{2}"), "%Y-%m-%d"),
    (re.compile(r"[A-Z][a-z]+ \d{1,2}, \d{4}"), "%B %d, %Y"),
    (re.compile(r"\d{1,2} [A-Z][a-z]+ \d{4}"), "%d %B %Y"),
]
MONEY = re.compile(r"\$?(\d{1,3}(,\d{3})+|\d+)(\.\d{2})?")


def parse_date(value):
    """Return a date for the three accepted formats, or None."""
    text = value.strip()
    for pattern, fmt in DATE_FORMATS:
        if pattern.fullmatch(text):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                return None
    return None


def parse_cents(value):
    """Return an amount like $1,450.00 in whole cents, or None."""
    text = value.strip()
    if not MONEY.fullmatch(text):
        return None
    return int(Decimal(text.replace("$", "").replace(",", "")) * 100)


def license_key(value):
    """Keep only uppercase letters and digits, so SX 771204 equals SX-771204."""
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def room_key(value):
    """Compare rooms ignoring case and outer spaces."""
    return value.strip().lower()


def days(count):
    """Write a number of days, singular for one."""
    return "1 day" if count == 1 else f"{count} days"


def money(cents):
    """Write cents as dollars, like $4,150.00."""
    return f"${cents // 100:,}.{cents % 100:02d}"


def names(items):
    """Join names as A, B and C."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
