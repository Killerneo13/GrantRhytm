"""Builds the WHERE part of Question Bank queries from filter values.

All user input goes into bind parameters (:name). Only fixed SQL fragments
from this file are concatenated, so there is no way to inject SQL.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.questions import Difficulty, QuestionStatus, Source

# Последняя отвеченная попытка пользователя по вопросу (тот же смысл, что в v_user_question_last_attempt,
# но через LATERAL — так планировщик использует индекс ix_question_attempts_user_question).
LAST_ATTEMPT_JOIN = """
LEFT JOIN LATERAL (
    SELECT a.is_correct
      FROM question_attempts a
     WHERE a.user_id = :user_id
       AND a.question_id = q.id
       AND num_nonnulls(a.selected_label, a.spr_response) = 1
     ORDER BY a.created_at DESC, a.id DESC
     LIMIT 1
) la ON true
LEFT JOIN bookmarks b ON b.user_id = :user_id AND b.question_id = q.id
"""

BASE_FROM = """
FROM questions q
JOIN skills sk    ON sk.id = q.skill_id
JOIN domains d    ON d.id = sk.domain_id
JOIN sections sec ON sec.id = d.section_id
""" + LAST_ATTEMPT_JOIN


class QuestionFilters(BaseModel):
    """Filters of the Question Bank (also stored in practice_sessions.filters)."""

    section: str | None = Field(default=None, description="RW or MATH")
    domain: str | None = Field(default=None, description="domain code, e.g. INI")
    skills: list[str] = Field(default_factory=list, description="skill codes, e.g. BOU, WIC")
    difficulty: list[Difficulty] = Field(default_factory=list)
    status: QuestionStatus = "all"
    source: Source | None = None
    q: str | None = Field(default=None, max_length=200, description="full-text search or question ID")

    def to_jsonb(self) -> dict[str, Any]:
        return self.model_dump(exclude_defaults=True)


@dataclass
class WhereClause:
    sql: str
    params: dict[str, Any] = field(default_factory=dict)
    has_search: bool = False


def build_where(filters: QuestionFilters, user_id: int, include_inactive: bool = False) -> WhereClause:
    parts: list[str] = [] if include_inactive else ["q.is_active"]
    params: dict[str, Any] = {"user_id": user_id}

    if filters.section:
        parts.append("sec.code = :section")
        params["section"] = filters.section.upper()
    if filters.domain:
        parts.append("d.code = :domain")
        params["domain"] = filters.domain.upper()
    if filters.skills:
        parts.append("sk.code = ANY(:skills)")
        params["skills"] = [s.upper() for s in filters.skills]
    if filters.difficulty:
        parts.append("q.difficulty = ANY(CAST(:difficulty AS sat.difficulty_level[]))")
        params["difficulty"] = list(filters.difficulty)
    if filters.source:
        parts.append("q.source = CAST(:source AS sat.question_source)")
        params["source"] = filters.source

    status_sql = {
        "unattempted": "la.is_correct IS NULL",
        "correct": "la.is_correct IS TRUE",
        "incorrect": "la.is_correct IS FALSE",
        "bookmarked": "b.user_id IS NOT NULL",
    }.get(filters.status)
    if status_sql:
        parts.append(status_sql)

    has_search = bool(filters.q and filters.q.strip())
    if has_search:
        term = filters.q.strip()
        # Текст → полнотекстовый поиск; число → id; иначе ещё и префикс external_id (QD-BOU-01, a1b2c3…).
        parts.append("(q.search_tsv @@ websearch_to_tsquery('english', :q)"
                     " OR q.external_id ILIKE :q_prefix OR q.id = :q_id)")
        params["q"] = term
        params["q_prefix"] = term.replace("%", r"\%").replace("_", r"\_") + "%"
        params["q_id"] = int(term) if term.isdigit() and len(term) < 18 else -1

    return WhereClause(" AND ".join(parts) if parts else "true", params, has_search)


ORDER_BY = {
    "id": "q.id ASC",
    "-id": "q.id DESC",
    "difficulty": "q.difficulty ASC, q.id ASC",
    "-difficulty": "q.difficulty DESC, q.id ASC",
    "skill": "sk.sort_order ASC, q.difficulty ASC, q.id ASC",
    "accuracy": "st.accuracy_pct ASC NULLS LAST, q.id ASC",
    "-accuracy": "st.accuracy_pct DESC NULLS LAST, q.id ASC",
    "relevance": "ts_rank(q.search_tsv, websearch_to_tsquery('english', :q)) DESC, q.id ASC",
}


def order_by(sort: str, has_search: bool) -> str:
    if sort == "relevance" and not has_search:
        sort = "id"
    return ORDER_BY.get(sort, ORDER_BY["id"])
