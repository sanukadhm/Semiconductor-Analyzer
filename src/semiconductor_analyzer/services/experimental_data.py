"""Read-only import, inspection, and guarded model comparison for experiments."""

import csv
import math
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Mapping
from urllib.parse import urlsplit

import numpy as np

from semiconductor_analyzer.domain.models.diode import shockley_diode_current
from semiconductor_analyzer.domain.models.mosfet import nmos_drain_current

MetadataScalar = str | int | float | bool | None
DeviceModel = str
_MISSING_VALUES = {"", "na", "n/a", "null", "none"}


class ExperimentalDataError(ValueError):
    """Raised when an experimental dataset cannot be safely inspected."""


class ProvenanceStatus(str, Enum):
    EXPERIMENTAL = "EXPERIMENTAL"
    PROCESSED_EXPERIMENTAL = "PROCESSED_EXPERIMENTAL"
    UNVERIFIED = "UNVERIFIED"


class ColumnKind(str, Enum):
    NUMERIC = "numeric"
    TEXT = "text"
    MIXED = "mixed"
    EMPTY = "empty"


class ComparisonStatus(str, Enum):
    COMPARABLE = "comparable"
    EXPLORATORY = "exploratory"
    INCOMPATIBLE = "incompatible"


@dataclass(frozen=True)
class ExperimentalDatasetMetadata:
    """Explicit source and measurement metadata; unknown fields stay unknown."""

    dataset_name: str
    provenance_status: ProvenanceStatus | str
    source: str | None = None
    source_url: str | None = None
    publication_doi: str | None = None
    license: str | None = None
    device_type: str | None = None
    semiconductor_material: str | None = None
    device_id_column: str | None = None
    measurement_variables: Mapping[str, str] = field(default_factory=dict)
    units: Mapping[str, str] = field(default_factory=dict)
    measurement_conditions: Mapping[str, MetadataScalar] = field(
        default_factory=dict
    )
    column_roles: Mapping[str, str] = field(default_factory=dict)
    model_parameters: Mapping[str, MetadataScalar] = field(default_factory=dict)
    known_limitations: tuple[str, ...] = ()
    additional_metadata: Mapping[str, MetadataScalar] = field(default_factory=dict)

    def __post_init__(self) -> None:
        dataset_name = _required_text(self.dataset_name, "dataset_name")
        try:
            status = ProvenanceStatus(self.provenance_status)
        except ValueError as exc:
            if str(self.provenance_status).upper() == "SYNTHETIC":
                raise ValueError(
                    "Synthetic provenance cannot be used in the experimental "
                    "data pathway."
                ) from exc
            raise ValueError(
                "provenance_status must be EXPERIMENTAL, "
                "PROCESSED_EXPERIMENTAL, or UNVERIFIED."
            ) from exc

        source = _optional_text(self.source, "source")
        source_url = _optional_text(self.source_url, "source_url")
        if source_url is not None:
            parsed_url = urlsplit(source_url)
            if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
                raise ValueError("source_url must be an absolute HTTP(S) URL.")

        object.__setattr__(self, "dataset_name", dataset_name)
        object.__setattr__(self, "provenance_status", status)
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "source_url", source_url)
        for name in (
            "publication_doi",
            "license",
            "device_type",
            "semiconductor_material",
            "device_id_column",
        ):
            object.__setattr__(self, name, _optional_text(getattr(self, name), name))

        object.__setattr__(
            self,
            "measurement_variables",
            _freeze_text_mapping(self.measurement_variables, "measurement_variables"),
        )
        object.__setattr__(self, "units", _freeze_text_mapping(self.units, "units"))
        object.__setattr__(
            self,
            "column_roles",
            _freeze_text_mapping(self.column_roles, "column_roles"),
        )
        object.__setattr__(
            self,
            "measurement_conditions",
            _freeze_scalar_mapping(
                self.measurement_conditions, "measurement_conditions"
            ),
        )
        object.__setattr__(
            self,
            "model_parameters",
            _freeze_scalar_mapping(self.model_parameters, "model_parameters"),
        )
        object.__setattr__(
            self,
            "additional_metadata",
            _freeze_scalar_mapping(self.additional_metadata, "additional_metadata"),
        )
        object.__setattr__(
            self,
            "known_limitations",
            _freeze_text_sequence(self.known_limitations, "known_limitations"),
        )


@dataclass(frozen=True)
class NumericStatistics:
    count: int
    mean: float
    standard_deviation: float
    minimum: float
    maximum: float
    median: float


@dataclass(frozen=True)
class ColumnInspection:
    name: str
    kind: ColumnKind
    unit: str | None
    nonmissing_count: int
    missing_count: int
    numeric_count: int
    invalid_count: int
    statistics: NumericStatistics | None


@dataclass(frozen=True)
class DatasetSummary:
    record_count: int
    column_count: int
    numeric_column_count: int
    mixed_column_count: int
    missing_cell_count: int
    invalid_value_count: int


@dataclass(frozen=True)
class ExperimentalDataset:
    """Immutable imported records plus inspections; raw CSV values are retained."""

    source_path: Path
    metadata: ExperimentalDatasetMetadata
    delimiter: str
    encoding: str
    decimal_separator: str
    columns: tuple[str, ...]
    rows: tuple[Mapping[str, str], ...]
    column_inspections: Mapping[str, ColumnInspection]
    numeric_values: Mapping[str, tuple[float | None, ...]]
    duplicate_record_groups: tuple[tuple[int, ...], ...]
    warnings: tuple[str, ...]

    @property
    def record_count(self) -> int:
        return len(self.rows)

    @property
    def summary(self) -> DatasetSummary:
        inspections = tuple(self.column_inspections.values())
        return DatasetSummary(
            record_count=self.record_count,
            column_count=len(self.columns),
            numeric_column_count=sum(
                inspection.kind is ColumnKind.NUMERIC for inspection in inspections
            ),
            mixed_column_count=sum(
                inspection.kind is ColumnKind.MIXED for inspection in inspections
            ),
            missing_cell_count=sum(
                inspection.missing_count for inspection in inspections
            ),
            invalid_value_count=sum(
                inspection.invalid_count for inspection in inspections
            ),
        )

    def numeric_array(self, column: str) -> np.ndarray:
        """Return a read-only float array; missing/invalid cells are NaN."""
        try:
            values = self.numeric_values[column]
        except KeyError as exc:
            raise ValueError(f"{column!r} is not an identified numeric column.") from exc
        array = np.asarray(
            [np.nan if value is None else value for value in values],
            dtype=np.float64,
        )
        array.setflags(write=False)
        return array


@dataclass(frozen=True)
class IVPlotData:
    """Visualization-ready points using the source units without conversion."""

    x_column: str
    y_column: str
    x_unit: str | None
    y_unit: str | None
    x_values: tuple[float, ...]
    y_values: tuple[float, ...]
    omitted_record_count: int
    record_indices: tuple[int, ...]
    excluded_record_indices: tuple[int, ...]


@dataclass(frozen=True)
class ModelComparisonAssessment:
    model: str
    status: ComparisonStatus
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class PhysicsComparison:
    """Measured/model currents; a comparison is not experimental validation."""

    model: str
    measured_current_a: tuple[float, ...]
    predicted_current_a: tuple[float, ...]
    residual_current_a: tuple[float, ...]
    status: ComparisonStatus = ComparisonStatus.COMPARABLE


_EXPECTED_UNITS = {
    "diode_voltage_V": "V",
    "current_A": "A",
    "temperature_K": "K",
    "saturation_current_A": "A",
    "ideality_factor": "1",
    "gate_source_voltage_V": "V",
    "drain_source_voltage_V": "V",
    "threshold_voltage_V": "V",
    "electron_mobility_m2_per_V_s": "m^2/(V s)",
    "oxide_capacitance_F_per_m2": "F/m^2",
    "channel_width_m": "m",
    "channel_length_m": "m",
}

_MODEL_FIELDS = {
    "diode": (
        "diode_voltage_V",
        "current_A",
        "temperature_K",
        "saturation_current_A",
        "ideality_factor",
    ),
    "nmos": (
        "gate_source_voltage_V",
        "drain_source_voltage_V",
        "current_A",
        "temperature_K",
        "threshold_voltage_V",
        "electron_mobility_m2_per_V_s",
        "oxide_capacitance_F_per_m2",
        "channel_width_m",
        "channel_length_m",
    ),
}

_MEASURED_COLUMNS = {
    "diode": {"diode_voltage_V", "current_A"},
    "nmos": {"gate_source_voltage_V", "drain_source_voltage_V", "current_A"},
}

_POSITIVE_MODEL_FIELDS = {
    "temperature_K",
    "saturation_current_A",
    "ideality_factor",
    "threshold_voltage_V",
    "electron_mobility_m2_per_V_s",
    "oxide_capacitance_F_per_m2",
    "channel_width_m",
    "channel_length_m",
}


def _required_text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _optional_text(value: str | None, name: str) -> str | None:
    if value is None:
        return None
    return _required_text(value, name)


def _freeze_text_mapping(
    values: Mapping[str, str], name: str
) -> Mapping[str, str]:
    if not isinstance(values, Mapping):
        raise ValueError(f"{name} must be a mapping of strings.")
    copied: dict[str, str] = {}
    for key, value in values.items():
        copied[_required_text(key, f"{name} key")] = _required_text(
            value, f"{name}[{key!r}]"
        )
    return MappingProxyType(copied)


def _freeze_scalar_mapping(
    values: Mapping[str, MetadataScalar], name: str
) -> Mapping[str, MetadataScalar]:
    if not isinstance(values, Mapping):
        raise ValueError(f"{name} must be a mapping of scalar values.")
    copied: dict[str, MetadataScalar] = {}
    for key, value in values.items():
        key = _required_text(key, f"{name} key")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"{name}[{key!r}] must be finite.")
        if value is not None and not isinstance(value, (str, int, float, bool)):
            raise ValueError(f"{name}[{key!r}] must be a scalar value.")
        copied[key] = value
    return MappingProxyType(copied)


def _freeze_text_sequence(values: tuple[str, ...], name: str) -> tuple[str, ...]:
    if isinstance(values, str):
        raise ValueError(f"{name} must be a sequence of strings.")
    try:
        return tuple(_required_text(value, name) for value in values)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence of strings.") from exc


def _is_missing(value: str) -> bool:
    return value.strip().casefold() in _MISSING_VALUES


def _parse_number(value: str, decimal_separator: str) -> float:
    token = value.strip()
    if decimal_separator == ",":
        if "." in token:
            raise ValueError("mixed decimal conventions")
        token = token.replace(",", ".")
    elif "," in token:
        raise ValueError("unexpected comma decimal/group separator")
    return float(token)


def _statistics(column: str, values: list[float]) -> NumericStatistics:
    array = np.asarray(values, dtype=np.float64)
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            result = NumericStatistics(
                count=int(array.size),
                mean=float(np.mean(array)),
                standard_deviation=float(np.std(array, ddof=0)),
                minimum=float(np.min(array)),
                maximum=float(np.max(array)),
                median=float(np.median(array)),
            )
    except FloatingPointError as exc:
        raise ExperimentalDataError(
            f"Statistics exceed the numeric range for column {column!r}."
        ) from exc
    if not all(
        math.isfinite(value)
        for value in (
            result.mean,
            result.standard_deviation,
            result.minimum,
            result.maximum,
            result.median,
        )
    ):
        raise ExperimentalDataError(
            f"Statistics exceed the numeric range for column {column!r}."
        )
    return result


def _inspect_column(
    column: str,
    rows: tuple[Mapping[str, str], ...],
    unit: str | None,
    expected_numeric: bool,
    decimal_separator: str,
) -> tuple[ColumnInspection, tuple[float | None, ...] | None]:
    raw_values = [row[column] for row in rows]
    missing_count = sum(_is_missing(value) for value in raw_values)
    nonmissing = [value for value in raw_values if not _is_missing(value)]
    numeric_values: list[float | None] = []
    finite_values: list[float] = []
    numeric_token_count = 0
    non_numeric_count = 0
    nonfinite_count = 0

    for value in raw_values:
        if _is_missing(value):
            numeric_values.append(None)
            continue
        try:
            number = _parse_number(value, decimal_separator)
        except ValueError:
            numeric_values.append(None)
            non_numeric_count += 1
            continue
        numeric_token_count += 1
        if not math.isfinite(number):
            numeric_values.append(None)
            nonfinite_count += 1
        else:
            numeric_values.append(number)
            finite_values.append(number)

    if not nonmissing:
        kind = ColumnKind.EMPTY
    elif numeric_token_count == 0:
        kind = ColumnKind.MIXED if expected_numeric else ColumnKind.TEXT
    elif non_numeric_count:
        kind = ColumnKind.MIXED
    else:
        kind = ColumnKind.NUMERIC

    invalid_count = nonfinite_count
    if numeric_token_count or expected_numeric:
        invalid_count += non_numeric_count
    inspection = ColumnInspection(
        name=column,
        kind=kind,
        unit=unit,
        nonmissing_count=len(nonmissing),
        missing_count=missing_count,
        numeric_count=len(finite_values),
        invalid_count=invalid_count,
        statistics=_statistics(column, finite_values) if finite_values else None,
    )
    parsed_values = (
        tuple(numeric_values) if numeric_token_count or expected_numeric else None
    )
    return inspection, parsed_values


def _find_duplicate_record_groups(
    rows: tuple[Mapping[str, str], ...], columns: tuple[str, ...]
) -> tuple[tuple[int, ...], ...]:
    records: dict[tuple[str, ...], list[int]] = {}
    for record_index, row in enumerate(rows, start=1):
        key = tuple(row[column] for column in columns)
        records.setdefault(key, []).append(record_index)
    return tuple(
        tuple(indices)
        for indices in records.values()
        if len(indices) > 1
    )


def import_experimental_csv(
    path: str | Path,
    metadata: ExperimentalDatasetMetadata,
    *,
    delimiter: str = ",",
    encoding: str = "utf-8-sig",
    decimal_separator: str = ".",
) -> ExperimentalDataset:
    """Inspect a CSV without modifying it or assigning a synthetic label.

    Blank cells and the tokens ``NA``, ``N/A``, ``NULL``, and ``NONE`` are
    treated as missing. Non-finite numeric tokens are counted as invalid.
    Raw cell text is retained in ``rows``. Delimiter, encoding, and decimal
    separator are explicit to avoid guessing and silently reinterpreting data.
    """
    if not isinstance(metadata, ExperimentalDatasetMetadata):
        raise TypeError("metadata must be ExperimentalDatasetMetadata.")
    if (
        not isinstance(delimiter, str)
        or len(delimiter) != 1
        or delimiter in {'"', "\r", "\n"}
    ):
        raise ValueError("delimiter must be one character other than quote/newline.")
    if not isinstance(encoding, str) or not encoding.strip():
        raise ValueError("encoding must be a non-empty codec name.")
    if not isinstance(decimal_separator, str) or decimal_separator not in {".", ","}:
        raise ValueError("decimal_separator must be '.' or ','.")
    source_path = Path(path)
    try:
        if not source_path.is_file():
            raise ExperimentalDataError(f"CSV file does not exist: {source_path}")
        with source_path.open("r", newline="", encoding=encoding) as file:
            reader = csv.reader(file, delimiter=delimiter, strict=True)
            try:
                headers = next(reader)
            except StopIteration as exc:
                raise ExperimentalDataError("CSV file is empty.") from exc
            if not headers or any(not header.strip() for header in headers):
                raise ExperimentalDataError(
                    "CSV header must contain non-empty column names."
                )
            normalized_headers = tuple(header.strip() for header in headers)
            if len(set(normalized_headers)) != len(normalized_headers):
                raise ExperimentalDataError("CSV contains duplicate column names.")

            columns = tuple(headers)
            rows: list[Mapping[str, str]] = []
            warnings: list[str] = []
            for row_number, values in enumerate(reader, start=2):
                if len(values) > len(columns):
                    raise ExperimentalDataError(
                        f"CSV row {row_number} has more fields than the header."
                    )
                if len(values) < len(columns):
                    warnings.append(
                        f"CSV row {row_number} has {len(values)} fields; "
                        f"padded {len(columns) - len(values)} trailing cells as missing."
                    )
                    values.extend([""] * (len(columns) - len(values)))
                rows.append(
                    MappingProxyType(dict(zip(columns, values, strict=True)))
                )
    except ExperimentalDataError:
        raise
    except (OSError, UnicodeError, LookupError, csv.Error) as exc:
        raise ExperimentalDataError(f"Could not read CSV file: {exc}") from exc

    if not rows:
        raise ExperimentalDataError("CSV contains a header but no measurement rows.")
    dataset_label_columns = tuple(
        column for column in columns if column.strip().casefold() == "dataset_label"
    )
    if dataset_label_columns and any(
        row[column].strip().upper() == "SYNTHETIC"
        for row in rows
        for column in dataset_label_columns
    ):
        raise ExperimentalDataError(
            "SYNTHETIC-labelled data cannot enter the experimental data pathway."
        )

    if (
        metadata.device_id_column is not None
        and metadata.device_id_column not in columns
    ):
        warnings.append(
            f"device_id_column {metadata.device_id_column!r} is not present in the CSV."
        )

    inspections: dict[str, ColumnInspection] = {}
    numeric_values: dict[str, tuple[float | None, ...]] = {}
    immutable_rows = tuple(rows)
    for column in columns:
        inspection, parsed_values = _inspect_column(
            column,
            immutable_rows,
            metadata.units.get(column),
            expected_numeric=column in metadata.column_roles.values(),
            decimal_separator=decimal_separator,
        )
        inspections[column] = inspection
        if parsed_values is not None:
            numeric_values[column] = parsed_values

    duplicate_record_groups = _find_duplicate_record_groups(
        immutable_rows, columns
    )
    warnings.extend(
        "Exact duplicate data records at indices "
        + ", ".join(str(index) for index in group)
        + "; all records are retained."
        for group in duplicate_record_groups
    )

    return ExperimentalDataset(
        source_path=source_path.resolve(),
        metadata=metadata,
        delimiter=delimiter,
        encoding=encoding,
        decimal_separator=decimal_separator,
        columns=columns,
        rows=immutable_rows,
        column_inspections=MappingProxyType(inspections),
        numeric_values=MappingProxyType(numeric_values),
        duplicate_record_groups=duplicate_record_groups,
        warnings=tuple(warnings),
    )


def prepare_iv_plot_data(
    dataset: ExperimentalDataset,
    voltage_column: str,
    current_column: str,
) -> IVPlotData:
    """Prepare explicitly selected numeric columns for a visualization.

    No column-name inference or unit conversion is performed. Rows with
    missing, invalid, or non-numeric values on either axis are omitted and
    counted.
    """
    if voltage_column == current_column:
        raise ValueError("Voltage and current columns must be different.")
    for column in (voltage_column, current_column):
        inspection = dataset.column_inspections.get(column)
        if inspection is None:
            raise ValueError(f"Unknown CSV column {column!r}.")
        if column not in dataset.numeric_values:
            raise ValueError(
                f"Column {column!r} has no numeric values and cannot be plotted."
            )

    x_values = dataset.numeric_values[voltage_column]
    y_values = dataset.numeric_values[current_column]
    paired_x: list[float] = []
    paired_y: list[float] = []
    record_indices: list[int] = []
    excluded_record_indices: list[int] = []
    for record_index, (x_value, y_value) in enumerate(
        zip(x_values, y_values, strict=True), start=1
    ):
        if x_value is None or y_value is None:
            excluded_record_indices.append(record_index)
        else:
            paired_x.append(x_value)
            paired_y.append(y_value)
            record_indices.append(record_index)
    return IVPlotData(
        x_column=voltage_column,
        y_column=current_column,
        x_unit=dataset.metadata.units.get(voltage_column),
        y_unit=dataset.metadata.units.get(current_column),
        x_values=tuple(paired_x),
        y_values=tuple(paired_y),
        omitted_record_count=len(excluded_record_indices),
        record_indices=tuple(record_indices),
        excluded_record_indices=tuple(excluded_record_indices),
    )


def _resolve_comparison_values(
    dataset: ExperimentalDataset, field_name: str
) -> tuple[float, ...] | None:
    column = dataset.metadata.column_roles.get(field_name)
    if column is not None:
        inspection = dataset.column_inspections.get(column)
        if inspection is None:
            return None
        if inspection.kind is not ColumnKind.NUMERIC:
            return None
        values = dataset.numeric_values[column]
        if any(value is None for value in values):
            return None
        return tuple(value for value in values if value is not None)

    fixed_value: MetadataScalar | None = None
    if field_name == "temperature_K":
        fixed_value = dataset.metadata.measurement_conditions.get(field_name)
    elif field_name in dataset.metadata.model_parameters:
        fixed_value = dataset.metadata.model_parameters[field_name]
    elif field_name in dataset.metadata.measurement_conditions:
        fixed_value = dataset.metadata.measurement_conditions[field_name]
    if isinstance(fixed_value, bool) or not isinstance(fixed_value, (int, float)):
        return None
    numeric_value = float(fixed_value)
    if not math.isfinite(numeric_value):
        return None
    return (numeric_value,) * dataset.record_count


def assess_model_comparison(
    dataset: ExperimentalDataset, model: DeviceModel
) -> ModelComparisonAssessment:
    """Assess whether explicitly mapped SI inputs support a model comparison.

    COMPARABLE means the documented inputs can be passed to the existing
    equation; it does not mean the model is experimentally validated.
    """
    if model not in _MODEL_FIELDS:
        raise ValueError("model must be 'diode' or 'nmos'.")
    reasons: list[str] = []
    if dataset.metadata.device_type != model:
        return ModelComparisonAssessment(
            model,
            ComparisonStatus.INCOMPATIBLE,
            (f"Metadata device_type must be exactly {model!r}.",),
        )

    required_columns = _MEASURED_COLUMNS[model]
    for field_name in _MODEL_FIELDS[model]:
        column = dataset.metadata.column_roles.get(field_name)
        if field_name in required_columns and column is None:
            reasons.append(f"No measured-column mapping is provided for {field_name}.")
            continue
        values = _resolve_comparison_values(dataset, field_name)
        if values is None:
            reasons.append(
                f"{field_name} is missing, non-numeric, incomplete, or not mapped."
            )
            continue

        if field_name in _POSITIVE_MODEL_FIELDS and any(
            value <= 0.0 for value in values
        ):
            reasons.append(f"{field_name} must be positive for the selected model.")
        if field_name == "drain_source_voltage_V" and any(
            value < 0.0 for value in values
        ):
            reasons.append("drain_source_voltage_V must be nonnegative for NMOS.")

        expected_unit = _EXPECTED_UNITS[field_name]
        unit_key = column if column is not None else field_name
        if dataset.metadata.units.get(unit_key) != expected_unit:
            reasons.append(
                f"{field_name} requires explicit unit {expected_unit!r}; "
                f"got {dataset.metadata.units.get(unit_key)!r}."
            )

    if dataset.metadata.provenance_status is ProvenanceStatus.UNVERIFIED:
        reasons.append("Dataset provenance is UNVERIFIED.")
    if not dataset.metadata.source and not dataset.metadata.source_url:
        reasons.append("Dataset source is not recorded.")

    has_mapped_axes = all(
        dataset.metadata.column_roles.get(field_name) is not None
        for field_name in required_columns
    )
    if not has_mapped_axes:
        status = ComparisonStatus.INCOMPATIBLE
    elif reasons:
        status = ComparisonStatus.EXPLORATORY
    else:
        status = ComparisonStatus.COMPARABLE
    return ModelComparisonAssessment(model, status, tuple(reasons))


def compare_with_model(
    dataset: ExperimentalDataset, model: DeviceModel
) -> PhysicsComparison:
    """Compare measured current with an existing model when inputs are complete."""
    assessment = assess_model_comparison(dataset, model)
    if assessment.status is not ComparisonStatus.COMPARABLE:
        detail = "; ".join(assessment.reasons) or "measurement inputs are incompatible"
        raise ExperimentalDataError(
            f"{model} model comparison is not permitted: {detail}"
        )

    inputs = {
        field_name: _resolve_comparison_values(dataset, field_name)
        for field_name in _MODEL_FIELDS[model]
    }
    if any(values is None for values in inputs.values()):
        raise ExperimentalDataError(
            "Model-comparison inputs changed or became incomplete after assessment."
        )

    resolved = {
        field_name: values
        for field_name, values in inputs.items()
        if values is not None
    }
    measured_current = resolved["current_A"]
    predicted: list[float] = []
    for row_index in range(dataset.record_count):
        value = lambda field: resolved[field][row_index]
        if model == "diode":
            current = shockley_diode_current(
                value("diode_voltage_V"),
                value("saturation_current_A"),
                value("ideality_factor"),
                value("temperature_K"),
            )
        else:
            current = nmos_drain_current(
                value("gate_source_voltage_V"),
                value("drain_source_voltage_V"),
                value("threshold_voltage_V"),
                value("electron_mobility_m2_per_V_s"),
                value("oxide_capacitance_F_per_m2"),
                value("channel_width_m"),
                value("channel_length_m"),
            )
        predicted.append(float(current))

    residuals = tuple(
        measured - expected
        for measured, expected in zip(measured_current, predicted, strict=True)
    )
    if not all(math.isfinite(value) for value in residuals):
        raise ExperimentalDataError("Current residuals exceed the numeric range.")
    return PhysicsComparison(
        model=model,
        measured_current_a=tuple(measured_current),
        predicted_current_a=tuple(predicted),
        residual_current_a=residuals,
    )
