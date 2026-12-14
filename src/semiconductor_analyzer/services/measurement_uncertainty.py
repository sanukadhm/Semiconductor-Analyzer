"""Experimental current-residual and uncertainty interpretation utilities."""

from dataclasses import dataclass
from enum import Enum
import math
from numbers import Real
from typing import Literal, Sequence

import numpy as np


DeviceType = Literal["diode", "nmos"]


class UncertaintyStatus(str, Enum):
    MISSING = "missing"
    ZERO = "zero"
    POSITIVE = "positive"
    INVALID = "invalid"


@dataclass(frozen=True)
class ResidualConfig:
    """No thresholds or uncertainty assumptions are inferred by this service."""

    reference_current_floor_a: float = 1e-12
    absolute_residual_threshold_a: float | None = None
    uncertainty_sigma_threshold: float | None = None

    def __post_init__(self) -> None:
        if (
            isinstance(self.reference_current_floor_a, bool)
            or not isinstance(self.reference_current_floor_a, Real)
            or not math.isfinite(float(self.reference_current_floor_a))
            or float(self.reference_current_floor_a) <= 0.0
        ):
            raise ValueError("reference_current_floor_a must be finite and positive.")
        for name, value in (
            ("absolute_residual_threshold_a", self.absolute_residual_threshold_a),
            ("uncertainty_sigma_threshold", self.uncertainty_sigma_threshold),
        ):
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not math.isfinite(float(value))
                or float(value) < 0.0
            ):
                raise ValueError(f"{name} must be finite and nonnegative.")


@dataclass(frozen=True)
class ResidualSummary:
    count: int
    mean: float | None
    standard_deviation: float | None
    minimum: float | None
    maximum: float | None
    median: float | None


@dataclass(frozen=True)
class ResidualRecord:
    source_record_index: int
    measured_current_a: float | None
    predicted_current_a: float | None
    signed_residual_a: float | None
    absolute_residual_a: float | None
    relative_absolute_residual: float | None
    measurement_uncertainty_a: float | None
    measurement_uncertainty_status: UncertaintyStatus
    model_uncertainty_a: float | None
    model_uncertainty_status: UncertaintyStatus
    combined_uncertainty_a: float | None
    outside_threshold: bool | None


@dataclass(frozen=True)
class ResidualPlotData:
    """Plot arrays that preserve one-to-one source-record identity."""

    source_record_indices: tuple[int, ...]
    measured_current_a: tuple[float | None, ...]
    predicted_current_a: tuple[float | None, ...]
    signed_residual_a: tuple[float | None, ...]
    absolute_residual_a: tuple[float | None, ...]
    relative_absolute_residual: tuple[float | None, ...]
    combined_uncertainty_a: tuple[float | None, ...]


@dataclass(frozen=True)
class ResidualAnalysis:
    device_type: DeviceType
    provenance_status: str
    records: tuple[ResidualRecord, ...]
    absolute_residual_summary: ResidualSummary
    relative_residual_summary: ResidualSummary
    plot_data: ResidualPlotData
    outside_threshold_indices: tuple[int, ...]
    excluded_record_indices: tuple[int, ...]
    combination_status: str


def _finite_scalar(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must contain real scalar values.")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must contain finite values.")
    return result


def _optional_sequence(
    values: Sequence[Real | None] | np.ndarray | None,
    length: int,
    name: str,
) -> tuple[float | None, ...]:
    if values is None:
        return (None,) * length
    if isinstance(values, np.ndarray):
        values = values.tolist()
    if len(values) != length:
        raise ValueError(f"{name} length must equal the current arrays.")
    result: list[float | None] = []
    for value in values:
        if value is None:
            result.append(None)
        elif isinstance(value, bool) or not isinstance(value, Real):
            result.append(float("nan"))
        else:
            result.append(float(value))
    return tuple(result)


def _classify_uncertainty(value: float | None) -> tuple[
    float | None, UncertaintyStatus
]:
    if value is None:
        return None, UncertaintyStatus.MISSING
    if not math.isfinite(value):
        return None, UncertaintyStatus.INVALID
    if value < 0.0:
        return None, UncertaintyStatus.INVALID
    if value == 0.0:
        return 0.0, UncertaintyStatus.ZERO
    return value, UncertaintyStatus.POSITIVE


def _summary(values: Sequence[float | None]) -> ResidualSummary:
    finite = np.asarray(
        [value for value in values if value is not None and math.isfinite(value)],
        dtype=np.float64,
    )
    if finite.size == 0:
        return ResidualSummary(0, None, None, None, None, None)
    return ResidualSummary(
        count=int(finite.size),
        mean=float(np.mean(finite)),
        standard_deviation=float(np.std(finite, ddof=0)),
        minimum=float(np.min(finite)),
        maximum=float(np.max(finite)),
        median=float(np.median(finite)),
    )


def calculate_experimental_residuals(
    *,
    device_type: DeviceType,
    provenance_status: str,
    measured_current_a: Sequence[Real | None] | np.ndarray,
    predicted_current_a: Sequence[Real | None] | np.ndarray,
    source_record_indices: Sequence[int] | None = None,
    measurement_uncertainty_a: Sequence[Real | None] | np.ndarray | None = None,
    model_uncertainty_a: Sequence[Real | None] | np.ndarray | None = None,
    uncertainties_independent: bool = False,
    config: ResidualConfig | None = None,
) -> ResidualAnalysis:
    """Calculate signed/absolute/stabilized relative current residuals.

    Relative residual uses max(abs(measured current), reference floor).
    Missing/invalid measurements and predictions remain represented as
    excluded records rather than being deleted. Negative or non-finite
    uncertainty values are invalid and never converted to zero.
    """
    if device_type not in {"diode", "nmos"}:
        raise ValueError("device_type must be 'diode' or 'nmos'.")
    if not isinstance(provenance_status, str):
        raise ValueError("provenance_status must be explicit.")
    if provenance_status.upper() == "SYNTHETIC":
        raise ValueError(
            "Synthetic data cannot enter the experimental residual pathway."
        )
    if provenance_status.upper() not in {
        "EXPERIMENTAL",
        "PROCESSED_EXPERIMENTAL",
    }:
        raise ValueError(
            "provenance_status must be EXPERIMENTAL or PROCESSED_EXPERIMENTAL."
        )
    if isinstance(measured_current_a, np.ndarray):
        measured_values = measured_current_a.tolist()
    else:
        measured_values = list(measured_current_a)
    if isinstance(predicted_current_a, np.ndarray):
        predicted_values = predicted_current_a.tolist()
    else:
        predicted_values = list(predicted_current_a)
    if len(measured_values) != len(predicted_values):
        raise ValueError("Measured and predicted current arrays must have equal length.")
    length = len(measured_values)
    if source_record_indices is None:
        indices = tuple(range(1, length + 1))
    else:
        indices = tuple(source_record_indices)
        if len(indices) != length:
            raise ValueError("source_record_indices length must equal the current arrays.")
        if len(set(indices)) != length:
            raise ValueError("source_record_indices must be unique.")
        if any(isinstance(index, bool) or not isinstance(index, int) or index < 1
               for index in indices):
            raise ValueError("source_record_indices must be positive integers.")

    measurement_uncertainties = _optional_sequence(
        measurement_uncertainty_a, length, "measurement_uncertainty_a"
    )
    model_uncertainties = _optional_sequence(
        model_uncertainty_a, length, "model_uncertainty_a"
    )
    config = config or ResidualConfig()

    records: list[ResidualRecord] = []
    absolute_values: list[float | None] = []
    relative_values: list[float | None] = []
    outside_indices: list[int] = []
    excluded_indices: list[int] = []

    if measurement_uncertainty_a is not None and model_uncertainty_a is not None:
        if uncertainties_independent:
            combination_status = "independent_quadrature"
        else:
            combination_status = "not_combined_independence_not_justified"
    elif measurement_uncertainty_a is not None or model_uncertainty_a is not None:
        combination_status = "partial_uncertainty_available"
    else:
        combination_status = "missing_uncertainties"

    for position, (measured, predicted, source_index) in enumerate(
        zip(measured_values, predicted_values, indices, strict=True)
    ):
        measured_valid = True
        predicted_valid = True
        try:
            measured_float = (
                None
                if measured is None
                else _finite_scalar(measured, "measured_current_a")
            )
        except ValueError:
            measured_float = None
            measured_valid = False
        try:
            predicted_float = (
                None
                if predicted is None
                else _finite_scalar(predicted, "predicted_current_a")
            )
        except ValueError:
            predicted_float = None
            predicted_valid = False

        if measured_float is None or predicted_float is None:
            signed = absolute = relative = None
            excluded_indices.append(source_index)
        else:
            signed = measured_float - predicted_float
            absolute = abs(signed)
            reference = max(
                abs(measured_float),
                float(config.reference_current_floor_a),
            )
            relative = absolute / reference

        measurement_uncertainty, measurement_status = _classify_uncertainty(
            measurement_uncertainties[position]
        )
        model_uncertainty, model_status = _classify_uncertainty(
            model_uncertainties[position]
        )

        combined: float | None = None
        if (
            uncertainties_independent
            and measurement_uncertainty is not None
            and model_uncertainty is not None
            and measurement_status
            in {UncertaintyStatus.ZERO, UncertaintyStatus.POSITIVE}
            and model_status
            in {UncertaintyStatus.ZERO, UncertaintyStatus.POSITIVE}
        ):
            combined = math.sqrt(
                measurement_uncertainty**2 + model_uncertainty**2
            )
        elif (
            measurement_uncertainty is not None
            and measurement_status
            in {UncertaintyStatus.ZERO, UncertaintyStatus.POSITIVE}
            and model_uncertainty is None
        ):
            combined = measurement_uncertainty
        elif (
            model_uncertainty is not None
            and model_status
            in {UncertaintyStatus.ZERO, UncertaintyStatus.POSITIVE}
            and measurement_uncertainty is None
        ):
            combined = model_uncertainty

        outside: bool | None = None
        thresholds: list[float] = []
        if config.absolute_residual_threshold_a is not None:
            thresholds.append(float(config.absolute_residual_threshold_a))
        if (
            combined is not None
            and config.uncertainty_sigma_threshold is not None
        ):
            thresholds.append(
                combined * float(config.uncertainty_sigma_threshold)
            )
        if absolute is not None:
            if thresholds:
                threshold = max(thresholds)
                outside = absolute > threshold
                if outside:
                    outside_indices.append(source_index)
            elif combined is not None and config.uncertainty_sigma_threshold is not None:
                outside = absolute > combined * float(
                    config.uncertainty_sigma_threshold
                )
                if outside:
                    outside_indices.append(source_index)

        absolute_values.append(absolute)
        relative_values.append(relative)
        records.append(
            ResidualRecord(
                source_record_index=source_index,
                measured_current_a=measured_float,
                predicted_current_a=predicted_float,
                signed_residual_a=signed,
                absolute_residual_a=absolute,
                relative_absolute_residual=relative,
                measurement_uncertainty_a=measurement_uncertainty,
                measurement_uncertainty_status=measurement_status,
                model_uncertainty_a=model_uncertainty,
                model_uncertainty_status=model_status,
                combined_uncertainty_a=combined,
                outside_threshold=outside,
            )
        )

    return ResidualAnalysis(
        device_type=device_type,
        provenance_status=provenance_status,
        records=tuple(records),
        absolute_residual_summary=_summary(absolute_values),
        relative_residual_summary=_summary(relative_values),
        plot_data=ResidualPlotData(
            source_record_indices=indices,
            measured_current_a=tuple(
                record.measured_current_a for record in records
            ),
            predicted_current_a=tuple(
                record.predicted_current_a for record in records
            ),
            signed_residual_a=tuple(
                record.signed_residual_a for record in records
            ),
            absolute_residual_a=tuple(
                record.absolute_residual_a for record in records
            ),
            relative_absolute_residual=tuple(
                record.relative_absolute_residual for record in records
            ),
            combined_uncertainty_a=tuple(
                record.combined_uncertainty_a for record in records
            ),
        ),
        outside_threshold_indices=tuple(outside_indices),
        excluded_record_indices=tuple(excluded_indices),
        combination_status=combination_status,
    )
