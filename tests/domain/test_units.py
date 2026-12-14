import pytest

from semiconductor_analyzer.domain.units import length_to_meters


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        (1, "m", 1.0),
        (1, "cm", 1e-2),
        (1, "mm", 1e-3),
        (1, "um", 1e-6),
        (1, "nm", 1e-9),
    ],
)
def test_length_to_meters(value: float, unit: str, expected: float) -> None:
    assert length_to_meters(value, unit) == pytest.approx(expected)


def test_length_to_meters_rejects_unsupported_unit() -> None:
    with pytest.raises(ValueError, match="Unsupported length unit"):
        length_to_meters(1, "angstrom")  # type: ignore[arg-type]
