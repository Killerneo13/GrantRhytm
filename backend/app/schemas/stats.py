from __future__ import annotations

from datetime import date, datetime

from app.schemas.common import ApiModel


class PredictionOut(ApiModel):
    source: str
    rw: int | None
    math: int | None
    total: int | None
    low: int | None
    high: int | None
    test_attempt_id: int | None = None
    note: str = "Approximate estimate, not an official College Board score"


class AccuracyRow(ApiModel):
    code: str
    name: str
    section_code: str
    domain_code: str | None = None
    domain_name: str | None = None
    attempts: int
    correct: int
    accuracy_pct: float | None


class ActivityDay(ApiModel):
    date: date
    questions: int
    correct: int
    words: int
    xp: int


class WeakSkill(ApiModel):
    code: str
    name: str
    domain_name: str
    section_code: str
    attempts: int
    accuracy_pct: float | None


class FocusSkill(WeakSkill):
    exam_weight: float
    priority: float


class RecentItem(ApiModel):
    kind: str             # practice | test
    id: int
    title: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    correct: int | None
    total: int | None
    score: int | None = None


class DailyGoal(ApiModel):
    questions_goal: int
    questions_done: int
    words_goal: int
    words_done: int


class WeekPlan(ApiModel):
    week: int
    starts_on: date
    ends_on: date
    focus: list[str]
    questions_goal: int
    words_goal: int
    mock_test: bool
    note: str


class StudyPlanOut(ApiModel):
    sat_date: date | None
    days_left: int | None
    horizon_days: int
    baseline_score: int
    target_score: int
    gap: int
    daily_questions: int
    daily_words: int
    words_left: int
    focus_skills: list[FocusSkill]
    weeks: list[WeekPlan]
    assumptions: list[str]


class RankOut(ApiModel):
    rank: int | None
    weekly_xp: int
    players: int


class Totals(ApiModel):
    questions_answered: int
    accuracy_pct: float | None
    words_learning: int
    words_mastered: int
    tests_finished: int
    xp: int


class DashboardOut(ApiModel):
    full_name: str
    sat_date: date | None
    days_to_sat: int | None
    target_score: int | None
    prediction: PredictionOut
    streak: int
    daily_goal: DailyGoal
    sections: list[AccuracyRow]
    domains: list[AccuracyRow]
    skills: list[AccuracyRow]
    activity: list[ActivityDay]
    weak_skills: list[WeakSkill]
    untried_skills: list[WeakSkill]
    recent: list[RecentItem]
    words_due: int
    leaderboard: RankOut
    totals: Totals


class SkillsOut(ApiModel):
    sections: list[AccuracyRow]
    domains: list[AccuracyRow]
    skills: list[AccuracyRow]


class LeaderboardEntry(ApiModel):
    rank: int
    user_id: int
    full_name: str
    weekly_xp: int
    total_xp: int
    is_me: bool


class LeaderboardOut(ApiModel):
    week_starts_at: datetime | None
    refreshed_at: datetime | None
    entries: list[LeaderboardEntry]
    me: LeaderboardEntry | None
