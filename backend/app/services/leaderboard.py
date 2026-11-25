"""Weekly leaderboard = materialized view mv_leaderboard_weekly.

It is refreshed by refresh_leaderboard() (SECURITY DEFINER) when the data is
older than LEADERBOARD_TTL_SEC, by the admin button, and by the seed script.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.timeutils import utcnow


def refreshed_at(db: Session) -> datetime | None:
    return db.execute(text("SELECT max(refreshed_at) FROM mv_leaderboard_weekly")).scalar()


def refresh(db: Session) -> datetime:
    db.execute(text("SELECT refresh_leaderboard()"))
    return refreshed_at(db) or utcnow()


def ensure_fresh(db: Session) -> None:
    last = refreshed_at(db)
    if last is None or utcnow() - last > timedelta(seconds=get_settings().leaderboard_ttl_sec):
        refresh(db)


def user_rank(db: Session, user_id: int) -> dict | None:
    ensure_fresh(db)
    row = db.execute(
        text("SELECT rank, weekly_xp, (SELECT count(*) FROM mv_leaderboard_weekly) AS players "
             "FROM mv_leaderboard_weekly WHERE user_id = :uid"),
        {"uid": user_id},
    ).mappings().first()
    return dict(row) if row else None


def top(db: Session, user_id: int, limit: int = 50) -> dict:
    ensure_fresh(db)
    rows = db.execute(
        text("SELECT rank, user_id, full_name, weekly_xp, total_xp FROM mv_leaderboard_weekly "
             "ORDER BY rank, full_name LIMIT :limit"),
        {"limit": limit},
    ).mappings().all()
    meta = db.execute(text("SELECT max(week_starts_at) AS week_starts_at, max(refreshed_at) AS refreshed_at "
                           "FROM mv_leaderboard_weekly")).mappings().first()
    entries = [{**r, "is_me": r["user_id"] == user_id} for r in rows]
    me = next((e for e in entries if e["is_me"]), None)
    if me is None:
        mine = db.execute(text("SELECT rank, user_id, full_name, weekly_xp, total_xp FROM mv_leaderboard_weekly "
                               "WHERE user_id = :uid"), {"uid": user_id}).mappings().first()
        me = {**mine, "is_me": True} if mine else None
    return {"entries": entries, "me": me, **(meta or {})}
