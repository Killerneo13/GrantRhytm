from __future__ import annotations

from fastapi import APIRouter

from app.core.database import DbSession
from app.core.security import CurrentUser
from app.schemas.taxonomy import SectionOut
from app.services import taxonomy as taxonomy_service

router = APIRouter(tags=["taxonomy"])


@router.get("/taxonomy", response_model=list[SectionOut],
            summary="Sections → domains → skills with the number of active questions")
def get_taxonomy(_: CurrentUser, db: DbSession) -> list[SectionOut]:
    return taxonomy_service.get_taxonomy(db)
