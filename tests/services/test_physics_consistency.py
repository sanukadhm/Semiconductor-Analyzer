import numpy as np
import pytest

from semiconductor_analyzer.services.anomaly_detection import IsolationForestConfig
from semiconductor_analyzer.services.dataset_generation import (
    DiodeDatasetConfig,
    NmosDatasetConfig,
    NumericRange,
    generate_diode_dataset,
    generate_nmos_dataset,
)
from semiconductor_analyzer.services.dataset_inspection import import_dataset_csv
from semiconductor_analyzer.services.physics_consistency import (
    PhysicsResidualThresholdConfig,
    add_measurement_like_noise,
    apply_parameter_uncertainty,
    calculate_physics_consistency,
    compare_physics_aware_methods,
    detect_physics_residual_anomalies,
    inject_physics_current_deviations,
)


def _inspection(path, device_type="diode", seed=17, count=80, fixed_zero=False):
    if device_type == "diode":
        voltage = NumericRange(0.0, 0.0) if fixed_zero else NumericRange(-0.05, 0.25)
        generated = generate_diode_dataset(
            DiodeDatasetConfig(
                sample_count=count,
                random_seed=seed,
                saturation_current_a=NumericRange(1e-12, 1e-11, "log_uniform"),
                ideality_factor=NumericRange(1.0, 2.0),
                temperature_k=NumericRange(280.0, 340.0),
                voltage_v=voltage,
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


def test_diode_model_recalculation_has_near_zero_residual(tmp_path):
    inspection = _inspection(tmp_path / "diode.csv")

    result = calculate_physics_consistency(inspection, "diode")

    np.testing.assert_allclose(
        result.expected_current_A,
        [row["current_A"] for row in inspection.rows],
        rtol=1e-12,
        atol=0.0,
    )
    assert np.max(result.absolute_residual_A) == pytest.approx(0.0, abs=1e-20)
    assert np.isfinite(result.relative_residual).all()


def test_nmos_model_recalculation_is_kept_device_specific(tmp_path):
    inspection = _inspection(tmp_path / "nmos.csv", "nmos")

    result = calculate_physics_consistency(inspection, "nmos")

    assert result.device_type == "nmos"
    np.testing.assert_allclose(
        result.expected_current_A,
        [row["current_A"] for row in inspection.rows],
        rtol=1e-12,
        atol=1e-18,
    )
    assert np.max(result.absolute_residual_A) <= 1e-18


def test_zero_reference_current_uses_floor_without_division_by_zero(tmp_path):
    inspection = _inspection(
        tmp_path / "zero-diode.csv", count=30, fixed_zero=True
    )
    evaluation = inject_physics_current_deviations(
        inspection,
        "diode",
        "high_current_deviation",
        anomaly_fraction=0.1,
        random_seed=7,
        magnitude=2.0,
    )

    result = calculate_physics_consistency(evaluation, reference_current_floor_a=1e-12)
    injected_positions = [item.row_position for item in evaluation.modifications]

    assert np.all(result.expected_current_A == 0.0)
    np.testing.assert_allclose(result.relative_residual[injected_positions], 2.0)
    assert np.isfinite(result.relative_residual).all()
    detected = detect_physics_residual_anomalies(evaluation)
    assert np.all(detected.predictions[injected_positions] == -1)


@pytest.mark.parametrize(
    "anomaly_type",
    ["high_current_deviation", "low_current_deviation"],
)
def test_deviation_injection_preserves_source_and_records_traceability(
    tmp_path, anomaly_type
):
    inspection = _inspection(tmp_path / "evaluation.csv")
    original_rows = [dict(row) for row in inspection.rows]
    original_bytes = inspection.source_path.read_bytes()

    evaluation = inject_physics_current_deviations(
        inspection,
        "diode",
        anomaly_type,
        anomaly_fraction=0.1,
        random_seed=21,
        magnitude=1.5,
    )

    assert inspection.source_path.read_bytes() == original_bytes
    assert [dict(row) for row in inspection.rows] == original_rows
    assert evaluation.provenance == "SYNTHETIC_EVALUATION"
    assert evaluation.injection_seed == 21
    assert sum(evaluation.labels) == len(evaluation.modifications) == 8
    for sample in evaluation.modifications:
        assert sample.anomaly_type == anomaly_type
        assert sample.magnitude == 1.5
        assert sample.expected_current_A is not None
        assert sample.sample_index == inspection.rows[sample.row_position]["sample_index"]
        assert evaluation.rows[sample.row_position]["current_A"] == sample.modified_value
        assert sample.original_value == inspection.rows[sample.row_position]["current_A"]
        assert "not a physical defect label" in sample.reason


@pytest.mark.parametrize("device_type", ["diode", "nmos"])
def test_three_detector_comparison_uses_same_holdout_rows(tmp_path, device_type):
    training = _inspection(tmp_path / f"{device_type}-train.csv", device_type, 71)
    evaluation = _inspection(tmp_path / f"{device_type}-eval.csv", device_type, 72)

    result = compare_physics_aware_methods(
        training,
        evaluation,
        device_type,
        "low_current_deviation",
        anomaly_fraction=0.1,
        injection_seed=11,
        relative_noise_sigma=0.01,
        noise_seed=13,
        parameter_uncertainty_relative_sigma=0.005,
        parameter_uncertainty_seed=17,
        isolation_config=IsolationForestConfig(
            contamination=0.1, random_seed=11, n_estimators=30
        ),
    )

    assert result.device_type == device_type
    assert result.evaluation_data.provenance == "SYNTHETIC_EVALUATION"
    assert result.evaluation_data.relative_noise_sigma == 0.01
    assert result.evaluation_data.parameter_uncertainty_relative_sigma == 0.005
    assert len(result.evaluation_data.measurement_noise_samples) == len(
        result.evaluation_data.rows
    )
    assert len(result.evaluation_data.parameter_uncertainties) == (
        len(result.evaluation_data.rows) * (3 if device_type == "diode" else 5)
    )
    assert [item.detector for item in result.comparisons] == [
        "Isolation Forest",
        "Physics residual threshold",
        "Robust-z baseline",
    ]
    for item in result.comparisons:
        assert item.evaluation.detection.rows == result.evaluation_data.rows
        matrix = item.evaluation.confusion_matrix
        assert sum(sum(row) for row in matrix) == len(result.evaluation_data.rows)
        assert item.false_positive_count == matrix[0][1]
        assert item.false_negative_count == matrix[1][0]
    physics = result.comparisons[1]
    assert physics.evaluation.recall == 1.0
    assert physics.false_negative_count == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"relative_threshold": 0.0},
        {"absolute_residual_threshold_a": -1e-12},
        {"reference_current_floor_a": 0.0},
    ],
)
def test_residual_threshold_configuration_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        PhysicsResidualThresholdConfig(**kwargs)


@pytest.mark.parametrize(
    "relative_noise_sigma",
    [-0.01, 1.1],
)
def test_invalid_measurement_noise_levels_are_rejected(
    relative_noise_sigma, tmp_path
):
    inspection = _inspection(tmp_path / f"bad-noise-{relative_noise_sigma}.csv")

    with pytest.raises(ValueError, match="relative_noise_sigma"):
        add_measurement_like_noise(
            inspection, "diode", relative_noise_sigma, random_seed=9
        )


def test_comparison_requires_separate_training_and_evaluation_sources(tmp_path):
    inspection = _inspection(tmp_path / "same.csv")

    with pytest.raises(ValueError, match="separate sources"):
        compare_physics_aware_methods(
            inspection,
            inspection,
            "diode",
            "high_current_deviation",
        )


def test_measurement_noise_is_reproducible_traceable_and_non_destructive(tmp_path):
    inspection = _inspection(tmp_path / "noise.csv")
    original_rows = [dict(row) for row in inspection.rows]
    zero_noise = add_measurement_like_noise(
        inspection, "diode", relative_noise_sigma=0.0, random_seed=29
    )
    noisy_first = add_measurement_like_noise(
        inspection, "diode", relative_noise_sigma=0.05, random_seed=29
    )
    noisy_second = add_measurement_like_noise(
        inspection, "diode", relative_noise_sigma=0.05, random_seed=29
    )

    assert zero_noise.provenance == noisy_first.provenance == "SYNTHETIC_EVALUATION"
    assert all(label == 0 for label in noisy_first.labels)
    assert zero_noise.relative_noise_sigma == 0.0
    assert noisy_first.relative_noise_sigma == 0.05
    assert noisy_first.noise_seed == 29
    assert all(sample.noise_delta_A == 0.0 for sample in zero_noise.measurement_noise_samples)
    assert [row["current_A"] for row in noisy_first.rows] == [
        row["current_A"] for row in noisy_second.rows
    ]
    assert [sample.noise_delta_A for sample in noisy_first.measurement_noise_samples] == [
        sample.noise_delta_A for sample in noisy_second.measurement_noise_samples
    ]
    assert [dict(row) for row in inspection.rows] == original_rows


def test_noise_only_rows_remain_labelled_normal_but_trigger_residuals(tmp_path):
    inspection = _inspection(tmp_path / "noise-only.csv")
    noisy = add_measurement_like_noise(
        inspection, "diode", relative_noise_sigma=0.01, random_seed=83
    )

    detection = detect_physics_residual_anomalies(noisy)

    assert not any(noisy.labels)
    assert not noisy.modifications
    assert np.count_nonzero(detection.predictions == -1) > 0
    assert np.max(detection.consistency.absolute_residual_A) > 0.0


def test_parameter_uncertainty_is_separate_from_current_anomaly_labels(tmp_path):
    inspection = _inspection(tmp_path / "parameter-uncertainty.csv")
    clean_copy = add_measurement_like_noise(
        inspection, "diode", relative_noise_sigma=0.0, random_seed=2
    )
    small = apply_parameter_uncertainty(
        clean_copy, "diode", relative_sigma=0.001, random_seed=30
    )
    small_repeat = apply_parameter_uncertainty(
        clean_copy, "diode", relative_sigma=0.001, random_seed=30
    )
    larger = apply_parameter_uncertainty(
        clean_copy, "diode", relative_sigma=0.05, random_seed=30
    )

    small_residual = calculate_physics_consistency(small)
    larger_residual = calculate_physics_consistency(larger)

    assert all(label == 0 for label in small.labels + larger.labels)
    assert small.modifications == larger.modifications == ()
    assert len(small.parameter_uncertainties) == len(inspection.rows) * 3
    assert small.parameter_uncertainty_relative_sigma == 0.001
    assert small.parameter_uncertainty_seed == 30
    assert small.parameter_uncertainties == small_repeat.parameter_uncertainties
    assert [row["temperature_K"] for row in small.rows] == [
        row["temperature_K"] for row in small_repeat.rows
    ]
    assert np.percentile(larger_residual.relative_residual, 95) > np.percentile(
        small_residual.relative_residual, 95
    )
    assert [
        row["current_A"] for row in small.rows
    ] == [
        row["current_A"] for row in inspection.rows
    ]


@pytest.mark.parametrize("magnitude", [0.1, 0.5, 2.0])
def test_current_deviation_magnitudes_are_recorded(magnitude, tmp_path):
    inspection = _inspection(tmp_path / f"magnitude-{magnitude}.csv")

    evaluation = inject_physics_current_deviations(
        inspection,
        "diode",
        "high_current_deviation",
        anomaly_fraction=0.1,
        random_seed=5,
        magnitude=magnitude,
    )

    for sample in evaluation.modifications:
        expected_delta = sample.modified_value - sample.expected_current_A
        reference = max(abs(sample.expected_current_A), 1e-12)
        assert sample.magnitude == magnitude
        assert expected_delta == pytest.approx(magnitude * reference)
