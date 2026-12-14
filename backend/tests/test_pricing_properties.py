from decimal import ROUND_HALF_UP, Decimal
from types import SimpleNamespace

import pytest

hypothesis = pytest.importorskip("hypothesis")
from hypothesis import given
from hypothesis import strategies as st

from app.core.milk_pricing import calculate


@given(
    quantity=st.decimals(min_value=Decimal("0.01"), max_value=1000, places=2),
    fat=st.decimals(min_value=0, max_value=100, places=2),
    snf=st.decimals(min_value=0, max_value=100, places=2),
)
def test_synthetic_fat_snf_calculation_preserves_decimal_rounding(quantity, fat, snf):
    chart = SimpleNamespace(
        basis="L",
        method="fat_snf",
        fat_rate=Decimal("35.25"),
        snf_rate=Decimal("20.45"),
        precision=2,
        rounding="half_up",
    )
    expected = (quantity * (fat * chart.fat_rate + snf * chart.snf_rate) / 100).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    assert calculate(chart, quantity, "L", fat, snf).amount == expected
