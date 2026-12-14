from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from app.api.milk_common import decimal_value


class SerialTransport(Protocol):
    def exchange(self, frame: bytes) -> bytes: ...


class UsbTransport(Protocol):
    def exchange(self, frame: bytes) -> bytes: ...


class NetworkTransport(Protocol):
    def exchange(self, frame: bytes) -> bytes: ...


class MilkAnalyzer(Protocol):
    def reading(self, name: str, value: str, unit: str) -> tuple[Decimal, str]: ...


class WeighingScale(Protocol):
    def reading(self, name: str, value: str, unit: str) -> tuple[Decimal, str]: ...


class ReceiptPrinter(Protocol):
    def render(self, receipt_reference: str) -> str: ...


_UNITS = {
    "fat": {"%": (1, "%")},
    "snf": {"%": (1, "%")},
    "clr": {"CLR": (1, "CLR")},
    "quantity": {"L": (1, "L"), "mL": (Decimal("0.001"), "L")},
    "weight": {"kg": (1, "kg"), "g": (Decimal("0.001"), "kg")},
    "density": {"kg/L": (1, "kg/L"), "g/mL": (1, "kg/L")},
    "temperature": {"C": (1, "C")},
}

_CATEGORIES = {
    "analyzer": {"fat", "snf", "clr", "density", "temperature"},
    "scale": {"weight", "quantity"},
    "printer": set(),
}


@dataclass(frozen=True)
class Simulator:
    category: str

    def reading(self, name: str, value: str, unit: str) -> tuple[Decimal, str]:
        if name not in _CATEGORIES[self.category] or unit not in _UNITS[name]:
            raise ValueError("Measurement or unit is incompatible with the device")
        factor, target = _UNITS[name][unit]
        normalized = decimal_value(value) * factor
        if (name != "temperature" and normalized < 0) or (
            name in {"quantity", "weight", "density"} and normalized == 0
        ):
            raise ValueError("Measurement must be positive")
        if name in {"fat", "snf"} and normalized > 100:
            raise ValueError("Percentage cannot exceed 100")
        if normalized != normalized.quantize(Decimal("0.000001")):
            raise ValueError("Conversion exceeds stored precision")
        return normalized, target

    def render(self, receipt_reference: str) -> str:
        if self.category != "printer":
            raise ValueError("Device is not a printer")
        return receipt_reference
