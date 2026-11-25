from __future__ import annotations

from fastapi import APIRouter

from app.core.database import DbSession
from app.core.security import CurrentUser
from app.schemas.lessons import LessonCard, LessonOut
from app.services import lessons as lesson_service

router = APIRouter(prefix="/lessons", tags=["lessons"])


@router.get("", response_model=list[LessonCard], summary="Lessons with your progress on their questions")
def list_lessons(user: CurrentUser, db: DbSession) -> list[LessonCard]:
    return lesson_service.list_lessons(db, user)


@router.get("/{slug}", response_model=LessonOut,
            summary="Lesson: rule (Markdown), 3–5 questions without answers (check via /questions/{id}/check), traps")
def get_lesson(slug: str, user: CurrentUser, db: DbSession) -> LessonOut:
    return lesson_service.get_lesson(db, user, slug)
