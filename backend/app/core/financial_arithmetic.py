from decimal import Decimal

MONEY = Decimal("0.0001")


def money(value):
    return Decimal(value).quantize(MONEY)


def allocation_outstanding(original, allocated, settled):
    original = money(original)
    allocated = money(allocated)
    settled = money(settled)
    if original < 0 or allocated < 0 or settled < 0:
        raise ValueError("Amounts must be nonnegative")
    if settled > allocated or allocated > original:
        raise ValueError("Settlement allocation exceeds its payable")
    return original - allocated, allocated - settled
