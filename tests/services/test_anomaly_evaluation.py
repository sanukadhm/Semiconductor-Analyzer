from pathlib import Path

import numpy as np
import pytest

from semiconductor_analyzer.services.anomaly_detection import (
    IsolationForestConfig,
    evaluate_holdout_anomalies,
    fit_anomaly_detector,
    inject_labeled_anomalies,
    predict_anomalies,
)
from semiconductor_analyzer.services.anomaly_evaluation import (
    RobustnessAuditConfig,
    evaluate_predictions,
    fit_threshold_baseline,
    predict_threshold_baseline,
    run_robustness_audit,
)
from semiconductor_analyzer.services.dataset_generation import (
    DiodeDatasetConfig,
    NmosDatasetConfig,
    NumericRange,
    generate_diode_dataset,
    generate_nmos_dataset,
)
from semiconductor_analyzer.services.dataset_inspection import import_dataset_csv


def _inspection(path: Path, seed: int, device_type: str = "diode", count: int = 80):
    if device_type == "diode":
        generated = generate_diode_dataset(
            DiodeDatasetConfig(
                sample_count=count,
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
                sample_count=count,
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


@pytest.mark.parametrize(
    "anomaly_type",
    ["high_current", "low_current", "inconsistent_parameter_current"],
)
def test_injection_types_are_labelled_and_traceable(tmp_path, anomaly_type):
    inspection = _inspection(tmp_path / "source.csv", 12)

    injected = inject_labeled_anomalies(
        inspection,
        "diode",
        anomaly_fraction=0.15,
        random_seed=7,
        anomaly_types=(anomaly_type,),
    )

    assert sum(injected.labels) == len(injected.modifications) == 12
    for modification in injected.modifications:
        source_row = inspection.rows[modification.row_position]
        changed_row = injected.rows[modification.row_position]
        assert modification.anomaly_type == anomaly_type
        assert modification.reason
        assert changed_row[modification.modified_feature] == modification.modified_value
        assert source_row[modification.modified_feature] == modification.original_value
        if anomaly_type == "high_current":
            assert modification.modified_value > max(
                row["current_A"] for row in inspection.rows
            )
            assert changed_row["current_A"] == modification.modified_value
        elif anomaly_type == "low_current":
            assert modification.modified_value < min(
                row["current_A"] for row in inspection.rows
            )
            assert changed_row["current_A"] == modification.modified_value
        else:
            assert modification.modified_feature == "diode_voltage_V"
            assert changed_row["current_A"] == source_row["current_A"]
            assert "without recalculating current" in modification.reason


def test_inconsistent_nmos_anomaly_changes_gate_input_only(tmp_path):
    inspection = _inspection(tmp_path / "nmos.csv", 14, "nmos")

    injected = inject_labeled_anomalies(
        inspection,
        "nmos",
        anomaly_fraction=0.1,
        random_seed=3,
        anomaly_types=("inconsistent_parameter_current",),
    )

    for modification in injected.modifications:
        original = inspection.rows[modification.row_position]
        altered = injected.rows[modification.row_position]
        assert modification.modified_feature == "gate_source_voltage_V"
        assert altered["gate_source_voltage_V"] != original["gate_source_voltage_V"]
        assert altered["current_A"] == original["current_A"]


def test_holdout_detector_fits_only_clean_training_data(tmp_path):
    training = _inspection(tmp_path / "training.csv", 41)
    evaluation_clean = _inspection(tmp_path / "evaluation.csv", 92)
    evaluation = inject_labeled_anomalies(
        evaluation_clean,
        "diode",
        anomaly_fraction=0.1,
        random_seed=17,
        anomaly_types=("high_current",),
    )
    settings = IsolationForestConfig(
        contamination=0.1, random_seed=8, n_estimators=30
    )
    original_training = [dict(row) for row in training.rows]

    detector = fit_anomaly_detector(training, "diode", settings)
    result = predict_anomalies(detector, evaluation)

    np.testing.assert_allclose(
        detector.scaler.mean_,
        np.mean(
            np.asarray(
                [
                    [row[name] for name in detector.feature_names]
                    for row in training.rows
                ],
                dtype=np.float64,
            ),
            axis=0,
        ),
    )
    assert detector.estimator.max_samples_ == len(training.rows)
    assert len(result.rows) == len(evaluation.rows)
    assert training.source_path != evaluation.source_path
    assert [dict(row) for row in training.rows] == original_training

    evaluation_with_other_labels = evaluation.__class__(
        source_path=evaluation.source_path,
        provenance=evaluation.provenance,
        device_type=evaluation.device_type,
        rows=evaluation.rows,
        labels=tuple(0 for _ in evaluation.labels),
        modifications=evaluation.modifications,
    )
    result_with_other_labels = predict_anomalies(detector, evaluation_with_other_labels)
    np.testing.assert_array_equal(result.predictions, result_with_other_labels.predictions)


def test_holdout_evaluation_rejects_reused_training_source(tmp_path):
    training = _inspection(tmp_path / "same.csv", 51)
    evaluation = inject_labeled_anomalies(
        training,
        "diode",
        anomaly_types=("high_current",),
    )

    with pytest.raises(ValueError, match="separate sources"):
        evaluate_holdout_anomalies(training, evaluation)


def test_feature_ablation_and_threshold_baseline_share_holdout_samples(tmp_path):
    training = _inspection(tmp_path / "train.csv", 61)
    clean_evaluation = _inspection(tmp_path / "eval.csv", 62)
    evaluation = inject_labeled_anomalies(
        clean_evaluation,
        "diode",
        anomaly_fraction=0.1,
        random_seed=9,
        anomaly_types=("inconsistent_parameter_current",),
    )

    full = evaluate_holdout_anomalies(
        training,
        evaluation,
        IsolationForestConfig(contamination=0.1, random_seed=3, n_estimators=30),
    )
    without_current = evaluate_holdout_anomalies(
        training,
        evaluation,
        IsolationForestConfig(contamination=0.1, random_seed=3, n_estimators=30),
        include_current=False,
    )
    baseline = fit_threshold_baseline(training, "diode", threshold=4.5)
    baseline_result = predict_threshold_baseline(baseline, evaluation)
    baseline_metrics = evaluate_predictions(baseline_result, evaluation.labels)

    assert "current_A" in full.detection.feature_names
    assert "current_A" not in without_current.detection.feature_names
    assert full.detection.rows == without_current.detection.rows == evaluation.rows
    assert baseline_metrics.confusion_matrix[0][0] + baseline_metrics.confusion_matrix[0][1] == 72


def test_multi_seed_audit_is_reproducible_and_returns_all_comparisons():
    settings = RobustnessAuditConfig(
        seeds=(3, 7),
        training_samples=80,
        evaluation_samples=60,
        anomaly_fraction=0.1,
        contamination_values=(0.05, 0.1, 0.2),
        nominal_contamination=0.1,
        n_estimators=20,
    )

    first = run_robustness_audit("diode", settings)
    second = run_robustness_audit("diode", settings)

    assert first == second
    assert len(first.results) == 15
    assert all(result.run_count == 2 for result in first.results)
    assert {
        result.anomaly_type for result in first.results
    } == {
        "high_current",
        "low_current",
        "inconsistent_parameter_current",
    }
    assert {
        result.detector for result in first.results
    } == {
        "Isolation Forest",
        "Isolation Forest (without current)",
        "Robust z-threshold baseline",
    }
    assert all(
        0.0 <= result.metrics.f1_minimum <= result.metrics.f1_maximum <= 1.0
        for result in first.results
    )


def test_robustness_audit_supports_nmos_datasets():
    settings = RobustnessAuditConfig(
        seeds=(4,),
        training_samples=50,
        evaluation_samples=40,
        contamination_values=(0.1,),
        nominal_contamination=0.1,
        n_estimators=10,
    )

    report = run_robustness_audit("nmos", settings)

    assert report.device_type == "nmos"
    assert len(report.results) == 9
    assert all(result.run_count == 1 for result in report.results)


def test_robustness_settings_reject_invalid_values():
    with pytest.raises(ValueError, match="contamination_values"):
        RobustnessAuditConfig(contamination_values=(0.1, 0.1))
    with pytest.raises(ValueError, match="nominal_contamination"):
        RobustnessAuditConfig(contamination_values=(0.05, 0.2))
