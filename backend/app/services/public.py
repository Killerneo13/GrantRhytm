"""Public data for the landing page (no login required)."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.schemas.public import PublicOverview, SatDate, SatDatesOut, TopicCard

# Месяцы, в которые SAT обычно проводится. Точные даты каждый год публикует College Board.
TYPICAL_SAT_MONTHS = (3, 5, 6, 8, 10, 11, 12)

TOPICS_SQL = """
SELECT l.slug, l.title, l.glyph, l.summary, sec.code AS section_code, sk.code AS skill_code,
       count(DISTINCT lq.question_id) + 0 AS lesson_questions,
       (SELECT count(*) FROM questions q WHERE q.skill_id = l.skill_id AND q.is_active) AS skill_questions,
       stats.accuracy_pct, stats.learners
  FROM lessons l
  LEFT JOIN skills sk   ON sk.id = l.skill_id
  LEFT JOIN domains d   ON d.id = sk.domain_id
  LEFT JOIN sections sec ON sec.id = d.section_id
  LEFT JOIN lesson_questions lq ON lq.lesson_id = l.id
  LEFT JOIN LATERAL (
        SELECT round(100.0 * avg(a.is_correct::int), 1) AS accuracy_pct, count(DISTINCT a.user_id) AS learners
          FROM question_attempts a
          JOIN questions q ON q.id = a.question_id
         WHERE (q.skill_id = l.skill_id
                OR (l.skill_id IS NULL AND q.id IN (SELECT question_id FROM lesson_questions WHERE lesson_id = l.id)))
           AND num_nonnulls(a.selected_label, a.spr_response) = 1
  ) stats ON true
 WHERE l.is_published
 GROUP BY l.id, sec.code, sk.code, stats.accuracy_pct, stats.learners
 ORDER BY l.sort_order
"""


def overview(db: Session) -> PublicOverview:
    settings = get_settings()
    counts = db.execute(text("""
        SELECT (SELECT count(*) FROM questions WHERE is_active) AS questions,
               (SELECT count(*) FROM vocab_words) AS words,
               (SELECT count(*) FROM users WHERE role = 'student' AND is_active) AS students,
               (SELECT count(*) FROM question_attempts) AS answers
    """)).mappings().one()
    topics = [
        TopicCard(slug=r["slug"], title=r["title"], glyph=r["glyph"], summary=r["summary"],
                  section_code=r["section_code"] or "MATH", skill_code=r["skill_code"],
                  question_count=r["skill_questions"] if r["skill_code"] else r["lesson_questions"],
                  accuracy_pct=float(r["accuracy_pct"]) if r["accuracy_pct"] is not None else None,
                  learners=r["learners"] or 0)
        for r in db.execute(text(TOPICS_SQL)).mappings()
    ]
    return PublicOverview(app_name=settings.app_name, tagline=settings.app_tagline, topics=topics, **counts)


def first_saturday(year: int, month: int) -> date:
    day = date(year, month, 1)
    return day + timedelta(days=(5 - day.weekday()) % 7)


def upcoming_sat_dates(today: date, count: int = 5) -> SatDatesOut:
    dates: list[SatDate] = []
    year, month = today.year, today.month
    while len(dates) < count:
        if month in TYPICAL_SAT_MONTHS:
            candidate = first_saturday(year, month)
            if candidate > today:
                dates.append(SatDate(date=candidate, label=f"{candidate:%b} {candidate.day}, {candidate.year}"))
        month += 1
        if month > 12:
            year, month = year + 1, 1
    return SatDatesOut(dates=dates, note="Typical test dates (first Saturday of SAT months). "
                                         "Confirm the official schedule on the College Board website.")
