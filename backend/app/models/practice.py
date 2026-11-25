from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, CHAR, DateTime, ForeignKey, Integer, SmallInteger, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import SESSION_MODE, SESSION_STATUS


class PracticeSession(Base):
    __tablename__ = "practice_sessions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    mode: Mapped[str] = mapped_column(SESSION_MODE, server_default="practice")
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    question_count: Mapped[int] = mapped_column(SmallInteger)
    time_limit_sec: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(SESSION_STATUS, server_default="active")
    correct_count: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    items: Mapped[list[PracticeSessionItem]] = relationship(order_by="PracticeSessionItem.position")


class PracticeSessionItem(Base):
    __tablename__ = "practice_session_items"

    session_id: Mapped[int] = mapped_column(ForeignKey("practice_sessions.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))


class QuestionAttempt(Base):
    __tablename__ = "question_attempts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))
    session_id: Mapped[int | None] = mapped_column(ForeignKey("practice_sessions.id", ondelete="SET NULL"))
    test_module_attempt_id: Mapped[int | None] = mapped_column(
        ForeignKey("test_module_attempts.id", ondelete="CASCADE")
    )
    selected_label: Mapped[str | None] = mapped_column(CHAR(1))
    spr_response: Mapped[str | None] = mapped_column(String(20))
    is_correct: Mapped[bool] = mapped_column(Boolean, server_default="false")
    is_flagged: Mapped[bool] = mapped_column(Boolean, server_default="false")
    time_spent_ms: Mapped[int] = mapped_column(Integer, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
