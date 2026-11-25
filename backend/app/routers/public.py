from __future__ import annotations

from datetime import date

from fastapi import APIRouter

from app.core.database import DbSession
from app.schemas.public import PublicOverview, SatDatesOut
from app.services import public as public_service

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/overview", response_model=PublicOverview,
            summary="Live numbers and topic cards for the landing page (no login)")
def overview(db: DbSession) -> PublicOverview:
    return public_service.overview(db)


@router.get("/sat-dates", response_model=SatDatesOut, summary="Upcoming typical SAT dates for the onboarding form")
def sat_dates() -> SatDatesOut:
    return public_service.upcoming_sat_dates(date.today())
