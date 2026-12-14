"""Explicit conversions to SI base units."""

from typing import Final, Literal

LengthUnit = Literal["m", "cm", "mm", "um", "nm"]

_METERS_PER_UNIT: Final[dict[LengthUnit, float]] = {
    "m": 1.0,
    "cm": 1e-2,
    "mm": 1e-3,
    "um": 1e-6,
    "nm": 1e-9,
}


def length_to_meters(value: float, unit: LengthUnit) -> float:
    """Convert a length to meters, the SI base unit for length."""
    try:
        scale = _METERS_PER_UNIT[unit]
    except KeyError as exc:
        raise ValueError(f"Unsupported length unit: {unit!r}") from exc
    return value * scale
