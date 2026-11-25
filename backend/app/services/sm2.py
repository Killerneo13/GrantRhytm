"""SM-2 spaced repetition (SuperMemo 2), as described in docs/10-algorithms.md.

Grades from the flashcard buttons: Again = 1, Hard = 3, Good = 4, Easy = 5.
  * q < 3  → repetitions = 0, interval = 1 day (the word is learned again);
  * q ≥ 3  → intervals 1 → 6 → round(previous interval × EF);
  * EF := EF + (0.1 − (5 − q) · (0.08 + (5 − q) · 0.02)), never below 1.3;
  * status = mastered when interval ≥ 21 days.
The interval is computed with the EF from BEFORE this review (as in the original algorithm).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

GRADES = {"again": 1, "hard": 3, "good": 4, "easy": 5}
MIN_EF = 1.3
MASTERED_INTERVAL = 21


@dataclass(frozen=True)
class Sm2State:
    ease_factor: float = 2.5
    interval_days: int = 0
    repetitions: int = 0


@dataclass(frozen=True)
class Sm2Result:
    ease_factor: float
    interval_days: int
    repetitions: int
    status: str
    due_at: datetime


def _round(value: float) -> int:
    # round() в Python округляет 0.5 к чётному (round(37.5) == 38, но round(2.5) == 2); нам нужно «к большему».
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def new_ease_factor(ef: float, grade: int) -> float:
    d = 5 - grade
    return round(max(MIN_EF, ef + (0.1 - d * (0.08 + d * 0.02))), 2)


def status_for(interval_days: int, repetitions: int) -> str:
    if interval_days >= MASTERED_INTERVAL:
        return "mastered"
    return "learning" if repetitions <= 1 else "review"


def review(state: Sm2State, grade: int, now: datetime) -> Sm2Result:
    if grade not in (0, 1, 2, 3, 4, 5):
        raise ValueError("grade must be between 0 and 5")
    if grade < 3:
        repetitions, interval = 0, 1
    else:
        if state.repetitions == 0:
            interval = 1
        elif state.repetitions == 1:
            interval = 6
        else:
            interval = _round(state.interval_days * state.ease_factor)
        repetitions = state.repetitions + 1
    ef = new_ease_factor(state.ease_factor, grade)
    return Sm2Result(ef, interval, repetitions, status_for(interval, repetitions), now + timedelta(days=interval))
