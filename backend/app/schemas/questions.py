from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from app.schemas.common import ApiModel

Difficulty = Literal["easy", "medium", "hard"]
QuestionStatus = Literal["all", "unattempted", "correct", "incorrect", "bookmarked"]
Source = Literal["collegeboard", "original", "admin"]
QuestionSort = Literal["id", "-id", "difficulty", "-difficulty", "accuracy", "-accuracy", "skill", "relevance"]


class SkillRef(ApiModel):
    code: str
    name: str
    domain_code: str
    domain_name: str
    section_code: str


class QuestionListItem(ApiModel):
    id: int
    external_id: str | None
    skill: SkillRef
    difficulty: Difficulty
    qtype: Literal["mcq", "spr"]
    source: Source
    preview: str = Field(description="first characters of the question text, HTML stripped")
    status: Literal["unattempted", "correct", "incorrect"]
    bookmarked: bool
    attempts: int = Field(description="attempts by all users")
    accuracy_pct: float | None = Field(description="share of correct answers by all users")


class ChoiceOut(ApiModel):
    label: str
    content_html: str


class LastAttempt(ApiModel):
    is_correct: bool
    selected_label: str | None
    spr_response: str | None
    attempted_at: datetime


class QuestionDetail(ApiModel):
    """Everything needed to show a question — WITHOUT the correct answer."""

    id: int
    external_id: str | None
    skill: SkillRef
    difficulty: Difficulty
    qtype: Literal["mcq", "spr"]
    source: Source
    stimulus_html: str | None
    stem_html: str
    choices: list[ChoiceOut]
    bookmarked: bool
    note: str | None
    last_attempt: LastAttempt | None


class AnswerIn(ApiModel):
    selected_label: Literal["A", "B", "C", "D"] | None = None
    spr_response: str | None = Field(default=None, max_length=20)
    time_spent_ms: int = Field(default=0, ge=0, le=6 * 60 * 60 * 1000)

    @model_validator(mode="after")
    def one_answer(self) -> "AnswerIn":
        if (self.selected_label is None) == (not self.spr_response):
            raise ValueError("send exactly one of selected_label or spr_response")
        return self


class ChoiceResult(ApiModel):
    label: str
    is_correct: bool


class CheckResult(ApiModel):
    is_correct: bool
    correct_label: str | None
    accepted_answers: list[str] | None
    explanation_html: str | None
    choices: list[ChoiceResult]
    xp_awarded: int
    xp_total: int
    attempts: int
    accuracy_pct: float | None


class NeighborsOut(ApiModel):
    prev_id: int | None
    next_id: int | None
    position: int | None
    total: int


class NoteIn(ApiModel):
    body: str = Field(max_length=5000)


class NoteOut(ApiModel):
    body: str | None
    updated_at: datetime | None


class BookmarkOut(ApiModel):
    bookmarked: bool
