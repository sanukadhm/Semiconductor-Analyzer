"""Reproducible holdout experiments for synthetic anomaly detection."""

from dataclasses import dataclass
import math
from numbers import Integral, Real
from pathlib import Path
import tempfile

import numpy as np

from semiconductor_analyzer.services.anomaly_detection import (
    AnomalyDetectionResult,
    AnomalyEvaluation,
    AnomalyType,
    IsolationForestConfig,
    LabeledEvaluationDataset,
    evaluate_holdout_anomalies,
    evaluate_predictions,
    fit_anomaly_detector,
    inject_labeled_anomalies,
    predict_anomalies,
    prepare_features,
)
from semiconductor_analyzer.services.dataset_generation import (
    DeviceType,
    DiodeDatasetConfig,
    NmosDatasetConfig,
    NumericRange,
    generate_diode_dataset,
    generate_nmos_dataset,
)
from semiconductor_analyzer.services.dataset_inspection import (
    DatasetInspection,
    import_dataset_csv,
)

_AUDIT_ANOMALY_TYPES: tuple[AnomalyType, ...] = (
    "high_current",
    "low_current",
    "inconsistent_parameter_current",
)


@dataclass(frozen=True)
class ThresholdBaseline:
    """Transparent per-feature robust-z threshold model."""

    device_type: DeviceType
    feature_names: tuple[str, ...]
    centers: np.ndarray
    scales: np.ndarray
    threshold: float
    include_current: bool


@dataclass(frozen=True)
class RobustnessAuditConfig:
    """Fixed settings for the multi-seed robustness experiment."""

    seeds: tuple[int, ...] = (11, 23, 37, 51, 73)
    training_samples: int = 500
    evaluation_samples: int = 300
    anomaly_fraction: float = 0.1
    contamination_values: tuple[float, ...] = (0.05, 0.1, 0.2)
    nominal_contamination: float = 0.1
    n_estimators: int = 100
    baseline_threshold: float = 4.5

    def __post_init__(self) -> None:
        if (
            not self.seeds
            or len(set(self.seeds)) != len(self.seeds)
            or any(
                isinstance(seed, bool)
                or not isinstance(seed, Integral)
                or not 0 <= seed <= np.iinfo(np.uint32).max
                for seed in self.seeds
            )
        ):
            raise ValueError("seeds must be unique nonnegative integers.")
        if (
            isinstance(self.training_samples, bool)
            or not isinstance(self.training_samples, Integral)
            or self.training_samples < 2
            or isinstance(self.evaluation_samples, bool)
            or not isinstance(self.evaluation_samples, Integral)
            or self.evaluation_samples < 2
        ):
            raise ValueError("training_samples and evaluation_samples must be >= 2.")
        if (
            isinstance(self.anomaly_fraction, bool)
            or not isinstance(self.anomaly_fraction, Real)
            or not math.isfinite(float(self.anomaly_fraction))
            or not 0.0 < float(self.anomaly_fraction) <= 0.5
        ):
            raise ValueError("anomaly_fraction must be finite and in (0, 0.5].")
        if (
            not self.contamination_values
            or len(set(self.contamination_values)) != len(self.contamination_values)
        ):
            raise ValueError("contamination_values must be nonempty and unique.")
        for value in self.contamination_values:
            IsolationForestConfig(
                contamination=value,
                random_seed=int(self.seeds[0]),
                n_estimators=self.n_estimators,
            )
        if self.nominal_contamination not in self.contamination_values:
            raise ValueError("nominal_contamination must be included in the sweep.")
        if (
            isinstance(self.baseline_threshold, bool)
            or not isinstance(self.baseline_threshold, Real)
            or not math.isfinite(float(self.baseline_threshold))
            or float(self.baseline_threshold) <= 0.0
        ):
            raise ValueError("baseline_threshold must be finite and positive.")


@dataclass(frozen=True)
class MetricSummary:
    precision_mean: float
    precision_standard_deviation: float
    precision_minimum: float
    precision_maximum: float
    recall_mean: float
    recall_standard_deviation: float
    recall_minimum: float
    recall_maximum: float
    f1_mean: float
    f1_standard_deviation: float
    f1_minimum: float
    f1_maximum: float


@dataclass(frozen=True)
class RobustnessResult:
    detector: str
    anomaly_type: AnomalyType
    contamination: float | None
    metrics: MetricSummary
    run_count: int


@dataclass(frozen=True)
class RobustnessAuditReport:
    device_type: DeviceType
    config: RobustnessAuditConfig
    results: tuple[RobustnessResult, ...]


def fit_threshold_baseline(
    training_data: DatasetInspection,
    device_type: DeviceType,
    threshold: float = 4.5,
    include_current: bool = True,
) -> ThresholdBaseline:
    """Fit a median/MAD robust-z detector using training data only."""
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, Real)
        or not math.isfinite(float(threshold))
        or float(threshold) <= 0.0
    ):
        raise ValueError("threshold must be finite and positive.")
    features = prepare_features(
        training_data, device_type, include_current=include_current
    )
    centers = np.median(features.values, axis=0)
    deviations = np.median(np.abs(features.values - centers), axis=0)
    scales = deviations * 1.4826
    for column in range(features.values.shape[1]):
        if scales[column] == 0.0:
            quartiles = np.percentile(features.values[:, column], [25.0, 75.0])
            scales[column] = (quartiles[1] - quartiles[0]) / 1.349
    active = scales > 0.0
    if not np.any(active):
        raise ValueError("Training data has no varying features for baseline.")
    return ThresholdBaseline(
        device_type=device_type,
        feature_names=tuple(
            name for name, enabled in zip(features.feature_names, active) if enabled
        ),
        centers=centers[active],
        scales=scales[active],
        threshold=float(threshold),
        include_current=include_current,
    )


def predict_threshold_baseline(
    detector: ThresholdBaseline,
    dataset: DatasetInspection | LabeledEvaluationDataset,
) -> AnomalyDetectionResult:
    """Apply the transparent robust-z threshold to separate evaluation rows."""
    features = prepare_features(
        dataset,
        detector.device_type if isinstance(dataset, DatasetInspection) else None,
        include_current=detector.include_current,
    )
    if features.device_type != detector.device_type:
        raise ValueError("Training and evaluation device types do not match.")
    selected_columns = tuple(
        index
        for index, name in enumerate(features.feature_names)
        if name in detector.feature_names
    )
    if tuple(features.feature_names[index] for index in selected_columns) != (
        detector.feature_names
    ):
        raise ValueError("Training and evaluation feature sets do not match.")
    standardized = np.abs(
        (features.values[:, selected_columns] - detector.centers) / detector.scales
    )
    scores = np.max(standardized, axis=1)
    predictions = np.where(scores > detector.threshold, -1, 1).astype(np.int8)
    return AnomalyDetectionResult(
        device_type=features.device_type,
        feature_names=features.feature_names,
        feature_values=features.values.copy(),
        rows=features.rows,
        predictions=predictions,
        anomaly_scores=scores,
    )


def run_robustness_audit(
    device_type: DeviceType = "diode",
    config: RobustnessAuditConfig | None = None,
) -> RobustnessAuditReport:
    """Run multi-seed, holdout anomaly-type, contamination, ablation, and baseline comparisons."""
    settings = config or RobustnessAuditConfig()
    run_metrics: dict[tuple[str, AnomalyType, float | None], list[AnomalyEvaluation]] = {}

    with tempfile.TemporaryDirectory(prefix="semiconductor-anomaly-audit-") as directory:
        root = Path(directory)
        for seed in settings.seeds:
            training = _generate_inspection(
                root / f"train-{device_type}-{seed}.csv",
                device_type,
                int(seed),
                settings.training_samples,
            )
            evaluation_seed = (int(seed) + 1_000_003) % (2**32)
            evaluation_clean = _generate_inspection(
                root / f"evaluation-{device_type}-{seed}.csv",
                device_type,
                evaluation_seed,
                settings.evaluation_samples,
            )
            injection_seed = (int(seed) + 2_000_033) % (2**32)
            baseline = fit_threshold_baseline(
                training, device_type, settings.baseline_threshold
            )

            for anomaly_type in _AUDIT_ANOMALY_TYPES:
                evaluation = inject_labeled_anomalies(
                    evaluation_clean,
                    device_type,
                    anomaly_fraction=settings.anomaly_fraction,
                    random_seed=injection_seed,
                    anomaly_types=(anomaly_type,),
                )
                for contamination in settings.contamination_values:
                    key = ("Isolation Forest", anomaly_type, contamination)
                    result = evaluate_holdout_anomalies(
                        training,
                        evaluation,
                        IsolationForestConfig(
                            contamination=contamination,
                            random_seed=int(seed),
                            n_estimators=settings.n_estimators,
                        ),
                    )
                    run_metrics.setdefault(key, []).append(result)

                ablation_key = (
                    "Isolation Forest (without current)",
                    anomaly_type,
                    settings.nominal_contamination,
                )
                ablation = evaluate_holdout_anomalies(
                    training,
                    evaluation,
                    IsolationForestConfig(
                        contamination=settings.nominal_contamination,
                        random_seed=int(seed),
                        n_estimators=settings.n_estimators,
                    ),
                    include_current=False,
                )
                run_metrics.setdefault(ablation_key, []).append(ablation)

                baseline_result = predict_threshold_baseline(baseline, evaluation)
                baseline_evaluation = evaluate_predictions(
                    baseline_result, evaluation.labels
                )
                baseline_key = ("Robust z-threshold baseline", anomaly_type, None)
                run_metrics.setdefault(baseline_key, []).append(baseline_evaluation)

    results = tuple(
        RobustnessResult(
            detector=detector,
            anomaly_type=anomaly_type,
            contamination=contamination,
            metrics=_summarize(values),
            run_count=len(values),
        )
        for (detector, anomaly_type, contamination), values in run_metrics.items()
    )
    return RobustnessAuditReport(
        device_type=device_type, config=settings, results=results
    )


def _generate_inspection(
    path: Path, device_type: DeviceType, seed: int, sample_count: int
) -> DatasetInspection:
    if device_type == "diode":
        generated = generate_diode_dataset(
            DiodeDatasetConfig(
                sample_count=sample_count,
                random_seed=seed,
                saturation_current_a=NumericRange(1e-12, 1e-11, "log_uniform"),
                ideality_factor=NumericRange(1.0, 2.0),
                temperature_k=NumericRange(280.0, 340.0),
                voltage_v=NumericRange(-0.05, 0.25),
            )
        )
    else:
        generated = generate_nmos_dataset(
            NmosDatasetConfig(
                sample_count=sample_count,
                random_seed=seed,
                threshold_voltage_v=NumericRange(0.4, 0.7),
                electron_mobility_m2_per_v_s=NumericRange(0.03, 0.08),
                oxide_capacitance_f_per_m2=NumericRange(0.001, 0.003),
                channel_width_m=NumericRange(5e-6, 2e-5),
                channel_length_m=NumericRange(0.5e-6, 2e-6),
                gate_source_voltage_v=NumericRange(0.3, 2.0),
                drain_source_voltage_v=NumericRange(0.0, 1.5),
            )
        )
    generated.export_csv(path)
    return import_dataset_csv(path)


def _summarize(evaluations: list[AnomalyEvaluation]) -> MetricSummary:
    metric_values = {
        "precision": [result.precision for result in evaluations],
        "recall": [result.recall for result in evaluations],
        "f1": [result.f1_score for result in evaluations],
    }
    summary: dict[str, float] = {}
    for metric, values in metric_values.items():
        array = np.asarray(values, dtype=np.float64)
        summary[f"{metric}_mean"] = float(np.mean(array))
        summary[f"{metric}_standard_deviation"] = float(np.std(array))
        summary[f"{metric}_minimum"] = float(np.min(array))
        summary[f"{metric}_maximum"] = float(np.max(array))
    return MetricSummary(**summary)
