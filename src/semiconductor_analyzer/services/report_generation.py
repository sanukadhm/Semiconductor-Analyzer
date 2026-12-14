"""Structured experimental analysis report preparation."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import hashlib
import math
from typing import Mapping, Sequence

from semiconductor_analyzer import __version__
from semiconductor_analyzer.services.experimental_data import (
    ExperimentalDataset,
    IVPlotData,
)
from semiconductor_analyzer.services.measurement_uncertainty import (
    ResidualAnalysis,
)


@dataclass(frozen=True)
class ReportIdentity:
    filename: str
    dataset_name: str
    source: str
    source_url: str | None
    publication_doi: str | None
    licence: str
    dataset_hash_sha256: str | None
    archive_hash_sha256: str | None


@dataclass(frozen=True)
class ReportQuality:
    total_records: int
    valid_plotted_records: int
    excluded_records: int
    missing_values: int
    invalid_values: int
    duplicate_record_groups: tuple[tuple[int, ...], ...]
    voltage_column: str | None
    current_column: str | None
    voltage_unit: str
    current_unit: str
    excluded_record_indices: tuple[int, ...]


@dataclass(frozen=True)
class ReportComparison:
    status: str
    model: str | None
    parameters: Mapping[str, str]
    assumptions: tuple[str, ...]
    predicted_source_indices: tuple[int, ...]
    predicted_values_a: tuple[float, ...]


@dataclass(frozen=True)
class ReportResidual:
    available: bool
    convention: str
    absolute_summary: Mapping[str, float | int | None]
    relative_summary: Mapping[str, float | int | None]
    current_floor_a: float | None
    uncertainty_status: str
    outside_threshold_indices: tuple[int, ...]
    excluded_record_indices: tuple[int, ...]
    signed_residuals: tuple[tuple[int, float | None], ...]
    absolute_residuals: tuple[tuple[int, float | None], ...]
    relative_residuals: tuple[tuple[int, float | None], ...]


@dataclass(frozen=True)
class ExperimentalAnalysisReport:
    title: str
    report_version: str
    generated_at: datetime
    software_version: str
    classification: str
    identity: ReportIdentity
    measurement_conditions: Mapping[str, str]
    quality: ReportQuality
    comparison: ReportComparison
    residual: ReportResidual
    iv_points: tuple[tuple[int, float, float], ...]
    known_limitations: tuple[str, ...]
    reproducibility: Mapping[str, str]


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    source = Path(path)
    with source.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_summary(summary) -> dict[str, float | int | None]:
    return {
        "count": summary.count,
        "mean": summary.mean,
        "standard_deviation": summary.standard_deviation,
        "minimum": summary.minimum,
        "maximum": summary.maximum,
        "median": summary.median,
    }


def generate_experimental_report(
    dataset: ExperimentalDataset,
    *,
    voltage_column: str | None,
    current_column: str | None,
    iv_plot: IVPlotData | None = None,
    residual: ResidualAnalysis | None = None,
    comparison_status: str = "Not eligible",
    model: str | None = None,
    model_parameters: Mapping[str, float | str] | None = None,
    predicted_source_indices: Sequence[int] = (),
    predicted_values_a: Sequence[float] = (),
    relative_residual_floor_a: float | None = None,
    import_configuration: Mapping[str, str] | None = None,
    report_version: str = "1.0",
    generated_at: datetime | None = None,
) -> ExperimentalAnalysisReport:
    """Build a structured report without modifying or recalculating source data."""
    if not isinstance(dataset, ExperimentalDataset):
        raise TypeError("dataset must be an ExperimentalDataset.")
    metadata = dataset.metadata
    if generated_at is None:
        generated_at = datetime.now().astimezone()

    dataset_hash: str | None = None
    archive_hash: str | None = None
    try:
        dataset_hash = sha256_file(dataset.source_path)
    except OSError:
        dataset_hash = None
    additional = metadata.additional_metadata
    archive_hash = additional.get("archive_sha256")
    if not isinstance(archive_hash, str):
        archive_hash = None

    iv_points: list[tuple[int, float, float]] = []
    if iv_plot is not None:
        for index, voltage, current in zip(
            iv_plot.record_indices,
            iv_plot.x_values,
            iv_plot.y_values,
            strict=True,
        ):
            if math.isfinite(voltage) and math.isfinite(current):
                iv_points.append((int(index), float(voltage), float(current)))

    if residual is None:
        residual_report = ReportResidual(
            available=False,
            convention="I_residual = I_measured - I_predicted",
            absolute_summary={},
            relative_summary={},
            current_floor_a=relative_residual_floor_a,
            uncertainty_status="Unavailable",
            outside_threshold_indices=(),
            excluded_record_indices=(),
            signed_residuals=(),
            absolute_residuals=(),
            relative_residuals=(),
        )
    else:
        residual_report = ReportResidual(
            available=True,
            convention="I_residual = I_measured - I_predicted",
            absolute_summary=_safe_summary(residual.absolute_residual_summary),
            relative_summary=_safe_summary(residual.relative_residual_summary),
            current_floor_a=relative_residual_floor_a,
            uncertainty_status=(
                "Missing: no measurement uncertainty was supplied."
                if residual.combination_status == "missing_uncertainties"
                else residual.combination_status
            ),
            outside_threshold_indices=residual.outside_threshold_indices,
            excluded_record_indices=residual.excluded_record_indices,
            signed_residuals=tuple(
                (record.source_record_index, record.signed_residual_a)
                for record in residual.records
            ),
            absolute_residuals=tuple(
                (record.source_record_index, record.absolute_residual_a)
                for record in residual.records
            ),
            relative_residuals=tuple(
                (record.source_record_index, record.relative_absolute_residual)
                for record in residual.records
            ),
        )

    if voltage_column is not None:
        voltage_unit = dataset.metadata.units.get(voltage_column)
    else:
        voltage_unit = None
    if current_column is not None:
        current_unit = dataset.metadata.units.get(current_column)
    else:
        current_unit = None

    missing_values = dataset.summary.missing_cell_count
    invalid_values = dataset.summary.invalid_value_count
    valid_count = len(iv_points) if iv_plot is not None else 0
    excluded = (
        iv_plot.excluded_record_indices
        if iv_plot is not None
        else ()
    )

    conditions: dict[str, str] = {}
    if metadata.measurement_conditions:
        for key, value in metadata.measurement_conditions.items():
            conditions[str(key)] = "Unknown" if value is None else str(value)
    else:
        conditions["Temperature"] = "Not provided"
    conditions["Instrument"] = str(
        metadata.additional_metadata.get("instrument") or "Not provided"
    )
    conditions["Measurement uncertainty"] = str(
        metadata.additional_metadata.get("measurement_uncertainty")
        or "Not provided"
    )

    parameters = {
        str(key): str(value)
        for key, value in (model_parameters or {}).items()
    }
    assumptions = tuple(metadata.known_limitations)

    reproducibility = {
        "Dataset filename": dataset.source_path.name,
        "Selected voltage column": voltage_column or "Not selected",
        "Selected current column": current_column or "Not selected",
        "Voltage unit": voltage_unit or "Unit not specified",
        "Current unit": current_unit or "Unit not specified",
        "Software version": __version__,
        "Report version": report_version,
        "Import delimiter": dataset.delimiter,
        "Import encoding": dataset.encoding,
        "Import decimal separator": dataset.decimal_separator,
    }
    if import_configuration:
        for key, value in import_configuration.items():
            reproducibility[str(key)] = str(value)

    identity = ReportIdentity(
        filename=dataset.source_path.name,
        dataset_name=metadata.dataset_name,
        source=metadata.source or "Not provided",
        source_url=metadata.source_url,
        publication_doi=metadata.publication_doi,
        licence=metadata.license or "Not provided",
        dataset_hash_sha256=dataset_hash,
        archive_hash_sha256=archive_hash,
    )
    quality = ReportQuality(
        total_records=dataset.record_count,
        valid_plotted_records=valid_count,
        excluded_records=len(excluded),
        missing_values=missing_values,
        invalid_values=invalid_values,
        duplicate_record_groups=dataset.duplicate_record_groups,
        voltage_column=voltage_column,
        current_column=current_column,
        voltage_unit=voltage_unit or "Unit not specified",
        current_unit=current_unit or "Unit not specified",
        excluded_record_indices=excluded,
    )
    comparison = ReportComparison(
        status=comparison_status,
        model=model,
        parameters=parameters,
        assumptions=assumptions,
        predicted_source_indices=tuple(int(index) for index in predicted_source_indices),
        predicted_values_a=tuple(
            float(value) for value in predicted_values_a
            if math.isfinite(float(value))
        ),
    )

    return ExperimentalAnalysisReport(
        title=f"Experimental Analysis - {metadata.dataset_name}",
        report_version=report_version,
        generated_at=generated_at,
        software_version=__version__,
        classification=(
            "Experimental"
            if metadata.provenance_status.value
            in {"EXPERIMENTAL", "PROCESSED_EXPERIMENTAL"}
            else "Unknown/unclassified"
        ),
        identity=identity,
        measurement_conditions=conditions,
        quality=quality,
        comparison=comparison,
        residual=residual_report,
        iv_points=tuple(iv_points),
        known_limitations=tuple(metadata.known_limitations),
        reproducibility=reproducibility,
    )
