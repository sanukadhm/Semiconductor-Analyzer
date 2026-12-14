import numpy as np
import pytest

from semiconductor_analyzer.domain.constants import (
    BOLTZMANN_CONSTANT_J_PER_K,
    ELEMENTARY_CHARGE_C,
)
from semiconductor_analyzer.domain.models.diode import shockley_diode_current

REFERENCE_BOLTZMANN_CONSTANT_J_PER_K = 1.380649e-23
REFERENCE_ELEMENTARY_CHARGE_C = 1.602176634e-19
IS_A = 1e-12
IDEALITY_FACTOR = 1.0
TEMPERATURE_K = 300.0


def shockley_reference_current(
    voltage_v: float | np.ndarray,
    saturation_current_a: float,
    ideality_factor: float,
    temperature_k: float,
) -> float | np.ndarray:
    voltage = np.asarray(voltage_v, dtype=np.float64)
    exponent = (
        REFERENCE_ELEMENTARY_CHARGE_C
        * voltage
        / (
            ideality_factor
            * REFERENCE_BOLTZMANN_CONSTANT_J_PER_K
            * temperature_k
        )
    )
    current = saturation_current_a * np.expm1(exponent)
    if voltage.ndim == 0:
        return float(current)
    return current


def test_physical_constants_match_exact_si_values() -> None:
    assert BOLTZMANN_CONSTANT_J_PER_K == REFERENCE_BOLTZMANN_CONSTANT_J_PER_K
    assert ELEMENTARY_CHARGE_C == REFERENCE_ELEMENTARY_CHARGE_C


def test_zero_voltage_produces_approximately_zero_current() -> None:
    current = shockley_diode_current(0.0, IS_A, IDEALITY_FACTOR, TEMPERATURE_K)

    assert current == pytest.approx(0.0, abs=1e-30)


def test_forward_current_matches_independent_equation_and_is_positive() -> None:
    voltage_v = 0.2
    current = shockley_diode_current(
        voltage_v, IS_A, IDEALITY_FACTOR, TEMPERATURE_K
    )
    expected = shockley_reference_current(
        voltage_v, IS_A, IDEALITY_FACTOR, TEMPERATURE_K
    )

    assert current > 0.0
    assert current == pytest.approx(expected, rel=1e-12)


def test_reverse_current_approaches_negative_saturation_current_limit() -> None:
    voltage_v = -1.0
    current = shockley_diode_current(
        voltage_v, IS_A, IDEALITY_FACTOR, TEMPERATURE_K
    )
    expected = shockley_reference_current(
        voltage_v, IS_A, IDEALITY_FACTOR, TEMPERATURE_K
    )

    assert current == pytest.approx(expected, rel=1e-12)
    assert current == pytest.approx(-IS_A, rel=1e-12)


def test_forward_current_increases_monotonically_and_matches_equation() -> None:
    voltage_v = np.array([0.05, 0.1, 0.2, 0.3])
    current = shockley_diode_current(
        voltage_v, IS_A, IDEALITY_FACTOR, TEMPERATURE_K
    )
    expected = shockley_reference_current(
        voltage_v, IS_A, IDEALITY_FACTOR, TEMPERATURE_K
    )

    assert np.all(np.diff(current) > 0.0)
    np.testing.assert_allclose(current, expected, rtol=1e-12, atol=0.0)


def test_small_forward_voltage_retains_expm1_precision() -> None:
    voltage_v = 1e-12
    current = shockley_diode_current(
        voltage_v, IS_A, IDEALITY_FACTOR, TEMPERATURE_K
    )
    expected = shockley_reference_current(
        voltage_v, IS_A, IDEALITY_FACTOR, TEMPERATURE_K
    )

    assert current > 0.0
    assert current == pytest.approx(expected, rel=1e-12)


def test_large_but_representable_forward_exponent_matches_equation() -> None:
    voltage_v = 1.5
    saturation_current_a = 1e-300
    current = shockley_diode_current(
        voltage_v, saturation_current_a, IDEALITY_FACTOR, TEMPERATURE_K
    )
    expected = shockley_reference_current(
        voltage_v, saturation_current_a, IDEALITY_FACTOR, TEMPERATURE_K
    )

    assert current > 0.0
    assert np.isfinite(current)
    assert current == pytest.approx(expected, rel=1e-12)


def test_temperature_changes_current_when_saturation_current_is_fixed() -> None:
    voltage_v = 0.2
    current_at_250_k = shockley_diode_current(voltage_v, IS_A, IDEALITY_FACTOR, 250.0)
    current_at_400_k = shockley_diode_current(voltage_v, IS_A, IDEALITY_FACTOR, 400.0)
    expected_at_250_k = shockley_reference_current(
        voltage_v, IS_A, IDEALITY_FACTOR, 250.0
    )
    expected_at_400_k = shockley_reference_current(
        voltage_v, IS_A, IDEALITY_FACTOR, 400.0
    )

    assert current_at_250_k > current_at_400_k
    assert current_at_250_k == pytest.approx(expected_at_250_k, rel=1e-12)
    assert current_at_400_k == pytest.approx(expected_at_400_k, rel=1e-12)


def test_scalar_input_returns_python_float() -> None:
    current = shockley_diode_current(0.1, IS_A, IDEALITY_FACTOR, TEMPERATURE_K)

    assert isinstance(current, float)
    assert current > 0.0


def test_array_input_preserves_shape_and_calculates_each_voltage() -> None:
    voltages = np.array([0.0, 0.1, 0.2])
    currents = shockley_diode_current(
        voltages, IS_A, IDEALITY_FACTOR, TEMPERATURE_K
    )
    expected = shockley_reference_current(
        voltages, IS_A, IDEALITY_FACTOR, TEMPERATURE_K
    )

    assert isinstance(currents, np.ndarray)
    assert currents.shape == voltages.shape
    np.testing.assert_allclose(currents, expected, rtol=1e-12, atol=0.0)


@pytest.mark.parametrize(
    ("parameter", "value"),
    [
        ("saturation_current_a", 0.0),
        ("saturation_current_a", -IS_A),
        ("saturation_current_a", float("inf")),
        ("ideality_factor", 0.0),
        ("ideality_factor", -1.0),
        ("ideality_factor", float("nan")),
        ("temperature_k", 0.0),
        ("temperature_k", -300.0),
        ("temperature_k", float("inf")),
    ],
)
def test_invalid_parameters_raise_clear_errors(parameter: str, value: float) -> None:
    parameters = {
        "saturation_current_a": IS_A,
        "ideality_factor": IDEALITY_FACTOR,
        "temperature_k": TEMPERATURE_K,
    }
    parameters[parameter] = value

    with pytest.raises(ValueError, match=parameter):
        shockley_diode_current(0.1, **parameters)


def test_non_finite_voltage_is_rejected() -> None:
    with pytest.raises(ValueError, match="voltage_v"):
        shockley_diode_current(float("nan"), IS_A, IDEALITY_FACTOR, TEMPERATURE_K)


def test_complex_voltage_is_rejected() -> None:
    with pytest.raises(ValueError, match="finite real values"):
        shockley_diode_current(0.1 + 0.2j, IS_A, IDEALITY_FACTOR, TEMPERATURE_K)


def test_unrepresentable_forward_current_raises_overflow_error() -> None:
    with pytest.raises(OverflowError, match="float64 range"):
        shockley_diode_current(100.0, IS_A, IDEALITY_FACTOR, TEMPERATURE_K)
