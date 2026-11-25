from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, Computed, DateTime, ForeignKey, Integer, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.enums import MODULE_VARIANT, TEST_STATUS


class MockTest(Base):
    __tablename__ = "mock_tests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(Text)
    break_sec: Mapped[int] = mapped_column(Integer, server_default="600")
    is_published: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")


class MockTestModule(Base):
    __tablename__ = "mock_test_modules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mock_test_id: Mapped[int] = mapped_column(ForeignKey("mock_tests.id", ondelete="CASCADE"))
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"))
    module_no: Mapped[int] = mapped_column(SmallInteger)
    variant: Mapped[str] = mapped_column(MODULE_VARIANT)
    time_limit_sec: Mapped[int] = mapped_column(Integer)


class MockTestModuleQuestion(Base):
    __tablename__ = "mock_test_module_questions"

    module_id: Mapped[int] = mapped_column(ForeignKey("mock_test_modules.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))


class TestAttempt(Base):
    __tablename__ = "test_attempts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    mock_test_id: Mapped[int] = mapped_column(ForeignKey("mock_tests.id"))
    status: Mapped[str] = mapped_column(TEST_STATUS, server_default="in_progress")
    break_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rw_scaled: Mapped[int | None] = mapped_column(SmallInteger)
    math_scaled: Mapped[int | None] = mapped_column(SmallInteger)
    total_scaled: Mapped[int | None] = mapped_column(SmallInteger, Computed("rw_scaled + math_scaled", persisted=True))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TestModuleAttempt(Base):
    __tablename__ = "test_module_attempts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    test_attempt_id: Mapped[int] = mapped_column(ForeignKey("test_attempts.id", ondelete="CASCADE"))
    module_id: Mapped[int] = mapped_column(ForeignKey("mock_test_modules.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    correct_count: Mapped[int | None] = mapped_column(SmallInteger)
