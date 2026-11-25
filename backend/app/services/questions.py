"""Question Bank: list with filters, single question, answer check, bookmarks, notes."""
from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import NotFound
from app.models import Bookmark, Domain, Question, QuestionAttempt, QuestionNote, Skill, User
from app.schemas.common import Page
from app.schemas.questions import (
    AnswerIn,
    CheckResult,
    ChoiceOut,
    ChoiceResult,
    LastAttempt,
    NeighborsOut,
    NoteOut,
    QuestionDetail,
    QuestionListItem,
    SkillRef,
)
from app.services import grading
from app.services.question_filters import BASE_FROM, QuestionFilters, build_where, order_by

PREVIEW_SQL = "left(btrim(regexp_replace(coalesce(nullif(q.stimulus_html, ''), q.stem_html), '<[^>]*>', ' ', 'g')), 160)"


def _status(last_correct: bool | None) -> str:
    return "unattempted" if last_correct is None else ("correct" if last_correct else "incorrect")


def question_stats(db: Session, question_ids: list[int]) -> dict[int, dict[str, Any]]:
    if not question_ids:
        return {}
    rows = db.execute(
        text("SELECT question_id, attempts, accuracy_pct FROM v_question_stats WHERE question_id = ANY(:ids)"),
        {"ids": question_ids},
    ).mappings()
    return {r["question_id"]: dict(r) for r in rows}


def list_questions(db: Session, user_id: int, filters: QuestionFilters, sort: str,
                   page: int, page_size: int) -> Page[QuestionListItem]:
    where = build_where(filters, user_id)
    stats_join = "LEFT JOIN v_question_stats st ON st.question_id = q.id" if "accuracy" in sort else ""
    sql = f"""
        SELECT q.id, q.external_id, q.difficulty, q.qtype, q.source,
               {PREVIEW_SQL} AS preview,
               sk.code AS skill_code, sk.name AS skill_name, d.code AS domain_code, d.name AS domain_name,
               sec.code AS section_code,
               la.is_correct AS last_correct,
               (b.user_id IS NOT NULL) AS bookmarked,
               count(*) OVER () AS total_count
        {BASE_FROM}
        {stats_join}
        WHERE {where.sql}
        ORDER BY {order_by(sort, where.has_search)}
        LIMIT :limit OFFSET :offset
    """
    params = {**where.params, "limit": page_size, "offset": (page - 1) * page_size}
    rows = db.execute(text(sql), params).mappings().all()
    stats = question_stats(db, [r["id"] for r in rows])
    total = rows[0]["total_count"] if rows else count_questions(db, user_id, filters)
    items = [
        QuestionListItem(
            id=r["id"], external_id=r["external_id"], difficulty=r["difficulty"], qtype=r["qtype"],
            source=r["source"], preview=r["preview"] or "",
            skill=SkillRef(code=r["skill_code"], name=r["skill_name"], domain_code=r["domain_code"],
                           domain_name=r["domain_name"], section_code=r["section_code"]),
            status=_status(r["last_correct"]), bookmarked=r["bookmarked"],
            attempts=stats.get(r["id"], {}).get("attempts", 0),
            accuracy_pct=_float(stats.get(r["id"], {}).get("accuracy_pct")),
        )
        for r in rows
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)


def count_questions(db: Session, user_id: int, filters: QuestionFilters) -> int:
    where = build_where(filters, user_id)
    return db.execute(text(f"SELECT count(*) {BASE_FROM} WHERE {where.sql}"), where.params).scalar_one()


def matching_question_ids(db: Session, user_id: int, filters: QuestionFilters) -> list[int]:
    where = build_where(filters, user_id)
    return list(db.execute(text(f"SELECT q.id {BASE_FROM} WHERE {where.sql} ORDER BY q.id"), where.params).scalars())


def neighbors(db: Session, user_id: int, question_id: int, filters: QuestionFilters, sort: str) -> NeighborsOut:
    """Prev/Next inside the current selection — LAG/LEAD over the same filtered, sorted list."""
    where = build_where(filters, user_id)
    stats_join = "LEFT JOIN v_question_stats st ON st.question_id = q.id" if "accuracy" in sort else ""
    order = order_by(sort, where.has_search)
    sql = f"""
        SELECT prev_id, next_id, position, total FROM (
            SELECT q.id,
                   lag(q.id)  OVER w AS prev_id,
                   lead(q.id) OVER w AS next_id,
                   row_number() OVER w AS position,
                   count(*) OVER () AS total
            {BASE_FROM}
            {stats_join}
            WHERE {where.sql}
            WINDOW w AS (ORDER BY {order})
        ) ranked
        WHERE id = :question_id
    """
    row = db.execute(text(sql), {**where.params, "question_id": question_id}).mappings().first()
    if row is None:
        return NeighborsOut(prev_id=None, next_id=None, position=None, total=count_questions(db, user_id, filters))
    return NeighborsOut(**row)


def load_question(db: Session, question_id: int, include_inactive: bool = False) -> Question:
    question = db.scalar(
        select(Question)
        .options(selectinload(Question.choices),
                 joinedload(Question.skill).joinedload(Skill.domain).joinedload(Domain.section))
        .where(Question.id == question_id)
    )
    if question is None or (not question.is_active and not include_inactive):
        raise NotFound(f"Question {question_id} not found")
    return question


def skill_ref(question: Question) -> SkillRef:
    skill = question.skill
    return SkillRef(code=skill.code, name=skill.name, domain_code=skill.domain.code,
                    domain_name=skill.domain.name, section_code=skill.domain.section.code)


def question_detail(db: Session, user_id: int, question_id: int) -> QuestionDetail:
    question = load_question(db, question_id)
    last = db.execute(
        text("SELECT is_correct, selected_label, spr_response, attempted_at "
             "FROM v_user_question_last_attempt WHERE user_id = :u AND question_id = :q"),
        {"u": user_id, "q": question_id},
    ).mappings().first()
    note = db.get(QuestionNote, (user_id, question_id))
    return QuestionDetail(
        id=question.id, external_id=question.external_id, skill=skill_ref(question),
        difficulty=question.difficulty, qtype=question.qtype, source=question.source,
        stimulus_html=question.stimulus_html, stem_html=question.stem_html,
        choices=[ChoiceOut(label=c.label, content_html=c.content_html) for c in question.choices],
        bookmarked=db.get(Bookmark, (user_id, question_id)) is not None,
        note=note.body if note else None,
        last_attempt=LastAttempt(**last) if last else None,
    )


def current_xp(db: Session, user_id: int) -> int:
    return db.execute(select(User.xp).where(User.id == user_id)).scalar_one()


def reveal(question: Question) -> dict[str, Any]:
    """The parts of a question that are shown only AFTER it has been answered."""
    return {
        "correct_label": grading.correct_label(question),
        "accepted_answers": question.spr_answers if question.qtype == "spr" else None,
        "explanation_html": question.explanation_html,
        "choices": [ChoiceResult(label=c.label, is_correct=c.is_correct) for c in question.choices],
    }


def record_attempt(db: Session, user_id: int, question: Question, data: AnswerIn,
                   session_id: int | None = None) -> QuestionAttempt:
    grading.validate_answer_kind(question, data.selected_label, data.spr_response)
    attempt = QuestionAttempt(
        user_id=user_id, question_id=question.id, session_id=session_id,
        selected_label=data.selected_label,
        spr_response=data.spr_response.strip() if data.spr_response else None,
        is_correct=grading.is_answer_correct(question, data.selected_label, data.spr_response),
        time_spent_ms=data.time_spent_ms,
    )
    db.add(attempt)
    db.flush()  # INSERT выполняется здесь — срабатывает триггер trg_question_attempts_xp
    return attempt


def check_answer(db: Session, user_id: int, question_id: int, data: AnswerIn) -> CheckResult:
    question = load_question(db, question_id)
    xp_before = current_xp(db, user_id)
    attempt = record_attempt(db, user_id, question, data)
    xp_after = current_xp(db, user_id)
    stats = question_stats(db, [question.id]).get(question.id, {})
    return CheckResult(
        is_correct=attempt.is_correct, **reveal(question),
        xp_awarded=xp_after - xp_before, xp_total=xp_after,
        attempts=stats.get("attempts", 0), accuracy_pct=_float(stats.get("accuracy_pct")),
    )


def set_bookmark(db: Session, user_id: int, question_id: int, value: bool) -> bool:
    load_question(db, question_id)
    if value:
        db.execute(pg_insert(Bookmark).values(user_id=user_id, question_id=question_id)
                   .on_conflict_do_nothing(index_elements=["user_id", "question_id"]))
    else:
        db.execute(delete(Bookmark).where(Bookmark.user_id == user_id, Bookmark.question_id == question_id))
    return value


def save_note(db: Session, user_id: int, question_id: int, body: str) -> NoteOut:
    load_question(db, question_id)
    body = body.strip()
    if not body:
        db.execute(delete(QuestionNote).where(QuestionNote.user_id == user_id,
                                              QuestionNote.question_id == question_id))
        return NoteOut(body=None, updated_at=None)
    stmt = pg_insert(QuestionNote).values(user_id=user_id, question_id=question_id, body=body)
    stmt = stmt.on_conflict_do_update(index_elements=["user_id", "question_id"],
                                      set_={"body": stmt.excluded.body})
    db.execute(stmt)
    note = db.execute(select(QuestionNote.body, QuestionNote.updated_at)
                      .where(QuestionNote.user_id == user_id, QuestionNote.question_id == question_id)).one()
    return NoteOut(body=note.body, updated_at=note.updated_at)


def _float(value: Any) -> float | None:
    return float(value) if value is not None else None
