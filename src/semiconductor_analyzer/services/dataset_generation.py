"""Reproducible, model-derived synthetic semiconductor datasets."""

import csv
import math
from dataclasses import dataclass
from numbers import Integral
from pathlib import Path
from typing import Literal

import numpy as np

from semiconductor_analyzer.domain.models.diode import shockley_diode_current
from semiconductor_analyzer.domain.models.mosfet import (
    nmos_beta,
    nmos_drain_current,
    nmos_operating_region,
)

SamplingDistribution = Literal["uniform", "log_uniform"]
DeviceType = Literal["diode", "nmos"]
DatasetValue = str | int | float
DatasetRow = dict[str, DatasetValue]

SYNTHETIC_LABEL = "SYNTHETIC"
DATASET_COLUMNS = (
    "dataset_label",
    "sample_index",
    "device_type",
    "physics_model",
    "random_seed",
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
    "operating_region",
)


@dataclass(frozen=True)
class NumericRange:
    """Finite sampling interval, using uniform or log-uniform draws."""

    minimum: float
    maximum: float
    distribution: SamplingDistribution = "uniform"

    def __post_init__(self) -> None:
        try:
            minimum = float(self.minimum)
            maximum = float(self.maximum)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Range limits must be finite numbers.") from exc
        if not math.isfinite(minimum) or not math.isfinite(maximum):
            raise ValueError("Range limits must be finite numbers.")
        if minimum > maximum:
            raise ValueError("Range minimum must not exceed its maximum.")
        if self.distribution not in ("uniform", "log_uniform"):
            raise ValueError("Distribution must be 'uniform' or 'log_uniform'.")
        if self.distribution == "log_uniform" and minimum <= 0.0:
            raise ValueError("Log-uniform ranges must be strictly positive.")
        object.__setattr__(self, "minimum", minimum)
        object.__setattr__(self, "maximum", maximum)

    def sample(self, rng: np.random.Generator, size: int) -> np.ndarray:
        """Draw values from this interval using the configured distribution."""
        unit_samples = rng.random(size)
        if self.distribution == "log_uniform":
            log_minimum = math.log(self.minimum)
            log_maximum = math.log(self.maximum)
            return np.exp(
                (1.0 - unit_samples) * log_minimum + unit_samples * log_maximum
            )
        return (
            (1.0 - unit_samples) * self.minimum
            + unit_samples * self.maximum
        )


def _validate_sample_count_and_seed(sample_count: int, random_seed: int) -> None:
    if isinstance(sample_count, bool) or not isinstance(sample_count, Integral):
        raise ValueError("sample_count must be a positive integer.")
    if sample_count < 1:
        raise ValueError("sample_count must be a positive integer.")
    if isinstance(random_seed, bool) or not isinstance(random_seed, Integral):
        raise ValueError("random_seed must be a nonnegative integer.")
    if random_seed < 0:
        raise ValueError("random_seed must be a nonnegative integer.")


def _validate_positive_range(value_range: NumericRange, name: str) -> None:
    if not isinstance(value_range, NumericRange):
        raise ValueError(f"{name} must be a NumericRange.")
    if value_range.minimum <= 0.0:
        raise ValueError(f"{name} range must be strictly positive.")


@dataclass(frozen=True)
class DiodeDatasetConfig:
    """Parameter ranges and sample count for Shockley diode data."""

    sample_count: int
    random_seed: int
    saturation_current_a: NumericRange
    ideality_factor: NumericRange
    temperature_k: NumericRange
    voltage_v: NumericRange

    def __post_init__(self) -> None:
        _validate_sample_count_and_seed(self.sample_count, self.random_seed)
        _validate_positive_range(self.saturation_current_a, "saturation_current_a")
        _validate_positive_range(self.ideality_factor, "ideality_factor")
        _validate_positive_range(self.temperature_k, "temperature_k")
        if not isinstance(self.voltage_v, NumericRange):
            raise ValueError("voltage_v must be a NumericRange.")


@dataclass(frozen=True)
class NmosDatasetConfig:
    """Parameter and operating-condition ranges for long-channel NMOS data."""

    sample_count: int
    random_seed: int
    threshold_voltage_v: NumericRange
    electron_mobility_m2_per_v_s: NumericRange
    oxide_capacitance_f_per_m2: NumericRange
    channel_width_m: NumericRange
    channel_length_m: NumericRange
    gate_source_voltage_v: NumericRange
    drain_source_voltage_v: NumericRange

    def __post_init__(self) -> None:
        _validate_sample_count_and_seed(self.sample_count, self.random_seed)
        _validate_positive_range(self.threshold_voltage_v, "threshold_voltage_v")
        _validate_positive_range(
            self.electron_mobility_m2_per_v_s, "electron_mobility_m2_per_v_s"
        )
        _validate_positive_range(
            self.oxide_capacitance_f_per_m2, "oxide_capacitance_f_per_m2"
        )
        _validate_positive_range(self.channel_width_m, "channel_width_m")
        _validate_positive_range(self.channel_length_m, "channel_length_m")
        if not isinstance(self.gate_source_voltage_v, NumericRange):
            raise ValueError("gate_source_voltage_v must be a NumericRange.")
        if not isinstance(self.drain_source_voltage_v, NumericRange):
            raise ValueError("drain_source_voltage_v must be a NumericRange.")
        if self.drain_source_voltage_v.minimum < 0.0:
            raise ValueError("drain_source_voltage_v range must be nonnegative.")


@dataclass(frozen=True)
class SyntheticDataset:
    """Rows generated by a physics model and labelled as synthetic."""

    device_type: DeviceType
    random_seed: int
    rows: tuple[DatasetRow, ...]

    @property
    def label(self) -> str:
        return SYNTHETIC_LABEL

    @property
    def columns(self) -> tuple[str, ...]:
        return DATASET_COLUMNS

    def export_csv(self, path: str | Path) -> None:
        """Export rows with SI units encoded in the column names."""
        with Path(path).open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=self.columns)
            writer.writeheader()
            writer.writerows(self.rows)


def _new_row(
    sample_index: int,
    device_type: DeviceType,
    physics_model: str,
    random_seed: int,
) -> DatasetRow:
    row: DatasetRow = {column: "" for column in DATASET_COLUMNS}
    row.update(
        {
            "dataset_label": SYNTHETIC_LABEL,
            "sample_index": sample_index,
            "device_type": device_type,
            "physics_model": physics_model,
            "random_seed": random_seed,
        }
    )
    return row


def generate_diode_dataset(config: DiodeDatasetConfig) -> SyntheticDataset:
    """Generate labelled rows with currents computed by the Shockley model."""
    rng = np.random.default_rng(config.random_seed)
    saturation_currents = config.saturation_current_a.sample(rng, config.sample_count)
    ideality_factors = config.ideality_factor.sample(rng, config.sample_count)
    temperatures = config.temperature_k.sample(rng, config.sample_count)
    voltages = config.voltage_v.sample(rng, config.sample_count)
    rows: list[DatasetRow] = []

    for index in range(config.sample_count):
        saturation_current = float(saturation_currents[index])
        ideality_factor = float(ideality_factors[index])
        temperature = float(temperatures[index])
        voltage = float(voltages[index])
        current = shockley_diode_current(
            voltage, saturation_current, ideality_factor, temperature
        )
        row = _new_row(index, "diode", "shockley_ideal_diode", config.random_seed)
        row.update(
            {
                "saturation_current_A": saturation_current,
                "ideality_factor": ideality_factor,
                "temperature_K": temperature,
                "diode_voltage_V": voltage,
                "current_A": current,
                "operating_region": "not_applicable",
            }
        )
        rows.append(row)

    return SyntheticDataset("diode", config.random_seed, tuple(rows))


def generate_nmos_dataset(config: NmosDatasetConfig) -> SyntheticDataset:
    """Generate labelled rows with currents computed by the NMOS domain model."""
    rng = np.random.default_rng(config.random_seed)
    thresholds = config.threshold_voltage_v.sample(rng, config.sample_count)
    mobilities = config.electron_mobility_m2_per_v_s.sample(rng, config.sample_count)
    oxide_capacitances = config.oxide_capacitance_f_per_m2.sample(
        rng, config.sample_count
    )
    widths = config.channel_width_m.sample(rng, config.sample_count)
    lengths = config.channel_length_m.sample(rng, config.sample_count)
    gate_voltages = config.gate_source_voltage_v.sample(rng, config.sample_count)
    drain_voltages = config.drain_source_voltage_v.sample(rng, config.sample_count)
    rows: list[DatasetRow] = []

    for index in range(config.sample_count):
        threshold = float(thresholds[index])
        mobility = float(mobilities[index])
        oxide_capacitance = float(oxide_capacitances[index])
        width = float(widths[index])
        length = float(lengths[index])
        gate_voltage = float(gate_voltages[index])
        drain_voltage = float(drain_voltages[index])
        beta = nmos_beta(mobility, oxide_capacitance, width, length)
        current = nmos_drain_current(
            gate_voltage,
            drain_voltage,
            threshold,
            mobility,
            oxide_capacitance,
            width,
            length,
        )
        region = nmos_operating_region(gate_voltage, drain_voltage, threshold)
        row = _new_row(
            index, "nmos", "ideal_long_channel_nmos_square_law", config.random_seed
        )
        row.update(
            {
                "beta_A_per_V2": beta,
                "threshold_voltage_V": threshold,
                "electron_mobility_m2_per_V_s": mobility,
                "oxide_capacitance_F_per_m2": oxide_capacitance,
                "channel_width_m": width,
                "channel_length_m": length,
                "gate_source_voltage_V": gate_voltage,
                "drain_source_voltage_V": drain_voltage,
                "current_A": current,
                "operating_region": region,
            }
        )
        rows.append(row)

    return SyntheticDataset("nmos", config.random_seed, tuple(rows))
