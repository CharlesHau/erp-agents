from decimal import Decimal

import pytest

from app.core.money import round_amount


def test_rg05_round_half_up():
    assert round_amount(Decimal("2.345"), 2) == Decimal("2.35")
    assert round_amount(Decimal("-2.345"), 2) == Decimal("-2.35")
    assert round_amount(Decimal("10.5"), 0) == Decimal("11")


def test_rg05_float_rejected():
    with pytest.raises(TypeError):
        round_amount(2.345, 2)
