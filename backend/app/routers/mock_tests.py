from __future__ import annotations

from fastapi import APIRouter

from app.core.database import DbSession
from app.core.security import CurrentUser
from app.schemas.mock_tests import (
    AttemptHistoryItem,
    CurrentOut,
    MockTestOut,
    ReportOut,
    SubmitModuleIn,
    SubmitModuleOut,
    TestAnswerIn,
    TestAnswerOut,
)
from app.services import mock_tests as test_service

router = APIRouter(tags=["mock tests"])


@router.get("/mock-tests", response_model=list[MockTestOut],
            summary="Published practice tests with structure, your active attempt and last score")
def list_tests(user: CurrentUser, db: DbSession) -> list[MockTestOut]:
    return test_service.list_tests(db, user)


@router.post("/mock-tests/{mock_test_id}/attempts", response_model=CurrentOut,
             summary="Start a test (or resume the unfinished attempt): opens R&W module 1")
def start(mock_test_id: int, user: CurrentUser, db: DbSession) -> CurrentOut:
    return test_service.start_attempt(db, user, mock_test_id)


@router.get("/test-attempts", response_model=list[AttemptHistoryItem], summary="Your test history")
def history(user: CurrentUser, db: DbSession) -> list[AttemptHistoryItem]:
    return test_service.history(db, user)


@router.get("/test-attempts/{attempt_id}/current", response_model=CurrentOut,
            summary="Current stage: module questions (no answers), saved answers, server-side remaining time, or break",
            description="If the module time ran out while you were away, it is submitted now and the next "
                        "module starts at this moment.")
def get_current(attempt_id: int, user: CurrentUser, db: DbSession) -> CurrentOut:
    return test_service.current(db, user, attempt_id)


@router.put("/test-attempts/{attempt_id}/answers", response_model=TestAnswerOut,
            summary="Autosave an answer / flag in the current module (upsert)")
def save_answer(attempt_id: int, data: TestAnswerIn, user: CurrentUser, db: DbSession) -> TestAnswerOut:
    return test_service.save_answer(db, user, attempt_id, data)


@router.post("/test-attempts/{attempt_id}/submit-module", response_model=SubmitModuleOut,
             summary="Submit the current module: module 1 → adaptive module 2, last R&W module → break, last → finish")
def submit_module(attempt_id: int, data: SubmitModuleIn, user: CurrentUser, db: DbSession) -> SubmitModuleOut:
    return test_service.submit_module(db, user, attempt_id, data.module_attempt_id)


@router.post("/test-attempts/{attempt_id}/continue", response_model=CurrentOut,
             summary="End the break and start the next section")
def continue_test(attempt_id: int, user: CurrentUser, db: DbSession) -> CurrentOut:
    return test_service.continue_after_break(db, user, attempt_id)


@router.post("/test-attempts/{attempt_id}/finish", response_model=ReportOut,
             summary="Finish the test (CALL finish_test_attempt): scores, status and +100 XP in one transaction")
def finish(attempt_id: int, user: CurrentUser, db: DbSession) -> ReportOut:
    return test_service.finish(db, user, attempt_id)


@router.get("/test-attempts/{attempt_id}/report", response_model=ReportOut,
            summary="Report: R&W, Math and total (approximate), modules, domains, every question reviewed")
def report(attempt_id: int, user: CurrentUser, db: DbSession) -> ReportOut:
    return test_service.report(db, user, attempt_id)
