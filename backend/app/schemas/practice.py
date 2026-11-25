from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from app.schemas.common import ApiModel
from app.schemas.questions import ChoiceOut, ChoiceResult, QuestionDetail, SkillRef
from app.services.question_filters import QuestionFilters

Mode = Literal["practice", "timed", "mistakes_review"]


class PracticeCreateIn(ApiModel):
    filters: QuestionFilters = Field(default_factory=QuestionFilters)
    count: int = Field(default=10, ge=1, le=50)
    mode: Literal["practice", "timed"] = "practice"
    time_limit_sec: int | None = Field(default=None, ge=60, le=4 * 3600)
    question_ids: list[int] | None = Field(default=None, max_length=50,
                                           description="exact questions (e.g. 'Retry incorrect'); filters are ignored")

    @model_validator(mode="after")
    def timed_needs_limit(self) -> "PracticeCreateIn":
        if self.mode == "timed" and self.time_limit_sec is None:
            self.time_limit_sec = self.count * 90  # по умолчанию 1,5 минуты на вопрос
        if self.mode == "practice":
            self.time_limit_sec = None
        return self


class MistakesSessionIn(ApiModel):
    skills: list[str] = Field(default_factory=list)
    count: int = Field(default=10, ge=1, le=50)


class SessionAnswerIn(ApiModel):
    question_id: int
    selected_label: Literal["A", "B", "C", "D"] | None = None
    spr_response: str | None = Field(default=None, max_length=20)
    time_spent_ms: int = Field(default=0, ge=0, le=6 * 60 * 60 * 1000)

    @model_validator(mode="after")
    def one_answer(self) -> "SessionAnswerIn":
        if (self.selected_label is None) == (not self.spr_response):
            raise ValueError("send exactly one of selected_label or spr_response")
        return self


class Reveal(ApiModel):
    correct_label: str | None
    accepted_answers: list[str] | None
    explanation_html: str | None
    choices: list[ChoiceResult]


class ItemAnswer(ApiModel):
    selected_label: str | None
    spr_response: str | None
    is_correct: bool | None = Field(description="null while a timed session is running")
    time_spent_ms: int


class SessionItem(ApiModel):
    position: int
    question: QuestionDetail
    answer: ItemAnswer | None
    reveal: Reveal | None


class SessionOut(ApiModel):
    id: int
    mode: Mode
    status: Literal["active", "finished", "abandoned"]
    question_count: int
    answered_count: int
    correct_count: int | None
    time_limit_sec: int | None
    remaining_sec: int | None
    started_at: datetime
    finished_at: datetime | None
    filters: dict[str, Any]
    items: list[SessionItem]


class AnswerResult(ApiModel):
    saved: bool
    is_correct: bool | None
    reveal: Reveal | None
    xp_awarded: int
    answered_count: int
    question_count: int


class ResultItem(ApiModel):
    position: int
    question_id: int
    external_id: str | None
    skill: SkillRef
    difficulty: str
    qtype: str
    source: str
    stimulus_html: str | None
    stem_html: str
    choices: list[ChoiceOut]
    selected_label: str | None
    spr_response: str | None
    is_correct: bool
    answered: bool
    time_spent_ms: int
    reveal: Reveal


class SkillBreakdown(ApiModel):
    code: str
    name: str
    total: int
    correct: int


class SessionResults(ApiModel):
    id: int
    mode: Mode
    status: str
    started_at: datetime
    finished_at: datetime | None
    question_count: int
    answered: int
    correct: int
    percent: float
    total_time_ms: int
    avg_time_ms: int
    xp_earned: int
    by_skill: list[SkillBreakdown]
    items: list[ResultItem]


class MistakeItem(ApiModel):
    question_id: int
    external_id: str | None
    skill: SkillRef
    difficulty: str
    qtype: str
    preview: str
    wrong_attempts: int
    last_attempt_at: datetime
    selected_label: str | None
    spr_response: str | None
