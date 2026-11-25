from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.core.database import DbSession
from app.core.security import CurrentUser
from app.schemas.stats import ActivityDay, DashboardOut, LeaderboardOut, SkillsOut, StudyPlanOut
from app.services import leaderboard, recommendations
from app.services import stats as stats_service

router = APIRouter(tags=["stats"])


@router.get("/stats/dashboard", response_model=DashboardOut, summary="All dashboard widgets in one request")
def dashboard(user: CurrentUser, db: DbSession) -> DashboardOut:
    return stats_service.dashboard(db, user)


@router.get("/stats/skills", response_model=SkillsOut, summary="Accuracy by section, domain and skill")
def skills(user: CurrentUser, db: DbSession) -> SkillsOut:
    return stats_service.accuracy_levels(db, user.id)


@router.get("/stats/activity", response_model=list[ActivityDay],
            summary="Questions, words and XP per local day (calendar)")
def activity(user: CurrentUser, db: DbSession, weeks: Annotated[int, Query(ge=1, le=52)] = 12) -> list[ActivityDay]:
    return stats_service.activity(db, user, weeks)


@router.get("/stats/study-plan", response_model=StudyPlanOut, summary="Plan until the SAT date")
def study_plan(user: CurrentUser, db: DbSession) -> StudyPlanOut:
    return recommendations.study_plan(db, user)


@router.get("/leaderboard", response_model=LeaderboardOut,
            summary="Weekly XP leaderboard (materialized view, refreshed every 5 minutes)")
def get_leaderboard(user: CurrentUser, db: DbSession,
                    limit: Annotated[int, Query(ge=1, le=200)] = 50) -> LeaderboardOut:
    return LeaderboardOut(**leaderboard.top(db, user.id, limit))
