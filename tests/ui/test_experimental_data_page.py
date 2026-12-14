import csv
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from semiconductor_analyzer.ui.experimental_data_page import (
    PREVIEW_LIMIT,
    ExperimentalDataPage,
)


@pytest.fixture
def page() -> ExperimentalDataPage:
    app = QApplication.instance() or QApplication([])
    test_page = ExperimentalDataPage()
    test_page.show()
    app.processEvents()
    yield test_page
    test_page.close()
    app.processEvents()


def _write_csv(path: Path, columns: tuple[str, ...], rows: tuple[tuple[str, ...], ...]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)


def _write_metadata(path: Path, device_type: str = "diode") -> None:
    import json

    metadata = {
        "dataset_name": "Test experimental diode",
        "provenance_status": "EXPERIMENTAL",
        "publisher": "Test laboratory",
        "license": {"measurement_data": "CC BY 4.0"},
        "device": {
            "device_type": device_type,
            "semiconductor_material": "Si",
        },
        "documented_measurement": {
            "units": (
                {"vgs": "V", "vds": "V", "id": "A"}
                if device_type == "nmos"
                else {"voltage": "V", "current": "A"}
            )
        },
        "temperature_k": None,
        "known_limitations": ["Test dataset"],
    }
    path.with_name("metadata.json").write_text(
        json.dumps(metadata), encoding="utf-8"
    )


def test_experimental_page_creation(page: ExperimentalDataPage) -> None:
    assert page.isVisible()
    assert page.import_button.text() == "Import CSV"
    assert page.classification_label.text().startswith("Classification:")
    assert page.table.rowCount() == 0
    assert page.mapping_status_label.text()


def test_valid_csv_import_inspects_and_preserves_raw_values(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "unclassified.csv"
    _write_csv(
        csv_path,
        ("voltage", "current", "device"),
        (
            ("0.1", "1e-6", "D-1"),
            ("", "2e-6", "D-1"),
            ("0.3", "bad", "D-2"),
        ),
    )
    original = csv_path.read_bytes()

    dataset = page.import_csv(csv_path)

    assert dataset is not None
    assert csv_path.read_bytes() == original
    assert page._classification == "Unknown/unclassified"
    assert "Unknown/unclassified" in page.classification_label.text()
    assert "3 records" in page.summary_label.text()
    assert "missing" in page.summary_label.text().lower()
    assert "invalid" in page.summary_label.text().lower()
    assert page.table.rowCount() == 3
    assert page.table.item(0, 0).text() == "1"
    assert page.table.item(1, 1).text() == "<missing>"
    assert page.table.item(2, 2).text() == "bad"
    assert "Unit not specified" in page.columns_label.text()


def test_file_selection_dialog_handles_selected_path(
    page: ExperimentalDataPage, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    csv_path = tmp_path / "selection.csv"
    _write_csv(csv_path, ("v", "i"), (("1", "2"),))
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *args, **kwargs: (str(csv_path), "CSV files (*.csv)"),
    )

    page.choose_csv()

    assert page.file_label.text() == str(csv_path)
    assert page._dataset is not None


def test_invalid_csv_and_missing_file_show_clear_errors(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    missing = tmp_path / "missing.csv"
    page.import_csv(missing)
    assert "does not exist" in page.status_label.text()

    malformed = tmp_path / "malformed.csv"
    malformed.write_text("a,a\n1,2\n", encoding="utf-8")
    page.import_csv(malformed)
    assert "duplicate column" in page.status_label.text().lower()
    assert page.table.rowCount() == 0


def test_column_mapping_supports_explicit_names_and_rejects_invalid_mapping(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "mapping.csv"
    _write_csv(
        csv_path,
        ("bias", "sense", "label"),
        (("0.1", "1e-6", "good"), ("0.2", "bad", "good")),
    )
    page.import_csv(csv_path)

    voltage_index = page.voltage_column_combo.findData("bias")
    current_index = page.current_column_combo.findData("sense")
    assert voltage_index >= 0
    assert current_index >= 0
    page.voltage_column_combo.setCurrentIndex(voltage_index)
    page.current_column_combo.setCurrentIndex(current_index)
    assert "Mapping:" in page.mapping_status_label.text()

    page.current_column_combo.setCurrentIndex(voltage_index)
    assert "different columns" in page.mapping_status_label.text()


def test_text_only_column_is_reported_as_incompatible(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "text-only.csv"
    _write_csv(
        csv_path,
        ("voltage", "device"),
        (("0.1", "A"), ("0.2", "B")),
    )
    page.import_csv(csv_path)

    page.voltage_column_combo.setCurrentIndex(
        page.voltage_column_combo.findData("voltage")
    )
    page.current_column_combo.setCurrentIndex(
        page.current_column_combo.findData("device")
    )

    assert "text-only" in page.mapping_status_label.text()
    assert "incompatible" in page.mapping_status_label.text()


def test_synthetic_label_is_detected_and_never_imported(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "synthetic.csv"
    _write_csv(
        csv_path,
        ("dataset_label", "voltage_V", "current_A"),
        (("SYNTHETIC", "0.1", "1e-6"),),
    )

    dataset = page.import_csv(csv_path)

    assert dataset is None
    assert page._classification == "Synthetic"
    assert "Synthetic" in page.classification_label.text()
    assert "synthetic-data workflow" in page.warning_label.text()
    assert page.table.rowCount() == 0


def test_pilot_csv_loads_sidecar_metadata_and_suggests_voltage_current(
    page: ExperimentalDataPage,
) -> None:
    project_root = Path(__file__).resolve().parents[2]
    csv_path = (
        project_root
        / "data"
        / "experimental"
        / "1n4004_forward"
        / "1n4004_forward.csv"
    )

    dataset = page.import_csv(csv_path)

    assert dataset is not None
    assert page._classification == "Experimental"
    assert "Experimental" in page.classification_label.text()
    assert "CC BY 4.0" in page.provenance_label.text()
    assert page.voltage_column_combo.currentData() == "v_meas"
    assert page.current_column_combo.currentData() == "i_meas"
    assert "Mapping:" in page.mapping_status_label.text()


def test_large_dataset_preview_is_limited(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "large.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("v", "i"))
        writer.writerows((str(index), "1e-3") for index in range(PREVIEW_LIMIT + 50))

    dataset = page.import_csv(csv_path)

    assert dataset is not None
    assert dataset.record_count == PREVIEW_LIMIT + 50
    assert page.table.rowCount() == PREVIEW_LIMIT
    assert "preview limited" in page.status_label.text()


def test_explicit_iv_plot_uses_valid_points_and_unknown_units(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "plot.csv"
    _write_csv(
        csv_path,
        ("voltage", "current"),
        (
            ("0.1", "1e-6"),
            ("", "2e-6"),
            ("0.3", "bad"),
            ("0.4", "4e-6"),
        ),
    )
    page.import_csv(csv_path)
    page.voltage_column_combo.setCurrentIndex(
        page.voltage_column_combo.findData("voltage")
    )
    page.current_column_combo.setCurrentIndex(
        page.current_column_combo.findData("current")
    )

    page.plot_experimental_iv()

    assert len(page.iv_axes.lines[0].get_xdata()) == 2
    assert "Valid plotted: 2" in page.quality_label.text()
    assert "Excluded: 2" in page.quality_label.text()
    assert "unit not specified" in page.iv_axes.get_xlabel().lower()
    assert "unit not specified" in page.iv_axes.get_ylabel().lower()
    assert "source indices" in page.quality_label.text().lower()


def test_pilot_iv_plot_preserves_indices_and_uses_measured_column(
    page: ExperimentalDataPage,
) -> None:
    project_root = Path(__file__).resolve().parents[2]
    csv_path = (
        project_root
        / "data"
        / "experimental"
        / "1n4004_forward"
        / "1n4004_forward.csv"
    )
    page.import_csv(csv_path)

    page.plot_experimental_iv()

    assert len(page.iv_axes.lines[0].get_xdata()) == 170
    assert page.iv_axes.get_xlabel() == "Measured voltage (V)"
    assert page.iv_axes.get_ylabel() == "Measured current (mA)"
    assert "Valid plotted: 170" in page.quality_label.text()
    assert "Excluded: 1" in page.quality_label.text()
    assert "Excluded source indices: 1" in page.quality_label.text()
    assert "1N4004 forward measured I-V" in page.iv_axes.get_title()


def test_diode_comparison_requires_temperature_and_parameters(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "diode.csv"
    _write_csv(
        csv_path,
        ("voltage", "current"),
        (("0.1", "1e-6"), ("0.2", "2e-6")),
    )
    _write_metadata(csv_path)
    page.import_csv(csv_path)
    page.voltage_column_combo.setCurrentIndex(
        page.voltage_column_combo.findData("voltage")
    )
    page.current_column_combo.setCurrentIndex(
        page.current_column_combo.findData("current")
    )

    page.model_combo.setCurrentIndex(page.model_combo.findData("diode"))
    page.calculate_comparison()

    assert "Not eligible" in page.model_status_label.text()
    assert "Saturation current" in page.model_status_label.text()
    assert "No parameters were fitted" in page.warning_label.text()


def test_pilot_missing_temperature_prevents_diode_calculation(
    page: ExperimentalDataPage,
) -> None:
    project_root = Path(__file__).resolve().parents[2]
    csv_path = (
        project_root
        / "data"
        / "experimental"
        / "1n4004_forward"
        / "1n4004_forward.csv"
    )
    page.import_csv(csv_path)
    page.model_combo.setCurrentIndex(page.model_combo.findData("diode"))
    page.saturation_current_input.setText("1e-12")
    page.ideality_factor_input.setText("1.6")

    page.calculate_comparison()

    assert "Not eligible" in page.model_status_label.text()
    assert "Temperature" in page.model_status_label.text()
    assert "no parameters" in page.warning_label.text().lower()
    assert "were fitted" in page.warning_label.text().lower()


def test_complete_diode_assumptions_calculate_residual_in_exploratory_mode(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "diode.csv"
    _write_csv(
        csv_path,
        ("voltage", "current"),
        (("0.1", "1e-6"), ("0.2", "2e-6")),
    )
    _write_metadata(csv_path)
    page.import_csv(csv_path)
    page.voltage_column_combo.setCurrentIndex(
        page.voltage_column_combo.findData("voltage")
    )
    page.current_column_combo.setCurrentIndex(
        page.current_column_combo.findData("current")
    )
    page.model_combo.setCurrentIndex(page.model_combo.findData("diode"))
    page.saturation_current_input.setText("1e-12")
    page.ideality_factor_input.setText("1.6")
    page.temperature_input.setText("300")

    page.calculate_comparison()

    assert "Comparison calculated" in page.model_status_label.text()
    assert "experimental model validation" in page.model_status_label.text()
    assert "Residuals:" not in page.residual_summary_label.text() or (
        "Absolute residual" in page.residual_summary_label.text()
    )
    assert "Missing: no measurement uncertainty" in (
        page.residual_summary_label.text()
    )
    assert len(page.residual_axes.lines) >= 1


def test_nmos_dataset_is_not_forced_from_diode_metadata(
    page: ExperimentalDataPage,
) -> None:
    project_root = Path(__file__).resolve().parents[2]
    csv_path = (
        project_root
        / "data"
        / "experimental"
        / "1n4004_forward"
        / "1n4004_forward.csv"
    )
    page.import_csv(csv_path)
    page.model_combo.setCurrentIndex(page.model_combo.findData("nmos"))

    page.calculate_comparison()

    assert "Not eligible" in page.model_status_label.text()
    assert "diode" in page.model_status_label.text().lower() or (
        "NMOS" in page.model_status_label.text()
    )


def test_dataset_replacement_clears_previous_plot_and_residual_state(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    first = tmp_path / "first.csv"
    _write_csv(
        first,
        ("voltage", "current"),
        (("0.1", "1e-6"), ("0.2", "2e-6")),
    )
    page.import_csv(first)
    page.voltage_column_combo.setCurrentIndex(
        page.voltage_column_combo.findData("voltage")
    )
    page.current_column_combo.setCurrentIndex(
        page.current_column_combo.findData("current")
    )
    page.plot_experimental_iv()
    assert len(page.iv_axes.lines) == 1

    second = tmp_path / "second.csv"
    _write_csv(second, ("v", "i"), (("1", "NA"),))
    page.import_csv(second)

    assert len(page.iv_axes.lines) == 0
    assert len(page.residual_axes.lines) == 0
    assert "no comparison calculated" in (
        page.residual_summary_label.text().lower()
    )
    assert "Not eligible" in page.model_status_label.text()


def test_column_selection_change_clears_stale_plot_and_residual(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "selection.csv"
    _write_csv(
        csv_path,
        ("v1", "v2", "i"),
        (("0.1", "0.2", "1e-6"), ("0.2", "0.3", "2e-6")),
    )
    page.import_csv(csv_path)
    page.voltage_column_combo.setCurrentIndex(
        page.voltage_column_combo.findData("v1")
    )
    page.current_column_combo.setCurrentIndex(
        page.current_column_combo.findData("i")
    )
    page.plot_experimental_iv()
    assert len(page.iv_axes.lines) == 1

    page.voltage_column_combo.setCurrentIndex(
        page.voltage_column_combo.findData("v2")
    )

    assert len(page.iv_axes.lines) == 0
    assert len(page.residual_axes.lines) == 0
    assert "No residual analysis" in page.residual_axes.get_title()


def test_import_failure_recovery_clears_previous_dataset(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    valid = tmp_path / "valid.csv"
    _write_csv(valid, ("v", "i"), (("0.1", "1e-6"),))
    assert page.import_csv(valid) is not None

    malformed = tmp_path / "bad.csv"
    malformed.write_text("v,v\n1,2\n", encoding="utf-8")
    assert page.import_csv(malformed) is None

    assert page._dataset is None
    assert "Import failed" in page.status_label.text()
    assert page.table.rowCount() == 0
    assert len(page.iv_axes.lines) == 0
    assert len(page.residual_axes.lines) == 0


def test_missing_nmos_parameters_are_not_calculated(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "nmos.csv"
    _write_csv(
        csv_path,
        ("vgs", "vds", "id"),
        (("0.8", "0.1", "1e-6"), ("1.2", "0.2", "2e-6")),
    )
    _write_metadata(csv_path, "nmos")
    page.import_csv(csv_path)
    page.model_combo.setCurrentIndex(page.model_combo.findData("nmos"))
    page.nmos_gate_column_combo.setCurrentIndex(
        page.nmos_gate_column_combo.findData("vgs")
    )
    page.nmos_drain_column_combo.setCurrentIndex(
        page.nmos_drain_column_combo.findData("vds")
    )
    page.voltage_column_combo.setCurrentIndex(
        page.voltage_column_combo.findData("vds")
    )
    page.current_column_combo.setCurrentIndex(
        page.current_column_combo.findData("id")
    )

    page.calculate_comparison()

    assert "Not eligible" in page.model_status_label.text()
    assert "NMOS" in page.model_status_label.text()


def test_missing_voltage_and_current_units_block_comparison(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "unknown-units.csv"
    _write_csv(
        csv_path,
        ("voltage", "current"),
        (("0.1", "1e-6"), ("0.2", "2e-6")),
    )
    page.import_csv(csv_path)
    page.voltage_column_combo.setCurrentIndex(
        page.voltage_column_combo.findData("voltage")
    )
    page.current_column_combo.setCurrentIndex(
        page.current_column_combo.findData("current")
    )
    page.model_combo.setCurrentIndex(page.model_combo.findData("diode"))
    page.saturation_current_input.setText("1e-12")
    page.ideality_factor_input.setText("1.6")
    page.temperature_input.setText("300")

    page.calculate_comparison()

    assert "Not eligible" in page.model_status_label.text()
    assert "Unit not specified" in page.model_status_label.text()


def test_report_generation_and_preview_buttons_exist(
    page: ExperimentalDataPage,
) -> None:
    assert page.generate_report_button.text() == "Generate Report"
    assert page.export_pdf_button.text() == "Export PDF"
    assert page.export_valid_csv_button.text() == "Export Valid CSV"
    assert page.export_excluded_csv_button.text() == "Export Excluded CSV"
    assert page.export_residual_csv_button.text() == "Export Residual CSV"
    assert page.export_prediction_csv_button.text() == "Export Predictions CSV"
    assert page.report_status_label.text() == "Report: not generated"


def test_generate_report_for_pilot_has_no_validation_claim(
    page: ExperimentalDataPage,
) -> None:
    project_root = Path(__file__).resolve().parents[2]
    csv_path = (
        project_root
        / "data"
        / "experimental"
        / "1n4004_forward"
        / "1n4004_forward.csv"
    )
    page.import_csv(csv_path)
    page.plot_experimental_iv()

    report = page.generate_report()

    assert report is not None
    assert report.identity.filename == "1n4004_forward.csv"
    assert report.quality.valid_plotted_records == 170
    assert report.quality.excluded_record_indices == (1,)
    assert report.classification == "Experimental"
    assert "comparison" in page.report_status_label.text().lower()


def test_large_import_ui_preview_remains_bounded(
    page: ExperimentalDataPage, tmp_path: Path
) -> None:
    csv_path = tmp_path / "large-ui.csv"
    record_count = 25_000
    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("voltage", "current"))
        writer.writerows(
            (f"{index * 1e-4:.6g}", "1e-3")
            for index in range(record_count)
        )

    dataset = page.import_csv(csv_path)

    assert dataset is not None
    assert dataset.record_count == record_count
    assert page.table.rowCount() == PREVIEW_LIMIT
