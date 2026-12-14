"""Ideal Shockley p-n junction diode model."""

import math

import numpy as np
from numpy.typing import NDArray

from semiconductor_analyzer.domain.constants import (
    BOLTZMANN_CONSTANT_J_PER_K,
    ELEMENTARY_CHARGE_C,
)

FloatArray = NDArray[np.float64]


def _positive_finite_parameter(value: float, name: str) -> float:
    try:
        parameter = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite positive number.") from exc
    if not math.isfinite(parameter) or parameter <= 0.0:
        raise ValueError(f"{name} must be a finite positive number.")
    return parameter


def shockley_diode_current(
    voltage_v: float | np.ndarray,
    saturation_current_a: float,
    ideality_factor: float,
    temperature_k: float,
) -> float | FloatArray:
    """Calculate ideal diode current in amperes from voltage in volts.

    The model is I = Is * (exp(qV / (n kB T)) - 1). Inputs Is, T, and n must
    be positive and finite. Array voltage inputs return an array with the same
    shape; scalar inputs return a Python float.

    Raises:
        ValueError: If an input parameter or voltage is invalid.
        OverflowError: If the resulting forward current is not representable
            as a finite float64 value.
    """
    saturation_current_a = _positive_finite_parameter(
        saturation_current_a, "saturation_current_a"
    )
    ideality_factor = _positive_finite_parameter(ideality_factor, "ideality_factor")
    temperature_k = _positive_finite_parameter(temperature_k, "temperature_k")

    if np.iscomplexobj(voltage_v):
        raise ValueError("voltage_v must contain finite real values.")
    try:
        voltage = np.asarray(voltage_v, dtype=np.float64)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("voltage_v must contain finite real values.") from exc
    if not np.all(np.isfinite(voltage)):
        raise ValueError("voltage_v must contain only finite values.")

    thermal_voltage_v = (
        (BOLTZMANN_CONSTANT_J_PER_K / ELEMENTARY_CHARGE_C)
        * temperature_k
        * ideality_factor
    )
    if not math.isfinite(thermal_voltage_v) or thermal_voltage_v <= 0.0:
        raise OverflowError("Thermal voltage is outside the float64 range.")

    with np.errstate(over="ignore", divide="ignore"):
        exponent = voltage / thermal_voltage_v
    if np.any(np.isposinf(exponent)):
        raise OverflowError("Diode current exceeds the float64 range.")

    current = np.empty_like(exponent, dtype=np.float64)
    nonpositive = exponent <= 0.0
    moderate_forward = (exponent > 0.0) & (exponent <= 50.0)
    large_forward = exponent > 50.0

    try:
        with np.errstate(over="raise", invalid="raise", under="ignore"):
            current[nonpositive] = saturation_current_a * np.expm1(
                exponent[nonpositive]
            )
            current[moderate_forward] = saturation_current_a * np.expm1(
                exponent[moderate_forward]
            )
    except FloatingPointError as exc:
        raise OverflowError("Diode current exceeds the float64 range.") from exc

    if np.any(large_forward):
        log_current = math.log(saturation_current_a) + exponent[large_forward]
        if np.any(log_current > math.log(np.finfo(np.float64).max)):
            raise OverflowError("Diode current exceeds the float64 range.")
        try:
            with np.errstate(over="raise", invalid="raise", under="ignore"):
                current[large_forward] = np.exp(log_current) - saturation_current_a
        except FloatingPointError as exc:
            raise OverflowError("Diode current exceeds the float64 range.") from exc

    if voltage.ndim == 0:
        return float(current)
    return current
