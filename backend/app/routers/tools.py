from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.core.database import DbSession
from app.core.security import CurrentUser
from app.schemas.mock_tests import ScoreEstimateIn, ScoreEstimateOut, SectionEstimateOut
from app.services import scoring

router = APIRouter(prefix="/tools", tags=["tools"])


@router.post("/score-estimate", response_model=ScoreEstimateOut,
             summary="Score calculator: correct answers per module (27 R&W / 22 Math) → approximate scaled score")
def score_estimate(data: ScoreEstimateIn, _: CurrentUser, db: DbSession) -> ScoreEstimateOut:
    rw = scoring.estimate_section(db, "RW", data.rw_module1, data.rw_module2,
                                  None if data.rw_variant == "auto" else data.rw_variant)
    math = scoring.estimate_section(db, "MATH", data.math_module1, data.math_module2,
                                    None if data.math_variant == "auto" else data.math_variant)
    total = rw.scaled + math.scaled
    return ScoreEstimateOut(rw=SectionEstimateOut(**rw.__dict__), math=SectionEstimateOut(**math.__dict__), total=total,
                            low=max(400, total - scoring.PREDICTION_MARGIN), high=min(1600, total + scoring.PREDICTION_MARGIN),
                            threshold=get_settings().adaptive_threshold)
