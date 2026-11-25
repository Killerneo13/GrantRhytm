from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, File, Query, UploadFile, status

from app.core.config import get_settings
from app.core.database import DbSession
from app.core.errors import AppError
from app.core.security import AdminUser
from app.schemas.admin import (
    AdminOverview,
    AdminQuestionIn,
    AdminQuestionOut,
    AdminQuestionRow,
    AdminUserOut,
    AdminUserPatch,
    ImportJobOut,
    ImportReportOut,
)
from app.schemas.common import Page
from app.services import admin as admin_service
from app.services import importer, leaderboard

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/overview", response_model=AdminOverview, summary="Users, questions, activity of the last 7 days, imports")
def overview(_: AdminUser, db: DbSession) -> AdminOverview:
    return admin_service.overview(db)


@router.get("/questions", response_model=Page[AdminQuestionRow], summary="All questions incl. hidden ones")
def list_questions(_: AdminUser, db: DbSession, q: str | None = None, skill: str | None = None,
                   status_: Annotated[str, Query(alias="status", pattern="^(all|active|inactive)$")] = "all",
                   page: Annotated[int, Query(ge=1)] = 1,
                   page_size: Annotated[int, Query(ge=1, le=100)] = 25) -> Page[AdminQuestionRow]:
    return admin_service.list_questions(db, q, skill, status_, page, page_size)


@router.get("/questions/{question_id}", response_model=AdminQuestionOut,
            summary="Question with correct answers, stats and audit history")
def get_question(question_id: int, _: AdminUser, db: DbSession) -> AdminQuestionOut:
    return admin_service.get_question(db, question_id)


@router.post("/questions", response_model=AdminQuestionOut, status_code=status.HTTP_201_CREATED,
             summary="Create a question (HTML is sanitised; audit trigger records the author)")
def create_question(data: AdminQuestionIn, admin: AdminUser, db: DbSession) -> AdminQuestionOut:
    return admin_service.create_question(db, admin, data)


@router.put("/questions/{question_id}", response_model=AdminQuestionOut,
            summary="Update a question and its choices (SET LOCAL app.user_id for the audit)")
def update_question(question_id: int, data: AdminQuestionIn, admin: AdminUser, db: DbSession) -> AdminQuestionOut:
    return admin_service.update_question(db, admin, question_id, data)


@router.delete("/questions/{question_id}", summary="Delete an unused question, or hide (deactivate) one with history")
def delete_question(question_id: int, admin: AdminUser, db: DbSession) -> dict[str, Any]:
    return admin_service.delete_question(db, admin, question_id)


async def _read_upload(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_mb * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise AppError(f"File is larger than {get_settings().max_upload_mb} MB", code="file_too_large", status_code=413)
    if not content:
        raise AppError("The file is empty", code="empty_file", status_code=422)
    return content


async def _mapping(mapping: UploadFile | None) -> dict[str, Any] | None:
    if mapping is None:
        return None
    try:
        return importer.load_mapping(await mapping.read())
    except importer.ImportFormatError as exc:
        raise AppError(str(exc), code="bad_mapping", status_code=422) from exc


def _report(report: importer.ImportReport) -> ImportReportOut:
    return ImportReportOut(**{**report.__dict__, "errors": [e.__dict__ for e in report.errors]})


@router.post("/import/questions", response_model=ImportReportOut,
             summary="Import questions from CSV (multipart). dry_run=true validates only; false = one-transaction upsert",
             description="Columns are matched by data/import_mapping.yaml or by an uploaded `mapping` YAML file.")
async def import_questions(admin: AdminUser, db: DbSession, file: Annotated[UploadFile, File()],
                           mapping: Annotated[UploadFile | None, File()] = None, dry_run: bool = True) -> ImportReportOut:
    content = await _read_upload(file)
    try:
        report = importer.import_questions(db, content, file.filename or "upload.csv", await _mapping(mapping),
                                           dry_run=dry_run, user_id=admin.id)
    except importer.ImportFormatError as exc:
        raise AppError(str(exc), code="bad_file", status_code=422) from exc
    return _report(report)


@router.post("/import/vocab", response_model=ImportReportOut, summary="Import vocabulary from CSV (upsert by word)")
async def import_vocab(admin: AdminUser, db: DbSession, file: Annotated[UploadFile, File()],
                       mapping: Annotated[UploadFile | None, File()] = None, dry_run: bool = True) -> ImportReportOut:
    content = await _read_upload(file)
    try:
        report = importer.import_vocab(db, content, file.filename or "vocab.csv", await _mapping(mapping),
                                       dry_run=dry_run, user_id=admin.id)
    except importer.ImportFormatError as exc:
        raise AppError(str(exc), code="bad_file", status_code=422) from exc
    return _report(report)


@router.get("/import-jobs", response_model=list[ImportJobOut], summary="Import history (dry runs included)")
def import_jobs(_: AdminUser, db: DbSession, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[ImportJobOut]:
    return admin_service.import_jobs(db, limit)


@router.get("/users", response_model=Page[AdminUserOut], summary="Users with search")
def list_users(_: AdminUser, db: DbSession, q: str | None = None, page: Annotated[int, Query(ge=1)] = 1,
               page_size: Annotated[int, Query(ge=1, le=100)] = 25) -> Page[AdminUserOut]:
    return admin_service.list_users(db, q, page, page_size)


@router.patch("/users/{user_id}", response_model=AdminUserOut,
              summary="Change role or (de)activate a user; deactivation revokes all sessions")
def patch_user(user_id: int, data: AdminUserPatch, admin: AdminUser, db: DbSession) -> AdminUserOut:
    return admin_service.patch_user(db, admin, user_id, data)


@router.post("/leaderboard/refresh", summary="Refresh the weekly leaderboard (REFRESH MATERIALIZED VIEW CONCURRENTLY)")
def refresh_leaderboard(_: AdminUser, db: DbSession) -> dict[str, Any]:
    return {"refreshed_at": leaderboard.refresh(db)}
