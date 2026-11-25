from datetime import datetime, timezone

import pytest

from app.services.sm2 import Sm2State, new_ease_factor, review

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def run(grades):
    state, out = Sm2State(), []
    for g in grades:
        r = review(state, g, NOW)
        out.append(r)
        state = Sm2State(r.ease_factor, r.interval_days, r.repetitions)
    return out


def test_four_good_reviews_follow_1_6_15_38():
    results = run([4, 4, 4, 4])
    assert [r.interval_days for r in results] == [1, 6, 15, 38]
    assert all(r.ease_factor == 2.5 for r in results)           # Good (4) не меняет EF
    assert [r.status for r in results] == ["learning", "review", "review", "mastered"]


def test_manual_example_from_docs():
    # Easy, Good, Hard, Good — пример расчёта из главы 10
    results = run([5, 4, 3, 4])
    assert [(r.interval_days, r.ease_factor, r.repetitions) for r in results] == [
        (1, 2.6, 1), (6, 2.6, 2), (16, 2.46, 3), (39, 2.46, 4)]
    assert results[-1].due_at.date().isoformat() == "2026-02-09"


def test_again_resets_but_lowers_ease():
    results = run([4, 4, 1])
    assert results[-1].repetitions == 0 and results[-1].interval_days == 1
    assert results[-1].ease_factor == 1.96 and results[-1].status == "learning"


def test_ease_factor_never_below_minimum():
    assert new_ease_factor(1.3, 1) == 1.3
    results = run([1] * 10)
    assert min(r.ease_factor for r in results) == 1.3


def test_invalid_grade():
    with pytest.raises(ValueError):
        review(Sm2State(), 7, NOW)
