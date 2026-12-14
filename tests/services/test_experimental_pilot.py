import csv
import hashlib
from pathlib import Path

import pytest

from semiconductor_analyzer.services.experimental_data import ComparisonStatus
from semiconductor_analyzer.services.experimental_pilot import (
    PILOT_DATA_LICENSE,
    PILOT_INSTRUMENT,
    inspect_1n4004_pilot,
    pilot_metadata,
    save_1n4004_iv_plot,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PILOT_ARCHIVE = (
    PROJECT_ROOT
    / "data"
    / "experimental"
    / "originals"
    / "diode-iv-measurements-main.zip"
)
PILOT_CSV = (
    PROJECT_ROOT
    / "data"
    / "experimental"
    / "1n4004_forward"
    / "1n4004_forward.csv"
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_pilot_import_preserves_source_and_reports_invalid_first_reading(
    tmp_path,
) -> None:
    original = _sha256(PILOT_CSV)

    dataset, inspection = inspect_1n4004_pilot(PILOT_CSV)

    assert _sha256(PILOT_CSV) == original
    assert dataset.source_path == PILOT_CSV.resolve()
    assert dataset.record_count == 171
    assert inspection.record_count == 171
    assert inspection.valid_record_count == 170
    assert inspection.invalid_record_indices == (1,)
    assert dataset.rows[0]["v_set"] == "0.0"
    assert dataset.rows[0]["v_meas"] == "nan"
    assert dataset.rows[0]["i_meas"] == "nan"
    assert dataset.metadata is not None


def test_preserved_archive_and_csv_checksums() -> None:
    assert PILOT_ARCHIVE.is_file()
    assert _sha256(PILOT_ARCHIVE) == (
        "ccb094f8133fc572dd363598774ab0827fa561a19fa15f4edf5eb"
        "4d3a56eb7da"
    )
    assert _sha256(PILOT_CSV) == (
        "fa9b50010b3c276aa917238742a2d9d1e02b38139b848358d"
        "6fd54ea2f1414b4"
    )


def test_pilot_inspection_reports_ranges_duplicates_and_sweep_behavior(
) -> None:
    _, inspection = inspect_1n4004_pilot(PILOT_CSV)

    assert inspection.measured_voltage_range_v == pytest.approx(
        (-0.0002423983, 0.8146680333333333)
    )
    assert inspection.measured_current_range_a == pytest.approx(
        (-1.595252e-05, 0.05003510666666667)
    )
    assert inspection.exact_duplicate_groups == ()
    assert inspection.duplicate_measured_voltage_groups == ()
    assert inspection.nonmonotonic_voltage_indices == (3, 169, 170, 171)
    assert len(inspection.nonmonotonic_current_indices) == 20
    assert inspection.nonmonotonic_current_indices[-1] == 171
    assert inspection.high_current_plateau_indices == (166, 167, 168, 169, 170, 171)


def test_pilot_metadata_records_known_documented_and_unknown_fields() -> None:
    metadata = pilot_metadata()

    assert metadata.provenance_status.value == "EXPERIMENTAL"
    assert metadata.device_type == "diode"
    assert metadata.semiconductor_material == "Si"
    assert metadata.units == {
        "v_set": "V",
        "v_meas": "V",
        "i_meas": "A",
    }
    assert metadata.measurement_conditions == {}
    assert metadata.additional_metadata["instrument"] == PILOT_INSTRUMENT
    assert metadata.additional_metadata["temperature_K"] == "unknown"
    assert metadata.additional_metadata["measurement_uncertainty"] == "unknown"
    assert metadata.license == PILOT_DATA_LICENSE
    assert "synthetic" not in metadata.provenance_status.value.casefold()


def test_pilot_plot_uses_measured_voltage_and_reports_record_indices(
    tmp_path,
) -> None:
    dataset, _ = inspect_1n4004_pilot(PILOT_CSV)
    output = tmp_path / "1n4004_forward_iv.png"

    plot_path, voltages, currents, record_indices = save_1n4004_iv_plot(
        dataset, output
    )

    assert plot_path == output.resolve()
    assert output.is_file()
    assert len(voltages) == 170
    assert len(currents) == 170
    assert record_indices == tuple(range(2, 172))
    assert voltages[0] == pytest.approx(0.0)
    assert voltages[-1] == pytest.approx(0.8145613000000002)


def test_pilot_comparison_is_exploratory_not_quantitative() -> None:
    dataset, inspection = inspect_1n4004_pilot(PILOT_CSV)

    assert inspection.comparison_status is ComparisonStatus.EXPLORATORY
    assert any("temperature_K" in reason for reason in inspection.comparison_reasons)
    assert "SYNTHETIC" not in dataset.metadata.provenance_status.value
