"""Synthetic-data anomaly detection and controlled evaluation utilities."""

from dataclasses import dataclass
import math
from numbers import Integral, Real
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, Mapping

import numpy as np

from semiconductor_analyzer.services.dataset_generation import (
    DeviceType,
    SYNTHETIC_LABEL,
)
from semiconductor_analyzer.services.dataset_inspection import (
    DatasetInspection,
    DatasetRecord,
)

_FEATURES_BY_DEVICE: dict[DeviceType, tuple[str, ...]] = {
    "diode": (
        "saturation_current_A",
        "ideality_factor",
        "temperature_K",
        "diode_voltage_V",
        "current_A",
    ),
    "nmos": (
        "threshold_voltage_V",
        "electron_mobility_m2_per_V_s",
        "oxide_capacitance_F_per_m2",
        "channel_width_m",
        "channel_length_m",
        "gate_source_voltage_V",
        "drain_source_voltage_V",
        "current_A",
    ),
}
AnomalyType = Literal[
    "high_current",
    "low_current",
    "inconsistent_parameter_current",
    "high_current_deviation",
    "low_current_deviation",
]
_ANOMALY_TYPES: tuple[AnomalyType, ...] = (
    "high_current",
    "low_current",
    "inconsistent_parameter_current",
)


@dataclass(frozen=True)
class IsolationForestConfig:
    """Reproducible Isolation Forest configuration."""

    contamination: float = 0.05
    random_seed: int = 42
    n_estimators: int = 100

    def __post_init__(self) -> None:
        if (
            isinstance(self.contamination, bool)
            or not isinstance(self.contamination, Real)
            or not math.isfinite(float(self.contamination))
            or not 0.0 < float(self.contamination) <= 0.5
        ):
            raise ValueError("contamination must be finite and in (0, 0.5].")
        if (
            isinstance(self.random_seed, bool)
            or not isinstance(self.random_seed, Integral)
            or not 0 <= self.random_seed <= np.iinfo(np.uint32).max
        ):
            raise ValueError("random_seed must be an integer in [0, 2**32 - 1].")
        if (
            isinstance(self.n_estimators, bool)
            or not isinstance(self.n_estimators, Integral)
            or self.n_estimators < 1
        ):
            raise ValueError("n_estimators must be a positive integer.")


@dataclass(frozen=True)
class PreparedFeatures:
    """Selected physical features in their original SI-valued representation."""

    device_type: DeviceType
    feature_names: tuple[str, ...]
    values: np.ndarray
    rows: tuple[DatasetRecord, ...]
    include_current: bool


@dataclass(frozen=True)
class InjectedAnomaly:
    """Traceable description of one deliberately altered evaluation sample."""

    row_position: int
    sample_index: int
    modified_feature: str
    original_value: float
    modified_value: float
    reason: str
    anomaly_type: AnomalyType = "high_current"
    magnitude: float | None = None
    expected_current_A: float | None = None
    random_seed: int | None = None


@dataclass(frozen=True)
class MeasurementNoiseSample:
    row_position: int
    sample_index: int
    expected_current_A: float
    noise_standard_deviation_A: float
    noise_delta_A: float


@dataclass(frozen=True)
class ParameterUncertaintySample:
    row_position: int
    sample_index: int
    parameter_name: str
    original_value: float
    perturbed_value: float
    relative_change: float


@dataclass(frozen=True)
class LabeledEvaluationDataset:
    """A copied synthetic dataset with explicit artificial-anomaly labels."""

    source_path: Path
    provenance: str
    device_type: DeviceType
    rows: tuple[DatasetRecord, ...]
    labels: tuple[int, ...]
    modifications: tuple[InjectedAnomaly, ...]
    relative_noise_sigma: float = 0.0
    noise_seed: int | None = None
    measurement_noise_samples: tuple[MeasurementNoiseSample, ...] = ()
    parameter_uncertainty_relative_sigma: float = 0.0
    parameter_uncertainty_seed: int | None = None
    parameter_uncertainties: tuple[ParameterUncertaintySample, ...] = ()
    injection_seed: int | None = None


@dataclass(frozen=True)
class AnomalyDetectionResult:
    """Prediction and score arrays aligned with the prepared dataset rows.

    Predictions follow scikit-learn's convention: -1 is anomalous and +1 is
    normal. Scores are negated decision-function values, so higher is more
    anomalous.
    """

    device_type: DeviceType
    feature_names: tuple[str, ...]
    feature_values: np.ndarray
    rows: tuple[DatasetRecord, ...]
    predictions: np.ndarray
    anomaly_scores: np.ndarray


@dataclass(frozen=True)
class AnomalyEvaluation:
    """Binary classification metrics for known injected evaluation labels."""

    detection: AnomalyDetectionResult
    precision: float
    recall: float
    f1_score: float
    confusion_matrix: tuple[tuple[int, int], tuple[int, int]]


@dataclass(frozen=True)
class FittedAnomalyDetector:
    """Scaler and Isolation Forest trained only on a clean training dataset."""

    device_type: DeviceType
    feature_names: tuple[str, ...]
    config: IsolationForestConfig
    scaler: Any
    estimator: Any


def _load_sklearn():
    try:
        from sklearn.ensemble import IsolationForest
        from sklearn.preprocessing import StandardScaler
    except ImportError as exc:
        raise RuntimeError(
            "Anomaly detection requires scikit-learn. Install it with "
            "`python -m pip install -e \".[ml]\"`."
        ) from exc
    return IsolationForest, StandardScaler


def _rows_for_device(
    dataset: DatasetInspection | LabeledEvaluationDataset,
    device_type: DeviceType | None,
) -> tuple[DeviceType, tuple[DatasetRecord, ...]]:
    if isinstance(dataset, DatasetInspection):
        if dataset.provenance != SYNTHETIC_LABEL:
            raise ValueError("Only validated SYNTHETIC datasets are supported.")
        if device_type not in _FEATURES_BY_DEVICE:
            raise ValueError("device_type must be explicitly set to 'diode' or 'nmos'.")
        if device_type not in dataset.device_types:
            raise ValueError(f"Dataset does not contain {device_type!r} rows.")
        return device_type, dataset.filter_rows(device_type)

    if isinstance(dataset, LabeledEvaluationDataset):
        if dataset.provenance != "SYNTHETIC_EVALUATION":
            raise ValueError("Evaluation data must retain SYNTHETIC_EVALUATION provenance.")
        if device_type is not None and device_type != dataset.device_type:
            raise ValueError("Requested device_type does not match evaluation data.")
        return dataset.device_type, dataset.rows

    raise TypeError("dataset must be a DatasetInspection or LabeledEvaluationDataset.")


def prepare_features(
    dataset: DatasetInspection | LabeledEvaluationDataset,
    device_type: DeviceType | None = None,
    include_current: bool = True,
) -> PreparedFeatures:
    """Select device-specific physical inputs and calculated current.

    Dataset labels, device/model identifiers, sample indexes, random seeds,
    NMOS beta, and operating-region labels are deliberately excluded.
    """
    selected_device, rows = _rows_for_device(dataset, device_type)
    if len(rows) < 2:
        raise ValueError("At least two rows are required for anomaly detection.")
    feature_names = _FEATURES_BY_DEVICE[selected_device]
    if not include_current:
        feature_names = tuple(
            feature_name for feature_name in feature_names
            if feature_name != "current_A"
        )
    matrix = np.empty((len(rows), len(feature_names)), dtype=np.float64)
    for row_index, row in enumerate(rows):
        if row.get("device_type") != selected_device:
            raise ValueError("Dataset contains rows incompatible with device_type.")
        for column_index, feature_name in enumerate(feature_names):
            value = row.get(feature_name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
            ):
                raise ValueError(
                    f"Feature {feature_name!r} must contain finite numeric values."
                )
            matrix[row_index, column_index] = float(value)
    if not np.isfinite(matrix).all():
        raise ValueError("Selected feature matrix contains non-finite values.")
    return PreparedFeatures(
        device_type=selected_device,
        feature_names=feature_names,
        values=matrix,
        rows=rows,
        include_current=include_current,
    )


def _fit_prepared(
    prepared: PreparedFeatures, settings: IsolationForestConfig
) -> FittedAnomalyDetector:
    IsolationForest, StandardScaler = _load_sklearn()
    scaler = StandardScaler().fit(prepared.values)
    scaled = scaler.transform(prepared.values)
    if not np.isfinite(scaled).all():
        raise ValueError("Feature scaling produced non-finite values.")
    estimator = IsolationForest(
        contamination=float(settings.contamination),
        random_state=int(settings.random_seed),
        n_estimators=int(settings.n_estimators),
        n_jobs=1,
    )
    estimator.fit(scaled)
    return FittedAnomalyDetector(
        device_type=prepared.device_type,
        feature_names=prepared.feature_names,
        config=settings,
        scaler=scaler,
        estimator=estimator,
    )


def fit_anomaly_detector(
    training_data: DatasetInspection,
    device_type: DeviceType,
    config: IsolationForestConfig | None = None,
    include_current: bool = True,
) -> FittedAnomalyDetector:
    """Fit scaler and Isolation Forest using validated training rows only."""
    if not isinstance(training_data, DatasetInspection):
        raise TypeError("training_data must be a validated DatasetInspection.")
    prepared = prepare_features(
        training_data, device_type, include_current=include_current
    )
    return _fit_prepared(prepared, config or IsolationForestConfig())


def predict_anomalies(
    detector: FittedAnomalyDetector,
    dataset: DatasetInspection | LabeledEvaluationDataset,
    device_type: DeviceType | None = None,
) -> AnomalyDetectionResult:
    """Score rows with a previously fitted detector without refitting it."""
    if not isinstance(detector, FittedAnomalyDetector):
        raise TypeError("detector must be a fitted anomaly detector.")
    prepared = prepare_features(
        dataset,
        device_type,
        include_current="current_A" in detector.feature_names,
    )
    if prepared.device_type != detector.device_type:
        raise ValueError("Training and evaluation device types do not match.")
    if prepared.feature_names != detector.feature_names:
        raise ValueError("Training and evaluation feature sets do not match.")
    scaled = detector.scaler.transform(prepared.values)
    if not np.isfinite(scaled).all():
        raise ValueError("Feature scaling produced non-finite values.")
    predictions = detector.estimator.predict(scaled).astype(np.int8, copy=False)
    anomaly_scores = -detector.estimator.decision_function(scaled)
    if not np.isfinite(anomaly_scores).all():
        raise ValueError("Isolation Forest produced non-finite anomaly scores.")
    return AnomalyDetectionResult(
        device_type=prepared.device_type,
        feature_names=prepared.feature_names,
        feature_values=prepared.values.copy(),
        rows=prepared.rows,
        predictions=predictions,
        anomaly_scores=anomaly_scores,
    )


def detect_anomalies(
    dataset: DatasetInspection | LabeledEvaluationDataset,
    device_type: DeviceType | None = None,
    config: IsolationForestConfig | None = None,
) -> AnomalyDetectionResult:
    """Fit Isolation Forest to one device type and predict its rows.

    Standard scaling is fitted to the same dataset supplied for scoring.
    This is an unsupervised, within-dataset analysis, not a held-out
    generalization estimate.
    """
    prepared = prepare_features(dataset, device_type)
    settings = config or IsolationForestConfig()
    return predict_anomalies(
        _fit_prepared(prepared, settings), dataset, device_type
    )


def inject_labeled_anomalies(
    inspection: DatasetInspection,
    device_type: DeviceType,
    anomaly_fraction: float = 0.1,
    random_seed: int = 42,
    magnitude: float = 20.0,
    anomaly_types: tuple[AnomalyType, ...] = ("high_current",),
) -> LabeledEvaluationDataset:
    """Create copied rows with traceable, deliberately artificial anomalies.

    These labels identify only the deliberate test perturbations. They do not
    represent physical defects or real manufacturing failure modes.
    """
    if not isinstance(inspection, DatasetInspection):
        raise TypeError("inspection must be a validated DatasetInspection.")
    if (
        isinstance(anomaly_fraction, bool)
        or not isinstance(anomaly_fraction, Real)
        or not math.isfinite(float(anomaly_fraction))
        or not 0.0 < float(anomaly_fraction) <= 0.5
    ):
        raise ValueError("anomaly_fraction must be finite and in (0, 0.5].")
    if (
        isinstance(random_seed, bool)
        or not isinstance(random_seed, Integral)
        or random_seed < 0
    ):
        raise ValueError("random_seed must be a nonnegative integer.")
    if (
        isinstance(magnitude, bool)
        or not isinstance(magnitude, Real)
        or not math.isfinite(float(magnitude))
        or float(magnitude) <= 1.0
    ):
        raise ValueError("magnitude must be finite and greater than 1.")
    if (
        not anomaly_types
        or len(set(anomaly_types)) != len(anomaly_types)
        or any(anomaly_type not in _ANOMALY_TYPES for anomaly_type in anomaly_types)
    ):
        raise ValueError(
            "anomaly_types must contain unique supported anomaly types."
        )

    prepared = prepare_features(inspection, device_type)
    current_column_index = prepared.feature_names.index("current_A")
    currents = prepared.values[:, current_column_index]
    scale = max(
        float(np.max(np.abs(currents))),
        float(np.ptp(currents)),
        1e-12,
    )
    count = min(
        len(prepared.rows) // 2,
        max(1, int(math.ceil(len(prepared.rows) * float(anomaly_fraction)))),
    )
    selected = np.random.default_rng(int(random_seed)).choice(
        len(prepared.rows), size=count, replace=False
    )

    copied_rows = [dict(row) for row in prepared.rows]
    labels = [0] * len(copied_rows)
    modifications: list[InjectedAnomaly] = []
    parameter_feature = (
        "diode_voltage_V" if device_type == "diode" else "gate_source_voltage_V"
    )
    parameter_column_index = prepared.feature_names.index(parameter_feature)
    parameter_values = prepared.values[:, parameter_column_index]
    parameter_scale = max(
        float(np.max(np.abs(parameter_values))),
        float(np.ptp(parameter_values)),
        1e-12,
    )
    for rank, row_position in enumerate(selected):
        original_value = float(currents[row_position])
        anomaly_type = anomaly_types[rank % len(anomaly_types)]
        if anomaly_type == "high_current":
            modified_feature = "current_A"
            original_modified_value = original_value
            modified_value = float(np.max(currents)) + (
                float(magnitude) + rank
            ) * scale
            reason = (
                "Artificial unusually high current injected for algorithm "
                "evaluation; not a physical defect label."
            )
        elif anomaly_type == "low_current":
            modified_feature = "current_A"
            original_modified_value = original_value
            modified_value = float(np.min(currents)) - (
                float(magnitude) + rank
            ) * scale
            reason = (
                "Artificial unusually low current injected for algorithm "
                "evaluation; not a physical defect label."
            )
        else:
            modified_feature = parameter_feature
            original_modified_value = float(parameter_values[row_position])
            modified_value = float(np.max(parameter_values)) + (
                float(magnitude) + rank
            ) * parameter_scale
            reason = (
                f"Artificially changed {parameter_feature} without recalculating "
                "current, creating an inconsistent parameter/current pair; "
                "not a physical defect label."
            )
        if not math.isfinite(modified_value):
            raise ValueError("Requested injection magnitude would overflow.")
        row = copied_rows[int(row_position)]
        row[modified_feature] = modified_value
        labels[int(row_position)] = 1
        modifications.append(
            InjectedAnomaly(
                row_position=int(row_position),
                sample_index=int(row["sample_index"]),
                modified_feature=modified_feature,
                original_value=original_modified_value,
                modified_value=modified_value,
                reason=reason,
                anomaly_type=anomaly_type,
                magnitude=float(magnitude),
                random_seed=int(random_seed),
            )
        )

    return LabeledEvaluationDataset(
        source_path=inspection.source_path,
        provenance="SYNTHETIC_EVALUATION",
        device_type=device_type,
        rows=tuple(MappingProxyType(row) for row in copied_rows),
        labels=tuple(labels),
        modifications=tuple(modifications),
        injection_seed=int(random_seed),
    )


def evaluate_injected_anomalies(
    dataset: LabeledEvaluationDataset,
    config: IsolationForestConfig | None = None,
) -> AnomalyEvaluation:
    """Evaluate detection predictions against known artificial labels."""
    if not isinstance(dataset, LabeledEvaluationDataset):
        raise TypeError("dataset must be a LabeledEvaluationDataset.")
    if len(dataset.labels) != len(dataset.rows) or any(
        isinstance(label, bool)
        or not isinstance(label, Integral)
        or label not in (0, 1)
        for label in dataset.labels
    ):
        raise ValueError("Evaluation labels must be binary and aligned with rows.")
    detection = detect_anomalies(dataset, config=config)
    return _metrics_for_predictions(detection, dataset.labels)


def evaluate_holdout_anomalies(
    training_data: DatasetInspection,
    evaluation_data: LabeledEvaluationDataset,
    config: IsolationForestConfig | None = None,
    include_current: bool = True,
) -> AnomalyEvaluation:
    """Fit on clean training rows and evaluate once on separate labelled rows.

    Injection labels are used only for the final metric calculation, never for
    fitting the scaler or Isolation Forest.
    """
    if not isinstance(evaluation_data, LabeledEvaluationDataset):
        raise TypeError("evaluation_data must be a LabeledEvaluationDataset.")
    if len(evaluation_data.labels) != len(evaluation_data.rows) or any(
        isinstance(label, bool)
        or not isinstance(label, Integral)
        or label not in (0, 1)
        for label in evaluation_data.labels
    ):
        raise ValueError("Evaluation labels must be binary and aligned with rows.")
    if training_data.source_path == evaluation_data.source_path:
        raise ValueError("Training and evaluation datasets must have separate sources.")
    settings = config or IsolationForestConfig()
    detector = fit_anomaly_detector(
        training_data,
        evaluation_data.device_type,
        settings,
        include_current=include_current,
    )
    detection = predict_anomalies(detector, evaluation_data)
    return evaluate_predictions(detection, evaluation_data.labels)


def evaluate_predictions(
    detection: AnomalyDetectionResult, labels: tuple[int, ...]
) -> AnomalyEvaluation:
    """Calculate binary metrics for aligned anomaly predictions and labels."""
    if len(labels) != len(detection.predictions) or any(
        isinstance(label, bool)
        or not isinstance(label, Integral)
        or label not in (0, 1)
        for label in labels
    ):
        raise ValueError("Evaluation labels must be binary and aligned with predictions.")
    return _metrics_for_predictions(detection, labels)


def _metrics_for_predictions(
    detection: AnomalyDetectionResult, labels: tuple[int, ...]
) -> AnomalyEvaluation:
    precision_score, recall_score, f1_score, confusion_matrix = _load_metrics()
    truth = np.asarray(labels, dtype=np.int8)
    predicted = (detection.predictions == -1).astype(np.int8)
    matrix = confusion_matrix(truth, predicted, labels=[0, 1])
    return AnomalyEvaluation(
        detection=detection,
        precision=float(precision_score(truth, predicted, zero_division=0)),
        recall=float(recall_score(truth, predicted, zero_division=0)),
        f1_score=float(f1_score(truth, predicted, zero_division=0)),
        confusion_matrix=(
            (int(matrix[0, 0]), int(matrix[0, 1])),
            (int(matrix[1, 0]), int(matrix[1, 1])),
        ),
    )


def _load_metrics():
    try:
        from sklearn.metrics import (
            confusion_matrix,
            f1_score,
            precision_score,
            recall_score,
        )
    except ImportError as exc:
        raise RuntimeError(
            "Anomaly evaluation requires scikit-learn. Install it with "
            "`python -m pip install -e \".[ml]\"`."
        ) from exc
    return precision_score, recall_score, f1_score, confusion_matrix
