"""Adaptive mock tests.

Flow: R&W module 1 → R&W module 2 (easier/harder) → break → Math module 1 → Math module 2 → finish.
The server is the only clock: remaining time = started_at + limit − now. If a module ran out of
time while the student was away, it is submitted on the next request, and the following module
starts at THAT moment (so the student never loses time they were not present for).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.timeutils import utcnow
from app.models import MockTest, MockTestModule, QuestionAttempt, Section, TestAttempt, TestModuleAttempt, User
from app.schemas.mock_tests import (
    AttemptHistoryItem,
    BreakInfo,
    CurrentModule,
    CurrentOut,
    DomainScore,
    MockTestOut,
    ModuleQuestion,
    ModuleSummary,
    ReportOut,
    ReportQuestion,
    SavedAnswer,
    SectionPlan,
    SectionReport,
    SubmitModuleOut,
    TestAnswerIn,
    TestAnswerOut,
)
from app.schemas.practice import Reveal
from app.schemas.questions import ChoiceOut, QuestionDetail
from app.services import grading
from app.services import questions as question_service
from app.services.adaptive import choose_module2_variant
from app.services.practice import _questions

ACTIVE = ("in_progress", "on_break")


# ----------------------------------------------------------------- structure
@dataclass
class TestPlan:
    test: MockTest
    sections: list[Section]                       # в порядке экзамена (sort_order)
    modules: dict[tuple[int, int, str], MockTestModule]   # (section_id, module_no, variant) → модуль
    counts: dict[int, int]                         # module_id → число вопросов


def load_plan(db: Session, mock_test_id: int) -> TestPlan:
    test = db.get(MockTest, mock_test_id)
    if test is None:
        raise NotFound(f"Mock test {mock_test_id} not found")
    modules = list(db.scalars(select(MockTestModule).where(MockTestModule.mock_test_id == mock_test_id)))
    section_ids = {m.section_id for m in modules}
    sections = list(db.scalars(select(Section).where(Section.id.in_(section_ids)).order_by(Section.sort_order)))
    counts = dict(db.execute(text(
        "SELECT module_id, count(*) FROM mock_test_module_questions "
        "WHERE module_id IN (SELECT id FROM mock_test_modules WHERE mock_test_id = :t) GROUP BY module_id"
    ), {"t": mock_test_id}).all())
    return TestPlan(test, sections, {(m.section_id, m.module_no, m.variant): m for m in modules}, counts)


def list_tests(db: Session, user: User) -> list[MockTestOut]:
    out = []
    for test in db.scalars(select(MockTest).where(MockTest.is_published).order_by(MockTest.id)):
        plan = load_plan(db, test.id)
        sections = []
        for s in plan.sections:
            m1 = plan.modules.get((s.id, 1, "standard"))
            m2 = plan.modules.get((s.id, 2, "harder")) or plan.modules.get((s.id, 2, "easier"))
            mods = [m for m in (m1, m2) if m]
            sections.append(SectionPlan(code=s.code, name=s.name, questions=sum(plan.counts.get(m.id, 0) for m in mods),
                                        minutes=sum(m.time_limit_sec for m in mods) // 60))
        stats = db.execute(text("""
            SELECT (SELECT id FROM test_attempts WHERE user_id = :u AND mock_test_id = :t
                     AND status IN ('in_progress', 'on_break') ORDER BY started_at DESC LIMIT 1) AS active_id,
                   (SELECT total_scaled FROM test_attempts WHERE user_id = :u AND mock_test_id = :t
                     AND status = 'finished' ORDER BY finished_at DESC LIMIT 1) AS last_total,
                   (SELECT count(*) FROM test_attempts WHERE user_id = :u AND mock_test_id = :t
                     AND status = 'finished') AS finished
        """), {"u": user.id, "t": test.id}).mappings().one()
        out.append(MockTestOut(
            id=test.id, title=test.title, slug=test.slug, description=test.description, break_sec=test.break_sec,
            sections=sections, total_questions=sum(s.questions for s in sections),
            total_minutes=sum(s.minutes for s in sections), active_attempt_id=stats["active_id"],
            last_total=stats["last_total"], attempts_finished=stats["finished"],
        ))
    return out


# ----------------------------------------------------------------- attempts
def _attempt(db: Session, user: User, attempt_id: int, lock: bool = False) -> TestAttempt:
    stmt = select(TestAttempt).where(TestAttempt.id == attempt_id)
    if lock:
        stmt = stmt.with_for_update()   # два одновременных submit не создадут два модуля
    attempt = db.scalar(stmt)
    if attempt is None or attempt.user_id != user.id:
        raise NotFound(f"Test attempt {attempt_id} not found")
    return attempt


def _open_module(db: Session, attempt_id: int) -> TestModuleAttempt | None:
    return db.scalar(select(TestModuleAttempt).where(TestModuleAttempt.test_attempt_id == attempt_id,
                                                     TestModuleAttempt.submitted_at.is_(None)))


def _taken(db: Session, attempt_id: int) -> list[tuple[TestModuleAttempt, MockTestModule]]:
    rows = db.execute(select(TestModuleAttempt, MockTestModule)
                      .join(MockTestModule, MockTestModule.id == TestModuleAttempt.module_id)
                      .where(TestModuleAttempt.test_attempt_id == attempt_id)
                      .order_by(TestModuleAttempt.started_at, TestModuleAttempt.id)).all()
    return [(r[0], r[1]) for r in rows]


def _start_module(db: Session, attempt: TestAttempt, module: MockTestModule) -> TestModuleAttempt:
    tma = TestModuleAttempt(test_attempt_id=attempt.id, module_id=module.id, started_at=utcnow())
    db.add(tma)
    db.flush()
    return tma


def start_attempt(db: Session, user: User, mock_test_id: int) -> CurrentOut:
    plan = load_plan(db, mock_test_id)
    if not plan.test.is_published:
        raise NotFound(f"Mock test {mock_test_id} not found")
    active = db.scalar(select(TestAttempt).where(TestAttempt.user_id == user.id,
                                                 TestAttempt.mock_test_id == mock_test_id,
                                                 TestAttempt.status.in_(ACTIVE)))
    if active:   # уже начатый тест не дублируем — продолжаем его
        return current(db, user, active.id)
    attempt = TestAttempt(user_id=user.id, mock_test_id=mock_test_id, status="in_progress", started_at=utcnow())
    db.add(attempt)
    db.flush()
    _start_module(db, attempt, plan.modules[(plan.sections[0].id, 1, "standard")])
    return current(db, user, attempt.id)


def _deadline(tma: TestModuleAttempt, module: MockTestModule):
    return tma.started_at + timedelta(seconds=module.time_limit_sec)


def _remaining(tma: TestModuleAttempt, module: MockTestModule) -> int:
    return max(0, int((_deadline(tma, module) - utcnow()).total_seconds()))


def _expired(tma: TestModuleAttempt, module: MockTestModule) -> bool:
    return utcnow() > _deadline(tma, module) + timedelta(seconds=get_settings().test_grace_sec)


def _correct_in_module(db: Session, tma_id: int) -> int:
    return db.execute(text("SELECT count(*) FROM question_attempts WHERE test_module_attempt_id = :id AND is_correct"),
                      {"id": tma_id}).scalar_one()


def _advance(db: Session, attempt: TestAttempt, plan: TestPlan, tma: TestModuleAttempt,
             module: MockTestModule) -> tuple[str, str | None]:
    """Close the module and move to the next stage. Returns (next_stage, chosen_variant)."""
    tma.correct_count = _correct_in_module(db, tma.id)
    tma.submitted_at = max(utcnow(), tma.started_at)
    db.flush()
    if module.module_no == 1:
        variant = choose_module2_variant(tma.correct_count, plan.counts.get(module.id, 0))
        _start_module(db, attempt, plan.modules[(module.section_id, 2, variant)])
        return "module", variant
    index = [s.id for s in plan.sections].index(module.section_id)
    if index + 1 < len(plan.sections):
        if plan.test.break_sec > 0:
            attempt.status = "on_break"
            attempt.break_started_at = utcnow()
            db.flush()
            return "break", None
        _start_module(db, attempt, plan.modules[(plan.sections[index + 1].id, 1, "standard")])
        return "module", None
    _finish(db, attempt)
    return "finished", None


def _finish(db: Session, attempt: TestAttempt) -> None:
    # Баллы, статус и +100 XP считает процедура в БД — одной транзакцией.
    db.execute(text("CALL finish_test_attempt(:id)"), {"id": attempt.id})
    db.flush()
    db.refresh(attempt)


def _catch_up(db: Session, attempt: TestAttempt, plan: TestPlan) -> None:
    """Submit a module whose time ran out while the student was away."""
    tma = _open_module(db, attempt.id)
    if tma is None:
        return
    module = db.get(MockTestModule, tma.module_id)
    if _expired(tma, module):
        _advance(db, attempt, plan, tma, module)


def current(db: Session, user: User, attempt_id: int) -> CurrentOut:
    attempt = _attempt(db, user, attempt_id, lock=True)
    plan = load_plan(db, attempt.mock_test_id)
    if attempt.status == "in_progress":
        _catch_up(db, attempt, plan)
    base = dict(attempt_id=attempt.id, mock_test_id=attempt.mock_test_id, title=plan.test.title, status=attempt.status)

    if attempt.status == "finished":
        return CurrentOut(**base, stage="finished", module=None, break_info=None)
    if attempt.status == "on_break":
        taken_sections = {m.section_id for _, m in _taken(db, attempt.id)}
        next_section = next(s for s in plan.sections if s.id not in taken_sections)
        left = plan.test.break_sec - (utcnow() - attempt.break_started_at).total_seconds()
        return CurrentOut(**base, stage="break", module=None,
                          break_info=BreakInfo(remaining_sec=max(0, int(left)), total_sec=plan.test.break_sec,
                                               next_section=next_section.name))

    tma = _open_module(db, attempt.id)
    module = db.get(MockTestModule, tma.module_id)
    section = next(s for s in plan.sections if s.id == module.section_id)
    section_index = [s.id for s in plan.sections].index(section.id)
    rows = db.execute(text("SELECT position, question_id FROM mock_test_module_questions "
                           "WHERE module_id = :m ORDER BY position"), {"m": module.id}).all()
    questions = _questions(db, [r.question_id for r in rows])
    answers = db.scalars(select(QuestionAttempt).where(QuestionAttempt.test_module_attempt_id == tma.id))
    return CurrentOut(**base, stage="module", break_info=None, module=CurrentModule(
        module_attempt_id=tma.id, section_code=section.code, section_name=section.name, module_no=module.module_no,
        variant=module.variant, index=section_index * 2 + module.module_no, total_modules=len(plan.sections) * 2,
        time_limit_sec=module.time_limit_sec, remaining_sec=_remaining(tma, module), started_at=tma.started_at,
        questions=[ModuleQuestion(position=r.position, question=_detail(questions[r.question_id])) for r in rows],
        answers=[SavedAnswer(question_id=a.question_id, selected_label=a.selected_label, spr_response=a.spr_response,
                             is_flagged=a.is_flagged) for a in answers],
    ))


def _detail(q) -> QuestionDetail:
    return QuestionDetail(
        id=q.id, external_id=q.external_id, skill=question_service.skill_ref(q), difficulty=q.difficulty,
        qtype=q.qtype, source=q.source, stimulus_html=q.stimulus_html, stem_html=q.stem_html,
        choices=[ChoiceOut(label=c.label, content_html=c.content_html) for c in q.choices],
        bookmarked=False, note=None, last_attempt=None,
    )


def save_answer(db: Session, user: User, attempt_id: int, data: TestAnswerIn) -> TestAnswerOut:
    attempt = _attempt(db, user, attempt_id, lock=True)
    if attempt.status != "in_progress":
        raise Conflict("The test is not in a module right now", code="not_in_module")
    tma = _open_module(db, attempt.id)
    module = db.get(MockTestModule, tma.module_id)
    if _expired(tma, module):
        _advance(db, attempt, load_plan(db, attempt.mock_test_id), tma, module)
        db.commit()
        raise Conflict("Time is up for this module", code="time_up")
    in_module = db.execute(text("SELECT 1 FROM mock_test_module_questions WHERE module_id = :m AND question_id = :q"),
                           {"m": module.id, "q": data.question_id}).first()
    if not in_module:
        raise AppError("This question is not in the current module", code="not_in_module", status_code=422)

    question = question_service.load_question(db, data.question_id, include_inactive=True)
    spr = data.spr_response.strip() if data.spr_response and data.spr_response.strip() else None
    if data.selected_label or spr:
        grading.validate_answer_kind(question, data.selected_label, spr)
    values = dict(user_id=user.id, question_id=question.id, test_module_attempt_id=tma.id,
                  selected_label=data.selected_label, spr_response=spr, is_flagged=data.is_flagged,
                  is_correct=grading.is_answer_correct(question, data.selected_label, spr),
                  time_spent_ms=data.time_spent_ms)
    # Автосохранение = upsert по UNIQUE (test_module_attempt_id, question_id); время копится.
    stmt = pg_insert(QuestionAttempt).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["test_module_attempt_id", "question_id"],
        set_={"selected_label": stmt.excluded.selected_label, "spr_response": stmt.excluded.spr_response,
              "is_flagged": stmt.excluded.is_flagged, "is_correct": stmt.excluded.is_correct,
              "time_spent_ms": QuestionAttempt.time_spent_ms + stmt.excluded.time_spent_ms},
    )
    db.execute(stmt)
    counts = db.execute(text(
        "SELECT count(*) FILTER (WHERE num_nonnulls(selected_label, spr_response) = 1), count(*) FILTER (WHERE is_flagged) "
        "FROM question_attempts WHERE test_module_attempt_id = :id"), {"id": tma.id}).one()
    return TestAnswerOut(saved=True, answered=counts[0], flagged=counts[1], remaining_sec=_remaining(tma, module))


def submit_module(db: Session, user: User, attempt_id: int, module_attempt_id: int) -> SubmitModuleOut:
    attempt = _attempt(db, user, attempt_id, lock=True)
    tma = _open_module(db, attempt.id) if attempt.status == "in_progress" else None
    if tma is None or tma.id != module_attempt_id:
        raise Conflict("This module is already submitted", code="module_closed")
    module = db.get(MockTestModule, tma.module_id)
    stage, variant = _advance(db, attempt, load_plan(db, attempt.mock_test_id), tma, module)
    return SubmitModuleOut(next=stage, module2_variant=variant, current=current(db, user, attempt.id))


def continue_after_break(db: Session, user: User, attempt_id: int) -> CurrentOut:
    attempt = _attempt(db, user, attempt_id, lock=True)
    if attempt.status != "on_break":
        raise Conflict("The test is not on a break", code="not_on_break")
    plan = load_plan(db, attempt.mock_test_id)
    taken_sections = {m.section_id for _, m in _taken(db, attempt.id)}
    next_section = next(s for s in plan.sections if s.id not in taken_sections)
    attempt.status = "in_progress"
    db.flush()
    _start_module(db, attempt, plan.modules[(next_section.id, 1, "standard")])
    return current(db, user, attempt.id)


def finish(db: Session, user: User, attempt_id: int) -> ReportOut:
    attempt = _attempt(db, user, attempt_id, lock=True)
    if attempt.status != "finished":
        _finish(db, attempt)   # досрочное завершение: открытые модули закроет процедура
    return report(db, user, attempt_id)


# ----------------------------------------------------------------- report & history
REPORT_SQL = """
SELECT m.section_id, m.module_no, m.variant::text AS variant, mq.position, mq.question_id,
       tma.started_at, tma.submitted_at, m.time_limit_sec,
       qa.selected_label, qa.spr_response, coalesce(qa.is_correct, false) AS is_correct,
       coalesce(qa.is_flagged, false) AS is_flagged, coalesce(qa.time_spent_ms, 0) AS time_spent_ms,
       num_nonnulls(qa.selected_label, qa.spr_response) = 1 AS answered
  FROM test_module_attempts tma
  JOIN mock_test_modules m           ON m.id = tma.module_id
  JOIN mock_test_module_questions mq ON mq.module_id = m.id
  LEFT JOIN question_attempts qa     ON qa.test_module_attempt_id = tma.id AND qa.question_id = mq.question_id
 WHERE tma.test_attempt_id = :id
 ORDER BY m.section_id, m.module_no, mq.position
"""


def report(db: Session, user: User, attempt_id: int) -> ReportOut:
    attempt = _attempt(db, user, attempt_id)
    if attempt.status != "finished":
        raise Conflict("The report is available after the test is finished", code="not_finished")
    plan = load_plan(db, attempt.mock_test_id)
    rows = db.execute(text(REPORT_SQL), {"id": attempt.id}).mappings().all()
    questions = _questions(db, list({r["question_id"] for r in rows}))
    scaled = {"RW": attempt.rw_scaled, "MATH": attempt.math_scaled}

    sections: list[SectionReport] = []
    report_questions: list[ReportQuestion] = []
    for section in plan.sections:
        srows = [r for r in rows if r["section_id"] == section.id]
        modules: dict[int, ModuleSummary] = {}
        domains: dict[str, DomainScore] = {}
        for r in srows:
            q = questions[r["question_id"]]
            mod = modules.setdefault(r["module_no"], ModuleSummary(
                module_no=r["module_no"], variant=r["variant"], correct=0, total=0,
                time_used_sec=int(((r["submitted_at"] or attempt.finished_at) - r["started_at"]).total_seconds()),
                time_limit_sec=r["time_limit_sec"]))
            mod.total += 1
            mod.correct += int(r["is_correct"])
            dom = domains.setdefault(q.skill.domain.code, DomainScore(code=q.skill.domain.code, name=q.skill.domain.name,
                                                                      correct=0, total=0))
            dom.total += 1
            dom.correct += int(r["is_correct"])
            report_questions.append(ReportQuestion(
                section_code=section.code, module_no=r["module_no"], variant=r["variant"], position=r["position"],
                question_id=q.id, external_id=q.external_id, skill=question_service.skill_ref(q),
                difficulty=q.difficulty, qtype=q.qtype, source=q.source, stimulus_html=q.stimulus_html,
                stem_html=q.stem_html, choices=[ChoiceOut(label=c.label, content_html=c.content_html) for c in q.choices],
                selected_label=r["selected_label"], spr_response=r["spr_response"], is_correct=r["is_correct"],
                answered=r["answered"], is_flagged=r["is_flagged"], time_spent_ms=r["time_spent_ms"],
                reveal=Reveal(**question_service.reveal(q)),
            ))
        mods = sorted(modules.values(), key=lambda m: m.module_no)
        sections.append(SectionReport(
            code=section.code, name=section.name, scaled=scaled.get(section.code) or 200,
            correct=sum(m.correct for m in mods), total=sum(m.total for m in mods), modules=mods,
            domains=sorted(domains.values(), key=lambda d: d.code),
        ))
    return ReportOut(attempt_id=attempt.id, title=plan.test.title, started_at=attempt.started_at,
                     finished_at=attempt.finished_at, rw_scaled=attempt.rw_scaled, math_scaled=attempt.math_scaled,
                     total_scaled=attempt.total_scaled, sections=sections, questions=report_questions)


def history(db: Session, user: User) -> list[AttemptHistoryItem]:
    rows = db.execute(text("""
        SELECT ta.id, ta.mock_test_id, mt.title, ta.status::text AS status, ta.started_at, ta.finished_at,
               ta.rw_scaled, ta.math_scaled, ta.total_scaled
          FROM test_attempts ta JOIN mock_tests mt ON mt.id = ta.mock_test_id
         WHERE ta.user_id = :u ORDER BY ta.started_at DESC
    """), {"u": user.id}).mappings()
    return [AttemptHistoryItem(**r) for r in rows]
