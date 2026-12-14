import csv
import statistics

import numpy as np
import pytest

from semiconductor_analyzer.services.dataset_generation import (
    DATASET_COLUMNS,
    SYNTHETIC_LABEL,
    DiodeDatasetConfig,
    NmosDatasetConfig,
    NumericRange,
    generate_diode_dataset,
    generate_nmos_dataset,
)
from semiconductor_analyzer.services.dataset_inspection import (
    DatasetValidationError,
    import_dataset_csv,
)


def _diode_config(
    sample_count: int = 6, voltage_v: NumericRange | None = None
) -> DiodeDatasetConfig:
    return DiodeDatasetConfig(
        sample_count=sample_count,
        random_seed=41,
        saturation_current_a=NumericRange(1e-12, 1e-12),
        ideality_factor=NumericRange(1.0, 1.0),
        temperature_k=NumericRange(300.0, 300.0),
        voltage_v=voltage_v or NumericRange(-0.1, 0.2),
    )


def _nmos_config(
    gate_voltage: float, drain_voltage: float, seed: int
) -> NmosDatasetConfig:
    return NmosDatasetConfig(
        sample_count=1,
        random_seed=seed,
        threshold_voltage_v=NumericRange(0.5, 0.5),
        electron_mobility_m2_per_v_s=NumericRange(0.05, 0.05),
        oxide_capacitance_f_per_m2=NumericRange(1e-3, 1e-3),
        channel_width_m=NumericRange(1e-5, 1e-5),
        channel_length_m=NumericRange(1e-6, 1e-6),
        gate_source_voltage_v=NumericRange(gate_voltage, gate_voltage),
        drain_source_voltage_v=NumericRange(drain_voltage, drain_voltage),
    )


def _write_csv(path, rows, columns=DATASET_COLUMNS) -> None:
    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(
            {column: row.get(column, "") for column in columns} for row in rows
        )


def test_valid_import_preserves_provenance_and_does_not_modify_source(
    tmp_path,
) -> None:
    dataset = generate_diode_dataset(_diode_config())
    csv_path = tmp_path / "diode.csv"
    dataset.export_csv(csv_path)
    original_contents = csv_path.read_bytes()

    inspection = import_dataset_csv(csv_path)

    assert csv_path.read_bytes() == original_contents
    assert inspection.source_path == csv_path.resolve()
    assert inspection.provenance == SYNTHETIC_LABEL
    assert inspection.device_types == ("diode",)
    assert inspection.columns == DATASET_COLUMNS
    assert len(inspection.rows) == 6
    assert isinstance(inspection.rows[0]["current_A"], float)
    assert inspection.rows[0]["dataset_label"] == SYNTHETIC_LABEL


def test_import_rejects_missing_required_schema_columns(tmp_path) -> None:
    row = generate_diode_dataset(_diode_config(sample_count=1)).rows[0]
    columns = tuple(column for column in DATASET_COLUMNS if column != "current_A")
    csv_path = tmp_path / "missing-column.csv"
    _write_csv(csv_path, [row], columns)

    with pytest.raises(DatasetValidationError, match="current_A"):
        import_dataset_csv(csv_path)


def test_import_rejects_missing_required_values(tmp_path) -> None:
    row = dict(generate_diode_dataset(_diode_config(sample_count=1)).rows[0])
    row["temperature_K"] = ""
    csv_path = tmp_path / "missing-value.csv"
    _write_csv(csv_path, [row])

    with pytest.raises(DatasetValidationError, match="temperature_K"):
        import_dataset_csv(csv_path)


def test_import_rejects_invalid_numeric_values_and_units(tmp_path) -> None:
    row = dict(generate_diode_dataset(_diode_config(sample_count=1)).rows[0])
    row["current_A"] = "not-a-number"
    csv_path = tmp_path / "invalid-number.csv"
    _write_csv(csv_path, [row])

    with pytest.raises(DatasetValidationError, match="current_A must be numeric"):
        import_dataset_csv(csv_path)

    columns = tuple(
        "current_mA" if column == "current_A" else column
        for column in DATASET_COLUMNS
    )
    _write_csv(csv_path, [row], columns)
    with pytest.raises(DatasetValidationError, match="current_A"):
        import_dataset_csv(csv_path)


def test_import_rejects_non_synthetic_labels_and_inconsistent_model_metadata(
    tmp_path,
) -> None:
    row = dict(generate_diode_dataset(_diode_config(sample_count=1)).rows[0])
    row["dataset_label"] = "UNKNOWN"
    csv_path = tmp_path / "bad-label.csv"
    _write_csv(csv_path, [row])

    with pytest.raises(DatasetValidationError, match="must be SYNTHETIC"):
        import_dataset_csv(csv_path)

    row["dataset_label"] = "EXPERIMENTAL"
    _write_csv(csv_path, [row])
    with pytest.raises(
        DatasetValidationError, match="EXPERIMENTAL input is not supported"
    ):
        import_dataset_csv(csv_path)

    row["dataset_label"] = SYNTHETIC_LABEL
    row["physics_model"] = "ideal_long_channel_nmos_square_law"
    _write_csv(csv_path, [row])
    with pytest.raises(DatasetValidationError, match="inconsistent with device_type"):
        import_dataset_csv(csv_path)


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_import_rejects_non_finite_numeric_values(tmp_path, value) -> None:
    row = dict(generate_diode_dataset(_diode_config(sample_count=1)).rows[0])
    row["diode_voltage_V"] = value
    csv_path = tmp_path / "non-finite.csv"
    _write_csv(csv_path, [row])

    with pytest.raises(DatasetValidationError, match="must be finite"):
        import_dataset_csv(csv_path)


def test_duplicate_rows_are_reported_and_retained(tmp_path) -> None:
    config = _diode_config(
        sample_count=3, voltage_v=NumericRange(0.1, 0.1)
    )
    dataset = generate_diode_dataset(config)
    csv_path = tmp_path / "duplicates.csv"
    dataset.export_csv(csv_path)

    inspection = import_dataset_csv(csv_path)

    assert inspection.duplicate_row_groups == ((2, 3, 4),)
    assert inspection.warnings
    assert len(inspection.rows) == 3
    assert inspection.current_distributions["diode"].count == 3


def test_statistics_and_distribution_summaries(tmp_path) -> None:
    csv_path = tmp_path / "statistics.csv"
    generate_diode_dataset(_diode_config()).export_csv(csv_path)
    inspection = import_dataset_csv(csv_path)
    values = [row["diode_voltage_V"] for row in inspection.rows]
    summary = inspection.statistics_by_device["diode"]["diode_voltage_V"]
    currents = [row["current_A"] for row in inspection.rows]

    assert summary.count == len(values)
    assert summary.mean == pytest.approx(statistics.mean(values))
    assert summary.standard_deviation == pytest.approx(
        statistics.pstdev(values)
    )
    assert summary.minimum == min(values)
    assert summary.maximum == max(values)
    assert summary.median == pytest.approx(statistics.median(values))
    assert inspection.statistics_by_device["diode"]["sample_index"].count == 6
    assert inspection.statistics_by_device["diode"]["random_seed"].mean == 41.0
    assert "diode_voltage_V" in inspection.parameter_distributions["diode"]
    assert "sample_index" not in inspection.parameter_distributions["diode"]
    assert "current_A" not in inspection.parameter_distributions["diode"]
    assert inspection.current_distributions["diode"].mean == pytest.approx(
        statistics.mean(currents)
    )

def test_filtering_by_device_and_nmos_operating_region(tmp_path) -> None:
    diode = generate_diode_dataset(_diode_config(sample_count=1))
    nmos_rows = []
    for seed, gate_voltage, drain_voltage in (
        (11, 0.4, 0.2),
        (12, 1.5, 0.3),
        (13, 1.5, 1.5),
    ):
        nmos_rows.extend(
            generate_nmos_dataset(
                _nmos_config(gate_voltage, drain_voltage, seed)
            ).rows
        )
    csv_path = tmp_path / "mixed-devices.csv"
    _write_csv(csv_path, [*diode.rows, *nmos_rows])

    inspection = import_dataset_csv(csv_path)

    assert inspection.device_types == ("diode", "nmos")
    linear_rows = inspection.filter_rows("nmos", "linear")
    assert len(linear_rows) == 1
    assert linear_rows[0]["operating_region"] == "linear"
    assert inspection.filter_rows("diode", "linear") == ()
    arrays = inspection.numeric_arrays("nmos", "saturation")
    assert arrays["gate_source_voltage_V"].shape == (1,)
    assert arrays["current_A"].shape == (1,)
    with pytest.raises(ValueError, match="No dataset rows"):
        inspection.numeric_arrays("diode", "linear")


def test_correlations_are_computed_for_varying_physical_features(tmp_path) -> None:
    config = NmosDatasetConfig(
        sample_count=20,
        random_seed=7,
        threshold_voltage_v=NumericRange(0.5, 0.5),
        electron_mobility_m2_per_v_s=NumericRange(0.05, 0.05),
        oxide_capacitance_f_per_m2=NumericRange(1e-3, 1e-3),
        channel_width_m=NumericRange(1e-5, 1e-5),
        channel_length_m=NumericRange(1e-6, 1e-6),
        gate_source_voltage_v=NumericRange(1.5, 1.5),
        drain_source_voltage_v=NumericRange(0.0, 0.9),
    )
    csv_path = tmp_path / "correlations.csv"
    generate_nmos_dataset(config).export_csv(csv_path)

    inspection = import_dataset_csv(csv_path)

    arrays = inspection.numeric_arrays("nmos")
    correlation = inspection.correlations_by_device["nmos"]
    expected = np.corrcoef(
        arrays["drain_source_voltage_V"], arrays["current_A"]
    )[0, 1]
    assert correlation["drain_source_voltage_V"]["current_A"] == pytest.approx(
        expected
    )
    assert correlation["current_A"]["drain_source_voltage_V"] == pytest.approx(
        expected
    )
