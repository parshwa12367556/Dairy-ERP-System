from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, localcontext

ROUNDING = {"half_up": ROUND_HALF_UP, "half_even": ROUND_HALF_EVEN}


@dataclass(frozen=True)
class Price:
    fat: Decimal
    snf: Decimal | None
    amount: Decimal
    rate: Decimal
    basis_quantity: Decimal


def from_clr(clr, fat, formula):
    with localcontext() as ctx:
        ctx.prec = 42
        return (
            clr / Decimal(formula["divisor"])
            + Decimal(formula["fat_factor"]) * fat
            + Decimal(formula["offset"])
        ).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def calculate(chart, quantity, unit, fat, snf=None, *, clr=None, density=None):
    if quantity <= 0 or not 0 <= fat <= 100 or unit not in {"L", "kg"}:
        raise ValueError("Invalid milk measurement")
    with localcontext() as ctx:
        ctx.prec = 42
        base = quantity
        if unit != chart.basis:
            if (
                chart.basis != "kg"
                or unit != "L"
                or not chart.allow_density
                or not density
                or density <= 0
            ):
                raise ValueError("An approved unit conversion is required")
            base = quantity * density
        if snf is None and clr is not None and chart.clr_formula:
            snf = from_clr(clr, fat, chart.clr_formula)
        if snf is not None and not 0 <= snf <= 100:
            raise ValueError("Invalid SNF")
        if chart.method == "fat_only":
            raw = base * fat * chart.fat_rate
        elif chart.method == "fat_snf" and snf is not None:
            raw = base * (fat * chart.fat_rate + snf * chart.snf_rate) / Decimal(100)
        else:
            raise ValueError("SNF is required for this method")
        amount = raw.quantize(
            Decimal(1).scaleb(-chart.precision), rounding=ROUNDING[chart.rounding]
        )
        rate = (amount / quantity).quantize(Decimal("0.000001"), rounding=ROUNDING[chart.rounding])
        if amount >= Decimal("1e15") or rate >= Decimal("1e13"):
            raise ValueError("Amount or rate exceeds supported precision")
        return Price(fat, snf, amount, rate, base)
