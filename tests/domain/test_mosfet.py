import numpy as np
import pytest

from semiconductor_analyzer.domain.models.mosfet import (
    nmos_beta,
    nmos_drain_current,
    nmos_operating_region,
)

THRESHOLD_V = 0.5
MOBILITY_M2_PER_V_S = 0.05
OXIDE_CAPACITANCE_F_PER_M2 = 1e-3
CHANNEL_WIDTH_M = 10e-6
CHANNEL_LENGTH_M = 1e-6
BETA_A_PER_V2 = (
    MOBILITY_M2_PER_V_S
    * OXIDE_CAPACITANCE_F_PER_M2
    * CHANNEL_WIDTH_M
    / CHANNEL_LENGTH_M
)


def reference_current(
    gate_source_voltage_v: float | np.ndarray,
    drain_source_voltage_v: float | np.ndarray,
) -> float | np.ndarray:
    gate_voltage, drain_voltage = np.broadcast_arrays(
        np.asarray(gate_source_voltage_v, dtype=np.float64),
        np.asarray(drain_source_voltage_v, dtype=np.float64),
    )
    overdrive = gate_voltage - THRESHOLD_V
    current = np.where(
        gate_voltage <= THRESHOLD_V,
        0.0,
        np.where(
            drain_voltage < overdrive,
            BETA_A_PER_V2
            * (overdrive * drain_voltage - 0.5 * drain_voltage**2),
            0.5 * BETA_A_PER_V2 * overdrive**2,
        ),
    )
    if current.ndim == 0:
        return float(current)
    return current


def calculate_current(
    gate_source_voltage_v: float | np.ndarray,
    drain_source_voltage_v: float | np.ndarray,
) -> float | np.ndarray:
    return nmos_drain_current(
        gate_source_voltage_v,
        drain_source_voltage_v,
        THRESHOLD_V,
        MOBILITY_M2_PER_V_S,
        OXIDE_CAPACITANCE_F_PER_M2,
        CHANNEL_WIDTH_M,
        CHANNEL_LENGTH_M,
    )


def test_beta_matches_independent_si_parameter_calculation() -> None:
    beta = nmos_beta(
        MOBILITY_M2_PER_V_S,
        OXIDE_CAPACITANCE_F_PER_M2,
        CHANNEL_WIDTH_M,
        CHANNEL_LENGTH_M,
    )

    assert beta == pytest.approx(BETA_A_PER_V2, rel=1e-15)


def test_cutoff_region_matches_reference_equation() -> None:
    current = calculate_current(0.4, 0.2)

    assert current == 0.0
    assert current == pytest.approx(reference_current(0.4, 0.2))


def test_linear_region_matches_reference_equation() -> None:
    current = calculate_current(1.5, 0.3)

    assert current > 0.0
    assert current == pytest.approx(reference_current(1.5, 0.3), rel=1e-14)


def test_saturation_region_matches_reference_equation() -> None:
    current = calculate_current(1.5, 1.5)

    assert current > 0.0
    assert current == pytest.approx(reference_current(1.5, 1.5), rel=1e-14)


@pytest.mark.parametrize(
    ("gate_voltage", "drain_voltage", "expected"),
    [
        (THRESHOLD_V, 0.2, 0.0),
        (1.5, 0.0, 0.0),
        (1.5, 1.0, 0.5 * BETA_A_PER_V2),
    ],
)
def test_region_boundaries_match_reference_equation(
    gate_voltage: float, drain_voltage: float, expected: float
) -> None:
    current = calculate_current(gate_voltage, drain_voltage)

    assert current == pytest.approx(expected, rel=1e-14, abs=0.0)
    assert current == pytest.approx(
        reference_current(gate_voltage, drain_voltage), rel=1e-14, abs=0.0
    )


def test_linear_and_saturation_equations_are_continuous_at_boundary() -> None:
    gate_voltage = 1.5
    drain_voltage = gate_voltage - THRESHOLD_V
    overdrive = gate_voltage - THRESHOLD_V
    linear_current = BETA_A_PER_V2 * (
        overdrive * drain_voltage - 0.5 * drain_voltage**2
    )
    saturation_current = 0.5 * BETA_A_PER_V2 * overdrive**2
    model_current = calculate_current(gate_voltage, drain_voltage)

    assert linear_current == pytest.approx(saturation_current, rel=1e-14)
    assert model_current == pytest.approx(linear_current, rel=1e-14)


def test_current_increases_monotonically_with_drain_voltage() -> None:
    drain_voltage = np.array([0.0, 0.2, 0.4, 0.8, 1.2])
    current = calculate_current(1.5, drain_voltage)
    expected = reference_current(1.5, drain_voltage)

    assert np.all(np.diff(current) >= 0.0)
    np.testing.assert_allclose(current, expected, rtol=1e-14, atol=0.0)


def test_current_increases_monotonically_with_gate_voltage() -> None:
    gate_voltage = np.array([0.5, 0.7, 0.9, 1.1])
    current = calculate_current(gate_voltage, 0.1)
    expected = reference_current(gate_voltage, 0.1)

    assert np.all(np.diff(current) > 0.0)
    np.testing.assert_allclose(current, expected, rtol=1e-14, atol=0.0)


def test_array_inputs_broadcast_and_match_reference_equation() -> None:
    gate_voltage = np.array([[0.4], [1.0], [1.5]])
    drain_voltage = np.array([0.0, 0.25])
    current = calculate_current(gate_voltage, drain_voltage)
    expected = reference_current(gate_voltage, drain_voltage)

    assert isinstance(current, np.ndarray)
    assert current.shape == (3, 2)
    np.testing.assert_allclose(current, expected, rtol=1e-14, atol=0.0)


def test_scalar_inputs_return_python_float() -> None:
    assert isinstance(calculate_current(1.5, 0.3), float)


def test_operating_region_classifier_matches_model_regions() -> None:
    regions = nmos_operating_region(
        np.array([0.4, 1.5, 1.5]),
        np.array([0.2, 0.3, 1.5]),
        THRESHOLD_V,
    )

    np.testing.assert_array_equal(regions, ["cutoff", "linear", "saturation"])


def test_operating_region_classifier_returns_scalar_string() -> None:
    assert nmos_operating_region(1.5, 0.3, THRESHOLD_V) == "linear"


@pytest.mark.parametrize(
    ("parameter", "value"),
    [
        ("threshold_voltage_v", 0.0),
        ("threshold_voltage_v", -0.5),
        ("threshold_voltage_v", float("inf")),
        ("electron_mobility_m2_per_v_s", 0.0),
        ("electron_mobility_m2_per_v_s", -0.05),
        ("electron_mobility_m2_per_v_s", float("nan")),
        ("oxide_capacitance_f_per_m2", 0.0),
        ("oxide_capacitance_f_per_m2", -1e-3),
        ("oxide_capacitance_f_per_m2", float("inf")),
        ("channel_width_m", 0.0),
        ("channel_width_m", -1e-6),
        ("channel_width_m", float("nan")),
        ("channel_length_m", 0.0),
        ("channel_length_m", -1e-6),
        ("channel_length_m", float("inf")),
    ],
)
def test_invalid_device_parameters_raise_clear_errors(
    parameter: str, value: float
) -> None:
    parameters = {
        "threshold_voltage_v": THRESHOLD_V,
        "electron_mobility_m2_per_v_s": MOBILITY_M2_PER_V_S,
        "oxide_capacitance_f_per_m2": OXIDE_CAPACITANCE_F_PER_M2,
        "channel_width_m": CHANNEL_WIDTH_M,
        "channel_length_m": CHANNEL_LENGTH_M,
    }
    parameters[parameter] = value

    with pytest.raises(ValueError, match=parameter):
        nmos_drain_current(1.0, 0.2, **parameters)


def test_non_finite_voltages_are_rejected() -> None:
    with pytest.raises(ValueError, match="gate_source_voltage_v"):
        calculate_current(float("nan"), 0.2)
    with pytest.raises(ValueError, match="drain_source_voltage_v"):
        calculate_current(1.0, float("inf"))


def test_negative_drain_source_voltage_is_rejected() -> None:
    with pytest.raises(ValueError, match="nonnegative"):
        calculate_current(1.0, -0.1)


def test_incompatible_voltage_array_shapes_are_rejected() -> None:
    with pytest.raises(ValueError, match="broadcast-compatible"):
        calculate_current(np.ones(2), np.ones(3))


def test_beta_overflow_raises_clear_error() -> None:
    with pytest.raises(OverflowError, match="beta"):
        nmos_beta(1e308, 1e308, 1.0, 1.0)


def test_drain_current_overflow_raises_clear_error() -> None:
    with pytest.raises(OverflowError, match="drain current"):
        calculate_current(1e200, 1e200)
