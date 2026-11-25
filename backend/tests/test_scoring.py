from __future__ import annotations

from sqlalchemy import text

from app.services.adaptive import choose_module2_variant


def test_adaptive_threshold():
    assert choose_module2_variant(4, 6, threshold=0.6) == "harder"     # 0.667
    assert choose_module2_variant(3, 6, threshold=0.6) == "easier"     # 0.5
    assert choose_module2_variant(17, 27, threshold=0.6) == "harder"   # 0.63
    assert choose_module2_variant(16, 27, threshold=0.6) == "easier"   # 0.59
    assert choose_module2_variant(0, 0) == "easier"


def test_scaled_score_table_is_monotonic_and_harder_is_higher():
    from app.core.database import SessionLocal
    with SessionLocal() as db:
        rows = db.execute(text(
            "SELECT s.code, sc.module2_variant::text AS v, sc.percent_correct AS p, sc.scaled_score AS score "
            "FROM score_conversion sc JOIN sections s ON s.id = sc.section_id ORDER BY 1, 2, 3")).all()
        assert len(rows) == 404
        series: dict[tuple, list[int]] = {}
        for r in rows:
            series.setdefault((r.code, r.v), []).append(r.score)
        for scores in series.values():
            assert scores == sorted(scores) and scores[0] == 200
        assert series[("RW", "harder")][-1] == 800 and series[("RW", "easier")][-1] == 640
        assert all(h >= e for h, e in zip(series[("MATH", "harder")], series[("MATH", "easier")]))
        assert db.execute(text("SELECT fn_scaled_score(1, 'harder', 75)")).scalar() == 670
        assert db.execute(text("SELECT fn_scaled_score(1, 'easier', 75)")).scalar() == 530
        assert db.execute(text("SELECT fn_scaled_score(1, 'harder', 150)")).scalar() == 800   # зажимается в 0..100
