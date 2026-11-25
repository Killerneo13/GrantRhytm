from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import ApiModel
from app.schemas.practice import Reveal
from app.schemas.questions import ChoiceOut, QuestionDetail, SkillRef

TestStatus = Literal["in_progress", "on_break", "finished", "abandoned"]


class SectionPlan(ApiModel):
    code: str
    name: str
    questions: int = Field(description="module 1 + one module 2")
    minutes: int


class MockTestOut(ApiModel):
    id: int
    title: str
    slug: str
    description: str | None
    break_sec: int
    sections: list[SectionPlan]
    total_questions: int
    total_minutes: int
    active_attempt_id: int | None
    last_total: int | None
    attempts_finished: int


class ModuleQuestion(ApiModel):
    position: int
    question: QuestionDetail


class SavedAnswer(ApiModel):
    question_id: int
    selected_label: str | None
    spr_response: str | None
    is_flagged: bool


class CurrentModule(ApiModel):
    module_attempt_id: int
    section_code: str
    section_name: str
    module_no: int
    variant: str
    index: int = Field(description="1-based number of this module in the whole test")
    total_modules: int
    time_limit_sec: int
    remaining_sec: int
    started_at: datetime
    questions: list[ModuleQuestion]
    answers: list[SavedAnswer]


class BreakInfo(ApiModel):
    remaining_sec: int
    total_sec: int
    next_section: str


class CurrentOut(ApiModel):
    attempt_id: int
    mock_test_id: int
    title: str
    status: TestStatus
    stage: Literal["module", "break", "finished"]
    module: CurrentModule | None
    break_info: BreakInfo | None


class TestAnswerIn(ApiModel):
    question_id: int
    selected_label: Literal["A", "B", "C", "D"] | None = None
    spr_response: str | None = Field(default=None, max_length=20)
    is_flagged: bool = False
    time_spent_ms: int = Field(default=0, ge=0, le=3 * 60 * 60 * 1000, description="time since the previous save")


class TestAnswerOut(ApiModel):
    saved: bool
    answered: int
    flagged: int
    remaining_sec: int


class SubmitModuleIn(ApiModel):
    module_attempt_id: int


class SubmitModuleOut(ApiModel):
    next: Literal["module", "break", "finished"]
    module2_variant: str | None = None
    current: CurrentOut


class ModuleSummary(ApiModel):
    module_no: int
    variant: str
    correct: int
    total: int
    time_used_sec: int
    time_limit_sec: int


class DomainScore(ApiModel):
    code: str
    name: str
    correct: int
    total: int


class SectionReport(ApiModel):
    code: str
    name: str
    scaled: int
    correct: int
    total: int
    modules: list[ModuleSummary]
    domains: list[DomainScore]


class ReportQuestion(ApiModel):
    section_code: str
    module_no: int
    variant: str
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
    is_flagged: bool
    time_spent_ms: int
    reveal: Reveal


class ReportOut(ApiModel):
    attempt_id: int
    title: str
    started_at: datetime
    finished_at: datetime
    rw_scaled: int
    math_scaled: int
    total_scaled: int
    note: str = "Approximate estimate, not an official College Board score"
    sections: list[SectionReport]
    questions: list[ReportQuestion]


class AttemptHistoryItem(ApiModel):
    id: int
    mock_test_id: int
    title: str
    status: TestStatus
    started_at: datetime
    finished_at: datetime | None
    rw_scaled: int | None
    math_scaled: int | None
    total_scaled: int | None


class ScoreEstimateIn(ApiModel):
    rw_module1: int = Field(ge=0, le=27)
    rw_module2: int = Field(ge=0, le=27)
    math_module1: int = Field(ge=0, le=22)
    math_module2: int = Field(ge=0, le=22)
    rw_variant: Literal["auto", "easier", "harder"] = "auto"
    math_variant: Literal["auto", "easier", "harder"] = "auto"


class SectionEstimateOut(ApiModel):
    section: str
    module1_correct: int
    module2_correct: int
    module_size: int
    variant: str
    percent: float
    scaled: int


class ScoreEstimateOut(ApiModel):
    rw: SectionEstimateOut
    math: SectionEstimateOut
    total: int
    low: int
    high: int
    threshold: float
    note: str = "Approximate estimate, not an official College Board score"
