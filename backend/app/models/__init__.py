"""SQLAlchemy models — a mirror of database/02_tables.sql (tables are never created from here)."""
from app.models.taxonomy import Domain, ScoreConversion, Section, Skill
from app.models.user import RefreshToken, User
from app.models.question import AnswerChoice, Bookmark, Question, QuestionNote
from app.models.practice import PracticeSession, PracticeSessionItem, QuestionAttempt
from app.models.mock_test import (
    MockTest,
    MockTestModule,
    MockTestModuleQuestion,
    TestAttempt,
    TestModuleAttempt,
)
from app.models.vocab import UserWordProgress, VocabList, VocabListWord, VocabReview, VocabWord
from app.models.lesson import Lesson, LessonQuestion
from app.models.admin import ImportJob, QuestionAudit, XpEvent

__all__ = [
    "AnswerChoice", "Bookmark", "Domain", "ImportJob", "Lesson", "LessonQuestion", "MockTest",
    "MockTestModule", "MockTestModuleQuestion", "PracticeSession", "PracticeSessionItem", "Question",
    "QuestionAttempt", "QuestionAudit", "QuestionNote", "RefreshToken", "ScoreConversion", "Section",
    "Skill", "TestAttempt", "TestModuleAttempt", "User", "UserWordProgress", "VocabList",
    "VocabListWord", "VocabReview", "VocabWord", "XpEvent",
]
