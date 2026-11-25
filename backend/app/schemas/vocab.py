from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import ApiModel

WordStatus = Literal["new", "learning", "review", "mastered"]


class ListProgress(ApiModel):
    new: int
    learning: int
    review: int
    mastered: int


class VocabListOut(ApiModel):
    id: int
    slug: str
    title: str
    description: str | None
    level: int
    word_count: int
    due: int
    progress: ListProgress


class WordOut(ApiModel):
    id: int
    word: str
    part_of_speech: str
    definition_en: str
    translation_ru: str | None
    translation_kk: str | None
    example_sentence: str | None
    synonyms: list[str]
    level: int
    status: WordStatus
    due_at: datetime | None
    interval_days: int | None
    is_due: bool
    list_slug: str | None = None
    similarity: float | None = None


class ListWordsOut(ApiModel):
    list: VocabListOut
    words: list[WordOut]


class ReviewIn(ApiModel):
    word_id: int
    grade: Literal[1, 3, 4, 5] = Field(description="Again = 1, Hard = 3, Good = 4, Easy = 5")


class ReviewOut(ApiModel):
    word_id: int
    status: WordStatus
    ease_factor: float
    interval_days: int
    repetitions: int
    due_at: datetime
    xp_awarded: int


class QuizOption(ApiModel):
    word_id: int
    definition: str


class QuizQuestion(ApiModel):
    word_id: int
    word: str
    part_of_speech: str
    example_sentence: str | None
    options: list[QuizOption]


class QuizOut(ApiModel):
    list_slug: str
    questions: list[QuizQuestion]
