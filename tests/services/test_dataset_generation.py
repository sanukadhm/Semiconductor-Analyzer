import csv
import math

import pytest

from semiconductor_analyzer.domain.models.diode import shockley_diode_current
from semiconductor_analyzer.domain.models.mosfet import (
    nmos_beta,
    nmos_drain_current,
    nmos_operating_region,
)
from semiconductor_analyzer.services.dataset_generation import (
    DATASET_COLUMNS,
    SYNTHETIC_LABEL,
    DiodeDatasetConfig,
    NmosDatasetConfig,
    NumericRange,
    generate_diode_dataset,
    generate_nmos_dataset,
)


def diode_config(seed: int = 17) -> DiodeDatasetConfig:
    return DiodeDatasetConfig(
        sample_count=12,
        random_seed=seed,
        saturation_current_a=NumericRange(1e-12, 1e-9, "log_uniform"),
        ideality_factor=NumericRange(1.0, 2.0),
        temperature_k=NumericRange(250.0, 350.0),
        voltage_v=NumericRange(-0.1, 0.2),
    )


def nmos_config(seed: int = 29) -> NmosDatasetConfig:
    return NmosDatasetConfig(
        sample_count=12,
        random_seed=seed,
        threshold_voltage_v=NumericRange(0.4, 0.8),
        electron_mobility_m2_per_v_s=NumericRange(0.03, 0.07),
        oxide_capacitance_f_per_m2=NumericRange(5e-4, 2e-3, "log_uniform"),
        channel_width_m=NumericRange(5e-6, 20e-6, "log_uniform"),
        channel_length_m=NumericRange(0.5e-6, 2e-6, "log_uniform"),
        gate_source_voltage_v=NumericRange(0.0, 2.0),
        drain_source_voltage_v=NumericRange(0.0, 1.5),
    )


@pytest.mark.parametrize(
    ("generator", "configuration"),
    [
        (generate_diode_dataset, diode_config()),
        (generate_nmos_dataset, nmos_config()),
    ],
)
def test_generation_is_reproducible_for_same_seed(generator, configuration) -> None:
    first = generator(configuration)
    second = generator(configuration)

    assert first.rows == second.rows
    assert first.random_seed == second.random_seed


def test_diode_rows_are_model_calculated_labelled_and_within_ranges() -> None:
    config = diode_config()
    dataset = generate_diode_dataset(config)

    assert dataset.device_type == "diode"
    assert dataset.label == SYNTHETIC_LABEL
    assert len(dataset.rows) == config.sample_count
    assert dataset.columns == DATASET_COLUMNS
    for row in dataset.rows:
        assert row["dataset_label"] == SYNTHETIC_LABEL
        assert row["device_type"] == "diode"
        assert row["physics_model"] == "shockley_ideal_diode"
        assert row["random_seed"] == config.random_seed
        assert config.saturation_current_a.minimum <= row["saturation_current_A"]
        assert row["saturation_current_A"] <= config.saturation_current_a.maximum
        assert config.ideality_factor.minimum <= row["ideality_factor"]
        assert row["ideality_factor"] <= config.ideality_factor.maximum
        assert config.temperature_k.minimum <= row["temperature_K"]
        assert row["temperature_K"] <= config.temperature_k.maximum
        assert config.voltage_v.minimum <= row["diode_voltage_V"]
        assert row["diode_voltage_V"] <= config.voltage_v.maximum
        assert math.isfinite(row["current_A"])
        expected = shockley_diode_current(
            row["diode_voltage_V"],
            row["saturation_current_A"],
            row["ideality_factor"],
            row["temperature_K"],
        )
        assert row["current_A"] == pytest.approx(expected)
        assert row["operating_region"] == "not_applicable"
        assert row["beta_A_per_V2"] == ""


def test_nmos_rows_are_model_calculated_labelled_and_within_ranges() -> None:
    config = nmos_config()
    dataset = generate_nmos_dataset(config)

    assert dataset.device_type == "nmos"
    assert dataset.label == SYNTHETIC_LABEL
    assert len(dataset.rows) == config.sample_count
    assert all(row["dataset_label"] == SYNTHETIC_LABEL for row in dataset.rows)
    for row in dataset.rows:
        assert row["device_type"] == "nmos"
        assert row["physics_model"] == "ideal_long_channel_nmos_square_law"
        assert row["random_seed"] == config.random_seed
        assert config.threshold_voltage_v.minimum <= row["threshold_voltage_V"]
        assert row["threshold_voltage_V"] <= config.threshold_voltage_v.maximum
        assert (
            config.electron_mobility_m2_per_v_s.minimum
            <= row["electron_mobility_m2_per_V_s"]
            <= config.electron_mobility_m2_per_v_s.maximum
        )
        assert (
            config.oxide_capacitance_f_per_m2.minimum
            <= row["oxide_capacitance_F_per_m2"]
            <= config.oxide_capacitance_f_per_m2.maximum
        )
        assert config.channel_width_m.minimum <= row["channel_width_m"]
        assert row["channel_width_m"] <= config.channel_width_m.maximum
        assert config.channel_length_m.minimum <= row["channel_length_m"]
        assert row["channel_length_m"] <= config.channel_length_m.maximum
        assert (
            config.gate_source_voltage_v.minimum
            <= row["gate_source_voltage_V"]
            <= config.gate_source_voltage_v.maximum
        )
        assert config.drain_source_voltage_v.minimum <= row["drain_source_voltage_V"]
        assert row["drain_source_voltage_V"] <= config.drain_source_voltage_v.maximum
        expected_beta = nmos_beta(
            row["electron_mobility_m2_per_V_s"],
            row["oxide_capacitance_F_per_m2"],
            row["channel_width_m"],
            row["channel_length_m"],
        )
        expected_current = nmos_drain_current(
            row["gate_source_voltage_V"],
            row["drain_source_voltage_V"],
            row["threshold_voltage_V"],
            row["electron_mobility_m2_per_V_s"],
            row["oxide_capacitance_F_per_m2"],
            row["channel_width_m"],
            row["channel_length_m"],
        )
        expected_region = nmos_operating_region(
            row["gate_source_voltage_V"],
            row["drain_source_voltage_V"],
            row["threshold_voltage_V"],
        )
        assert row["beta_A_per_V2"] == pytest.approx(expected_beta)
        assert row["current_A"] == pytest.approx(expected_current)
        assert row["current_A"] >= 0.0
        assert math.isfinite(row["current_A"])
        assert row["operating_region"] == expected_region
        assert row["temperature_K"] == ""
        assert row["saturation_current_A"] == ""


@pytest.mark.parametrize(
    ("generator", "configuration"),
    [
        (generate_diode_dataset, diode_config()),
        (generate_nmos_dataset, nmos_config()),
    ],
)
def test_csv_export_has_unit_columns_and_synthetic_labels(
    generator, configuration, tmp_path
) -> None:
    dataset = generator(configuration)
    csv_path = tmp_path / f"{dataset.device_type}_synthetic.csv"

    dataset.export_csv(csv_path)

    with csv_path.open(newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        rows = list(reader)
    assert tuple(reader.fieldnames) == DATASET_COLUMNS
    assert len(rows) == configuration.sample_count
    assert all(row["dataset_label"] == "SYNTHETIC" for row in rows)
    assert "current_A" in reader.fieldnames
    assert "diode_voltage_V" in reader.fieldnames
    assert "gate_source_voltage_V" in reader.fieldnames
    assert "drain_source_voltage_V" in reader.fieldnames


def test_different_seed_changes_generated_samples() -> None:
    assert diode_config(17) != diode_config(18)
    assert generate_diode_dataset(diode_config(17)).rows != generate_diode_dataset(
        diode_config(18)
    ).rows


def test_invalid_ranges_sample_counts_and_seeds_are_rejected() -> None:
    with pytest.raises(ValueError, match="minimum"):
        NumericRange(2.0, 1.0)
    with pytest.raises(ValueError, match="strictly positive"):
        NumericRange(0.0, 1.0, "log_uniform")
    with pytest.raises(ValueError, match="sample_count"):
        DiodeDatasetConfig(
            sample_count=0,
            random_seed=1,
            saturation_current_a=NumericRange(1e-12, 1e-10),
            ideality_factor=NumericRange(1.0, 2.0),
            temperature_k=NumericRange(250.0, 350.0),
            voltage_v=NumericRange(-0.1, 0.2),
        )
    with pytest.raises(ValueError, match="random_seed"):
        diode_config(-1)


def test_negative_nmos_drain_voltage_range_is_rejected() -> None:
    with pytest.raises(ValueError, match="nonnegative"):
        NmosDatasetConfig(
            sample_count=2,
            random_seed=1,
            threshold_voltage_v=NumericRange(0.5, 0.5),
            electron_mobility_m2_per_v_s=NumericRange(0.05, 0.05),
            oxide_capacitance_f_per_m2=NumericRange(1e-3, 1e-3),
            channel_width_m=NumericRange(1e-5, 1e-5),
            channel_length_m=NumericRange(1e-6, 1e-6),
            gate_source_voltage_v=NumericRange(0.0, 2.0),
            drain_source_voltage_v=NumericRange(-0.1, 1.0),
        )


def test_model_overflow_fails_generation_without_invalid_rows() -> None:
    config = DiodeDatasetConfig(
        sample_count=1,
        random_seed=3,
        saturation_current_a=NumericRange(1e-12, 1e-12),
        ideality_factor=NumericRange(1.0, 1.0),
        temperature_k=NumericRange(300.0, 300.0),
        voltage_v=NumericRange(100.0, 100.0),
    )

    with pytest.raises(OverflowError, match="float64 range"):
        generate_diode_dataset(config)
