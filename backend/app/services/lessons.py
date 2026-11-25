"""Lessons: rule (content_md), practice questions, traps (why_md)."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.models import User
from app.schemas.lessons import LessonCard, LessonOut
from app.services import questions as question_service

LESSONS_SQL = """
SELECT l.id, l.slug, l.title, l.glyph, l.summary, l.content_md, l.why_md, l.sort_order,
       coalesce(sec.code, 'MATH') AS section_code, sk.code AS skill_code, sk.name AS skill_name,
       (SELECT count(*) FROM lesson_questions lq WHERE lq.lesson_id = l.id) AS question_count,
       (SELECT count(*) FROM lesson_questions lq
          JOIN v_user_question_last_attempt la ON la.question_id = lq.question_id AND la.user_id = :uid
         WHERE lq.lesson_id = l.id AND la.is_correct) AS solved,
       (SELECT v.accuracy_pct FROM v_user_skill_accuracy v
         WHERE v.user_id = :uid AND v.level = 'skill' AND v.skill_id = l.skill_id) AS skill_accuracy_pct
  FROM lessons l
  LEFT JOIN skills sk    ON sk.id = l.skill_id
  LEFT JOIN domains d    ON d.id = sk.domain_id
  LEFT JOIN sections sec ON sec.id = d.section_id
 WHERE l.is_published
 ORDER BY l.sort_order
"""


def _card(r) -> LessonCard:
    return LessonCard(**{k: r[k] for k in LessonCard.model_fields if k != "skill_accuracy_pct"},
                      skill_accuracy_pct=float(r["skill_accuracy_pct"]) if r["skill_accuracy_pct"] is not None else None)


def list_lessons(db: Session, user: User) -> list[LessonCard]:
    return [_card(r) for r in db.execute(text(LESSONS_SQL), {"uid": user.id}).mappings()]


def get_lesson(db: Session, user: User, slug: str) -> LessonOut:
    rows = db.execute(text(LESSONS_SQL), {"uid": user.id}).mappings().all()
    index = next((i for i, r in enumerate(rows) if r["slug"] == slug), None)
    if index is None:
        raise NotFound(f"Lesson '{slug}' not found")
    r = rows[index]
    ids = db.execute(text("SELECT question_id FROM lesson_questions WHERE lesson_id = :l ORDER BY position"),
                     {"l": r["id"]}).scalars().all()
    questions = [question_service.question_detail(db, user.id, qid) for qid in ids]
    return LessonOut(**_card(r).model_dump(), content_md=r["content_md"], why_md=r["why_md"], questions=questions,
                     prev_slug=rows[index - 1]["slug"] if index > 0 else None,
                     next_slug=rows[index + 1]["slug"] if index + 1 < len(rows) else None)
