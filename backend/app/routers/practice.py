from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.database import DbSession
from app.core.security import CurrentUser
from app.schemas.common import Page
from app.schemas.practice import (
    AnswerResult,
    MistakeItem,
    MistakesSessionIn,
    PracticeCreateIn,
    SessionAnswerIn,
    SessionOut,
    SessionResults,
)
from app.services import practice as practice_service

router = APIRouter(tags=["practice"])


@router.post("/practice-sessions", response_model=SessionOut, status_code=status.HTTP_201_CREATED,
             summary="Create a practice session from Question Bank filters (or exact question ids)",
             description="Random selection balanced by difficulty; questions answered correctly in the last "
                         "14 days go to the end of the queue. Mode `timed` reveals answers only after finish.")
def create_session(data: PracticeCreateIn, user: CurrentUser, db: DbSession) -> SessionOut:
    session = practice_service.create_session(db, user, data)
    return practice_service.get_session(db, user, session.id)


@router.get("/practice-sessions/{session_id}", response_model=SessionOut,
            summary="Session with its questions (no answers until answered / finished) and remaining time")
def get_session(session_id: int, user: CurrentUser, db: DbSession) -> SessionOut:
    return practice_service.get_session(db, user, session_id)


@router.post("/practice-sessions/{session_id}/answers", response_model=AnswerResult,
             summary="Answer one question of the session",
             description="practice / mistakes_review: returns the result and explanation immediately. "
                         "timed: only saves the answer; results come after finish.")
def answer(session_id: int, data: SessionAnswerIn, user: CurrentUser, db: DbSession) -> AnswerResult:
    return practice_service.answer(db, user, session_id, data)


@router.post("/practice-sessions/{session_id}/finish", response_model=SessionResults,
             summary="Finish the session (+20 XP if at least one answer) and get the results")
def finish(session_id: int, user: CurrentUser, db: DbSession) -> SessionResults:
    practice_service.finish_session(db, user, session_id)
    return practice_service.results(db, user, session_id)


@router.get("/practice-sessions/{session_id}/results", response_model=SessionResults,
            summary="Results of a finished session: score, time per question, full review")
def results(session_id: int, user: CurrentUser, db: DbSession) -> SessionResults:
    return practice_service.results(db, user, session_id)


@router.get("/mistakes", response_model=Page[MistakeItem],
            summary="Mistakes journal: questions whose latest attempt was wrong (view v_user_mistakes)")
def mistakes(
    user: CurrentUser, db: DbSession,
    skills: Annotated[list[str], Query()] = [],  # noqa: B006
    section: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[MistakeItem]:
    return practice_service.list_mistakes(db, user, skills, section, page, page_size)


@router.post("/mistakes/review-session", response_model=SessionOut, status_code=status.HTTP_201_CREATED,
             summary="Start a session from your mistakes (optionally only some skills)")
def mistakes_session(data: MistakesSessionIn, user: CurrentUser, db: DbSession) -> SessionOut:
    session = practice_service.create_mistakes_session(db, user, data.skills, data.count)
    return practice_service.get_session(db, user, session.id)
