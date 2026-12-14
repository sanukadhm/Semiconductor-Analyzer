"""Focused pilot workflow for the 1N4004 forward I-V archive."""

from dataclasses import dataclass
from pathlib import Path
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from semiconductor_analyzer.services.experimental_data import (
    ComparisonStatus,
    ExperimentalDataset,
    ExperimentalDatasetMetadata,
    ProvenanceStatus,
    assess_model_comparison,
    import_experimental_csv,
    prepare_iv_plot_data,
)


PILOT_REPOSITORY = "diode-iv-measurements-main"
PILOT_FILENAME = "1n4004_forward.csv"
PILOT_INSTRUMENT = "Rohde & Schwarz NGU411"
PILOT_DATA_LICENSE = "CC BY 4.0"
PILOT_CODE_LICENSE = "MIT"


@dataclass(frozen=True)
class PilotInspection:
    record_count: int
    valid_record_count: int
    invalid_record_indices: tuple[int, ...]
    measured_voltage_range_v: tuple[float, float]
    measured_current_range_a: tuple[float, float]
    exact_duplicate_groups: tuple[tuple[int, ...], ...]
    duplicate_measured_voltage_groups: tuple[tuple[int, ...], ...]
    nonmonotonic_voltage_indices: tuple[int, ...]
    nonmonotonic_current_indices: tuple[int, ...]
    high_current_plateau_indices: tuple[int, ...]
    comparison_status: ComparisonStatus
    comparison_reasons: tuple[str, ...]


def pilot_metadata() -> ExperimentalDatasetMetadata:
    """Explicit provenance and known/unknown 1N4004 measurement metadata."""
    return ExperimentalDatasetMetadata(
        dataset_name="1N4004 forward measured I-V",
        provenance_status=ProvenanceStatus.EXPERIMENTAL,
        source=PILOT_REPOSITORY,
        license=PILOT_DATA_LICENSE,
        device_type="diode",
        semiconductor_material="Si",
        measurement_variables={
            "v_set": "SMU programmed voltage",
            "v_meas": "Measured terminal voltage",
            "i_meas": "Measured terminal current",
        },
        units={"v_set": "V", "v_meas": "V", "i_meas": "A"},
        measurement_conditions={},
        column_roles={"diode_voltage_V": "v_meas", "current_A": "i_meas"},
        model_parameters={},
        known_limitations=(
            "The archive does not document the measurement temperature.",
            "The archive does not document measurement uncertainty.",
            "Script defaults and the README's example settings are not proven "
            "to be the settings used for this CSV.",
            "The first row is documented by the repository as an invalid settling reading.",
            "The high-current plateau may reflect instrument limits or compliance; "
            "the cause is not established.",
        ),
        additional_metadata={
            "repository": PILOT_REPOSITORY,
            "publisher": "Spitzlsperger Technologies GmbH (blueberrye.io)",
            "instrument": PILOT_INSTRUMENT,
            "dataset_filename": PILOT_FILENAME,
            "code_license": PILOT_CODE_LICENSE,
            "documented_sweep": "0 V to 0.815 V",
            "script_default_settle_seconds": 0.05,
            "script_default_average_count": 3,
            "script_example_compliance_amperes": 0.02,
            "temperature_K": "unknown",
            "measurement_uncertainty": "unknown",
        },
    )


def inspect_1n4004_pilot(csv_path: str | Path) -> tuple[
    ExperimentalDataset, PilotInspection
]:
    dataset = import_experimental_csv(csv_path, pilot_metadata())
    if dataset.columns != ("v_set", "v_meas", "i_meas"):
        raise ValueError("Unexpected 1N4004 forward CSV column schema.")

    voltage_values = dataset.numeric_values["v_meas"]
    current_values = dataset.numeric_values["i_meas"]

    valid_voltage = tuple(value for value in voltage_values if value is not None)
    valid_current = tuple(value for value in current_values if value is not None)
    invalid_indices = tuple(
        index
        for index, (voltage, current) in enumerate(
            zip(voltage_values, current_values, strict=True), start=1
        )
        if voltage is None or current is None
    )

    voltage_groups: dict[float, list[int]] = {}
    for index, voltage in enumerate(voltage_values, start=1):
        if voltage is not None:
            voltage_groups.setdefault(voltage, []).append(index)
    duplicate_voltage_groups = tuple(
        tuple(indices)
        for indices in voltage_groups.values()
        if len(indices) > 1
    )

    nonmonotonic_voltage = []
    nonmonotonic_current = []
    previous_voltage: float | None = None
    previous_current: float | None = None
    for index, (voltage, current) in enumerate(
        zip(voltage_values, current_values, strict=True), start=1
    ):
        if (
            voltage is not None
            and previous_voltage is not None
            and voltage < previous_voltage
        ):
            nonmonotonic_voltage.append(index)
        if (
            current is not None
            and previous_current is not None
            and current < previous_current
        ):
            nonmonotonic_current.append(index)
        if voltage is not None:
            previous_voltage = voltage
        if current is not None:
            previous_current = current

    high_current_plateau = tuple(
        index
        for index, current in enumerate(current_values, start=1)
        if current is not None and current >= 0.049
    )
    assessment = assess_model_comparison(dataset, "diode")

    if not valid_voltage or not valid_current:
        raise ValueError("No valid voltage/current measurements are available.")

    return dataset, PilotInspection(
        record_count=dataset.record_count,
        valid_record_count=len(valid_voltage),
        invalid_record_indices=invalid_indices,
        measured_voltage_range_v=(min(valid_voltage), max(valid_voltage)),
        measured_current_range_a=(min(valid_current), max(valid_current)),
        exact_duplicate_groups=dataset.duplicate_record_groups,
        duplicate_measured_voltage_groups=duplicate_voltage_groups,
        nonmonotonic_voltage_indices=tuple(nonmonotonic_voltage),
        nonmonotonic_current_indices=tuple(nonmonotonic_current),
        high_current_plateau_indices=high_current_plateau,
        comparison_status=assessment.status,
        comparison_reasons=assessment.reasons,
    )


def save_1n4004_iv_plot(
    dataset: ExperimentalDataset,
    output_path: str | Path,
) -> tuple[Path, tuple[float, ...], tuple[float, ...], tuple[int, ...]]:
    plot_data = prepare_iv_plot_data(dataset, "v_meas", "i_meas")
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    figure, axis = plt.subplots(figsize=(8.0, 5.0))
    axis.plot(
        plot_data.x_values,
        tuple(current * 1e3 for current in plot_data.y_values),
        "o-",
        markersize=2.5,
        linewidth=1.0,
        color="#2457A6",
        label=PILOT_FILENAME,
    )
    axis.set_xlabel("Measured voltage (V)")
    axis.set_ylabel("Measured current (mA)")
    axis.set_title("1N4004 Forward I-V Measurement")
    axis.grid(True, alpha=0.25)
    axis.legend()
    figure.tight_layout()
    figure.savefig(output, dpi=180)
    plt.close(figure)

    return (
        output.resolve(),
        plot_data.x_values,
        plot_data.y_values,
        plot_data.record_indices,
    )
