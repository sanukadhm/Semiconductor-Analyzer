"""Read-only validation and analysis for generated semiconductor CSV datasets."""

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

import numpy as np

from semiconductor_analyzer.domain.models.diode import shockley_diode_current
from semiconductor_analyzer.domain.models.mosfet import (
    nmos_beta,
    nmos_drain_current,
    nmos_operating_region,
)
from semiconductor_analyzer.services.dataset_generation import (
    DATASET_COLUMNS,
    SYNTHETIC_LABEL,
    DeviceType,
)

DatasetScalar = str | int | float | None
DatasetRecord = Mapping[str, DatasetScalar]

_INTEGER_COLUMNS = {"sample_index", "random_seed"}
_NUMERIC_STATISTICS_COLUMNS = ("sample_index", "random_seed")
_FEATURE_NUMERIC_COLUMNS = (
    "saturation_current_A",
    "ideality_factor",
    "temperature_K",
    "diode_voltage_V",
    "beta_A_per_V2",
    "threshold_voltage_V",
    "electron_mobility_m2_per_V_s",
    "oxide_capacitance_F_per_m2",
    "channel_width_m",
    "channel_length_m",
    "gate_source_voltage_V",
    "drain_source_voltage_V",
    "current_A",
)
_NUMERIC_COLUMNS = _INTEGER_COLUMNS | set(_FEATURE_NUMERIC_COLUMNS)
_DIODE_FIELDS = {
    "saturation_current_A",
    "ideality_factor",
    "temperature_K",
    "diode_voltage_V",
}
_NMOS_FIELDS = {
    "beta_A_per_V2",
    "threshold_voltage_V",
    "electron_mobility_m2_per_V_s",
    "oxide_capacitance_F_per_m2",
    "channel_width_m",
    "channel_length_m",
    "gate_source_voltage_V",
    "drain_source_voltage_V",
}
_DIODE_REQUIRED = {
    "sample_index",
    "random_seed",
    *_DIODE_FIELDS,
    "current_A",
}
_NMOS_REQUIRED = {
    "sample_index",
    "random_seed",
    *_NMOS_FIELDS,
    "current_A",
}
_POSITIVE_FIELDS = {
    "saturation_current_A",
    "ideality_factor",
    "temperature_K",
    "beta_A_per_V2",
    "threshold_voltage_V",
    "electron_mobility_m2_per_V_s",
    "oxide_capacitance_F_per_m2",
    "channel_width_m",
    "channel_length_m",
}
_DEVICE_TYPES = {"diode", "nmos"}
_OPERATING_REGIONS = {"cutoff", "linear", "saturation"}
_MODEL_BY_DEVICE = {
    "diode": "shockley_ideal_diode",
    "nmos": "ideal_long_channel_nmos_square_law",
}


class DatasetValidationError(ValueError):
    """Raised when an imported CSV violates the dataset contract."""

    def __init__(self, issues: tuple[str, ...]) -> None:
        self.issues = issues
        details = "\n".join(f"- {issue}" for issue in issues)
        super().__init__(f"Dataset validation failed:\n{details}")


@dataclass(frozen=True)
class DescriptiveStatistics:
    """Descriptive values; standard deviation uses the population definition."""

    count: int
    mean: float
    standard_deviation: float
    minimum: float
    maximum: float
    median: float


@dataclass(frozen=True)
class DatasetInspection:
    """Validated, read-only records and analysis summaries for an imported CSV."""

    source_path: Path
    provenance: str
    device_types: tuple[DeviceType, ...]
    columns: tuple[str, ...]
    rows: tuple[DatasetRecord, ...]
    duplicate_row_groups: tuple[tuple[int, ...], ...]
    warnings: tuple[str, ...]
    statistics_by_device: dict[str, dict[str, DescriptiveStatistics]]
    parameter_distributions: dict[str, dict[str, DescriptiveStatistics]]
    current_distributions: dict[str, DescriptiveStatistics]
    correlations_by_device: dict[str, dict[str, dict[str, float]]]

    def filter_rows(
        self,
        device_type: DeviceType | None = None,
        operating_region: str | None = None,
    ) -> tuple[DatasetRecord, ...]:
        """Return copies of records matching optional device and region filters."""
        if device_type is not None and device_type not in _DEVICE_TYPES:
            raise ValueError("device_type must be 'diode' or 'nmos'.")
        if operating_region is not None and operating_region not in _OPERATING_REGIONS:
            raise ValueError(
                "operating_region must be cutoff, linear, or saturation."
            )
        return tuple(
            MappingProxyType(dict(row))
            for row in self.rows
            if (device_type is None or row["device_type"] == device_type)
            and (
                operating_region is None
                or (
                    row["device_type"] == "nmos"
                    and row["operating_region"] == operating_region
                )
            )
        )

    def numeric_arrays(
        self,
        device_type: DeviceType | None = None,
        operating_region: str | None = None,
    ) -> dict[str, np.ndarray]:
        """Return aligned NumPy features for future plots or downstream analysis."""
        rows = self.filter_rows(device_type, operating_region)
        if not rows:
            raise ValueError("No dataset rows match the requested filters.")
        return {
            column: np.asarray([row[column] for row in rows], dtype=np.float64)
            for column in _FEATURE_NUMERIC_COLUMNS
            if all(row[column] is not None for row in rows)
        }


def _record_issue(issues: list[str], issue: str) -> None:
    if len(issues) < 100:
        issues.append(issue)


def _parse_csv_value(
    column: str, raw_value: str | None, row_number: int, issues: list[str]
) -> DatasetScalar:
    if raw_value is None or raw_value.strip() == "":
        return None
    value = raw_value.strip()
    if column in _INTEGER_COLUMNS:
        try:
            return int(value)
        except ValueError:
            _record_issue(
                issues,
                f"Row {row_number}: {column} must be an integer, got {value!r}.",
            )
            return None
    if column in _FEATURE_NUMERIC_COLUMNS:
        try:
            number = float(value)
        except ValueError:
            _record_issue(
                issues,
                f"Row {row_number}: {column} must be numeric, got {value!r}.",
            )
            return None
        if not math.isfinite(number):
            _record_issue(
                issues, f"Row {row_number}: {column} must be finite."
            )
            return None
        return number
    return value


def _validate_record(
    row: dict[str, DatasetScalar], row_number: int, issues: list[str]
) -> None:
    for column in ("dataset_label", "device_type", "physics_model", "operating_region"):
        if row.get(column) is None:
            _record_issue(issues, f"Row {row_number}: missing {column}.")

    label = row.get("dataset_label")
    if label is not None and label != SYNTHETIC_LABEL:
        if label == "EXPERIMENTAL":
            message = (
                "EXPERIMENTAL input is not supported by this synthetic-schema "
                "importer; the source will not be relabelled."
            )
        else:
            message = f"Row {row_number}: dataset_label must be SYNTHETIC."
        _record_issue(issues, message)

    device_type = row.get("device_type")
    if device_type not in _DEVICE_TYPES:
        if device_type is not None:
            _record_issue(
                issues,
                f"Row {row_number}: unsupported device_type {device_type!r}.",
            )
        return

    if row.get("physics_model") != _MODEL_BY_DEVICE[device_type]:
        _record_issue(
            issues,
            f"Row {row_number}: physics_model is inconsistent with device_type "
            f"{device_type!r}.",
        )

    required_fields = _DIODE_REQUIRED if device_type == "diode" else _NMOS_REQUIRED
    not_applicable_fields = _NMOS_FIELDS if device_type == "diode" else _DIODE_FIELDS
    for column in required_fields:
        if row.get(column) is None:
            _record_issue(issues, f"Row {row_number}: missing required value {column}.")
    for column in not_applicable_fields:
        if row.get(column) is not None:
            _record_issue(
                issues,
                f"Row {row_number}: {column} is not applicable to {device_type}.",
            )

    for column in _POSITIVE_FIELDS:
        value = row.get(column)
        if value is not None and isinstance(value, (int, float)) and value <= 0.0:
            _record_issue(
                issues, f"Row {row_number}: {column} must be strictly positive."
            )
    for column in _INTEGER_COLUMNS:
        value = row.get(column)
        if value is not None and isinstance(value, int) and value < 0:
            _record_issue(
                issues, f"Row {row_number}: {column} must be nonnegative."
            )

    if device_type == "diode":
        if row.get("operating_region") != "not_applicable":
            _record_issue(
                issues,
                f"Row {row_number}: diode operating_region must be not_applicable.",
            )
        diode_columns = (
            "diode_voltage_V",
            "saturation_current_A",
            "ideality_factor",
            "temperature_K",
            "current_A",
        )
        if all(isinstance(row.get(column), (int, float)) for column in diode_columns):
            try:
                expected_current = shockley_diode_current(
                    row["diode_voltage_V"],
                    row["saturation_current_A"],
                    row["ideality_factor"],
                    row["temperature_K"],
                )
            except (ValueError, OverflowError) as exc:
                _record_issue(
                    issues,
                    f"Row {row_number}: Shockley-model validation failed: {exc}",
                )
            else:
                if not math.isclose(
                    row["current_A"], expected_current, rel_tol=1e-10, abs_tol=0.0
                ):
                    _record_issue(
                        issues,
                        f"Row {row_number}: current_A is inconsistent with the "
                        "Shockley model and SI inputs.",
                    )
    else:
        if row.get("drain_source_voltage_V") is not None and row[
            "drain_source_voltage_V"
        ] < 0.0:
            _record_issue(
                issues, f"Row {row_number}: drain_source_voltage_V must be nonnegative."
            )
        if row.get("operating_region") not in _OPERATING_REGIONS:
            _record_issue(
                issues,
                f"Row {row_number}: invalid NMOS operating_region.",
            )
        nmos_columns = (
            "threshold_voltage_V",
            "electron_mobility_m2_per_V_s",
            "oxide_capacitance_F_per_m2",
            "channel_width_m",
            "channel_length_m",
            "gate_source_voltage_V",
            "drain_source_voltage_V",
            "beta_A_per_V2",
            "current_A",
        )
        if all(isinstance(row.get(column), (int, float)) for column in nmos_columns):
            try:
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
            except (ValueError, OverflowError) as exc:
                _record_issue(
                    issues,
                    f"Row {row_number}: NMOS-model validation failed: {exc}",
                )
            else:
                if not math.isclose(
                    row["beta_A_per_V2"], expected_beta, rel_tol=1e-10, abs_tol=0.0
                ):
                    _record_issue(
                        issues,
                        f"Row {row_number}: beta_A_per_V2 is inconsistent with "
                        "the SI device parameters.",
                    )
                if not math.isclose(
                    row["current_A"], expected_current, rel_tol=1e-10, abs_tol=0.0
                ):
                    _record_issue(
                        issues,
                        f"Row {row_number}: current_A is inconsistent with the "
                        "NMOS model and SI inputs.",
                    )
                if row["operating_region"] != expected_region:
                    _record_issue(
                        issues,
                        f"Row {row_number}: operating_region is inconsistent with "
                        "the NMOS operating point.",
                    )


def _duplicate_groups(
    rows: list[tuple[int, dict[str, DatasetScalar]]], columns: list[str]
) -> tuple[tuple[int, ...], ...]:
    groups: dict[tuple[tuple[str, DatasetScalar], ...], list[int]] = {}
    ignored = {"sample_index", "random_seed"}
    for row_number, row in rows:
        signature = tuple(
            (column, row.get(column))
            for column in columns
            if column not in ignored
        )
        groups.setdefault(signature, []).append(row_number)
    return tuple(tuple(numbers) for numbers in groups.values() if len(numbers) > 1)


def _statistics(values: list[float]) -> DescriptiveStatistics:
    ordered = sorted(values)
    scale = max(abs(value) for value in ordered)
    normalized = np.asarray(
        [value / scale for value in ordered] if scale else ordered,
        dtype=np.float64,
    )
    mean = scale * float(np.mean(normalized)) if scale else 0.0
    standard_deviation = scale * float(np.std(normalized)) if scale else 0.0
    middle = len(ordered) // 2
    if len(ordered) % 2:
        median = ordered[middle]
    else:
        median = ordered[middle - 1] / 2.0 + ordered[middle] / 2.0
    return DescriptiveStatistics(
        count=len(ordered),
        mean=mean,
        standard_deviation=standard_deviation,
        minimum=ordered[0],
        maximum=ordered[-1],
        median=median,
    )


def _correlations(rows: tuple[DatasetRecord, ...]) -> dict[str, dict[str, float]]:
    features: dict[str, np.ndarray] = {}
    for column in _FEATURE_NUMERIC_COLUMNS:
        values = [row[column] for row in rows]
        if (
            len(values) < 2
            or any(value is None for value in values)
            or all(value == values[0] for value in values)
        ):
            continue
        features[column] = np.asarray(values, dtype=np.float64)

    centered: dict[str, np.ndarray] = {}
    norms: dict[str, float] = {}
    for column, values in features.items():
        scale = float(np.max(np.abs(values)))
        normalized = values / scale if scale else values
        normalized -= np.mean(normalized)
        norm = float(np.linalg.norm(normalized))
        if norm > 0.0 and math.isfinite(norm):
            centered[column] = normalized
            norms[column] = norm

    result: dict[str, dict[str, float]] = {}
    for left, left_values in centered.items():
        result[left] = {}
        for right, right_values in centered.items():
            correlation = float(
                np.dot(left_values, right_values) / (norms[left] * norms[right])
            )
            result[left][right] = max(-1.0, min(1.0, correlation))
    return result


def _build_summaries(
    rows: tuple[DatasetRecord, ...], device_types: tuple[DeviceType, ...]
) -> tuple[
    dict[str, dict[str, DescriptiveStatistics]],
    dict[str, dict[str, DescriptiveStatistics]],
    dict[str, DescriptiveStatistics],
    dict[str, dict[str, dict[str, float]]],
]:
    all_statistics: dict[str, dict[str, DescriptiveStatistics]] = {}
    parameter_distributions: dict[str, dict[str, DescriptiveStatistics]] = {}
    current_distributions: dict[str, DescriptiveStatistics] = {}
    correlations: dict[str, dict[str, dict[str, float]]] = {}

    for device_type in device_types:
        device_rows = tuple(row for row in rows if row["device_type"] == device_type)
        statistics: dict[str, DescriptiveStatistics] = {}
        for column in (*_NUMERIC_STATISTICS_COLUMNS, *_FEATURE_NUMERIC_COLUMNS):
            values = [
                float(row[column])
                for row in device_rows
                if isinstance(row[column], (int, float))
            ]
            if values:
                statistics[column] = _statistics(values)
        all_statistics[device_type] = statistics
        parameter_distributions[device_type] = {
            column: summary
            for column, summary in statistics.items()
            if column not in {"sample_index", "random_seed", "current_A"}
        }
        current_distributions[device_type] = statistics["current_A"]
        correlations[device_type] = _correlations(device_rows)

    return (
        all_statistics,
        parameter_distributions,
        current_distributions,
        correlations,
    )


def import_dataset_csv(path: str | Path) -> DatasetInspection:
    """Import and validate a synthetic CSV without modifying its source file.

    Additional columns are retained as strings but are not interpreted as
    numerical features. Duplicate data rows are reported and retained.
    """
    source_path = Path(path).expanduser().resolve()
    try:
        with source_path.open("r", newline="", encoding="utf-8-sig") as csv_file:
            reader = csv.DictReader(csv_file)
            headers = reader.fieldnames
            if not headers:
                raise DatasetValidationError(("CSV is missing a header row.",))
            if any(not header.strip() for header in headers):
                raise DatasetValidationError(("CSV contains an empty column name.",))
            if len(headers) != len(set(headers)):
                raise DatasetValidationError(("CSV contains duplicate column names.",))
            missing_headers = sorted(set(DATASET_COLUMNS) - set(headers))
            if missing_headers:
                raise DatasetValidationError(
                    (f"CSV is missing required columns: {', '.join(missing_headers)}.",)
                )
            raw_rows = list(reader)
    except DatasetValidationError:
        raise
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise DatasetValidationError((f"Could not read CSV: {exc}",)) from exc

    issues: list[str] = []
    parsed_rows: list[tuple[int, dict[str, DatasetScalar]]] = []
    for row_number, raw_row in enumerate(raw_rows, start=2):
        if None in raw_row:
            _record_issue(
                issues,
                f"Row {row_number}: number of values does not match the CSV header.",
            )
            continue
        parsed: dict[str, DatasetScalar] = {}
        for column in headers:
            raw_value = raw_row.get(column)
            if column in _NUMERIC_COLUMNS:
                parsed[column] = _parse_csv_value(
                    column, raw_value, row_number, issues
                )
            elif column in {
                "dataset_label",
                "device_type",
                "physics_model",
                "operating_region",
            }:
                parsed[column] = (
                    raw_value.strip()
                    if raw_value is not None and raw_value.strip()
                    else None
                )
            else:
                parsed[column] = raw_value
        _validate_record(parsed, row_number, issues)
        parsed_rows.append((row_number, parsed))

    if not raw_rows:
        _record_issue(issues, "CSV contains no data rows.")
    labels = {row.get("dataset_label") for _, row in parsed_rows}
    if len(labels) > 1:
        _record_issue(issues, "dataset_label metadata is inconsistent across rows.")
    if issues:
        raise DatasetValidationError(tuple(issues))

    duplicate_groups = _duplicate_groups(parsed_rows, headers)
    warnings = tuple(
        "Duplicate data rows at CSV lines "
        + ", ".join(str(number) for number in group)
        + "; duplicate rows are retained in summaries."
        for group in duplicate_groups
    )
    rows = tuple(MappingProxyType(row) for _, row in parsed_rows)
    device_types = tuple(
        device_type
        for device_type in ("diode", "nmos")
        if any(row["device_type"] == device_type for row in rows)
    )
    (
        statistics_by_device,
        parameter_distributions,
        current_distributions,
        correlations_by_device,
    ) = _build_summaries(rows, device_types)

    return DatasetInspection(
        source_path=source_path,
        provenance=SYNTHETIC_LABEL,
        device_types=device_types,
        columns=tuple(headers),
        rows=rows,
        duplicate_row_groups=duplicate_groups,
        warnings=warnings,
        statistics_by_device=statistics_by_device,
        parameter_distributions=parameter_distributions,
        current_distributions=current_distributions,
        correlations_by_device=correlations_by_device,
    )
