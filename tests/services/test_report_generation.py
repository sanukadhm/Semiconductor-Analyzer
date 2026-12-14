import csv
from datetime import datetime, timezone
from pathlib import Path

import pytest

from semiconductor_analyzer.services.experimental_data import (
    ExperimentalDatasetMetadata,
    ProvenanceStatus,
    import_experimental_csv,
)
from semiconductor_analyzer.services.report_generation import (
    generate_experimental_report,
)


def _metadata() -> ExperimentalDatasetMetadata:
    return ExperimentalDatasetMetadata(
        dataset_name="Test experimental dataset",
        provenance_status=ProvenanceStatus.EXPERIMENTAL,
        source="Test laboratory",
        license="CC BY 4.0",
        device_type="diode",
        units={"voltage": "V", "current": "A"},
    )


def _dataset(tmp_path: Path):
    path = tmp_path / "test.csv"
    path.write_text(
        "voltage,current\n0.1,1e-6\n,2e-6\n0.3,not-a-number\n",
        encoding="utf-8",
    )
    return import_experimental_csv(path, _metadata())


def test_report_generation_valid_dataset_and_excluded_indices(tmp_path) -> None:
    dataset = _dataset(tmp_path)

    report = generate_experimental_report(
        dataset,
        voltage_column="voltage",
        current_column="current",
        iv_plot=None,
        generated_at=datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc),
    )

    assert report.identity.filename == "test.csv"
    assert report.identity.licence == "CC BY 4.0"
    assert report.quality.total_records == 3
    assert report.quality.valid_plotted_records == 0
    assert report.quality.excluded_records == 0
    assert report.quality.voltage_unit == "V"
    assert report.quality.current_unit == "A"
    assert report.residual.available is False
    assert report.comparison.status == "Not eligible"
    assert report.generated_at.isoformat().startswith("2026-12-13")


def test_report_missing_provenance_and_units_are_explicit(tmp_path) -> None:
    path = tmp_path / "unknown.csv"
    path.write_text("x,y\n1,2\n", encoding="utf-8")
    metadata = ExperimentalDatasetMetadata(
        dataset_name="Unknown source",
        provenance_status="UNVERIFIED",
    )
    dataset = import_experimental_csv(path, metadata)

    report = generate_experimental_report(
        dataset,
        voltage_column="x",
        current_column="y",
    )

    assert report.classification == "Unknown/unclassified"
    assert report.quality.voltage_unit == "Unit not specified"
    assert report.quality.current_unit == "Unit not specified"
    assert report.identity.source == "Not provided"
    assert report.identity.licence == "Not provided"


def test_report_exploratory_comparison_and_parameters_are_distinct(tmp_path) -> None:
    dataset = _dataset(tmp_path)

    report = generate_experimental_report(
        dataset,
        voltage_column="voltage",
        current_column="current",
        comparison_status="Eligible for exploratory comparison",
        model="Shockley PN-junction diode",
        model_parameters={
            "Saturation current (A)": "1e-12",
            "Ideality factor": "1.6",
            "Temperature (K)": "300",
        },
        predicted_source_indices=(1,),
        predicted_values_a=(1e-6,),
    )

    assert report.comparison.status == "Eligible for exploratory comparison"
    assert report.comparison.model == "Shockley PN-junction diode"
    assert report.comparison.predicted_source_indices == (1,)
    assert report.comparison.predicted_values_a == (1e-6,)
