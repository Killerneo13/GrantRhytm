from __future__ import annotations

from datetime import date

from app.schemas.common import ApiModel


class TopicCard(ApiModel):
    slug: str
    title: str
    glyph: str
    summary: str
    section_code: str | None
    skill_code: str | None
    question_count: int
    accuracy_pct: float | None
    learners: int


class PublicOverview(ApiModel):
    app_name: str
    tagline: str
    questions: int
    words: int
    students: int
    answers: int
    topics: list[TopicCard]


class SatDate(ApiModel):
    date: date
    label: str


class SatDatesOut(ApiModel):
    dates: list[SatDate]
    note: str
