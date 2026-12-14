from dataclasses import replace

import numpy as np
import pytest

from semiconductor_analyzer.services.anomaly_detection import (
    IsolationForestConfig,
    detect_anomalies,
    evaluate_injected_anomalies,
    inject_labeled_anomalies,
    prepare_features,
)
from semiconductor_analyzer.services.dataset_generation import (
    DiodeDatasetConfig,
    NmosDatasetConfig,
    NumericRange,
    generate_diode_dataset,
    generate_nmos_dataset,
)
from semiconductor_analyzer.services.dataset_inspection import (
    DatasetInspection,
    DatasetValidationError,
    import_dataset_csv,
)


def _inspection(tmp_path, device_type="diode", sample_count=100):
    csv_path = tmp_path / f"{device_type}.csv"
    if device_type == "diode":
        generated = generate_diode_dataset(
            DiodeDatasetConfig(
                sample_count=sample_count,
                random_seed=202,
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
                random_seed=202,
                threshold_voltage_v=NumericRange(0.4, 0.7),
                electron_mobility_m2_per_v_s=NumericRange(0.03, 0.08),
                oxide_capacitance_f_per_m2=NumericRange(0.001, 0.003),
                channel_width_m=NumericRange(5e-6, 2e-5),
                channel_length_m=NumericRange(0.5e-6, 2e-6),
                gate_source_voltage_v=NumericRange(0.3, 2.0),
                drain_source_voltage_v=NumericRange(0.0, 1.5),
            )
        )
    generated.export_csv(csv_path)
    return import_dataset_csv(csv_path)


def test_diode_feature_preparation_excludes_labels_and_identifiers(tmp_path):
    inspection = _inspection(tmp_path, "diode")

    prepared = prepare_features(inspection, "diode")

    assert prepared.feature_names == (
        "saturation_current_A",
        "ideality_factor",
        "temperature_K",
        "diode_voltage_V",
        "current_A",
    )
    assert prepared.values.shape == (100, 5)
    assert np.isfinite(prepared.values).all()
    assert all(
        name not in prepared.feature_names
        for name in (
            "dataset_label",
            "device_type",
            "physics_model",
            "sample_index",
            "random_seed",
        )
    )


def test_nmos_feature_preparation_omits_derived_beta_and_region(tmp_path):
    prepared = prepare_features(_inspection(tmp_path, "nmos"), "nmos")

    assert "current_A" in prepared.feature_names
    assert "beta_A_per_V2" not in prepared.feature_names
    assert "operating_region" not in prepared.feature_names
    assert prepared.values.shape == (100, len(prepared.feature_names))


def test_nmos_isolation_forest_runs_separately(tmp_path):
    result = detect_anomalies(
        _inspection(tmp_path, "nmos", sample_count=60),
        "nmos",
        IsolationForestConfig(contamination=0.1, random_seed=5),
    )

    assert result.device_type == "nmos"
    assert result.feature_values.shape == (60, len(result.feature_names))
    assert set(result.predictions) <= {-1, 1}
    assert np.isfinite(result.anomaly_scores).all()


def test_isolation_forest_predictions_and_scores_are_reproducible(tmp_path):
    inspection = _inspection(tmp_path)
    settings = IsolationForestConfig(
        contamination=0.1, random_seed=17, n_estimators=80
    )

    first = detect_anomalies(inspection, "diode", settings)
    second = detect_anomalies(inspection, "diode", settings)

    np.testing.assert_array_equal(first.predictions, second.predictions)
    np.testing.assert_array_equal(first.anomaly_scores, second.anomaly_scores)
    assert set(first.predictions) <= {-1, 1}
    assert np.count_nonzero(first.predictions == -1) > 0
    assert first.feature_values.shape == (100, len(first.feature_names))
    assert first.anomaly_scores.shape == (100,)


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"contamination": 0.0}, "contamination"),
        ({"contamination": 0.6}, "contamination"),
        ({"random_seed": -1}, "random_seed"),
        ({"n_estimators": 0}, "n_estimators"),
    ],
)
def test_invalid_model_configuration_is_rejected(kwargs, message):
    with pytest.raises(ValueError, match=message):
        IsolationForestConfig(**kwargs)


def test_invalid_or_incompatible_dataset_input_is_rejected(tmp_path):
    inspection = _inspection(tmp_path, sample_count=1)
    with pytest.raises(ValueError, match="At least two rows"):
        prepare_features(inspection, "diode")
    with pytest.raises(ValueError, match="does not contain"):
        prepare_features(inspection, "nmos")

    populated = _inspection(tmp_path, sample_count=20)
    bad_row = dict(populated.rows[0])
    bad_row["current_A"] = None
    malformed = DatasetInspection(
        source_path=populated.source_path,
        provenance=populated.provenance,
        device_types=populated.device_types,
        columns=populated.columns,
        rows=(bad_row, *populated.rows[1:]),
        duplicate_row_groups=populated.duplicate_row_groups,
        warnings=populated.warnings,
        statistics_by_device=populated.statistics_by_device,
        parameter_distributions=populated.parameter_distributions,
        current_distributions=populated.current_distributions,
        correlations_by_device=populated.correlations_by_device,
    )
    with pytest.raises(ValueError, match="current_A"):
        prepare_features(malformed, "diode")

    with pytest.raises(ValueError, match="device_type must"):
        detect_anomalies(populated, "combined")


def test_only_synthetic_provenance_is_accepted(tmp_path):
    inspection = _inspection(tmp_path)
    unverified = replace(inspection, provenance="EXPERIMENTAL")

    with pytest.raises(ValueError, match="validated SYNTHETIC"):
        prepare_features(unverified, "diode")


def test_injected_evaluation_data_preserves_original_and_tracks_changes(tmp_path):
    inspection = _inspection(tmp_path)
    original_rows = [dict(row) for row in inspection.rows]
    original_csv = inspection.source_path.read_bytes()

    evaluation_data = inject_labeled_anomalies(
        inspection, "diode", anomaly_fraction=0.1, random_seed=9
    )

    assert inspection.source_path.read_bytes() == original_csv
    assert [dict(row) for row in inspection.rows] == original_rows
    assert evaluation_data.provenance == "SYNTHETIC_EVALUATION"
    assert evaluation_data.source_path == inspection.source_path
    assert sum(evaluation_data.labels) == len(evaluation_data.modifications) == 10
    for modification in evaluation_data.modifications:
        altered = evaluation_data.rows[modification.row_position]
        original = inspection.rows[modification.row_position]
        assert altered["current_A"] == modification.modified_value
        assert original["current_A"] == modification.original_value
        assert modification.modified_feature == "current_A"
        assert "not a physical defect" in modification.reason
    assert all(
        evaluation_data.labels[index] == 1
        for index in (item.row_position for item in evaluation_data.modifications)
    )


def test_anomaly_injection_is_reproducible(tmp_path):
    inspection = _inspection(tmp_path)
    first = inject_labeled_anomalies(
        inspection, "diode", anomaly_fraction=0.12, random_seed=31
    )
    second = inject_labeled_anomalies(
        inspection, "diode", anomaly_fraction=0.12, random_seed=31
    )

    assert first.labels == second.labels
    assert first.modifications == second.modifications
    assert [row["current_A"] for row in first.rows] == [
        row["current_A"] for row in second.rows
    ]


def test_injection_configuration_and_evaluation_labels_are_validated(tmp_path):
    inspection = _inspection(tmp_path)
    with pytest.raises(ValueError, match="anomaly_fraction"):
        inject_labeled_anomalies(inspection, "diode", anomaly_fraction=0.0)
    with pytest.raises(ValueError, match="magnitude"):
        inject_labeled_anomalies(inspection, "diode", magnitude=1.0)

    evaluation_data = inject_labeled_anomalies(inspection, "diode")
    evaluation_data = replace(evaluation_data, labels=(1,))
    with pytest.raises(ValueError, match="binary and aligned"):
        evaluate_injected_anomalies(evaluation_data)


def test_evaluation_metrics_confusion_matrix_and_plot_ready_outputs(tmp_path):
    inspection = _inspection(tmp_path)
    evaluation_data = inject_labeled_anomalies(
        inspection, "diode", anomaly_fraction=0.1, random_seed=9
    )
    result = evaluate_injected_anomalies(
        evaluation_data,
        IsolationForestConfig(
            contamination=0.1, random_seed=9, n_estimators=100
        ),
    )
    actual = np.asarray(evaluation_data.labels, dtype=np.int8)
    predicted = (result.detection.predictions == -1).astype(np.int8)
    tn = int(np.sum((actual == 0) & (predicted == 0)))
    fp = int(np.sum((actual == 0) & (predicted == 1)))
    fn = int(np.sum((actual == 1) & (predicted == 0)))
    tp = int(np.sum((actual == 1) & (predicted == 1)))

    assert result.confusion_matrix == ((tn, fp), (fn, tp))
    assert result.precision == pytest.approx(tp / (tp + fp))
    assert result.recall == pytest.approx(tp / (tp + fn))
    assert result.f1_score == pytest.approx(
        2 * result.precision * result.recall / (result.precision + result.recall)
    )
    assert result.detection.anomaly_scores.shape == (100,)
    assert result.detection.feature_values.shape[0] == 100
