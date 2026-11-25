"""Admin: question CRUD (with audit), users, overview, imports journal."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core.errors import AppError, Conflict, NotFound
from app.core.database import set_audit_user
from app.models import AnswerChoice, Question, RefreshToken, Skill, User
from app.schemas.admin import (
    AdminChoiceIn,
    AdminOverview,
    AdminQuestionIn,
    AdminQuestionOut,
    AdminQuestionRow,
    AdminUserOut,
    AdminUserPatch,
    AuditEntry,
    DayCount,
    ImportJobOut,
)
from app.schemas.common import Page
from app.schemas.questions import SkillRef
from app.core.timeutils import utcnow
from app.services import leaderboard
from app.services import questions as question_service
from app.services.sanitize import clean_html

AUDIT_FIELDS = ("external_id", "skill_id", "difficulty", "qtype", "stimulus_html", "stem_html", "explanation_html",
                "spr_answers", "source", "is_active")


def _skill(db: Session, code: str) -> Skill:
    skill = db.scalar(select(Skill).where(Skill.code == code.upper()))
    if skill is None:
        raise AppError(f"Unknown skill '{code}'", code="unknown_skill", status_code=422)
    return skill


def list_questions(db: Session, q: str | None, skill: str | None, status: str, page: int, page_size: int) -> Page[AdminQuestionRow]:
    rows = db.execute(text("""
        SELECT q.id, q.external_id, q.difficulty, q.qtype, q.source, q.is_active, q.updated_at,
               sk.code AS skill_code, sk.name AS skill_name, d.code AS domain_code, d.name AS domain_name, sec.code AS section_code,
               left(btrim(regexp_replace(coalesce(nullif(q.stimulus_html, ''), q.stem_html), '<[^>]*>', ' ', 'g')), 140) AS preview,
               (SELECT count(*) FROM question_attempts a WHERE a.question_id = q.id) AS attempts,
               count(*) OVER () AS total
          FROM questions q JOIN skills sk ON sk.id = q.skill_id JOIN domains d ON d.id = sk.domain_id
          JOIN sections sec ON sec.id = d.section_id
         WHERE (CAST(:q AS text) IS NULL OR q.search_tsv @@ websearch_to_tsquery('english', :q)
                OR q.external_id ILIKE :q || '%' OR q.id::text = :q)
           AND (CAST(:skill AS text) IS NULL OR sk.code = :skill)
           AND (:status = 'all' OR (:status = 'active' AND q.is_active) OR (:status = 'inactive' AND NOT q.is_active))
         ORDER BY q.updated_at DESC, q.id DESC
         LIMIT :limit OFFSET :offset
    """), {"q": q or None, "skill": skill.upper() if skill else None, "status": status,
           "limit": page_size, "offset": (page - 1) * page_size}).mappings().all()
    items = [AdminQuestionRow(
        id=r["id"], external_id=r["external_id"], difficulty=r["difficulty"], qtype=r["qtype"], source=r["source"],
        is_active=r["is_active"], preview=r["preview"] or "", attempts=r["attempts"], updated_at=r["updated_at"],
        skill=SkillRef(code=r["skill_code"], name=r["skill_name"], domain_code=r["domain_code"],
                       domain_name=r["domain_name"], section_code=r["section_code"]),
    ) for r in rows]
    return Page(items=items, total=rows[0]["total"] if rows else 0, page=page, page_size=page_size)


def _audit(db: Session, question_id: int) -> list[AuditEntry]:
    entries = []
    for r in db.execute(text("""
        SELECT a.id, a.action, a.changed_at, a.old_data, a.new_data, u.full_name
          FROM question_audit a LEFT JOIN users u ON u.id = a.changed_by
         WHERE a.question_id = :id ORDER BY a.changed_at DESC, a.id DESC LIMIT 20
    """), {"id": question_id}).mappings():
        old, new = r["old_data"] or {}, r["new_data"] or {}
        changes = {k: {"old": old.get(k), "new": new.get(k)} for k in AUDIT_FIELDS if old.get(k) != new.get(k)}
        entries.append(AuditEntry(id=r["id"], action=r["action"], changed_by_name=r["full_name"],
                                  changed_at=r["changed_at"], changes=changes))
    return entries


def get_question(db: Session, question_id: int) -> AdminQuestionOut:
    q = question_service.load_question(db, question_id, include_inactive=True)
    stats = question_service.question_stats(db, [q.id]).get(q.id, {})
    return AdminQuestionOut(
        id=q.id, external_id=q.external_id, skill=question_service.skill_ref(q), difficulty=q.difficulty, qtype=q.qtype,
        stimulus_html=q.stimulus_html, stem_html=q.stem_html, explanation_html=q.explanation_html,
        spr_answers=q.spr_answers, source=q.source, is_active=q.is_active,
        choices=[AdminChoiceIn(label=c.label, content_html=c.content_html, is_correct=c.is_correct) for c in q.choices],
        attempts=stats.get("attempts", 0),
        accuracy_pct=float(stats["accuracy_pct"]) if stats.get("accuracy_pct") is not None else None,
        created_at=q.created_at, updated_at=q.updated_at, audit=_audit(db, q.id),
    )


def _apply(db: Session, q: Question, data: AdminQuestionIn) -> None:
    stem = clean_html(data.stem_html)
    if not stem:
        raise AppError("The question text is empty after removing unsafe HTML", code="empty_stem", status_code=422)
    q.external_id = data.external_id or None
    q.skill_id = _skill(db, data.skill_code).id
    q.difficulty, q.qtype, q.source, q.is_active = data.difficulty, data.qtype, data.source, data.is_active
    q.stimulus_html = clean_html(data.stimulus_html)
    q.stem_html = stem
    q.explanation_html = clean_html(data.explanation_html)
    q.spr_answers = data.spr_answers
    q.updated_at = utcnow()   # строка вопроса обновляется всегда → триггер аудита фиксирует и смену вариантов
    q.choices.clear()
    db.flush()                # сначала удаляем старые варианты (индекс «один правильный» не мешает)
    for c in data.choices:
        q.choices.append(AnswerChoice(label=c.label, content_html=clean_html(c.content_html) or "", is_correct=c.is_correct))


def create_question(db: Session, admin: User, data: AdminQuestionIn) -> AdminQuestionOut:
    set_audit_user(db, admin.id)
    q = Question(stem_html="", skill_id=_skill(db, data.skill_code).id, difficulty=data.difficulty)
    db.add(q)
    _apply(db, q, data)
    db.flush()
    return get_question(db, q.id)


def update_question(db: Session, admin: User, question_id: int, data: AdminQuestionIn) -> AdminQuestionOut:
    set_audit_user(db, admin.id)
    q = question_service.load_question(db, question_id, include_inactive=True)
    _apply(db, q, data)
    db.flush()
    db.expire(q)
    return get_question(db, q.id)


def delete_question(db: Session, admin: User, question_id: int) -> dict[str, Any]:
    """Questions with history are deactivated (FK RESTRICT protects attempts); unused ones are deleted."""
    set_audit_user(db, admin.id)
    q = question_service.load_question(db, question_id, include_inactive=True)
    used = db.execute(text(
        "SELECT EXISTS (SELECT 1 FROM question_attempts WHERE question_id = :id) "
        "OR EXISTS (SELECT 1 FROM practice_session_items WHERE question_id = :id) "
        "OR EXISTS (SELECT 1 FROM mock_test_module_questions WHERE question_id = :id)"), {"id": question_id}).scalar()
    if used:
        q.is_active = False
        db.flush()
        return {"deleted": False, "deactivated": True, "reason": "The question has history, so it was hidden instead"}
    db.delete(q)
    db.flush()
    return {"deleted": True, "deactivated": False, "reason": None}


def list_users(db: Session, q: str | None, page: int, page_size: int) -> Page[AdminUserOut]:
    rows = db.execute(text("""
        SELECT u.id, u.email, u.full_name, u.role::text AS role, u.is_active, u.xp, u.target_score, u.sat_date,
               u.created_at, u.last_login_at,
               (SELECT count(*) FROM question_attempts a WHERE a.user_id = u.id) AS answers,
               count(*) OVER () AS total
          FROM users u
         WHERE CAST(:q AS text) IS NULL OR u.email ILIKE '%' || :q || '%' OR u.full_name ILIKE '%' || :q || '%'
         ORDER BY u.created_at DESC
         LIMIT :limit OFFSET :offset
    """), {"q": q or None, "limit": page_size, "offset": (page - 1) * page_size}).mappings().all()
    return Page(items=[AdminUserOut(**{k: v for k, v in r.items() if k != "total"}) for r in rows],
                total=rows[0]["total"] if rows else 0, page=page, page_size=page_size)


def patch_user(db: Session, admin: User, user_id: int, data: AdminUserPatch) -> AdminUserOut:
    if user_id == admin.id:
        raise Conflict("You cannot change your own role or status", code="self_change")
    user = db.get(User, user_id)
    if user is None:
        raise NotFound(f"User {user_id} not found")
    if data.role is not None:
        user.role = data.role
    if data.is_active is not None:
        user.is_active = data.is_active
        if not data.is_active:   # отключённый пользователь теряет все сеансы
            db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
                       .values(revoked_at=utcnow()))
    db.flush()
    return next(u for u in list_users(db, user.email, 1, 5).items if u.id == user.id)


JOBS_SQL = """
SELECT j.id, j.kind::text AS kind, j.filename, j.is_dry_run, j.status::text AS status, j.rows_total, j.rows_inserted,
       j.rows_updated, j.rows_failed, j.errors, u.full_name AS created_by_name, j.started_at, j.finished_at
  FROM import_jobs j LEFT JOIN users u ON u.id = j.created_by
 ORDER BY j.started_at DESC, j.id DESC LIMIT :limit
"""


def import_jobs(db: Session, limit: int = 50) -> list[ImportJobOut]:
    return [ImportJobOut(**r) for r in db.execute(text(JOBS_SQL), {"limit": limit}).mappings()]


def overview(db: Session) -> AdminOverview:
    c = db.execute(text("""
        SELECT (SELECT count(*) FROM users) AS users,
               (SELECT count(*) FROM users WHERE role = 'student') AS students,
               (SELECT count(*) FROM users WHERE role = 'admin') AS admins,
               (SELECT count(DISTINCT user_id) FROM question_attempts WHERE created_at > now() - interval '7 days') AS active_users_7d,
               (SELECT count(*) FROM questions WHERE is_active) AS questions_active,
               (SELECT count(*) FROM questions WHERE NOT is_active) AS questions_inactive,
               (SELECT count(*) FROM vocab_words) AS words,
               (SELECT count(*) FROM question_attempts WHERE created_at > now() - interval '7 days') AS attempts_7d,
               (SELECT count(*) FROM practice_sessions WHERE started_at > now() - interval '7 days') AS sessions_7d,
               (SELECT count(*) FROM test_attempts WHERE status = 'finished' AND finished_at > now() - interval '7 days') AS tests_finished_7d
    """)).mappings().one()
    by_day = [DayCount(**r) for r in db.execute(text("""
        SELECT g.day::date AS date, count(a.id) AS answers, count(DISTINCT a.user_id) AS active_users
          FROM generate_series((now() AT TIME ZONE 'Asia/Almaty')::date - 6, (now() AT TIME ZONE 'Asia/Almaty')::date,
                               interval '1 day') AS g(day)
          LEFT JOIN question_attempts a ON (a.created_at AT TIME ZONE 'Asia/Almaty')::date = g.day::date
         GROUP BY g.day ORDER BY g.day
    """)).mappings()]
    hardest = [{**r, "accuracy_pct": float(r["accuracy_pct"])} for r in db.execute(text("""
        SELECT q.id, q.external_id, sk.name AS skill, s.attempts, s.accuracy_pct
          FROM v_question_stats s JOIN questions q ON q.id = s.question_id JOIN skills sk ON sk.id = q.skill_id
         WHERE s.attempts >= 5 ORDER BY s.accuracy_pct ASC, s.attempts DESC LIMIT 5
    """)).mappings()]
    return AdminOverview(**c, by_day=by_day, hardest=hardest, recent_imports=import_jobs(db, 5),
                         leaderboard_refreshed_at=leaderboard.refreshed_at(db))
