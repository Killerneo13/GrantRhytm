from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.database import DbSession
from app.core.security import CurrentUser
from app.schemas.common import Page
from app.schemas.questions import (
    AnswerIn,
    BookmarkOut,
    CheckResult,
    Difficulty,
    NeighborsOut,
    NoteIn,
    NoteOut,
    QuestionDetail,
    QuestionListItem,
    QuestionSort,
    QuestionStatus,
    Source,
)
from app.services import questions as question_service
from app.services.question_filters import QuestionFilters

router = APIRouter(prefix="/questions", tags=["questions"])


def bank_filters(
    section: Annotated[str | None, Query(description="RW or MATH")] = None,
    domain: Annotated[str | None, Query(description="domain code, e.g. INI")] = None,
    skills: Annotated[list[str], Query(description="skill codes: ?skills=BOU&skills=TRA")] = [],  # noqa: B006
    difficulty: Annotated[list[Difficulty], Query()] = [],  # noqa: B006
    status: QuestionStatus = "all",
    source: Source | None = None,
    q: Annotated[str | None, Query(max_length=200, description="full-text search, question id or external id")] = None,
) -> QuestionFilters:
    return QuestionFilters(section=section, domain=domain, skills=skills, difficulty=difficulty,
                           status=status, source=source, q=q)


Filters = Annotated[QuestionFilters, Depends(bank_filters)]


@router.get("", response_model=Page[QuestionListItem], summary="Question Bank: filter, search, sort, paginate")
def list_questions(
    user: CurrentUser, db: DbSession, filters: Filters,
    sort: QuestionSort = "id",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[QuestionListItem]:
    return question_service.list_questions(db, user.id, filters, sort, page, page_size)


@router.get("/{question_id}", response_model=QuestionDetail,
            summary="One question WITHOUT the correct answer (answer comes from /check)")
def get_question(question_id: int, user: CurrentUser, db: DbSession) -> QuestionDetail:
    return question_service.question_detail(db, user.id, question_id)


@router.get("/{question_id}/neighbors", response_model=NeighborsOut,
            summary="Previous/next question within the same filters and sort")
def get_neighbors(question_id: int, user: CurrentUser, db: DbSession, filters: Filters,
                  sort: QuestionSort = "id") -> NeighborsOut:
    return question_service.neighbors(db, user.id, question_id, filters, sort)


@router.post("/{question_id}/check", response_model=CheckResult,
             summary="Check an answer: records the attempt, returns the correct answer and explanation",
             description="XP is awarded by the database trigger trg_question_attempts_xp "
                         "(first correct answer only: easy 10, medium 15, hard 20).")
def check_answer(question_id: int, data: AnswerIn, user: CurrentUser, db: DbSession) -> CheckResult:
    return question_service.check_answer(db, user.id, question_id, data)


@router.post("/{question_id}/bookmark", response_model=BookmarkOut, summary="Bookmark a question")
def add_bookmark(question_id: int, user: CurrentUser, db: DbSession) -> BookmarkOut:
    return BookmarkOut(bookmarked=question_service.set_bookmark(db, user.id, question_id, True))


@router.delete("/{question_id}/bookmark", response_model=BookmarkOut, summary="Remove a bookmark")
def remove_bookmark(question_id: int, user: CurrentUser, db: DbSession) -> BookmarkOut:
    return BookmarkOut(bookmarked=question_service.set_bookmark(db, user.id, question_id, False))


@router.put("/{question_id}/note", response_model=NoteOut, summary="Save (or clear with an empty body) a note")
def put_note(question_id: int, data: NoteIn, user: CurrentUser, db: DbSession) -> NoteOut:
    return question_service.save_note(db, user.id, question_id, data.body)
