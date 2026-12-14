import csv

import numpy as np
import pytest

from semiconductor_analyzer.domain.models.diode import shockley_diode_current
from semiconductor_analyzer.domain.models.mosfet import nmos_drain_current
from semiconductor_analyzer.services.experimental_data import (
    ColumnKind,
    ComparisonStatus,
    ExperimentalDataError,
    ExperimentalDatasetMetadata,
    ProvenanceStatus,
    assess_model_comparison,
    compare_with_model,
    import_experimental_csv,
    prepare_iv_plot_data,
)


def _metadata(**overrides) -> ExperimentalDatasetMetadata:
    values = {
        "dataset_name": "Measured device sweep",
        "provenance_status": ProvenanceStatus.EXPERIMENTAL,
        "source": "Laboratory record",
    }
    values.update(overrides)
    return ExperimentalDatasetMetadata(**values)


def _write_csv(path, columns, rows) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)


def test_import_inspects_arbitrary_columns_and_preserves_source(tmp_path) -> None:
    path = tmp_path / "measurements.csv"
    _write_csv(
        path,
        ["Bias (mV)", "Current (uA)", "Device", "Quality", "Unused"],
        [
            ["0", "0.5", "D-1", "good", ""],
            ["100", "not-a-number", "D-1", "good", ""],
            ["NA", "inf", "D-2", "good", ""],
        ],
    )
    original_bytes = path.read_bytes()
    metadata = _metadata(
        source_url="https://example.org/measurement",
        device_type="diode",
        semiconductor_material="Si",
        device_id_column="Device",
        measurement_variables={
            "Bias (mV)": "Applied diode bias",
            "Current (uA)": "Measured current",
        },
        units={"Bias (mV)": "mV", "Current (uA)": "uA"},
        additional_metadata={"instrument": "SMU", "unknown_note": None},
    )

    dataset = import_experimental_csv(path, metadata)

    assert path.read_bytes() == original_bytes
    assert dataset.source_path == path.resolve()
    assert dataset.metadata is metadata
    assert dataset.record_count == 3
    assert dataset.columns == (
        "Bias (mV)",
        "Current (uA)",
        "Device",
        "Quality",
        "Unused",
    )
    assert dataset.rows[1]["Current (uA)"] == "not-a-number"
    assert dataset.column_inspections["Bias (mV)"].kind is ColumnKind.NUMERIC
    assert dataset.column_inspections["Bias (mV)"].missing_count == 1
    voltage_stats = dataset.column_inspections["Bias (mV)"].statistics
    assert voltage_stats is not None
    assert voltage_stats.count == 2
    assert voltage_stats.mean == 50.0
    assert voltage_stats.standard_deviation == 50.0
    assert voltage_stats.minimum == 0.0
    assert voltage_stats.maximum == 100.0
    assert voltage_stats.median == 50.0
    current = dataset.column_inspections["Current (uA)"]
    assert current.kind is ColumnKind.MIXED
    assert current.numeric_count == 1
    assert current.invalid_count == 2
    assert dataset.column_inspections["Device"].kind is ColumnKind.TEXT
    assert dataset.column_inspections["Unused"].kind is ColumnKind.EMPTY
    assert dataset.summary.missing_cell_count == 4
    assert dataset.summary.invalid_value_count == 2
    assert dataset.metadata.additional_metadata["unknown_note"] is None
    with pytest.raises(TypeError):
        dataset.rows[0]["Device"] = "changed"


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        ("", "empty"),
        ("a,a\n1,2\n", "duplicate"),
        ("a, a \n1,2\n", "duplicate"),
        ("a,b\n1,2,3\n", "more fields"),
        ("a,b\n", "no measurement rows"),
        ('a,b\n"unfinished,1\n', "Could not read CSV"),
        (" ,b\n1,2\n", "non-empty column names"),
    ],
)
def test_import_rejects_malformed_csv(tmp_path, contents, message) -> None:
    path = tmp_path / "bad.csv"
    path.write_text(contents, encoding="utf-8")

    with pytest.raises(ExperimentalDataError, match=message):
        import_experimental_csv(path, _metadata())


def test_import_pads_short_rows_and_reports_them(tmp_path) -> None:
    path = tmp_path / "short.csv"
    path.write_text("x,y\n1\n", encoding="utf-8")

    dataset = import_experimental_csv(path, _metadata())

    assert dataset.rows[0] == {"x": "1", "y": ""}
    assert "padded 1 trailing cells" in dataset.warnings[0]
    assert dataset.column_inspections["y"].missing_count == 1


def test_import_retains_completely_blank_csv_records_as_missing(tmp_path) -> None:
    path = tmp_path / "blank-record.csv"
    path.write_text("x,y\n\n1,2\n", encoding="utf-8")

    dataset = import_experimental_csv(path, _metadata())

    assert dataset.record_count == 2
    assert dataset.rows[0] == {"x": "", "y": ""}
    assert dataset.summary.missing_cell_count == 2


def test_import_supports_explicit_semicolon_delimiter_and_decimal_comma(
    tmp_path,
) -> None:
    path = tmp_path / "comma-decimal.csv"
    path.write_text(
        "Bias;Current;Sweep\n0,1;1,5e-6;forward\n0,2;NaN;reverse\n0,3;3e-6;forward\n",
        encoding="utf-8",
    )
    metadata = _metadata(
        column_roles={"diode_voltage_V": "Bias", "current_A": "Current"},
        units={"Bias": "V", "Current": "A"},
    )

    dataset = import_experimental_csv(
        path,
        metadata,
        delimiter=";",
        decimal_separator=",",
    )
    plot_data = prepare_iv_plot_data(dataset, "Bias", "Current")

    assert dataset.delimiter == ";"
    assert dataset.decimal_separator == ","
    assert dataset.numeric_array("Bias").tolist() == [0.1, 0.2, 0.3]
    current_inspection = dataset.column_inspections["Current"]
    assert current_inspection.missing_count == 0
    assert current_inspection.invalid_count == 1
    assert plot_data.record_indices == (1, 3)
    assert plot_data.excluded_record_indices == (2,)
    assert plot_data.omitted_record_count == 1
    assert plot_data.x_values == (0.1, 0.3)


@pytest.mark.parametrize(
    ("delimiter", "contents"),
    [
        ("\t", "Bias\tCurrent\n0.1\t1e-6\n"),
        ("|", "Bias|Current\n0.1|1e-6\n"),
    ],
)
def test_import_supports_explicit_alternate_delimiters(
    tmp_path, delimiter, contents
) -> None:
    path = tmp_path / "alternate.csv"
    path.write_text(contents, encoding="utf-8")

    dataset = import_experimental_csv(path, _metadata(), delimiter=delimiter)

    assert dataset.delimiter == delimiter
    assert dataset.columns == ("Bias", "Current")
    assert dataset.record_count == 1


def test_import_supports_bom_utf8_and_explicit_legacy_encoding(tmp_path) -> None:
    utf8_path = tmp_path / "utf8-bom.csv"
    utf8_path.write_bytes("\ufeffDevice,Note\nD-1,μ-device\n".encode("utf-8"))
    cp1252_path = tmp_path / "cp1252.csv"
    cp1252_path.write_bytes("Device,Note\nD-2,Café\n".encode("cp1252"))

    utf8_data = import_experimental_csv(utf8_path, _metadata())
    cp1252_data = import_experimental_csv(
        cp1252_path, _metadata(), encoding="cp1252"
    )

    assert utf8_data.encoding == "utf-8-sig"
    assert utf8_data.rows[0]["Note"] == "μ-device"
    assert cp1252_data.encoding == "cp1252"
    assert cp1252_data.rows[0]["Note"] == "Café"


def test_import_reports_unknown_encoding_and_invalid_format_options(tmp_path) -> None:
    path = tmp_path / "input.csv"
    path.write_text("x\n1\n", encoding="utf-8")

    with pytest.raises(ExperimentalDataError, match="unknown encoding"):
        import_experimental_csv(path, _metadata(), encoding="not-a-codec")
    with pytest.raises(ValueError, match="delimiter"):
        import_experimental_csv(path, _metadata(), delimiter="||")
    with pytest.raises(ValueError, match="decimal_separator"):
        import_experimental_csv(path, _metadata(), decimal_separator=" ")


def test_mapped_numeric_column_reports_all_text_values_as_invalid(tmp_path) -> None:
    path = tmp_path / "invalid-current.csv"
    _write_csv(path, ["I measured"], [["unknown"], ["unreadable"]])
    metadata = _metadata(column_roles={"current_A": "I measured"})

    dataset = import_experimental_csv(path, metadata)

    inspection = dataset.column_inspections["I measured"]
    assert inspection.kind is ColumnKind.MIXED
    assert inspection.invalid_count == 2
    assert inspection.numeric_count == 0
    assert np.isnan(dataset.numeric_array("I measured")).all()


def test_exact_duplicate_records_are_reported_but_retained(tmp_path) -> None:
    path = tmp_path / "duplicate-measurements.csv"
    _write_csv(
        path,
        ["Bias", "Current"],
        [["0.1", "1e-6"], ["0.1", "1.0e-6"], ["0.1", "1e-6"]],
    )

    dataset = import_experimental_csv(path, _metadata())

    assert dataset.duplicate_record_groups == ((1, 3),)
    assert dataset.record_count == 3
    assert dataset.rows[0]["Current"] == "1e-6"
    assert dataset.rows[1]["Current"] == "1.0e-6"
    assert "all records are retained" in dataset.warnings[0]


def test_large_csv_import_preserves_count_and_last_record(tmp_path) -> None:
    path = tmp_path / "large.csv"
    record_count = 25_000
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Index", "Current"])
        writer.writerows(
            (str(index), f"{index * 1e-9:.12g}")
            for index in range(record_count)
        )

    dataset = import_experimental_csv(path, _metadata())

    assert dataset.record_count == record_count
    assert dataset.rows[-1]["Index"] == str(record_count - 1)
    assert dataset.column_inspections["Index"].statistics.count == record_count


def test_optional_uncertainties_and_measurement_conditions_are_preserved(
    tmp_path,
) -> None:
    path = tmp_path / "uncertainty.csv"
    _write_csv(
        path,
        ["Bias", "Current", "Bias sigma", "Current sigma", "Device", "Direction"],
        [["0.1", "1e-6", "0.001", "2e-8", "D-7", "forward"]],
    )
    metadata = _metadata(
        device_type="diode",
        semiconductor_material="Si",
        device_id_column="Device",
        measurement_variables={
            "Bias sigma": "Standard uncertainty of applied voltage",
            "Current sigma": "Standard uncertainty of measured current",
        },
        units={
            "Bias sigma": "V",
            "Current sigma": "A",
            "Bias": "V",
            "Current": "A",
        },
        measurement_conditions={
            "temperature_K": 298.15,
            "measurement_configuration": "four-wire",
        },
    )

    dataset = import_experimental_csv(path, metadata)

    assert dataset.metadata.semiconductor_material == "Si"
    assert dataset.metadata.measurement_conditions["temperature_K"] == 298.15
    assert dataset.metadata.measurement_conditions["measurement_configuration"] == (
        "four-wire"
    )
    assert dataset.metadata.device_id_column == "Device"
    assert dataset.rows[0]["Device"] == "D-7"
    assert dataset.rows[0]["Direction"] == "forward"
    assert dataset.numeric_array("Bias sigma").tolist() == [0.001]
    assert dataset.numeric_array("Current sigma").tolist() == [2e-8]


def test_numeric_arrays_are_read_only_and_retain_missing_positions(tmp_path) -> None:
    path = tmp_path / "numeric.csv"
    path.write_text("voltage\n0.1\nNA\n0.3\n", encoding="utf-8")
    dataset = import_experimental_csv(path, _metadata())

    values = dataset.numeric_array("voltage")

    assert np.isnan(values[1])
    assert not values.flags.writeable
    with pytest.raises(ValueError):
        values[0] = 9.0


def test_iv_plot_preparation_uses_explicit_columns_and_raw_units(tmp_path) -> None:
    path = tmp_path / "sweep.csv"
    _write_csv(path, ["Bias", "Sense"], [["0", "1"], ["2", ""], ["4", "5"]])
    metadata = _metadata(units={"Bias": "mV", "Sense": "uA"})
    dataset = import_experimental_csv(path, metadata)

    plot_data = prepare_iv_plot_data(dataset, "Bias", "Sense")

    assert plot_data.x_unit == "mV"
    assert plot_data.y_unit == "uA"
    assert plot_data.x_values == (0.0, 4.0)
    assert plot_data.y_values == (1.0, 5.0)
    assert plot_data.omitted_record_count == 1
    assert plot_data.record_indices == (1, 3)
    assert plot_data.excluded_record_indices == (2,)
    assert dataset.numeric_array("Bias")[2] == 4.0


def test_iv_plot_preserves_order_and_reports_missing_and_invalid_records(
    tmp_path,
) -> None:
    path = tmp_path / "ordered-sweep.csv"
    _write_csv(
        path,
        ["Bias", "Sense"],
        [["0.3", "3"], ["0.1", "NA"], ["0.2", "inf"], ["0.4", "4"]],
    )
    metadata = _metadata(
        column_roles={"diode_voltage_V": "Bias", "current_A": "Sense"},
        units={"Bias": "V", "Sense": "A"},
    )
    dataset = import_experimental_csv(path, metadata)

    plot_data = prepare_iv_plot_data(dataset, "Bias", "Sense")

    assert plot_data.x_values == (0.3, 0.4)
    assert plot_data.y_values == (3.0, 4.0)
    assert plot_data.record_indices == (1, 4)
    assert plot_data.excluded_record_indices == (2, 3)
    assert plot_data.omitted_record_count == 2
    assert dataset.column_inspections["Sense"].missing_count == 1
    assert dataset.column_inspections["Sense"].invalid_count == 1


def test_iv_plot_reports_all_excluded_records_without_losing_identity(tmp_path) -> None:
    path = tmp_path / "empty-pairs.csv"
    _write_csv(path, ["V", "I"], [["bad", "inf"], ["NA", "NA"]])
    metadata = _metadata(
        column_roles={"diode_voltage_V": "V", "current_A": "I"},
        units={"V": "V", "I": "A"},
    )
    dataset = import_experimental_csv(path, metadata)

    plot_data = prepare_iv_plot_data(dataset, "V", "I")

    assert plot_data.x_values == ()
    assert plot_data.y_values == ()
    assert plot_data.record_indices == ()
    assert plot_data.excluded_record_indices == (1, 2)
    assert plot_data.omitted_record_count == 2


def test_iv_plot_requires_numeric_columns(tmp_path) -> None:
    path = tmp_path / "mixed.csv"
    _write_csv(
        path,
        ["voltage", "current"],
        [["0.1", "bad"], ["0.2", "unreadable"]],
    )
    dataset = import_experimental_csv(path, _metadata())

    with pytest.raises(ValueError, match="no numeric values"):
        prepare_iv_plot_data(dataset, "voltage", "current")


def test_metadata_allows_unknown_fields_but_rejects_synthetic_status() -> None:
    metadata = _metadata(additional_metadata={"instrument_serial": "unknown"})
    assert metadata.additional_metadata["instrument_serial"] == "unknown"
    with pytest.raises(TypeError):
        metadata.additional_metadata["new"] = "value"

    with pytest.raises(ValueError, match="cannot be used"):
        _metadata(provenance_status="SYNTHETIC")
    with pytest.raises(ValueError, match="HTTP"):
        _metadata(source_url="not-a-url")
    with pytest.raises(ValueError, match="dataset_name"):
        _metadata(dataset_name=" ")


def test_synthetic_label_cannot_enter_experimental_import(tmp_path) -> None:
    path = tmp_path / "synthetic.csv"
    _write_csv(path, [" dataset_label ", "current_A"], [["SYNTHETIC", "1e-6"]])

    with pytest.raises(ExperimentalDataError, match="SYNTHETIC-labelled"):
        import_experimental_csv(path, _metadata())


def test_diode_comparison_requires_explicit_complete_si_inputs(tmp_path) -> None:
    path = tmp_path / "diode.csv"
    voltage = [0.0, 0.05, 0.1]
    expected_current = [
        shockley_diode_current(value, 1e-12, 1.1, 300.0) for value in voltage
    ]
    _write_csv(
        path,
        ["V_junction", "I_measure", "T_stage"],
        [
            [f"{v:.17g}", f"{i:.17g}", "300"]
            for v, i in zip(voltage, expected_current, strict=True)
        ],
    )
    metadata = _metadata(
        device_type="diode",
        semiconductor_material="Si",
        column_roles={
            "diode_voltage_V": "V_junction",
            "current_A": "I_measure",
            "temperature_K": "T_stage",
        },
        units={
            "V_junction": "V",
            "I_measure": "A",
            "T_stage": "K",
            "saturation_current_A": "A",
            "ideality_factor": "1",
        },
        model_parameters={
            "saturation_current_A": 1e-12,
            "ideality_factor": 1.1,
        },
    )

    dataset = import_experimental_csv(path, metadata)
    assessment = assess_model_comparison(dataset, "diode")
    comparison = compare_with_model(dataset, "diode")

    assert assessment.status is ComparisonStatus.COMPARABLE
    assert comparison.predicted_current_a == pytest.approx(expected_current)
    assert comparison.residual_current_a == pytest.approx((0.0, 0.0, 0.0))


def test_model_comparison_refuses_missing_parameters_or_non_si_units(tmp_path) -> None:
    path = tmp_path / "incomplete-diode.csv"
    _write_csv(path, ["V", "I"], [["0.1", "1e-6"]])
    metadata = _metadata(
        device_type="diode",
        column_roles={"diode_voltage_V": "V", "current_A": "I"},
        units={"V": "mV", "I": "uA"},
    )
    dataset = import_experimental_csv(path, metadata)

    assessment = assess_model_comparison(dataset, "diode")

    assert assessment.status is ComparisonStatus.EXPLORATORY
    assert any("unit 'V'" in reason for reason in assessment.reasons)
    with pytest.raises(ExperimentalDataError, match="not permitted"):
        compare_with_model(dataset, "diode")


def test_model_comparison_marks_nonphysical_parameters_exploratory(tmp_path) -> None:
    path = tmp_path / "nonphysical-diode.csv"
    _write_csv(path, ["V", "I", "T"], [["0.1", "1e-6", "300"]])
    metadata = _metadata(
        device_type="diode",
        column_roles={
            "diode_voltage_V": "V",
            "current_A": "I",
            "temperature_K": "T",
        },
        units={
            "V": "V",
            "I": "A",
            "T": "K",
            "saturation_current_A": "A",
            "ideality_factor": "1",
        },
        model_parameters={"saturation_current_A": -1e-12, "ideality_factor": 1.0},
    )
    dataset = import_experimental_csv(path, metadata)

    assessment = assess_model_comparison(dataset, "diode")

    assert assessment.status is ComparisonStatus.EXPLORATORY
    assert any("saturation_current_A must be positive" in r for r in assessment.reasons)


def test_nmos_comparison_uses_existing_domain_model_only_with_full_metadata(
    tmp_path,
) -> None:
    path = tmp_path / "nmos.csv"
    vgs = [0.4, 0.8]
    vds = [0.1, 0.4]
    params = (0.5, 0.05, 1e-3, 1e-5, 1e-6)
    measured = [
        nmos_drain_current(g, d, *params) for g, d in zip(vgs, vds, strict=True)
    ]
    _write_csv(
        path,
        ["Gate", "Drain", "ID"],
        [
            [f"{g:.17g}", f"{d:.17g}", f"{i:.17g}"]
            for g, d, i in zip(vgs, vds, measured, strict=True)
        ],
    )
    metadata = _metadata(
        device_type="nmos",
        semiconductor_material="Si",
        column_roles={
            "gate_source_voltage_V": "Gate",
            "drain_source_voltage_V": "Drain",
            "current_A": "ID",
        },
        units={
            "Gate": "V",
            "Drain": "V",
            "ID": "A",
            "temperature_K": "K",
            "threshold_voltage_V": "V",
            "electron_mobility_m2_per_V_s": "m^2/(V s)",
            "oxide_capacitance_F_per_m2": "F/m^2",
            "channel_width_m": "m",
            "channel_length_m": "m",
        },
        measurement_conditions={"temperature_K": 300.0},
        model_parameters={
            "threshold_voltage_V": params[0],
            "electron_mobility_m2_per_V_s": params[1],
            "oxide_capacitance_F_per_m2": params[2],
            "channel_width_m": params[3],
            "channel_length_m": params[4],
        },
    )
    dataset = import_experimental_csv(path, metadata)

    assessment = assess_model_comparison(dataset, "nmos")
    comparison = compare_with_model(dataset, "nmos")

    assert assessment.status is ComparisonStatus.COMPARABLE
    assert comparison.predicted_current_a == pytest.approx(measured)


def test_nmos_comparison_requires_temperature_as_a_recorded_condition(
    tmp_path,
) -> None:
    path = tmp_path / "nmos-no-temperature.csv"
    _write_csv(path, ["VGS", "VDS", "ID"], [["0.8", "0.1", "1e-6"]])
    metadata = _metadata(
        device_type="nmos",
        column_roles={
            "gate_source_voltage_V": "VGS",
            "drain_source_voltage_V": "VDS",
            "current_A": "ID",
        },
        units={
            "VGS": "V",
            "VDS": "V",
            "ID": "A",
            "temperature_K": "K",
            "threshold_voltage_V": "V",
            "electron_mobility_m2_per_V_s": "m^2/(V s)",
            "oxide_capacitance_F_per_m2": "F/m^2",
            "channel_width_m": "m",
            "channel_length_m": "m",
        },
        model_parameters={
            "threshold_voltage_V": 0.5,
            "electron_mobility_m2_per_V_s": 0.05,
            "oxide_capacitance_F_per_m2": 1e-3,
            "channel_width_m": 1e-5,
            "channel_length_m": 1e-6,
        },
    )
    dataset = import_experimental_csv(path, metadata)

    assessment = assess_model_comparison(dataset, "nmos")

    assert assessment.status is ComparisonStatus.EXPLORATORY
    assert any("temperature_K is missing" in reason for reason in assessment.reasons)
    with pytest.raises(ExperimentalDataError, match="not permitted"):
        compare_with_model(dataset, "nmos")


def test_unverified_source_is_only_exploratory(tmp_path) -> None:
    path = tmp_path / "diode.csv"
    _write_csv(path, ["V", "I", "T"], [["0.1", "1e-6", "300"]])
    metadata = _metadata(
        provenance_status=ProvenanceStatus.UNVERIFIED,
        device_type="diode",
        source=None,
        column_roles={
            "diode_voltage_V": "V",
            "current_A": "I",
            "temperature_K": "T",
        },
        units={
            "V": "V",
            "I": "A",
            "T": "K",
            "saturation_current_A": "A",
            "ideality_factor": "1",
        },
        model_parameters={"saturation_current_A": 1e-12, "ideality_factor": 1.0},
    )
    dataset = import_experimental_csv(path, metadata)

    result = assess_model_comparison(dataset, "diode")

    assert result.status is ComparisonStatus.EXPLORATORY
    assert "Dataset provenance is UNVERIFIED." in result.reasons
