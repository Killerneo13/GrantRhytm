import pytest

from app.services.spr_check import is_correct, to_number
from fractions import Fraction


@pytest.mark.parametrize("raw, expected", [
    ("0.5", Fraction(1, 2)), (".5", Fraction(1, 2)), ("1/2", Fraction(1, 2)), (" 1 / 2 ", Fraction(1, 2)),
    ("-3/2", Fraction(-3, 2)), ("-1.5", Fraction(-3, 2)), ("−1.5", Fraction(-3, 2)), ("1,500", Fraction(1500)),
    ("5.", Fraction(5)), ("abc", None), ("1/0", None),
])
def test_to_number(raw, expected):
    assert to_number(raw) == expected


@pytest.mark.parametrize("response, accepted, ok", [
    ("20", ["20"], True),
    ("20.0", ["20"], True),
    (".3", ["3/10", "0.3"], True),
    ("3/10", ["0.3"], True),
    ("6/20", ["3/10"], True),            # эквивалентная дробь
    ("-1.5", ["-3/2"], True),
    ("-3/2", ["-1.5"], True),
    ("1.5", ["-3/2"], False),            # знак важен
    (".333", ["1/3"], True),             # усечённая десятичная
    (".3333", ["1/3"], True),
    (".667", ["2/3"], True),             # округлённая
    (".666", ["2/3"], True),             # усечённая
    (".33", ["1/3"], False),             # слишком мало знаков
    ("", ["1"], False),
    ("13", ["13"], True),
    ("13", None, False),
])
def test_is_correct(response, accepted, ok):
    assert is_correct(response, accepted) is ok
