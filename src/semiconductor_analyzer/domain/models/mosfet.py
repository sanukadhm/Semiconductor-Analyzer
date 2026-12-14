"""Ideal long-channel enhancement-mode NMOS square-law model."""

import math

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
RegionArray = NDArray[np.str_]
_CUTOFF = "cutoff"
_LINEAR = "linear"
_SATURATION = "saturation"


def _positive_finite_parameter(value: float, name: str) -> float:
    try:
        parameter = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite positive number.") from exc
    if not math.isfinite(parameter) or parameter <= 0.0:
        raise ValueError(f"{name} must be a finite positive number.")
    return parameter


def _finite_voltage(value: float | np.ndarray, name: str) -> FloatArray:
    if np.iscomplexobj(value):
        raise ValueError(f"{name} must contain finite real values.")
    try:
        voltage = np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must contain finite real values.") from exc
    if not np.all(np.isfinite(voltage)):
        raise ValueError(f"{name} must contain only finite values.")
    return voltage


def _broadcast_operating_voltages(
    gate_source_voltage_v: float | np.ndarray,
    drain_source_voltage_v: float | np.ndarray,
) -> tuple[FloatArray, FloatArray]:
    gate_voltage = _finite_voltage(gate_source_voltage_v, "gate_source_voltage_v")
    drain_voltage = _finite_voltage(drain_source_voltage_v, "drain_source_voltage_v")
    try:
        gate_voltage, drain_voltage = np.broadcast_arrays(gate_voltage, drain_voltage)
    except ValueError as exc:
        raise ValueError(
            "gate_source_voltage_v and drain_source_voltage_v must be "
            "broadcast-compatible."
        ) from exc
    if np.any(drain_voltage < 0.0):
        raise ValueError("drain_source_voltage_v must be nonnegative.")
    return gate_voltage, drain_voltage


def _classify_operating_regions(
    gate_voltage: FloatArray,
    drain_voltage: FloatArray,
    threshold_voltage_v: float,
) -> RegionArray:
    regions = np.full(gate_voltage.shape, _CUTOFF, dtype="<U10")
    conducting = gate_voltage > threshold_voltage_v
    overdrive = gate_voltage[conducting] - threshold_voltage_v
    linear = drain_voltage[conducting] < overdrive
    regions[conducting] = np.where(linear, _LINEAR, _SATURATION)
    return regions


def nmos_beta(
    electron_mobility_m2_per_v_s: float,
    oxide_capacitance_f_per_m2: float,
    channel_width_m: float,
    channel_length_m: float,
) -> float:
    """Calculate NMOS beta in A/V^2 from SI device parameters."""
    mobility = _positive_finite_parameter(
        electron_mobility_m2_per_v_s, "electron_mobility_m2_per_v_s"
    )
    oxide_capacitance = _positive_finite_parameter(
        oxide_capacitance_f_per_m2, "oxide_capacitance_f_per_m2"
    )
    width = _positive_finite_parameter(channel_width_m, "channel_width_m")
    length = _positive_finite_parameter(channel_length_m, "channel_length_m")

    try:
        with np.errstate(over="raise", divide="raise", invalid="raise", under="ignore"):
            beta = (
                np.float64(mobility)
                * np.float64(oxide_capacitance)
                * np.float64(width)
                / np.float64(length)
            )
    except FloatingPointError as exc:
        raise OverflowError("NMOS beta is outside the float64 range.") from exc

    beta = float(beta)
    if not math.isfinite(beta) or beta <= 0.0:
        raise OverflowError("NMOS beta is outside the representable float64 range.")
    return beta


def nmos_operating_region(
    gate_source_voltage_v: float | np.ndarray,
    drain_source_voltage_v: float | np.ndarray,
    threshold_voltage_v: float,
) -> str | RegionArray:
    """Return cutoff, linear, or saturation for scalar or broadcast voltages."""
    threshold_voltage_v = _positive_finite_parameter(
        threshold_voltage_v, "threshold_voltage_v"
    )
    gate_voltage, drain_voltage = _broadcast_operating_voltages(
        gate_source_voltage_v, drain_source_voltage_v
    )
    regions = _classify_operating_regions(
        gate_voltage, drain_voltage, threshold_voltage_v
    )
    if regions.ndim == 0:
        return str(regions)
    return regions


def nmos_drain_current(
    gate_source_voltage_v: float | np.ndarray,
    drain_source_voltage_v: float | np.ndarray,
    threshold_voltage_v: float,
    electron_mobility_m2_per_v_s: float,
    oxide_capacitance_f_per_m2: float,
    channel_width_m: float,
    channel_length_m: float,
) -> float | FloatArray:
    """Calculate ideal enhancement-mode NMOS drain current in amperes.

    Uses the long-channel square-law model for nonnegative VDS:

    - Cutoff, VGS <= Vth: ID = 0.
    - Linear, VGS > Vth and 0 <= VDS < VGS - Vth:
      ID = beta * ((VGS - Vth) * VDS - VDS**2 / 2).
    - Saturation, VGS > Vth and VDS >= VGS - Vth:
      ID = beta * (VGS - Vth)**2 / 2.

    Scalar voltage inputs return a Python float. Array inputs are broadcast
    together and return an array with the resulting broadcast shape.
    """
    threshold_voltage_v = _positive_finite_parameter(
        threshold_voltage_v, "threshold_voltage_v"
    )
    beta = nmos_beta(
        electron_mobility_m2_per_v_s,
        oxide_capacitance_f_per_m2,
        channel_width_m,
        channel_length_m,
    )

    gate_voltage, drain_voltage = _broadcast_operating_voltages(
        gate_source_voltage_v, drain_source_voltage_v
    )
    regions = _classify_operating_regions(
        gate_voltage, drain_voltage, threshold_voltage_v
    )

    current = np.zeros_like(gate_voltage, dtype=np.float64)
    conducting = regions != _CUTOFF
    overdrive = gate_voltage[conducting] - threshold_voltage_v
    conducting_vds = drain_voltage[conducting]
    conducting_regions = regions[conducting]
    linear = conducting_regions == _LINEAR
    saturation = conducting_regions == _SATURATION
    conducting_current = np.empty_like(overdrive, dtype=np.float64)

    try:
        with np.errstate(over="raise", invalid="raise", under="ignore"):
            conducting_current[linear] = (
                beta
                * conducting_vds[linear]
                * (overdrive[linear] - 0.5 * conducting_vds[linear])
            )
            conducting_current[saturation] = (
                0.5 * beta * overdrive[saturation] * overdrive[saturation]
            )
            current[conducting] = conducting_current
    except FloatingPointError as exc:
        raise OverflowError("NMOS drain current is outside the float64 range.") from exc

    if current.ndim == 0:
        return float(current)
    return current
