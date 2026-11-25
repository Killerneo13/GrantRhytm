from __future__ import annotations

import pytest
from sqlalchemy import text

from scripts.build_mock_test import BuildError, build_plan, largest_remainder, save


def test_largest_remainder_keeps_total_and_proportions():
    rw = largest_remainder(27, {"INI": 0.26, "CAS": 0.28, "EOI": 0.20, "SEC": 0.26})
    assert rw == {"INI": 7, "CAS": 8, "EOI": 5, "SEC": 7} and sum(rw.values()) == 27
    math = largest_remainder(22, {"ALG": 0.35, "ADV": 0.35, "PSDA": 0.15, "GEO": 0.15})
    assert math == {"ALG": 8, "ADV": 8, "PSDA": 3, "GEO": 3}
    assert largest_remainder(6, {"easy": 0.5, "medium": 0.35, "hard": 0.15}) == {"easy": 3, "medium": 2, "hard": 1}


def test_demo_bank_is_too_small_without_reuse():
    from app.core.database import SessionLocal
    with SessionLocal() as db, pytest.raises(BuildError):
        build_plan(db, 27, 22, 32, 35, allow_reuse=False, seed=1)


def test_full_size_plan_with_reuse_and_save():
    from app.core.database import SessionLocal
    with SessionLocal() as db:
        plans = build_plan(db, 27, 22, 32, 35, allow_reuse=True, seed=1)
        assert [(p.section, p.module_no, p.variant, len(p.question_ids)) for p in plans] == [
            ("RW", 1, "standard", 27), ("RW", 2, "easier", 27), ("RW", 2, "harder", 27),
            ("MATH", 1, "standard", 22), ("MATH", 2, "easier", 22), ("MATH", 2, "harder", 22)]
        assert all(len(set(p.question_ids)) == len(p.question_ids) for p in plans)   # без повторов в модуле
        diff = dict(db.execute(text("SELECT id, difficulty::text FROM questions")).all())
        easier, harder = plans[4], plans[5]
        assert sum(diff[i] == "hard" for i in harder.question_ids) > sum(diff[i] == "hard" for i in easier.question_ids)
        test_id = save(db, plans, "Build test", "build-test-pytest", "", 10, publish=False)
        modules = db.execute(text("SELECT count(*) FROM mock_test_modules WHERE mock_test_id = :t"), {"t": test_id}).scalar()
        assert modules == 6
        db.rollback()
