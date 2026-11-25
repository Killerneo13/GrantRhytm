"""Adaptive routing of module 2.

Simplification of the real Digital SAT (which uses Item Response Theory):
share of correct answers in module 1 ≥ threshold → harder module 2, else easier.
"""
from __future__ import annotations

from app.core.config import get_settings


def choose_module2_variant(correct: int, total: int, threshold: float | None = None) -> str:
    if threshold is None:
        threshold = get_settings().adaptive_threshold
    share = correct / total if total else 0.0
    return "harder" if share >= threshold else "easier"
