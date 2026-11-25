from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.core.database import DbSession
from app.core.security import CurrentUser
from app.schemas.vocab import ListWordsOut, QuizOut, ReviewIn, ReviewOut, VocabListOut, WordOut, WordStatus
from app.services import vocab as vocab_service

router = APIRouter(prefix="/vocab", tags=["vocab"])


@router.get("/lists", response_model=list[VocabListOut], summary="Word lists with the user's progress and due counts")
def lists(user: CurrentUser, db: DbSession) -> list[VocabListOut]:
    return vocab_service.lists(db, user)


@router.get("/lists/{slug}/words", response_model=ListWordsOut,
            summary="Words of a list with translations (RU, KZ) and the user's SM-2 status")
def list_words(slug: str, user: CurrentUser, db: DbSession, status: WordStatus | None = None) -> ListWordsOut:
    return vocab_service.list_words(db, user, slug, status)


@router.get("/search", response_model=list[WordOut],
            summary="Fuzzy word search (pg_trgm): 'ambigous' finds 'ambiguous'")
def search(user: CurrentUser, db: DbSession,
           q: Annotated[str, Query(min_length=2, max_length=60)]) -> list[WordOut]:
    return vocab_service.search(db, user, q.strip())


@router.get("/review/due", response_model=list[WordOut], summary="Words whose next review date has come")
def due(user: CurrentUser, db: DbSession, list: str | None = None,  # noqa: A002
        limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[WordOut]:
    return vocab_service.due_words(db, user, list, limit)


@router.post("/review", response_model=ReviewOut, summary="Grade a word (Again 1 / Hard 3 / Good 4 / Easy 5) → SM-2",
             description="Updates user_word_progress, logs vocab_reviews, +2 XP if the word was due or new.")
def review(data: ReviewIn, user: CurrentUser, db: DbSession) -> ReviewOut:
    return vocab_service.review(db, user, data.word_id, data.grade)


@router.get("/quiz", response_model=QuizOut,
            summary="Multiple-choice quiz: pick the definition; distractors come from the same list")
def quiz(user: CurrentUser, db: DbSession, list: str,  # noqa: A002
         n: Annotated[int, Query(ge=1, le=25)] = 10) -> QuizOut:
    return vocab_service.quiz(db, user, list, n)
