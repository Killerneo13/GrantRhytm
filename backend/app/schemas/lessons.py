from __future__ import annotations

from app.schemas.common import ApiModel
from app.schemas.questions import QuestionDetail


class LessonCard(ApiModel):
    slug: str
    title: str
    glyph: str
    summary: str
    section_code: str | None
    skill_code: str | None
    skill_name: str | None
    question_count: int
    solved: int
    skill_accuracy_pct: float | None


class LessonOut(LessonCard):
    content_md: str
    why_md: str | None
    questions: list[QuestionDetail]
    prev_slug: str | None
    next_slug: str | None
