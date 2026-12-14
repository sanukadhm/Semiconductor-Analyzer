"""Model-based current consistency checks and holdout comparisons."""

from dataclasses import dataclass
import math
from numbers import Integral, Real
from types import MappingProxyType
from typing import Literal

import numpy as np

from semiconductor_analyzer.domain.models.diode import shockley_diode_current
from semiconductor_analyzer.domain.models.mosfet import (
    nmos_beta,
    nmos_drain_current,
    nmos_operating_region,
)
from semiconductor_analyzer.services.anomaly_detection import (
    AnomalyDetectionResult,
    AnomalyEvaluation,
    AnomalyType,
    InjectedAnomaly,
    IsolationForestConfig,
    LabeledEvaluationDataset,
    MeasurementNoiseSample,
    ParameterUncertaintySample,
    evaluate_holdout_anomalies,
    evaluate_predictions,
    prepare_features,
)
from semiconductor_analyzer.services.anomaly_evaluation import (
    fit_threshold_baseline,
    predict_threshold_baseline,
)
from semiconductor_analyzer.services.dataset_generation import DeviceType
from semiconductor_analyzer.services.dataset_inspection import (
    DatasetInspection,
    DatasetRecord,
)

CurrentDeviationType = Literal["high_current_deviation", "low_current_deviation"]
_PARAMETERS_BY_DEVICE: dict[DeviceType, tuple[str, ...]] = {
    "diode": ("saturation_current_A", "ideality_factor", "temperature_K"),
    "nmos": (
        "threshold_voltage_V",
        "electron_mobility_m2_per_V_s",
        "oxide_capacitance_F_per_m2",
        "channel_width_m",
        "channel_length_m",
    ),
}


@dataclass(frozen=True)
class PhysicsResidualThresholdConfig:
    """Fixed residual thresholds; relative current uses a positive reference floor."""

    relative_threshold: float = 1e-6
    absolute_residual_threshold_a: float = 1e-18
    reference_current_floor_a: float = 1e-12

    def __post_init__(self) -> None:
        for name, value in (
            ("relative_threshold", self.relative_threshold),
            ("absolute_residual_threshold_a", self.absolute_residual_threshold_a),
            ("reference_current_floor_a", self.reference_current_floor_a),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not math.isfinite(float(value))
                or float(value) <= 0.0
            ):
                raise ValueError(f"{name} must be finite and positive.")


@dataclass(frozen=True)
class PhysicsConsistencyResult:
    """Expected currents and signed, absolute, and stabilized relative residuals."""

    device_type: DeviceType
    rows: tuple[DatasetRecord, ...]
    expected_current_A: np.ndarray
    supplied_current_A: np.ndarray
    signed_residual_A: np.ndarray
    absolute_residual_A: np.ndarray
    relative_residual: np.ndarray
    reference_current_floor_A: float


@dataclass(frozen=True)
class PhysicsResidualDetection:
    """Residual-threshold predictions aligned with physics consistency results."""

    consistency: PhysicsConsistencyResult
    predictions: np.ndarray
    anomaly_scores: np.ndarray


@dataclass(frozen=True)
class DetectorComparison:
    """One method's evaluation metrics and error counts."""

    detector: str
    evaluation: AnomalyEvaluation
    false_positive_count: int
    false_negative_count: int


@dataclass(frozen=True)
class PhysicsAwareComparison:
    """Three-detector comparison on one shared synthetic evaluation set."""

    device_type: DeviceType
    anomaly_type: CurrentDeviationType
    evaluation_data: LabeledEvaluationDataset
    physics_residuals: PhysicsResidualDetection
    comparisons: tuple[DetectorComparison, ...]


def add_measurement_like_noise(
    inspection: DatasetInspection,
    device_type: DeviceType,
    relative_noise_sigma: float,
    random_seed: int,
    reference_current_floor_a: float = 1e-12,
) -> LabeledEvaluationDataset:
    """Create a labelled-free copy with seeded additive Gaussian current noise.

    Per-row noise standard deviation is `relative_noise_sigma` times
    max(abs(model current), reference_current_floor_a). This is a declared
    simulation assumption, not a measured instrument-noise model.
    """
    if not isinstance(inspection, DatasetInspection):
        raise TypeError("inspection must be a validated DatasetInspection.")
    _validate_noise_level(relative_noise_sigma, "relative_noise_sigma", maximum=1.0)
    _validate_random_seed(random_seed, "random_seed")
    _validate_positive_finite(
        reference_current_floor_a, "reference_current_floor_a"
    )
    consistency = calculate_physics_consistency(
        inspection,
        device_type,
        reference_current_floor_a=reference_current_floor_a,
    )
    reference = np.maximum(
        np.abs(consistency.expected_current_A), float(reference_current_floor_a)
    )
    standard_deviation = float(relative_noise_sigma) * reference
    rng = np.random.default_rng(int(random_seed))
    noise = rng.normal(0.0, standard_deviation)
    noisy_current = consistency.supplied_current_A + noise
    if not np.isfinite(noisy_current).all():
        raise ValueError("Measurement-like noise produced non-finite currents.")

    rows = [dict(row) for row in consistency.rows]
    samples: list[MeasurementNoiseSample] = []
    for row_position, (row, delta, sigma, expected) in enumerate(
        zip(rows, noise, standard_deviation, consistency.expected_current_A)
    ):
        row["current_A"] = float(noisy_current[row_position])
        samples.append(
            MeasurementNoiseSample(
                row_position=row_position,
                sample_index=int(row["sample_index"]),
                expected_current_A=float(expected),
                noise_standard_deviation_A=float(sigma),
                noise_delta_A=float(delta),
            )
        )
    return LabeledEvaluationDataset(
        source_path=inspection.source_path,
        provenance="SYNTHETIC_EVALUATION",
        device_type=device_type,
        rows=tuple(MappingProxyType(row) for row in rows),
        labels=tuple(0 for _ in rows),
        modifications=(),
        relative_noise_sigma=float(relative_noise_sigma),
        noise_seed=int(random_seed),
        measurement_noise_samples=tuple(samples),
    )


def apply_parameter_uncertainty(
    dataset: DatasetInspection | LabeledEvaluationDataset,
    device_type: DeviceType,
    relative_sigma: float,
    random_seed: int,
) -> LabeledEvaluationDataset:
    """Perturb reported model-input parameters while preserving supplied current.

    Independent mean-preserving log-normal multipliers approximate relative
    parameter uncertainty. This changes analysis inputs only; it is recorded
    separately from current-deviation anomaly labels.
    """
    _validate_noise_level(relative_sigma, "relative_sigma", maximum=0.5)
    _validate_random_seed(random_seed, "random_seed")
    if isinstance(dataset, LabeledEvaluationDataset):
        if (
            any(dataset.labels)
            or dataset.modifications
            or dataset.parameter_uncertainties
        ):
            raise ValueError(
                "Parameter uncertainty must be applied once before current anomalies."
            )
    prepared = prepare_features(dataset, device_type)
    source_path = dataset.source_path
    existing_noise = (
        dataset if isinstance(dataset, LabeledEvaluationDataset) else None
    )
    rows = [dict(row) for row in prepared.rows]
    uncertainty_samples: list[ParameterUncertaintySample] = []
    if float(relative_sigma) > 0.0:
        rng = np.random.default_rng(int(random_seed))
        for row_position, row in enumerate(rows):
            for parameter_name in _PARAMETERS_BY_DEVICE[device_type]:
                original = float(row[parameter_name])
                multiplier = float(
                    np.exp(
                        rng.normal(
                            -0.5 * float(relative_sigma) ** 2,
                            float(relative_sigma),
                        )
                    )
                )
                perturbed = original * multiplier
                if not math.isfinite(perturbed) or perturbed <= 0.0:
                    raise ValueError(
                        "Parameter uncertainty produced an invalid parameter value."
                    )
                row[parameter_name] = perturbed
                uncertainty_samples.append(
                    ParameterUncertaintySample(
                        row_position=row_position,
                        sample_index=int(row["sample_index"]),
                        parameter_name=parameter_name,
                        original_value=original,
                        perturbed_value=perturbed,
                        relative_change=multiplier - 1.0,
                    )
                )
            if device_type == "nmos":
                row["beta_A_per_V2"] = nmos_beta(
                    row["electron_mobility_m2_per_V_s"],
                    row["oxide_capacitance_F_per_m2"],
                    row["channel_width_m"],
                    row["channel_length_m"],
                )
                row["operating_region"] = nmos_operating_region(
                    row["gate_source_voltage_V"],
                    row["drain_source_voltage_V"],
                    row["threshold_voltage_V"],
                )
    return LabeledEvaluationDataset(
        source_path=source_path,
        provenance="SYNTHETIC_EVALUATION",
        device_type=device_type,
        rows=tuple(MappingProxyType(row) for row in rows),
        labels=tuple(0 for _ in rows),
        modifications=(),
        relative_noise_sigma=(
            existing_noise.relative_noise_sigma if existing_noise else 0.0
        ),
        noise_seed=existing_noise.noise_seed if existing_noise else None,
        measurement_noise_samples=(
            existing_noise.measurement_noise_samples if existing_noise else ()
        ),
        parameter_uncertainty_relative_sigma=float(relative_sigma),
        parameter_uncertainty_seed=int(random_seed),
        parameter_uncertainties=tuple(uncertainty_samples),
        injection_seed=(
            existing_noise.injection_seed if existing_noise else None
        ),
    )


def calculate_physics_consistency(
    dataset: DatasetInspection | LabeledEvaluationDataset,
    device_type: DeviceType | None = None,
    reference_current_floor_a: float = 1e-12,
) -> PhysicsConsistencyResult:
    """Recalculate current with the existing domain model and calculate residuals."""
    if (
        isinstance(reference_current_floor_a, bool)
        or not isinstance(reference_current_floor_a, Real)
        or not math.isfinite(float(reference_current_floor_a))
        or float(reference_current_floor_a) <= 0.0
    ):
        raise ValueError("reference_current_floor_a must be finite and positive.")
    prepared = prepare_features(dataset, device_type)
    expected: list[float] = []
    supplied: list[float] = []
    for row_index, row in enumerate(prepared.rows):
        try:
            if prepared.device_type == "diode":
                model_current = shockley_diode_current(
                    row["diode_voltage_V"],
                    row["saturation_current_A"],
                    row["ideality_factor"],
                    row["temperature_K"],
                )
            else:
                model_current = nmos_drain_current(
                    row["gate_source_voltage_V"],
                    row["drain_source_voltage_V"],
                    row["threshold_voltage_V"],
                    row["electron_mobility_m2_per_V_s"],
                    row["oxide_capacitance_F_per_m2"],
                    row["channel_width_m"],
                    row["channel_length_m"],
                )
        except (ValueError, OverflowError) as exc:
            raise ValueError(
                f"Could not recalculate {prepared.device_type} current "
                f"for row {row_index}: {exc}"
            ) from exc
        expected.append(float(model_current))
        supplied.append(float(row["current_A"]))

    expected_values = np.asarray(expected, dtype=np.float64)
    supplied_values = np.asarray(supplied, dtype=np.float64)
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        signed_residual = supplied_values - expected_values
        absolute_residual = np.abs(signed_residual)
        reference = np.maximum(
            np.abs(expected_values), float(reference_current_floor_a)
        )
        relative_residual = absolute_residual / reference
    if not (
        np.isfinite(expected_values).all()
        and np.isfinite(supplied_values).all()
        and np.isfinite(signed_residual).all()
        and np.isfinite(absolute_residual).all()
        and np.isfinite(relative_residual).all()
    ):
        raise ValueError("Physics residual calculation produced non-finite values.")
    return PhysicsConsistencyResult(
        device_type=prepared.device_type,
        rows=prepared.rows,
        expected_current_A=expected_values,
        supplied_current_A=supplied_values,
        signed_residual_A=signed_residual,
        absolute_residual_A=absolute_residual,
        relative_residual=relative_residual,
        reference_current_floor_A=float(reference_current_floor_a),
    )


def detect_physics_residual_anomalies(
    dataset: DatasetInspection | LabeledEvaluationDataset,
    device_type: DeviceType | None = None,
    config: PhysicsResidualThresholdConfig | None = None,
) -> PhysicsResidualDetection:
    """Flag residuals exceeding both fixed absolute and relative tolerances."""
    settings = config or PhysicsResidualThresholdConfig()
    consistency = calculate_physics_consistency(
        dataset,
        device_type,
        reference_current_floor_a=settings.reference_current_floor_a,
    )
    anomalous = (
        (consistency.absolute_residual_A > settings.absolute_residual_threshold_a)
        & (consistency.relative_residual > settings.relative_threshold)
    )
    predictions = np.where(anomalous, -1, 1).astype(np.int8)
    return PhysicsResidualDetection(
        consistency=consistency,
        predictions=predictions,
        anomaly_scores=consistency.relative_residual.copy(),
    )


def inject_physics_current_deviations(
    inspection: DatasetInspection | LabeledEvaluationDataset,
    device_type: DeviceType,
    anomaly_type: CurrentDeviationType,
    anomaly_fraction: float = 0.1,
    random_seed: int = 42,
    magnitude: float = 2.0,
    reference_current_floor_a: float = 1e-12,
) -> LabeledEvaluationDataset:
    """Copy valid synthetic rows and add known current deviations.

    `magnitude` is a dimensionless multiple of max(abs(expected current),
    reference_current_floor_a). Positive deviations add that amount; negative
    deviations subtract it. The original inspection rows remain unchanged.
    """
    if not isinstance(inspection, (DatasetInspection, LabeledEvaluationDataset)):
        raise TypeError(
            "inspection must be a validated inspection or synthetic evaluation copy."
        )
    if anomaly_type not in ("high_current_deviation", "low_current_deviation"):
        raise ValueError("Unsupported current-deviation anomaly_type.")
    _validate_noise_level(anomaly_fraction, "anomaly_fraction", maximum=0.5)
    if float(anomaly_fraction) == 0.0:
        raise ValueError("anomaly_fraction must be greater than zero.")
    _validate_random_seed(random_seed, "random_seed")
    _validate_positive_finite(magnitude, "magnitude")
    _validate_positive_finite(
        reference_current_floor_a, "reference_current_floor_a"
    )
    if isinstance(inspection, LabeledEvaluationDataset) and (
        any(inspection.labels) or inspection.modifications
    ):
        raise ValueError("Current anomalies can only be injected once.")

    consistency = calculate_physics_consistency(
        inspection,
        device_type,
        reference_current_floor_a=reference_current_floor_a,
    )
    count = min(
        len(consistency.rows) // 2,
        max(1, int(math.ceil(len(consistency.rows) * float(anomaly_fraction)))),
    )
    selected = np.random.default_rng(int(random_seed)).choice(
        len(consistency.rows), size=count, replace=False
    )
    rows = [dict(row) for row in consistency.rows]
    labels = (
        list(inspection.labels)
        if isinstance(inspection, LabeledEvaluationDataset)
        else [0] * len(rows)
    )
    modifications: list[InjectedAnomaly] = []
    direction = 1.0 if anomaly_type == "high_current_deviation" else -1.0
    for row_position in selected:
        index = int(row_position)
        expected = float(consistency.expected_current_A[index])
        original = float(consistency.supplied_current_A[index])
        reference = max(abs(expected), float(reference_current_floor_a))
        modified = expected + direction * float(magnitude) * reference
        if not math.isfinite(modified):
            raise ValueError("Requested current deviation would overflow.")
        rows[index]["current_A"] = modified
        labels[index] = 1
        modifications.append(
            InjectedAnomaly(
                row_position=index,
                sample_index=int(rows[index]["sample_index"]),
                modified_feature="current_A",
                original_value=original,
                modified_value=modified,
                reason=(
                    f"Synthetic evaluation {anomaly_type}: supplied current "
                    f"deviates by {magnitude:g} reference-current multiples; "
                    "not a physical defect label."
                ),
                anomaly_type=anomaly_type,
                magnitude=float(magnitude),
                expected_current_A=expected,
                random_seed=int(random_seed),
            )
        )

    return LabeledEvaluationDataset(
        source_path=inspection.source_path,
        provenance="SYNTHETIC_EVALUATION",
        device_type=device_type,
        rows=tuple(MappingProxyType(row) for row in rows),
        labels=tuple(labels),
        modifications=tuple(modifications),
        relative_noise_sigma=(
            inspection.relative_noise_sigma
            if isinstance(inspection, LabeledEvaluationDataset)
            else 0.0
        ),
        noise_seed=(
            inspection.noise_seed
            if isinstance(inspection, LabeledEvaluationDataset)
            else None
        ),
        measurement_noise_samples=(
            inspection.measurement_noise_samples
            if isinstance(inspection, LabeledEvaluationDataset)
            else ()
        ),
        parameter_uncertainty_relative_sigma=(
            inspection.parameter_uncertainty_relative_sigma
            if isinstance(inspection, LabeledEvaluationDataset)
            else 0.0
        ),
        parameter_uncertainty_seed=(
            inspection.parameter_uncertainty_seed
            if isinstance(inspection, LabeledEvaluationDataset)
            else None
        ),
        parameter_uncertainties=(
            inspection.parameter_uncertainties
            if isinstance(inspection, LabeledEvaluationDataset)
            else ()
        ),
        injection_seed=int(random_seed),
    )


def compare_physics_aware_methods(
    training_data: DatasetInspection,
    clean_evaluation_data: DatasetInspection,
    device_type: DeviceType,
    anomaly_type: CurrentDeviationType,
    anomaly_fraction: float = 0.1,
    injection_seed: int = 42,
    injection_magnitude: float = 2.0,
    isolation_config: IsolationForestConfig | None = None,
    physics_config: PhysicsResidualThresholdConfig | None = None,
    baseline_threshold: float = 4.5,
    relative_noise_sigma: float = 0.0,
    noise_seed: int | None = None,
    parameter_uncertainty_relative_sigma: float = 0.0,
    parameter_uncertainty_seed: int | None = None,
) -> PhysicsAwareComparison:
    """Compare Isolation Forest, physics residuals, and robust-z on shared holdout rows."""
    if training_data.source_path == clean_evaluation_data.source_path:
        raise ValueError("Training and evaluation datasets must have separate sources.")
    noise_random_seed = (
        (injection_seed + 104_729) % (2**32)
        if noise_seed is None
        else noise_seed
    )
    uncertainty_random_seed = (
        (injection_seed + 130_363) % (2**32)
        if parameter_uncertainty_seed is None
        else parameter_uncertainty_seed
    )
    evaluation_base = add_measurement_like_noise(
        clean_evaluation_data,
        device_type,
        relative_noise_sigma=relative_noise_sigma,
        random_seed=noise_random_seed,
        reference_current_floor_a=(
            (physics_config or PhysicsResidualThresholdConfig())
            .reference_current_floor_a
        ),
    )
    evaluation_base = apply_parameter_uncertainty(
        evaluation_base,
        device_type,
        parameter_uncertainty_relative_sigma,
        uncertainty_random_seed,
    )
    evaluation = inject_physics_current_deviations(
        evaluation_base,
        device_type,
        anomaly_type,
        anomaly_fraction=anomaly_fraction,
        random_seed=injection_seed,
        magnitude=injection_magnitude,
        reference_current_floor_a=(
            (physics_config or PhysicsResidualThresholdConfig())
            .reference_current_floor_a
        ),
    )

    isolation_evaluation = evaluate_holdout_anomalies(
        training_data,
        evaluation,
        config=isolation_config or IsolationForestConfig(),
    )
    baseline = fit_threshold_baseline(
        training_data, device_type, threshold=baseline_threshold
    )
    baseline_result = predict_threshold_baseline(baseline, evaluation)
    baseline_evaluation = evaluate_predictions(baseline_result, evaluation.labels)

    physics_detection = detect_physics_residual_anomalies(
        evaluation,
        config=physics_config,
    )
    physics_consistency = physics_detection.consistency
    physics_features = np.column_stack(
        (
            physics_consistency.expected_current_A,
            physics_consistency.supplied_current_A,
            physics_consistency.absolute_residual_A,
            physics_consistency.relative_residual,
        )
    )
    physics_detection_result = AnomalyDetectionResult(
        device_type=device_type,
        feature_names=(
            "expected_current_A",
            "supplied_current_A",
            "absolute_residual_A",
            "relative_residual",
        ),
        feature_values=physics_features,
        rows=physics_consistency.rows,
        predictions=physics_detection.predictions,
        anomaly_scores=physics_detection.anomaly_scores,
    )
    physics_result = evaluate_predictions(
        physics_detection_result, evaluation.labels
    )
    comparisons = tuple(
        _comparison(name, result)
        for name, result in (
            ("Isolation Forest", isolation_evaluation),
            ("Physics residual threshold", physics_result),
            ("Robust-z baseline", baseline_evaluation),
        )
    )
    return PhysicsAwareComparison(
        device_type=device_type,
        anomaly_type=anomaly_type,
        evaluation_data=evaluation,
        physics_residuals=physics_detection,
        comparisons=comparisons,
    )


def _comparison(detector: str, evaluation: AnomalyEvaluation) -> DetectorComparison:
    matrix = evaluation.confusion_matrix
    return DetectorComparison(
        detector=detector,
        evaluation=evaluation,
        false_positive_count=matrix[0][1],
        false_negative_count=matrix[1][0],
    )


def _validate_noise_level(value: float, name: str, maximum: float) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, Real)
        or not math.isfinite(float(value))
        or not 0.0 <= float(value) <= maximum
    ):
        raise ValueError(f"{name} must be finite and in [0, {maximum}].")


def _validate_random_seed(value: int, name: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, Integral)
        or value < 0
    ):
        raise ValueError(f"{name} must be a nonnegative integer.")


def _validate_positive_finite(value: float, name: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, Real)
        or not math.isfinite(float(value))
        or float(value) <= 0.0
    ):
        raise ValueError(f"{name} must be finite and positive.")
