"""SQLAlchemy engine and session.

The backend connects as role sat_app (DML only). Every request gets its own
Session; get_db() commits on success and rolls back on any exception, so one
HTTP request = one transaction. scope="function" makes FastAPI run the code
after `yield` BEFORE the response is sent, so a failed COMMIT becomes an error
response instead of being silently lost.
"""
from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import MetaData, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,              # проверить соединение перед выдачей из пула
    pool_size=5,
    max_overflow=10,
    # search_path задан и для роли (06_roles.sql), здесь — на случай другой роли
    connect_args={"options": "-c search_path=sat,public -c timezone=UTC"},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base class for models. Tables are NOT created from it (no create_all) —
    the source of truth is database/*.sql."""

    metadata = MetaData(schema="sat")


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


DbSession = Annotated[Session, Depends(get_db, scope="function")]


def set_audit_user(db: Session, user_id: int) -> None:
    """Equivalent of `SET LOCAL app.user_id = '<id>'`, but parameterised.

    The audit trigger fn_question_audit() reads it with current_setting('app.user_id', true).
    The third argument `true` makes the value live only until the end of the transaction.
    """
    db.execute(text("SELECT set_config('app.user_id', :uid, true)"), {"uid": str(user_id)})


def check_database() -> bool:
    with engine.connect() as conn:
        return conn.execute(text("SELECT 1")).scalar() == 1
