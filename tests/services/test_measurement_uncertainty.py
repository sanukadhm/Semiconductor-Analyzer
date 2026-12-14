import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from semiconductor_analyzer.services.measurement_uncertainty import (
    ResidualConfig,
    UncertaintyStatus,
    calculate_experimental_residuals,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PILOT_DIR = (
    PROJECT_ROOT / "data" / "experimental" / "1n4004_forward"
)
PILOT_CSV = PILOT_DIR / "1n4004_forward.csv"
PILOT_ARCHIVE = (
    PROJECT_ROOT
    / "data"
    / "experimental"
    / "originals"
    / "diode-iv-measurements-main.zip"
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_pilot_provenance_corrections_license_hashes_and_attribution() -> None:
    metadata = json.loads((PILOT_DIR / "metadata.json").read_text(encoding="utf-8"))

    assert metadata["license"]["measurement_data"] == "CC BY 4.0"
    assert metadata["license"]["code"] == "MIT"
    assert "Spitzlsperger Technologies GmbH" in metadata["repository_attribution"]
    assert "blueberrye.io" in metadata["repository_attribution"]
    assert "CC BY 4.0" in metadata["repository_attribution"]
    assert _sha256(PILOT_ARCHIVE).upper() == metadata["archive_sha256"]
    assert _sha256(PILOT_CSV).upper() == metadata["csv_sha256"]
    assert metadata["archive_sha256"] == (
        "CCB094F8133FC572DD363598774AB0827FA561A19FA15F4EDF5EB4D3A56EB7DA"
    )
    assert metadata["csv_sha256"] == (
        "FA9B50010B3C276AA917238742A2D9D1E02B38139B848358D6FD54EA2F1414B4"
    )


def test_exact_signed_absolute_and_relative_residuals() -> None:
    result = calculate_experimental_residuals(
        device_type="diode",
        provenance_status="EXPERIMENTAL",
        measured_current_a=(0.003, 0.0, 2.0),
        predicted_current_a=(0.002, 0.001, 1.0),
        source_record_indices=(10, 20, 30),
        config=ResidualConfig(reference_current_floor_a=1e-6),
    )

    assert [record.source_record_index for record in result.records] == [10, 20, 30]
    assert [record.signed_residual_a for record in result.records] == pytest.approx(
        (0.001, -0.001, 1.0)
    )
    assert [record.absolute_residual_a for record in result.records] == pytest.approx(
        (0.001, 0.001, 1.0)
    )
    assert [record.relative_absolute_residual for record in result.records] == pytest.approx(
        (0.001 / 0.003, 0.001 / 1e-6, 1.0 / 2.0)
    )
    assert result.absolute_residual_summary.count == 3
    assert result.excluded_record_indices == ()


def test_zero_and_near_zero_references_use_explicit_floor_safely() -> None:
    result = calculate_experimental_residuals(
        device_type="diode",
        provenance_status="EXPERIMENTAL",
        measured_current_a=(0.0, 1e-9, None),
        predicted_current_a=(1e-12, 0.0, 1e-3),
        source_record_indices=(1, 2, 3),
        config=ResidualConfig(reference_current_floor_a=1e-12),
    )

    assert result.records[0].signed_residual_a == pytest.approx(-1e-12)
    assert result.records[0].relative_absolute_residual == pytest.approx(1.0)
    assert result.records[1].relative_absolute_residual == pytest.approx(1.0)
    assert result.records[2].signed_residual_a is None
    assert result.records[2].relative_absolute_residual is None
    assert result.excluded_record_indices == (3,)


def test_missing_zero_positive_and_invalid_uncertainties_are_distinct() -> None:
    result = calculate_experimental_residuals(
        device_type="diode",
        provenance_status="PROCESSED_EXPERIMENTAL",
        measured_current_a=(1.0, 1.0, 1.0, 1.0),
        predicted_current_a=(0.9, 0.9, 0.9, 0.9),
        source_record_indices=(101, 102, 103, 104),
        measurement_uncertainty_a=(None, 0.0, 0.01, -0.01),
    )

    statuses = [record.measurement_uncertainty_status for record in result.records]
    assert statuses == [
        UncertaintyStatus.MISSING,
        UncertaintyStatus.ZERO,
        UncertaintyStatus.POSITIVE,
        UncertaintyStatus.INVALID,
    ]
    assert result.records[3].measurement_uncertainty_a is None
    assert result.combination_status == "partial_uncertainty_available"


def test_invalid_uncertainty_tokens_and_nonfinite_values_are_invalid() -> None:
    result = calculate_experimental_residuals(
        device_type="nmos",
        provenance_status="EXPERIMENTAL",
        measured_current_a=(1e-3, 1e-3, 1e-3),
        predicted_current_a=(0.9e-3, 0.9e-3, 0.9e-3),
        measurement_uncertainty_a=(np.nan, np.inf, "unknown"),
    )

    assert [
        record.measurement_uncertainty_status for record in result.records
    ] == [
        UncertaintyStatus.INVALID,
        UncertaintyStatus.INVALID,
        UncertaintyStatus.INVALID,
    ]


def test_independent_quadrature_is_supported_only_when_requested() -> None:
    common = dict(
        device_type="diode",
        provenance_status="EXPERIMENTAL",
        measured_current_a=(1.0, 1.0),
        predicted_current_a=(0.8, 0.8),
        measurement_uncertainty_a=(0.03, 0.0),
        model_uncertainty_a=(0.04, 0.0),
    )
    not_combined = calculate_experimental_residuals(
        uncertainties_independent=False, **common
    )
    combined = calculate_experimental_residuals(
        uncertainties_independent=True, **common
    )

    assert not_combined.combination_status == (
        "not_combined_independence_not_justified"
    )
    assert not_combined.records[0].combined_uncertainty_a is None
    assert combined.combination_status == "independent_quadrature"
    assert combined.records[0].combined_uncertainty_a == pytest.approx(0.05)
    assert combined.records[1].combined_uncertainty_a == 0.0


@pytest.mark.parametrize(
    "measurement_uncertainty",
    [(-0.1,), (np.inf,), (np.nan,), ("unknown",)],
)
def test_invalid_uncertainty_never_creates_a_threshold(
    measurement_uncertainty,
) -> None:
    result = calculate_experimental_residuals(
        device_type="diode",
        provenance_status="EXPERIMENTAL",
        measured_current_a=(0.002,),
        predicted_current_a=(0.001,),
        measurement_uncertainty_a=measurement_uncertainty,
        config=ResidualConfig(
            absolute_residual_threshold_a=1e-4,
            uncertainty_sigma_threshold=2.0,
        ),
    )

    assert result.records[0].outside_threshold is True
    assert result.outside_threshold_indices == (1,)


def test_uncertainty_threshold_and_source_indices() -> None:
    result = calculate_experimental_residuals(
        device_type="nmos",
        provenance_status="EXPERIMENTAL",
        measured_current_a=(0.11, 0.12, 0.13),
        predicted_current_a=(0.10, 0.10, 0.10),
        source_record_indices=(7, 8, 9),
        measurement_uncertainty_a=(0.005, 0.005, 0.005),
        config=ResidualConfig(uncertainty_sigma_threshold=2.0),
    )

    assert result.outside_threshold_indices == (8, 9)
    assert result.plot_data.source_record_indices == (7, 8, 9)
    assert result.plot_data.signed_residual_a == pytest.approx(
        (0.01, 0.02, 0.03)
    )


def test_missing_and_invalid_currents_preserve_source_indices() -> None:
    result = calculate_experimental_residuals(
        device_type="diode",
        provenance_status="EXPERIMENTAL",
        measured_current_a=(None, np.nan, 0.002),
        predicted_current_a=(0.001, 0.001, None),
        source_record_indices=(44, 45, 46),
    )

    assert result.excluded_record_indices == (44, 45, 46)
    assert result.absolute_residual_summary.count == 0
    assert result.relative_residual_summary.count == 0
    assert result.plot_data.source_record_indices == (44, 45, 46)


def test_source_index_validation_and_synthetic_separation() -> None:
    with pytest.raises(ValueError, match="Synthetic data"):
        calculate_experimental_residuals(
            device_type="diode",
            provenance_status="SYNTHETIC",
            measured_current_a=(1.0,),
            predicted_current_a=(1.0,),
        )
    with pytest.raises(ValueError, match="equal length"):
        calculate_experimental_residuals(
            device_type="diode",
            provenance_status="EXPERIMENTAL",
            measured_current_a=(1.0,),
            predicted_current_a=(1.0, 2.0),
        )
    with pytest.raises(ValueError, match="unique"):
        calculate_experimental_residuals(
            device_type="nmos",
            provenance_status="EXPERIMENTAL",
            measured_current_a=(1.0, 2.0),
            predicted_current_a=(1.0, 2.0),
            source_record_indices=(5, 5),
        )


@pytest.mark.parametrize(
    ("floor", "error"),
    [
        (0.0, "positive"),
        (-1e-12, "positive"),
        (float("inf"), "positive"),
        (True, "positive"),
    ],
)
def test_residual_configuration_rejects_invalid_floor(floor, error) -> None:
    with pytest.raises(ValueError, match=error):
        ResidualConfig(reference_current_floor_a=floor)
