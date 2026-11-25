"""Checking student-produced responses (SPR) for Math grid-in questions.

Normalisation: spaces are ignored, '.5' == '0.5', '1/2' == '0.5', the unicode
minus '−' works like '-', '1,500' == '1500'. A long decimal may be truncated or
rounded (like on the real test): '.333' and '.3333' are accepted for '1/3'
when the response has at least 3 decimal places.
"""
from __future__ import annotations

import re
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from fractions import Fraction

FRACTION_RE = re.compile(r"^([+-]?\d+)/(\d+)$")
DECIMAL_RE = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)$")
THOUSANDS_RE = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d*)?$")


def clean(raw: str) -> str:
    value = raw.strip().replace(" ", "").replace("−", "-")
    if THOUSANDS_RE.match(value):
        value = value.replace(",", "")
    return value


def to_number(raw: str) -> Fraction | None:
    """Exact rational value of a response, or None if it is not a number."""
    value = clean(raw)
    match = FRACTION_RE.match(value)
    if match:
        denominator = int(match.group(2))
        return Fraction(int(match.group(1)), denominator) if denominator else None
    if DECIMAL_RE.match(value):
        try:
            return Fraction(Decimal(value))
        except InvalidOperation:
            return None
    return None


def decimal_places(raw: str) -> int:
    value = clean(raw)
    return len(value.split(".", 1)[1]) if "." in value else 0


def _approximates(response: str, response_value: Fraction, answer: Fraction) -> bool:
    places = decimal_places(response)
    if places < 3:
        return False
    exact = Decimal(answer.numerator) / Decimal(answer.denominator)
    quantum = Decimal(1).scaleb(-places)
    candidates = {exact.quantize(quantum, rounding=ROUND_DOWN), exact.quantize(quantum, rounding=ROUND_HALF_UP)}
    return Decimal(response_value.numerator) / Decimal(response_value.denominator) in candidates


def is_correct(response: str | None, accepted: list[str] | None) -> bool:
    if not response or not accepted:
        return False
    response_value = to_number(response)
    for answer in accepted:
        answer_value = to_number(answer)
        if response_value is not None and answer_value is not None:
            if response_value == answer_value or _approximates(response, response_value, answer_value):
                return True
        elif clean(response).lower() == clean(answer).lower():
            return True
    return False
