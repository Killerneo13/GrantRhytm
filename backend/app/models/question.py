from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CHAR, Computed, DateTime, ForeignKey, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import DIFFICULTY, QUESTION_SOURCE, QUESTION_TYPE
from app.models.taxonomy import Skill


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    external_id: Mapped[str | None] = mapped_column(String(40))
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"))
    difficulty: Mapped[str] = mapped_column(DIFFICULTY)
    qtype: Mapped[str] = mapped_column(QUESTION_TYPE, server_default="mcq")
    stimulus_html: Mapped[str | None] = mapped_column(Text)
    stem_html: Mapped[str] = mapped_column(Text)
    explanation_html: Mapped[str | None] = mapped_column(Text)
    spr_answers: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    source: Mapped[str] = mapped_column(QUESTION_SOURCE, server_default="original")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    # Generated column: SQLAlchemy never writes it (Computed), the expression lives in 02_tables.sql.
    search_tsv: Mapped[str | None] = mapped_column(TSVECTOR, Computed("see database/02_tables.sql", persisted=True))

    skill: Mapped[Skill] = relationship()
    choices: Mapped[list[AnswerChoice]] = relationship(
        back_populates="question", order_by="AnswerChoice.label", cascade="all, delete-orphan"
    )


class AnswerChoice(Base):
    __tablename__ = "answer_choices"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(CHAR(1))
    content_html: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(Boolean, server_default="false")

    question: Mapped[Question] = relationship(back_populates="choices")


class Bookmark(Base):
    __tablename__ = "bookmarks"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")


class QuestionNote(Base):
    __tablename__ = "question_notes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True)
    body: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
