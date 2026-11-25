from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.database import check_database

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness + database connectivity")
def health() -> JSONResponse:
    try:
        ok = check_database()
    except Exception:  # noqa: BLE001 — любая ошибка соединения = база недоступна
        ok = False
    return JSONResponse({"status": "ok" if ok else "degraded", "database": "ok" if ok else "unavailable"},
                        status_code=200 if ok else 503)
