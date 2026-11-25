"""Dashboard and statistics. Heavy lifting is done by the SQL views."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.timeutils import local_today
from app.models import User
from app.schemas.stats import (
    AccuracyRow,
    ActivityDay,
    DailyGoal,
    DashboardOut,
    PredictionOut,
    RankOut,
    RecentItem,
    SkillsOut,
    Totals,
)
from app.services import leaderboard, recommendations, scoring, streak

TAXONOMY_SQL = """
SELECT 'skill' AS level, sk.id, sk.code, sk.name, sec.code AS section_code, d.code AS domain_code, d.name AS domain_name,
       sk.sort_order + 100 AS ord
  FROM skills sk JOIN domains d ON d.id = sk.domain_id JOIN sections sec ON sec.id = d.section_id
UNION ALL
SELECT 'domain', d.id, d.code, d.name, sec.code, d.code, d.name, d.sort_order + 10
  FROM domains d JOIN sections sec ON sec.id = d.section_id
UNION ALL
SELECT 'section', sec.id, sec.code, sec.name, sec.code, NULL, NULL, sec.sort_order
  FROM sections sec
ORDER BY ord
"""

ACCURACY_SQL = """
SELECT level, section_id, domain_id, skill_id, attempts, correct, accuracy_pct
  FROM v_user_skill_accuracy WHERE user_id = :uid
"""


def accuracy_levels(db: Session, user_id: int) -> SkillsOut:
    """All sections/domains/skills (even never practiced) + the user's accuracy from v_user_skill_accuracy."""
    measured = {}
    for r in db.execute(text(ACCURACY_SQL), {"uid": user_id}).mappings():
        key_id = {"section": r["section_id"], "domain": r["domain_id"], "skill": r["skill_id"]}[r["level"]]
        measured[(r["level"], key_id)] = r
    result: dict[str, list[AccuracyRow]] = {"section": [], "domain": [], "skill": []}
    for t in db.execute(text(TAXONOMY_SQL)).mappings():
        m = measured.get((t["level"], t["id"]))
        result[t["level"]].append(AccuracyRow(
            code=t["code"], name=t["name"], section_code=t["section_code"],
            domain_code=t["domain_code"], domain_name=t["domain_name"],
            attempts=m["attempts"] if m else 0, correct=m["correct"] if m else 0,
            accuracy_pct=float(m["accuracy_pct"]) if m else None,
        ))
    return SkillsOut(sections=result["section"], domains=result["domain"], skills=result["skill"])


def activity(db: Session, user: User, weeks: int = 12) -> list[ActivityDay]:
    """One row per local day for the last `weeks` weeks (Monday-aligned), gaps filled with zeros."""
    today = local_today(user.timezone)
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks - 1)
    rows = db.execute(text("""
        SELECT g.day::date AS date,
               coalesce(a.questions_answered, 0) AS questions,
               coalesce(a.questions_correct, 0)  AS correct,
               coalesce(a.words_reviewed, 0)     AS words,
               coalesce(a.xp_earned, 0)          AS xp
          FROM generate_series(CAST(:start AS date), CAST(:end AS date), interval '1 day') AS g(day)
          LEFT JOIN v_user_daily_activity a ON a.user_id = :uid AND a.activity_date = g.day::date
         ORDER BY g.day
    """), {"uid": user.id, "start": start, "end": today}).mappings()
    return [ActivityDay(**r) for r in rows]


RECENT_SQL = """
SELECT 'practice' AS kind, ps.id, ps.mode::text AS title, ps.status::text AS status, ps.started_at, ps.finished_at,
       ps.correct_count AS correct, ps.question_count AS total, NULL::integer AS score
  FROM practice_sessions ps WHERE ps.user_id = :uid
UNION ALL
SELECT 'test', ta.id, mt.title, ta.status::text, ta.started_at, ta.finished_at, NULL, NULL, ta.total_scaled
  FROM test_attempts ta JOIN mock_tests mt ON mt.id = ta.mock_test_id WHERE ta.user_id = :uid
ORDER BY started_at DESC
LIMIT :limit
"""
MODE_TITLES = {"practice": "Practice session", "timed": "Timed practice", "mistakes_review": "Mistakes review"}


def recent(db: Session, user_id: int, limit: int = 6) -> list[RecentItem]:
    items = []
    for r in db.execute(text(RECENT_SQL), {"uid": user_id, "limit": limit}).mappings():
        title = MODE_TITLES.get(r["title"], r["title"]) if r["kind"] == "practice" else r["title"]
        items.append(RecentItem(**{**r, "title": title}))
    return items


def _today_counts(db: Session, user: User) -> dict:
    row = db.execute(text(
        "SELECT questions_answered, words_reviewed FROM v_user_daily_activity "
        "WHERE user_id = :uid AND activity_date = :today"
    ), {"uid": user.id, "today": local_today(user.timezone)}).mappings().first()
    return dict(row) if row else {"questions_answered": 0, "words_reviewed": 0}


def _totals(db: Session, user: User) -> Totals:
    row = db.execute(text("""
        SELECT (SELECT count(*) FROM question_attempts a
                 WHERE a.user_id = :uid AND num_nonnulls(a.selected_label, a.spr_response) = 1) AS answered,
               (SELECT round(100.0 * avg(a.is_correct::int), 1) FROM question_attempts a
                 WHERE a.user_id = :uid AND num_nonnulls(a.selected_label, a.spr_response) = 1) AS accuracy,
               (SELECT count(*) FROM user_word_progress WHERE user_id = :uid AND status IN ('learning', 'review')) AS learning,
               (SELECT count(*) FROM user_word_progress WHERE user_id = :uid AND status = 'mastered') AS mastered,
               (SELECT count(*) FROM test_attempts WHERE user_id = :uid AND status = 'finished') AS tests
    """), {"uid": user.id}).mappings().one()
    return Totals(questions_answered=row["answered"],
                  accuracy_pct=float(row["accuracy"]) if row["accuracy"] is not None else None,
                  words_learning=row["learning"], words_mastered=row["mastered"],
                  tests_finished=row["tests"], xp=user.xp)


def words_due(db: Session, user_id: int) -> int:
    return db.execute(text("SELECT count(*) FROM user_word_progress WHERE user_id = :uid AND due_at <= now()"),
                      {"uid": user_id}).scalar_one()


def dashboard(db: Session, user: User) -> DashboardOut:
    today: date = local_today(user.timezone)
    levels = accuracy_levels(db, user.id)
    plan = recommendations.study_plan(db, user)
    weak, untried = recommendations.weak_skills(db, user.id)
    counts = _today_counts(db, user)
    rank = leaderboard.user_rank(db, user.id)
    db.refresh(user)
    return DashboardOut(
        full_name=user.full_name,
        sat_date=user.sat_date,
        days_to_sat=(user.sat_date - today).days if user.sat_date and user.sat_date >= today else None,
        target_score=user.target_score,
        prediction=PredictionOut(**scoring.predict_score(db, user.id).__dict__),
        streak=streak.current_streak(db, user.id),
        daily_goal=DailyGoal(questions_goal=plan.daily_questions, questions_done=counts["questions_answered"],
                             words_goal=plan.daily_words, words_done=counts["words_reviewed"]),
        sections=levels.sections, domains=levels.domains, skills=levels.skills,
        activity=activity(db, user, 12),
        weak_skills=weak, untried_skills=untried,
        recent=recent(db, user.id),
        words_due=words_due(db, user.id),
        leaderboard=RankOut(rank=rank["rank"] if rank else None, weekly_xp=rank["weekly_xp"] if rank else 0,
                            players=rank["players"] if rank else 0),
        totals=_totals(db, user),
    )
