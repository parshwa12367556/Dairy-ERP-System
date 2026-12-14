from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from app.core.financial_arithmetic import allocation_outstanding


@given(
    original=st.decimals(min_value=Decimal(0), max_value=Decimal(100000), places=4),
    allocated_fraction=st.integers(min_value=0, max_value=100),
    settled_fraction=st.integers(min_value=0, max_value=100),
)
def test_allocation_conservation(original, allocated_fraction, settled_fraction):
    allocated = (original * Decimal(allocated_fraction) / Decimal(100)).quantize(
        Decimal("0.0001")
    )
    settled = (allocated * Decimal(settled_fraction) / Decimal(100)).quantize(
        Decimal("0.0001")
    )
    remaining, settled_remaining = allocation_outstanding(original, allocated, settled)
    assert remaining >= 0
    assert settled_remaining >= 0
    assert original == remaining + allocated
    assert allocated == settled + settled_remaining
