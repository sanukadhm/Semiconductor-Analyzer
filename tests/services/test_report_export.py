import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from semiconductor_analyzer.services.experimental_data import (
    ExperimentalDatasetMetadata,
    ProvenanceStatus,
    import_experimental_csv,
)
from semiconductor_analyzer.services.measurement_uncertainty import (
    ResidualConfig,
    calculate_experimental_residuals,
)
from semiconductor_analyzer.services.report_generation import (
    generate_experimental_report,
)
from semiconductor_analyzer.services.report_export import (
    export_excluded_records_csv,
    export_experimental_report_pdf,
    export_model_predictions_csv,
    export_residual_csv,
    export_valid_measurements_csv,
)


def _dataset(tmp_path: Path):
    path = tmp_path / "pilot.csv"
    path.write_text(
        "v_meas,i_meas,label\n"
        "0.1,1e-6,a\n"
        ",2e-6,b\n"
        "0.3,bad,c\n"
        "0.4,4e-6,d\n",
        encoding="utf-8",
    )
    metadata = ExperimentalDatasetMetadata(
        dataset_name="Test diode I-V",
        provenance_status=ProvenanceStatus.EXPERIMENTAL,
        source="Test laboratory",
        license="CC BY 4.0",
        device_type="diode",
        units={"v_meas": "V", "i_meas": "A"},
        additional_metadata={
            "instrument": "Test instrument",
            "archive_sha256": "abc123",
        },
    )
    return import_experimental_csv(path, metadata)


def test_valid_and_excluded_csv_exports_preserve_indices_and_source(
    tmp_path,
) -> None:
    dataset = _dataset(tmp_path)
    original = dataset.source_path.read_bytes()
    valid_path = tmp_path / "valid.csv"
    excluded_path = tmp_path / "excluded.csv"

    export_valid_measurements_csv(
        dataset, "v_meas", "i_meas", valid_path
    )
    export_excluded_records_csv(
        dataset, "v_meas", "i_meas", excluded_path
    )

    assert dataset.source_path.read_bytes() == original
    with valid_path.open(newline="", encoding="utf-8") as file:
        valid_rows = list(csv.DictReader(file))
    assert [row["source_record_index"] for row in valid_rows] == ["1", "4"]
    assert "v_meas_SI_V" in valid_rows[0]
    assert "i_meas_SI_A" in valid_rows[0]

    with excluded_path.open(newline="", encoding="utf-8") as file:
        excluded_rows = list(csv.DictReader(file))
    assert [row["source_record_index"] for row in excluded_rows] == ["2", "3"]
    assert "missing_or_invalid_voltage" in excluded_rows[0]["excluded_reason"]
    assert "missing_or_invalid_current" in excluded_rows[1]["excluded_reason"]


def test_residual_and_model_prediction_csv_exports(tmp_path) -> None:
    dataset = _dataset(tmp_path)
    residual = calculate_experimental_residuals(
        device_type="diode",
        provenance_status="EXPERIMENTAL",
        measured_current_a=(1e-6, 4e-6),
        predicted_current_a=(0.5e-6, 3e-6),
        source_record_indices=(1, 4),
        config=ResidualConfig(reference_current_floor_a=1e-12),
    )
    report = generate_experimental_report(
        dataset,
        voltage_column="v_meas",
        current_column="i_meas",
        residual=residual,
        comparison_status="Comparison calculated",
        model="Shockley PN-junction diode",
        model_parameters={"Temperature (K)": "300"},
        predicted_source_indices=(1, 4),
        predicted_values_a=(0.5e-6, 3e-6),
    )
    residual_path = tmp_path / "residual.csv"
    prediction_path = tmp_path / "prediction.csv"

    export_residual_csv(report, residual_path)
    export_model_predictions_csv(report, prediction_path)

    with residual_path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert [row["source_record_index"] for row in rows] == ["1", "4"]
    assert rows[0]["signed_residual_A"] == "5e-07"
    assert "CALCULATED" not in residual_path.read_text(encoding="utf-8")

    with prediction_path.open(newline="", encoding="utf-8") as file:
        prediction_rows = list(csv.DictReader(file))
    assert [row["source_record_index"] for row in prediction_rows] == ["1", "4"]
    assert prediction_rows[0]["calculation_status"] == (
        "CALCULATED_NOT_MEASURED"
    )


def test_pdf_is_created_with_missing_optional_sections(tmp_path) -> None:
    dataset = _dataset(tmp_path)
    report = generate_experimental_report(
        dataset,
        voltage_column=None,
        current_column=None,
        generated_at=datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc),
    )
    output = tmp_path / "report.pdf"

    result = export_experimental_report_pdf(report, output)

    assert result == output.resolve()
    assert output.is_file()
    assert output.read_bytes().startswith(b"%PDF")
    assert output.stat().st_size > 1000


def test_pdf_unicode_safe_and_multiple_pages(tmp_path) -> None:
    dataset = _dataset(tmp_path)
    report = generate_experimental_report(
        dataset,
        voltage_column="v_meas",
        current_column="i_meas",
        generated_at=datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc),
    )
    report = type(report)(
        title="Mu and Delta scientific report",
        report_version=report.report_version,
        generated_at=report.generated_at,
        software_version=report.software_version,
        classification=report.classification,
        identity=report.identity,
        measurement_conditions={
            **report.measurement_conditions,
            "symbol_note": "mu - Delta",
        },
        quality=report.quality,
        comparison=report.comparison,
        residual=report.residual,
        iv_points=tuple(
            (index, float(index), 1e-6 * index)
            for index in range(1, 300)
        ),
        known_limitations=tuple(
            f"Limitation {index}: explicitly unknown" for index in range(30)
        ),
        reproducibility=report.reproducibility,
    )
    output = tmp_path / "long-report.pdf"

    export_experimental_report_pdf(report, output)

    assert output.read_bytes().startswith(b"%PDF")
    assert len(output.read_bytes()) > 5000


def test_exports_refuse_existing_files_by_default(tmp_path) -> None:
    dataset = _dataset(tmp_path)
    existing = tmp_path / "existing.csv"
    existing.write_text("do not replace", encoding="utf-8")

    with pytest.raises(FileExistsError):
        export_valid_measurements_csv(
            dataset,
            "v_meas",
            "i_meas",
            existing,
        )


def test_invalid_output_path_is_reported(tmp_path) -> None:
    dataset = _dataset(tmp_path)
    report = generate_experimental_report(
        dataset,
        voltage_column="v_meas",
        current_column="i_meas",
    )
    directory = tmp_path / "directory.pdf"
    directory.mkdir()

    with pytest.raises(IsADirectoryError):
        export_experimental_report_pdf(report, directory)
