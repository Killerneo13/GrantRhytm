"""Weak skills and the study plan.

Formulas (explained with an example in docs/10-algorithms.md):
  * weak skills: skills with ≥ 5 answered attempts, lowest accuracy first;
  * focus priority = (1 − accuracy) × domain exam weight
    (accuracy 0.5 is assumed for skills with fewer than 5 attempts);
  * daily questions = ceil((300 + 4 × score gap) / days left), clamped to 10…60;
  * daily words = ceil(words not mastered / (days left − 7)), clamped to 5…30.
"""
from __future__ import annotations

import math
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.timeutils import local_today
from app.models import User
from app.schemas.stats import FocusSkill, StudyPlanOut, WeakSkill, WeekPlan
from app.services.scoring import predict_score

MIN_ATTEMPTS = 5
DEFAULT_HORIZON_DAYS = 60
PRIOR_ACCURACY = 0.5

SKILL_ACCURACY_SQL = """
SELECT sk.code, sk.name, sk.sort_order, d.name AS domain_name, d.exam_weight, sec.code AS section_code,
       coalesce(v.attempts, 0) AS attempts, v.accuracy_pct
  FROM skills sk
  JOIN domains d    ON d.id = sk.domain_id
  JOIN sections sec ON sec.id = d.section_id
  LEFT JOIN v_user_skill_accuracy v ON v.user_id = :uid AND v.level = 'skill' AND v.skill_id = sk.id
 ORDER BY sk.sort_order
"""


def skill_rows(db: Session, user_id: int) -> list[dict]:
    return [dict(r) for r in db.execute(text(SKILL_ACCURACY_SQL), {"uid": user_id}).mappings()]


def _weak(row: dict) -> WeakSkill:
    return WeakSkill(code=row["code"], name=row["name"], domain_name=row["domain_name"],
                     section_code=row["section_code"], attempts=row["attempts"],
                     accuracy_pct=float(row["accuracy_pct"]) if row["accuracy_pct"] is not None else None)


def weak_skills(db: Session, user_id: int, limit: int = 3) -> tuple[list[WeakSkill], list[WeakSkill]]:
    rows = skill_rows(db, user_id)
    tried = sorted((r for r in rows if r["attempts"] >= MIN_ATTEMPTS),
                   key=lambda r: (float(r["accuracy_pct"]), -r["attempts"]))
    untried = [r for r in rows if r["attempts"] == 0]
    return [_weak(r) for r in tried[:limit]], [_weak(r) for r in untried[:limit]]


def focus_skills(rows: list[dict], limit: int = 5) -> list[FocusSkill]:
    scored = []
    for r in rows:
        accuracy = float(r["accuracy_pct"]) / 100 if r["attempts"] >= MIN_ATTEMPTS else PRIOR_ACCURACY
        priority = round((1 - accuracy) * float(r["exam_weight"]), 4)
        scored.append(FocusSkill(**_weak(r).model_dump(), exam_weight=float(r["exam_weight"]), priority=priority))
    return sorted(scored, key=lambda s: (-s.priority, s.code))[:limit]


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def study_plan(db: Session, user: User) -> StudyPlanOut:
    today = local_today(user.timezone)
    days_left = (user.sat_date - today).days if user.sat_date and user.sat_date > today else None
    horizon = days_left or DEFAULT_HORIZON_DAYS

    prediction = predict_score(db, user.id)
    baseline = prediction.total or user.current_score or 1000
    target = user.target_score or min(1600, baseline + 150)
    gap = max(0, target - baseline)

    daily_questions = _clamp(math.ceil((300 + 4 * gap) / horizon), 10, 60)
    words = db.execute(text(
        "SELECT (SELECT count(*) FROM vocab_words) AS total, "
        "(SELECT count(*) FROM user_word_progress WHERE user_id = :uid AND status = 'mastered') AS mastered"
    ), {"uid": user.id}).mappings().one()
    words_left = words["total"] - words["mastered"]
    daily_words = 0 if words_left == 0 else _clamp(math.ceil(words_left / max(horizon - 7, 1)), 5, 30)

    focus = focus_skills(skill_rows(db, user.id))
    weeks = _weekly_plan(today, horizon, focus, daily_questions, daily_words)
    assumptions = [
        "Score gap = target − current estimate (latest test, otherwise weighted accuracy).",
        "About 4 extra practice questions per point of gap, plus 300 base questions.",
        "All words should be mastered one week before the test.",
        "Focus priority = (1 − accuracy) × domain weight on the exam; skills with < 5 attempts count as 50%.",
    ]
    if days_left is None:
        assumptions.insert(0, f"No SAT date set — the plan assumes {DEFAULT_HORIZON_DAYS} days.")
    return StudyPlanOut(sat_date=user.sat_date, days_left=days_left, horizon_days=horizon, baseline_score=baseline,
                        target_score=target, gap=gap, daily_questions=daily_questions, daily_words=daily_words,
                        words_left=words_left, focus_skills=focus, weeks=weeks, assumptions=assumptions)


def _weekly_plan(today, horizon: int, focus: list[FocusSkill], daily_q: int, daily_w: int) -> list[WeekPlan]:
    weeks_total = max(1, math.ceil(horizon / 7))
    plan: list[WeekPlan] = []
    for week in range(1, min(weeks_total, 12) + 1):
        start = today + timedelta(days=7 * (week - 1))
        end = min(start + timedelta(days=6), today + timedelta(days=horizon))
        is_last = week == weeks_total
        names = [focus[(2 * (week - 1) + i) % len(focus)].name for i in range(2)] if focus else []
        if is_last:
            note = "Final week: review your mistakes, take one last test early in the week, rest the day before."
        elif week % 2 == 0:
            note = "Take a full practice test this week and review every wrong answer."
        else:
            note = "Practice your focus skills in timed sessions and review due words daily."
        plan.append(WeekPlan(week=week, starts_on=start, ends_on=end, focus=names,
                             questions_goal=daily_q * 7, words_goal=daily_w * 7,
                             mock_test=is_last or week % 2 == 0, note=note))
    return plan
