from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from app.schemas.common import ApiModel
from app.schemas.questions import SkillRef


class ImportErrorOut(ApiModel):
    row: int
    field: str | None
    message: str


class ImportReportOut(ApiModel):
    job_id: int | None
    kind: str
    filename: str
    dry_run: bool
    status: str
    rows_total: int
    rows_valid: int
    rows_failed: int
    inserted: int
    updated: int
    columns_found: list[str]
    columns_mapped: dict[str, str | None]
    missing_required: list[str]
    errors: list[ImportErrorOut]
    preview: list[dict[str, Any]]


class ImportJobOut(ApiModel):
    id: int
    kind: str
    filename: str
    is_dry_run: bool
    status: str
    rows_total: int
    rows_inserted: int
    rows_updated: int
    rows_failed: int
    errors: list[dict[str, Any]]
    created_by_name: str | None
    started_at: datetime
    finished_at: datetime | None


class AdminChoiceIn(ApiModel):
    label: Literal["A", "B", "C", "D"]
    content_html: str = Field(min_length=1)
    is_correct: bool = False


class AdminQuestionIn(ApiModel):
    external_id: str | None = Field(default=None, max_length=40)
    skill_code: str
    difficulty: Literal["easy", "medium", "hard"]
    qtype: Literal["mcq", "spr"]
    stimulus_html: str | None = None
    stem_html: str = Field(min_length=1)
    explanation_html: str | None = None
    spr_answers: list[str] | None = None
    source: Literal["collegeboard", "original", "admin"] = "admin"
    is_active: bool = True
    choices: list[AdminChoiceIn] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_kind(self) -> "AdminQuestionIn":
        if self.qtype == "mcq":
            if sorted(c.label for c in self.choices) != ["A", "B", "C", "D"]:
                raise ValueError("a multiple-choice question needs exactly the choices A, B, C and D")
            if sum(c.is_correct for c in self.choices) != 1:
                raise ValueError("exactly one choice must be correct")
            self.spr_answers = None
        else:
            self.spr_answers = [a.strip() for a in (self.spr_answers or []) if a.strip()]
            if not self.spr_answers:
                raise ValueError("an SPR question needs at least one accepted answer")
            self.choices = []
        return self


class AuditEntry(ApiModel):
    id: int
    action: str
    changed_by_name: str | None
    changed_at: datetime
    changes: dict[str, Any]


class AdminQuestionOut(ApiModel):
    id: int
    external_id: str | None
    skill: SkillRef
    difficulty: str
    qtype: str
    stimulus_html: str | None
    stem_html: str
    explanation_html: str | None
    spr_answers: list[str] | None
    source: str
    is_active: bool
    choices: list[AdminChoiceIn]
    attempts: int
    accuracy_pct: float | None
    created_at: datetime
    updated_at: datetime
    audit: list[AuditEntry]


class AdminQuestionRow(ApiModel):
    id: int
    external_id: str | None
    skill: SkillRef
    difficulty: str
    qtype: str
    source: str
    is_active: bool
    preview: str
    attempts: int
    updated_at: datetime


class AdminUserOut(ApiModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    xp: int
    target_score: int | None
    sat_date: date | None
    created_at: datetime
    last_login_at: datetime | None
    answers: int


class AdminUserPatch(ApiModel):
    role: Literal["student", "admin"] | None = None
    is_active: bool | None = None


class DayCount(ApiModel):
    date: date
    answers: int
    active_users: int


class AdminOverview(ApiModel):
    users: int
    students: int
    admins: int
    active_users_7d: int
    questions_active: int
    questions_inactive: int
    words: int
    attempts_7d: int
    sessions_7d: int
    tests_finished_7d: int
    by_day: list[DayCount]
    hardest: list[dict[str, Any]]
    recent_imports: list[ImportJobOut]
    leaderboard_refreshed_at: datetime | None
