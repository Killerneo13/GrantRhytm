"""Current streak — computed in SQL by fn_user_streak() (gaps and islands)."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session


def current_streak(db: Session, user_id: int) -> int:
    return db.execute(text("SELECT fn_user_streak(:uid)"), {"uid": user_id}).scalar_one()
