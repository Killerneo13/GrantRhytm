"""Practice sessions: creation with balanced random selection, answers, finish, results, mistakes."""
from __future__ import annotations

import random
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import get_settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.timeutils import utcnow
from app.models import Domain, PracticeSession, PracticeSessionItem, Question, QuestionAttempt, Skill, User
from app.schemas.common import Page
from app.schemas.practice import (
    AnswerResult,
    ItemAnswer,
    MistakeItem,
    PracticeCreateIn,
    ResultItem,
    Reveal,
    SessionAnswerIn,
    SessionItem,
    SessionOut,
    SessionResults,
    SkillBreakdown,
)
from app.schemas.questions import AnswerIn, ChoiceOut, QuestionDetail, SkillRef
from app.services import questions as question_service
from app.services.question_filters import BASE_FROM, QuestionFilters, build_where

SESSION_XP = 20

# Подбор вопросов:
#   1) вопросы, решённые верно за последние N дней, уходят в конец очереди (recently_correct);
#   2) row_number() по сложности перемешивает уровни: 1-й easy, 1-й medium, 1-й hard, 2-й easy, …
#      так в сессии из 9 вопросов при всех трёх уровнях будет по 3 каждого (баланс сложности).
SELECT_SQL = """
WITH pool AS (
    SELECT q.id, q.difficulty,
           EXISTS (SELECT 1 FROM question_attempts a
                    WHERE a.user_id = :user_id AND a.question_id = q.id AND a.is_correct
                      AND a.created_at > now() - make_interval(days => :recent_days)) AS recently_correct
    {base_from}
    WHERE {where}
),
ranked AS (
    SELECT id, recently_correct,
           row_number() OVER (PARTITION BY recently_correct, difficulty ORDER BY random()) AS rn
      FROM pool
)
SELECT id FROM ranked ORDER BY recently_correct, rn, random() LIMIT :count
"""


def select_question_ids(db: Session, user_id: int, filters: QuestionFilters, count: int) -> list[int]:
    where = build_where(filters, user_id)
    sql = SELECT_SQL.format(base_from=BASE_FROM, where=where.sql)
    params = {**where.params, "count": count, "recent_days": get_settings().recently_correct_days}
    ids = list(db.execute(text(sql), params).scalars())
    random.shuffle(ids)  # чтобы сложность не шла «лесенкой»
    return ids


def _create(db: Session, user_id: int, mode: str, ids: list[int], filters: dict[str, Any],
            time_limit_sec: int | None) -> PracticeSession:
    if not ids:
        raise AppError("No questions match these filters", code="no_questions", status_code=422)
    session = PracticeSession(user_id=user_id, mode=mode, filters=filters, question_count=len(ids),
                              time_limit_sec=time_limit_sec)
    db.add(session)
    db.flush()
    db.add_all(PracticeSessionItem(session_id=session.id, position=i, question_id=qid) for i, qid in enumerate(ids, 1))
    db.flush()
    return session


def create_session(db: Session, user: User, data: PracticeCreateIn) -> PracticeSession:
    if data.question_ids:
        ids = list(dict.fromkeys(data.question_ids))
        found = set(db.scalars(select(Question.id).where(Question.id.in_(ids), Question.is_active)))
        ids = [i for i in ids if i in found]
        filters = {"question_ids": ids}
    else:
        ids = select_question_ids(db, user.id, data.filters, data.count)
        filters = data.filters.to_jsonb()
    return _create(db, user.id, data.mode, ids, filters, data.time_limit_sec)


def create_mistakes_session(db: Session, user: User, skills: list[str], count: int) -> PracticeSession:
    rows = db.execute(text(
        "SELECT question_id FROM v_user_mistakes WHERE user_id = :uid "
        "AND (cardinality(CAST(:skills AS text[])) = 0 OR skill_code = ANY(:skills)) "
        "ORDER BY random() LIMIT :count"
    ), {"uid": user.id, "skills": [s.upper() for s in skills], "count": count}).scalars().all()
    if not rows:
        raise AppError("You have no mistakes to review here", code="no_mistakes", status_code=422)
    return _create(db, user.id, "mistakes_review", list(rows), {"skills": skills, "source": "mistakes"}, None)


def _load_session(db: Session, user_id: int, session_id: int) -> PracticeSession:
    session = db.get(PracticeSession, session_id)
    if session is None or session.user_id != user_id:
        raise NotFound(f"Practice session {session_id} not found")
    return session


def _deadline_passed(session: PracticeSession) -> bool:
    if not session.time_limit_sec:
        return False
    grace = get_settings().test_grace_sec
    return utcnow() > session.started_at + timedelta(seconds=session.time_limit_sec + grace)


def _remaining(session: PracticeSession) -> int | None:
    if not session.time_limit_sec or session.status != "active":
        return None
    left = session.started_at + timedelta(seconds=session.time_limit_sec) - utcnow()
    return max(0, int(left.total_seconds()))


def _questions(db: Session, ids: list[int]) -> dict[int, Question]:
    rows = db.scalars(
        select(Question)
        .options(selectinload(Question.choices),
                 joinedload(Question.skill).joinedload(Skill.domain).joinedload(Domain.section))
        .where(Question.id.in_(ids))
    ).unique().all()
    return {q.id: q for q in rows}


def _attempts(db: Session, session_id: int) -> dict[int, QuestionAttempt]:
    rows = db.scalars(select(QuestionAttempt).where(QuestionAttempt.session_id == session_id))
    return {a.question_id: a for a in rows}


def _reveal(question: Question) -> Reveal:
    return Reveal(**question_service.reveal(question))


def _shows_feedback(session: PracticeSession) -> bool:
    """practice / mistakes_review — сразу; timed — только после завершения."""
    return session.mode != "timed" or session.status != "active"


def get_session(db: Session, user: User, session_id: int) -> SessionOut:
    session = _load_session(db, user.id, session_id)
    if session.status == "active" and _deadline_passed(session):
        finish_session(db, user, session_id)       # время вышло, пока ученика не было
        db.refresh(session)
    ids = [item.question_id for item in session.items]
    questions = _questions(db, ids)
    attempts = _attempts(db, session.id)
    feedback = _shows_feedback(session)
    items = []
    for item in session.items:
        q = questions[item.question_id]
        attempt = attempts.get(q.id)
        detail = QuestionDetail(
            id=q.id, external_id=q.external_id, skill=question_service.skill_ref(q), difficulty=q.difficulty,
            qtype=q.qtype, source=q.source, stimulus_html=q.stimulus_html, stem_html=q.stem_html,
            choices=[ChoiceOut(label=c.label, content_html=c.content_html) for c in q.choices],
            bookmarked=False, note=None, last_attempt=None,
        )
        answer = None
        if attempt:
            answer = ItemAnswer(selected_label=attempt.selected_label, spr_response=attempt.spr_response,
                                is_correct=attempt.is_correct if feedback else None,
                                time_spent_ms=attempt.time_spent_ms)
        items.append(SessionItem(position=item.position, question=detail, answer=answer,
                                 reveal=_reveal(q) if attempt and feedback else None))
    return SessionOut(
        id=session.id, mode=session.mode, status=session.status, question_count=session.question_count,
        answered_count=len(attempts),
        correct_count=sum(a.is_correct for a in attempts.values()) if feedback else None,
        time_limit_sec=session.time_limit_sec, remaining_sec=_remaining(session),
        started_at=session.started_at, finished_at=session.finished_at, filters=session.filters, items=items,
    )


def answer(db: Session, user: User, session_id: int, data: SessionAnswerIn) -> AnswerResult:
    session = _load_session(db, user.id, session_id)
    if session.status != "active":
        raise Conflict("This session is already finished", code="session_finished")
    if _deadline_passed(session):
        finish_session(db, user, session_id)
        db.commit()
        raise Conflict("Time is up for this session", code="time_up")
    in_session = db.scalar(select(PracticeSessionItem).where(PracticeSessionItem.session_id == session_id,
                                                             PracticeSessionItem.question_id == data.question_id))
    if in_session is None:
        raise AppError("This question is not part of the session", code="not_in_session", status_code=422)
    already = db.scalar(select(QuestionAttempt.id).where(QuestionAttempt.session_id == session_id,
                                                         QuestionAttempt.question_id == data.question_id))
    if already:
        raise Conflict("This question has already been answered in this session", code="already_answered")

    question = question_service.load_question(db, data.question_id, include_inactive=True)
    xp_before = question_service.current_xp(db, user.id)
    attempt = question_service.record_attempt(
        db, user.id, question,
        AnswerIn(selected_label=data.selected_label, spr_response=data.spr_response, time_spent_ms=data.time_spent_ms),
        session_id=session_id,
    )
    xp_awarded = question_service.current_xp(db, user.id) - xp_before
    answered = db.scalar(select(func.count()).select_from(QuestionAttempt).where(QuestionAttempt.session_id == session_id))
    feedback = session.mode != "timed"
    return AnswerResult(saved=True, is_correct=attempt.is_correct if feedback else None,
                        reveal=_reveal(question) if feedback else None,
                        xp_awarded=xp_awarded if feedback else 0,
                        answered_count=answered, question_count=session.question_count)


def finish_session(db: Session, user: User, session_id: int) -> PracticeSession:
    session = _load_session(db, user.id, session_id)
    if session.status != "active":
        return session
    correct, answered = db.execute(text(
        "SELECT count(*) FILTER (WHERE is_correct), count(*) FROM question_attempts WHERE session_id = :sid"
    ), {"sid": session_id}).one()
    session.status = "finished"
    session.finished_at = utcnow()
    session.correct_count = correct
    db.flush()
    if answered:
        db.execute(text("SELECT fn_award_xp(:uid, 'session_completed', :points)"),
                   {"uid": user.id, "points": SESSION_XP})
    return session


XP_IN_SESSION_SQL = """
SELECT coalesce(sum(CASE q.difficulty WHEN 'easy' THEN 10 WHEN 'medium' THEN 15 ELSE 20 END), 0)
  FROM question_attempts a JOIN questions q ON q.id = a.question_id
 WHERE a.session_id = :sid AND a.is_correct
   AND NOT EXISTS (SELECT 1 FROM question_attempts b
                    WHERE b.user_id = a.user_id AND b.question_id = a.question_id AND b.is_correct
                      AND b.test_module_attempt_id IS NULL AND b.id < a.id)
"""


def results(db: Session, user: User, session_id: int) -> SessionResults:
    session = _load_session(db, user.id, session_id)
    if session.status == "active":
        raise Conflict("Finish the session to see the results", code="session_active")
    questions = _questions(db, [i.question_id for i in session.items])
    attempts = _attempts(db, session.id)
    items: list[ResultItem] = []
    by_skill: dict[str, SkillBreakdown] = {}
    for item in session.items:
        q = questions[item.question_id]
        a = attempts.get(q.id)
        items.append(ResultItem(
            position=item.position, question_id=q.id, external_id=q.external_id,
            skill=question_service.skill_ref(q), difficulty=q.difficulty, qtype=q.qtype, source=q.source,
            stimulus_html=q.stimulus_html, stem_html=q.stem_html,
            choices=[ChoiceOut(label=c.label, content_html=c.content_html) for c in q.choices],
            selected_label=a.selected_label if a else None, spr_response=a.spr_response if a else None,
            is_correct=bool(a and a.is_correct), answered=a is not None,
            time_spent_ms=a.time_spent_ms if a else 0, reveal=_reveal(q),
        ))
        stat = by_skill.setdefault(q.skill.code, SkillBreakdown(code=q.skill.code, name=q.skill.name, total=0, correct=0))
        stat.total += 1
        stat.correct += int(bool(a and a.is_correct))
    answered = len(attempts)
    correct = sum(a.is_correct for a in attempts.values())
    total_time = sum(a.time_spent_ms for a in attempts.values())
    xp = db.execute(text(XP_IN_SESSION_SQL), {"sid": session.id}).scalar_one() + (SESSION_XP if answered else 0)
    return SessionResults(
        id=session.id, mode=session.mode, status=session.status, started_at=session.started_at,
        finished_at=session.finished_at, question_count=session.question_count, answered=answered, correct=correct,
        percent=round(100 * correct / session.question_count, 1) if session.question_count else 0.0,
        total_time_ms=total_time, avg_time_ms=total_time // answered if answered else 0, xp_earned=xp,
        by_skill=sorted(by_skill.values(), key=lambda s: s.correct / s.total), items=items,
    )


MISTAKES_SQL = """
SELECT m.question_id, q.external_id, m.difficulty, m.qtype, m.wrong_attempts, m.last_attempt_at,
       m.selected_label, m.spr_response,
       sk.code AS skill_code, sk.name AS skill_name, d.code AS domain_code, d.name AS domain_name,
       sec.code AS section_code,
       left(btrim(regexp_replace(coalesce(nullif(q.stimulus_html, ''), q.stem_html), '<[^>]*>', ' ', 'g')), 160) AS preview,
       count(*) OVER () AS total_count
  FROM v_user_mistakes m
  JOIN questions q  ON q.id = m.question_id
  JOIN skills sk    ON sk.id = m.skill_id
  JOIN domains d    ON d.id = sk.domain_id
  JOIN sections sec ON sec.id = d.section_id
 WHERE m.user_id = :uid
   AND (cardinality(CAST(:skills AS text[])) = 0 OR sk.code = ANY(:skills))
   AND (CAST(:section AS text) IS NULL OR sec.code = :section)
 ORDER BY m.last_attempt_at DESC
 LIMIT :limit OFFSET :offset
"""


def list_mistakes(db: Session, user: User, skills: list[str], section: str | None,
                  page: int, page_size: int) -> Page[MistakeItem]:
    rows = db.execute(text(MISTAKES_SQL), {
        "uid": user.id, "skills": [s.upper() for s in skills], "section": section.upper() if section else None,
        "limit": page_size, "offset": (page - 1) * page_size,
    }).mappings().all()
    items = [MistakeItem(
        question_id=r["question_id"], external_id=r["external_id"], difficulty=r["difficulty"], qtype=r["qtype"],
        preview=r["preview"] or "", wrong_attempts=r["wrong_attempts"], last_attempt_at=r["last_attempt_at"],
        selected_label=r["selected_label"], spr_response=r["spr_response"],
        skill=SkillRef(code=r["skill_code"], name=r["skill_name"], domain_code=r["domain_code"],
                       domain_name=r["domain_name"], section_code=r["section_code"]),
    ) for r in rows]
    total = rows[0]["total_count"] if rows else 0
    return Page(items=items, total=total, page=page, page_size=page_size)
