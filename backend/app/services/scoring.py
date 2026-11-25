"""Score prediction and the score calculator.

All numbers are approximate — NOT the official College Board scale.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.adaptive import choose_module2_variant

PREDICTION_MARGIN = 40
MIN_SECTION_ATTEMPTS = 5
# Полноразмерный Digital SAT: вопросов в модуле.
FULL_MODULE_SIZE = {"RW": 27, "MATH": 22}


@dataclass
class Prediction:
    source: str               # "test" | "accuracy" | "none"
    rw: int | None
    math: int | None
    total: int | None
    low: int | None
    high: int | None
    test_attempt_id: int | None = None


def scaled_score(db: Session, section_code: str, variant: str, percent: float) -> int:
    return db.execute(
        text("SELECT fn_scaled_score((SELECT id FROM sections WHERE code = :code), "
             "CAST(:variant AS sat.module_variant), CAST(:percent AS numeric))"),
        {"code": section_code, "variant": variant, "percent": percent},
    ).scalar_one()


def _with_range(source: str, rw: int | None, math: int | None, attempt_id: int | None = None) -> Prediction:
    if rw is None or math is None:
        return Prediction(source if (rw or math) else "none", rw, math, None, None, None, attempt_id)
    total = rw + math
    return Prediction(source, rw, math, total,
                      max(400, total - PREDICTION_MARGIN), min(1600, total + PREDICTION_MARGIN), attempt_id)


def predict_score(db: Session, user_id: int) -> Prediction:
    """1) the latest finished mock test, or 2) difficulty-weighted accuracy per section → same scale."""
    test = db.execute(
        text("SELECT id, rw_scaled, math_scaled FROM test_attempts "
             "WHERE user_id = :uid AND status = 'finished' ORDER BY finished_at DESC LIMIT 1"),
        {"uid": user_id},
    ).mappings().first()
    if test:
        return _with_range("test", test["rw_scaled"], test["math_scaled"], test["id"])

    rows = db.execute(
        text("SELECT section_code, attempts, weighted_accuracy_pct FROM v_user_skill_accuracy "
             "WHERE user_id = :uid AND level = 'section'"),
        {"uid": user_id},
    ).mappings().all()
    by_section: dict[str, int | None] = {"RW": None, "MATH": None}
    for row in rows:
        if row["attempts"] < MIN_SECTION_ATTEMPTS:
            continue
        percent = float(row["weighted_accuracy_pct"])
        variant = choose_module2_variant(round(percent), 100)
        by_section[row["section_code"]] = scaled_score(db, row["section_code"], variant, percent)
    return _with_range("accuracy", by_section["RW"], by_section["MATH"])


@dataclass
class SectionEstimate:
    section: str
    module1_correct: int
    module2_correct: int
    module_size: int
    variant: str
    percent: float
    scaled: int


def estimate_section(db: Session, section: str, m1: int, m2: int, variant: str | None = None) -> SectionEstimate:
    size = FULL_MODULE_SIZE[section]
    variant = variant or choose_module2_variant(m1, size)
    percent = 100.0 * (m1 + m2) / (2 * size)
    return SectionEstimate(section, m1, m2, size, variant, round(percent, 1),
                           scaled_score(db, section, variant, percent))
