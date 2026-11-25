from __future__ import annotations

from app.schemas.common import ApiModel


class SkillOut(ApiModel):
    id: int
    code: str
    name: str
    description: str | None
    question_count: int


class DomainOut(ApiModel):
    id: int
    code: str
    name: str
    exam_weight: float
    question_count: int
    skills: list[SkillOut]


class SectionOut(ApiModel):
    id: int
    code: str
    name: str
    question_count: int
    domains: list[DomainOut]
