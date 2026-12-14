"""PySide6 interface for NMOS output and transfer characteristics."""

import csv
import math
from pathlib import Path

import numpy as np
from matplotlib.axes import Axes
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from semiconductor_analyzer.domain.models.mosfet import (
    nmos_beta,
    nmos_drain_current,
    nmos_operating_region,
)

CsvRow = tuple[str, float, float, float, str]
CSV_HEADERS = (
    "curve_type",
    "gate_source_voltage_V",
    "drain_source_voltage_V",
    "drain_current_A",
    "operating_region",
)


class MosfetSimulationPage(QWidget):
    """Configure an NMOS model and plot its model-based characteristics."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._csv_rows: list[CsvRow] = []

        title = QLabel("MOSFET Simulation")
        title.setStyleSheet("font-size: 22px; font-weight: 700;")
        description = QLabel(
            "Explore ideal long-channel NMOS output and transfer characteristics "
            "using SI units."
        )
        description.setWordWrap(True)

        self.threshold_voltage_input = self._float_input("0.5")
        self.electron_mobility_input = self._float_input("0.05")
        self.oxide_capacitance_input = self._float_input("1e-3")
        self.channel_width_input = self._float_input("1e-5")
        self.channel_length_input = self._float_input("1e-6")

        parameter_group = QGroupBox("NMOS model parameters")
        parameter_form = QFormLayout(parameter_group)
        parameter_form.addRow("Threshold voltage (V)", self.threshold_voltage_input)
        parameter_form.addRow(
            "Electron mobility (m^2/V*s)", self.electron_mobility_input
        )
        parameter_form.addRow(
            "Oxide capacitance per area (F/m^2)", self.oxide_capacitance_input
        )
        parameter_form.addRow("Channel width (m)", self.channel_width_input)
        parameter_form.addRow("Channel length (m)", self.channel_length_input)

        self.characteristics_tabs = QTabWidget()
        self.characteristics_tabs.setObjectName("mosfet_characteristics_tabs")
        self._build_output_tab()
        self._build_transfer_tab()
        self._build_operating_point_tab()

        self.calculate_button = QPushButton("Calculate characteristics")
        self.calculate_button.setObjectName("calculate_mosfet_button")
        self.calculate_button.clicked.connect(self.calculate)

        self.export_button = QPushButton("Export curves to CSV")
        self.export_button.setObjectName("export_mosfet_csv_button")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self._choose_export_path)

        self.beta_result_label = QLabel("Beta: not calculated")
        self.beta_result_label.setObjectName("mosfet_beta_result")
        self.maximum_current_label = QLabel("Maximum drain current: not calculated")
        self.maximum_current_label.setObjectName("mosfet_maximum_current_result")
        self.operating_point_result = QLabel("Operating point: not calculated")
        self.operating_point_result.setObjectName("mosfet_operating_point_result")
        self.error_label = QLabel()
        self.error_label.setObjectName("mosfet_error_label")
        self.error_label.setStyleSheet("color: #b42318;")
        self.error_label.setWordWrap(True)
        self.export_status_label = QLabel()
        self.export_status_label.setObjectName("mosfet_export_status")
        self.export_status_label.setWordWrap(True)

        action_row = QHBoxLayout()
        action_row.addWidget(self.calculate_button)
        action_row.addWidget(self.export_button)
        action_row.addStretch()

        results = QHBoxLayout()
        results.addWidget(self.beta_result_label)
        results.addWidget(self.maximum_current_label)
        results.addStretch()

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(parameter_group)
        layout.addLayout(action_row)
        layout.addWidget(self.error_label)
        layout.addWidget(self.export_status_label)
        layout.addLayout(results)
        layout.addWidget(self.operating_point_result)
        layout.addWidget(self.characteristics_tabs, stretch=1)

    @staticmethod
    def _float_input(initial_value: str) -> QLineEdit:
        field = QLineEdit(initial_value)
        field.setValidator(QDoubleValidator(field))
        field.validator().setNotation(QDoubleValidator.Notation.ScientificNotation)
        return field

    @staticmethod
    def _read_finite_float(field: QLineEdit, name: str) -> float:
        try:
            value = float(field.text())
        except ValueError as exc:
            raise ValueError(f"{name} must be a valid number.") from exc
        if not math.isfinite(value):
            raise ValueError(f"{name} must be finite.")
        return value

    @staticmethod
    def _read_float_list(field: QLineEdit, name: str) -> list[float]:
        values: list[float] = []
        for token in field.text().split(","):
            try:
                value = float(token.strip())
            except ValueError as exc:
                raise ValueError(
                    f"{name} must be a comma-separated list of finite numbers."
                ) from exc
            if not math.isfinite(value):
                raise ValueError(f"{name} values must be finite.")
            values.append(value)
        if len(values) > 20:
            raise ValueError(f"{name} supports at most 20 values.")
        if len(set(values)) != len(values):
            raise ValueError(f"{name} values must be unique.")
        return values

    @staticmethod
    def _make_sweep(
        minimum: float, maximum: float, points: int, name: str
    ) -> np.ndarray:
        if minimum >= maximum:
            raise ValueError(f"{name} maximum must be greater than its minimum.")
        try:
            with np.errstate(over="raise", invalid="raise"):
                return np.linspace(minimum, maximum, points)
        except FloatingPointError as exc:
            raise ValueError(
                f"{name} sweep is outside the representable float64 range."
            ) from exc

    def _build_output_tab(self) -> None:
        tab = QWidget()
        controls = QGroupBox("Output-characteristic sweep")
        form = QFormLayout(controls)

        self.output_gate_voltages_input = QLineEdit("0.5, 1.0, 1.5, 2.0")
        self.output_gate_voltages_input.setObjectName("output_gate_voltages_input")
        self.output_drain_minimum_input = self._float_input("0")
        self.output_drain_maximum_input = self._float_input("2.0")
        self.output_points_input = self._points_input("output_points_input")
        form.addRow(
            "Gate-source voltages VGS (V, comma-separated)",
            self.output_gate_voltages_input,
        )
        form.addRow(
            "Minimum drain-source voltage VDS (V)", self.output_drain_minimum_input
        )
        form.addRow(
            "Maximum drain-source voltage VDS (V)", self.output_drain_maximum_input
        )
        form.addRow("Points per curve", self.output_points_input)

        self.output_figure, self.output_axes, self.output_canvas = self._make_chart(
            "NMOS Output Characteristics", "Drain-source voltage VDS (V)"
        )
        layout = QVBoxLayout(tab)
        layout.addWidget(controls)
        layout.addWidget(self.output_canvas, stretch=1)
        self.characteristics_tabs.addTab(tab, "Output characteristics")

    def _build_transfer_tab(self) -> None:
        tab = QWidget()
        controls = QGroupBox("Transfer-characteristic sweep")
        form = QFormLayout(controls)
        self.transfer_drain_voltage_input = self._float_input("1.0")
        self.transfer_gate_minimum_input = self._float_input("0")
        self.transfer_gate_maximum_input = self._float_input("2.5")
        self.transfer_points_input = self._points_input("transfer_points_input")
        form.addRow(
            "Fixed drain-source voltage VDS (V)", self.transfer_drain_voltage_input
        )
        form.addRow(
            "Minimum gate-source voltage VGS (V)", self.transfer_gate_minimum_input
        )
        form.addRow(
            "Maximum gate-source voltage VGS (V)", self.transfer_gate_maximum_input
        )
        form.addRow("Points per curve", self.transfer_points_input)

        self.transfer_figure, self.transfer_axes, self.transfer_canvas = self._make_chart(
            "NMOS Transfer Characteristic", "Gate-source voltage VGS (V)"
        )
        layout = QVBoxLayout(tab)
        layout.addWidget(controls)
        layout.addWidget(self.transfer_canvas, stretch=1)
        self.characteristics_tabs.addTab(tab, "Transfer characteristic")

    def _build_operating_point_tab(self) -> None:
        tab = QWidget()
        controls = QGroupBox("Selected operating point")
        form = QFormLayout(controls)
        self.operating_gate_voltage_input = self._float_input("1.5")
        self.operating_drain_voltage_input = self._float_input("1.0")
        form.addRow("Gate-source voltage VGS (V)", self.operating_gate_voltage_input)
        form.addRow("Drain-source voltage VDS (V)", self.operating_drain_voltage_input)

        layout = QVBoxLayout(tab)
        layout.addWidget(controls)
        layout.addWidget(
            QLabel("Operating-point results appear above after calculation.")
        )
        layout.addStretch()
        self.characteristics_tabs.addTab(tab, "Operating point")

    @staticmethod
    def _points_input(name: str) -> QSpinBox:
        points = QSpinBox()
        points.setObjectName(name)
        points.setRange(2, 20_000)
        points.setValue(201)
        return points

    @staticmethod
    def _make_chart(
        title: str, x_label: str
    ) -> tuple[Figure, Axes, FigureCanvasQTAgg]:
        figure = Figure()
        axes = figure.add_subplot(111)
        axes.set_title(title)
        axes.set_xlabel(x_label)
        axes.set_ylabel("Drain current ID (A)")
        axes.grid(True, alpha=0.3)
        canvas = FigureCanvasQTAgg(figure)
        canvas.setMinimumHeight(300)
        return figure, axes, canvas

    @staticmethod
    def _region_names(regions: str | np.ndarray) -> str:
        values = np.asarray(regions).reshape(-1)
        return ", ".join(dict.fromkeys(str(region) for region in values))

    def _clear_results(self) -> None:
        self.output_axes.clear()
        self.transfer_axes.clear()
        self.output_canvas.draw_idle()
        self.transfer_canvas.draw_idle()
        self.beta_result_label.setText("Beta: not calculated")
        self.maximum_current_label.setText("Maximum drain current: not calculated")
        self.operating_point_result.setText("Operating point: not calculated")
        self.export_status_label.clear()
        self._csv_rows.clear()
        self.export_button.setEnabled(False)

    def calculate(self) -> None:
        """Calculate both curves and the selected operating point via the domain."""
        self.error_label.clear()
        self._clear_results()

        try:
            threshold_voltage_v = self._read_finite_float(
                self.threshold_voltage_input, "Threshold voltage"
            )
            mobility = self._read_finite_float(
                self.electron_mobility_input, "Electron mobility"
            )
            oxide_capacitance = self._read_finite_float(
                self.oxide_capacitance_input, "Oxide capacitance per unit area"
            )
            width = self._read_finite_float(self.channel_width_input, "Channel width")
            length = self._read_finite_float(
                self.channel_length_input, "Channel length"
            )
            beta = nmos_beta(mobility, oxide_capacitance, width, length)

            gate_values = self._read_float_list(
                self.output_gate_voltages_input, "Output VGS"
            )
            output_vds_min = self._read_finite_float(
                self.output_drain_minimum_input, "Minimum output VDS"
            )
            output_vds_max = self._read_finite_float(
                self.output_drain_maximum_input, "Maximum output VDS"
            )
            if output_vds_min < 0.0:
                raise ValueError("Minimum output VDS must be nonnegative.")
            output_vds = self._make_sweep(
                output_vds_min,
                output_vds_max,
                self.output_points_input.value(),
                "Output VDS",
            )

            transfer_vds = self._read_finite_float(
                self.transfer_drain_voltage_input, "Transfer VDS"
            )
            transfer_vgs = self._make_sweep(
                self._read_finite_float(
                    self.transfer_gate_minimum_input, "Minimum transfer VGS"
                ),
                self._read_finite_float(
                    self.transfer_gate_maximum_input, "Maximum transfer VGS"
                ),
                self.transfer_points_input.value(),
                "Transfer VGS",
            )

            operating_vgs = self._read_finite_float(
                self.operating_gate_voltage_input, "Operating-point VGS"
            )
            operating_vds = self._read_finite_float(
                self.operating_drain_voltage_input, "Operating-point VDS"
            )

            output_curves: list[
                tuple[float, np.ndarray, np.ndarray, np.ndarray]
            ] = []
            max_current_a = 0.0
            for gate_voltage in gate_values:
                current = np.asarray(
                    nmos_drain_current(
                        gate_voltage,
                        output_vds,
                        threshold_voltage_v,
                        mobility,
                        oxide_capacitance,
                        width,
                        length,
                    ),
                    dtype=np.float64,
                )
                regions = np.asarray(
                    nmos_operating_region(
                        gate_voltage, output_vds, threshold_voltage_v
                    )
                )
                output_curves.append((gate_voltage, current, regions, output_vds))
                max_current_a = max(max_current_a, float(np.max(current)))

            transfer_current = np.asarray(
                nmos_drain_current(
                    transfer_vgs,
                    transfer_vds,
                    threshold_voltage_v,
                    mobility,
                    oxide_capacitance,
                    width,
                    length,
                ),
                dtype=np.float64,
            )
            transfer_regions = np.asarray(
                nmos_operating_region(
                    transfer_vgs, transfer_vds, threshold_voltage_v
                )
            )
            max_current_a = max(max_current_a, float(np.max(transfer_current)))

            operating_current = nmos_drain_current(
                operating_vgs,
                operating_vds,
                threshold_voltage_v,
                mobility,
                oxide_capacitance,
                width,
                length,
            )
            operating_region = nmos_operating_region(
                operating_vgs, operating_vds, threshold_voltage_v
            )
            max_current_a = max(max_current_a, float(operating_current))
        except (ValueError, OverflowError) as exc:
            self.error_label.setText(str(exc))
            return

        self.output_axes.set_title("NMOS Output Characteristics")
        self.output_axes.set_xlabel("Drain-source voltage VDS (V)")
        self.output_axes.set_ylabel("Drain current ID (A)")
        for gate_voltage, current, regions, drain_voltage in output_curves:
            label = f"VGS = {gate_voltage:g} V ({self._region_names(regions)})"
            self.output_axes.plot(drain_voltage, current, label=label)
            for vds, ids, region in zip(drain_voltage, current, regions):
                self._csv_rows.append(
                    ("output", gate_voltage, float(vds), float(ids), str(region))
                )
        self.output_axes.grid(True, alpha=0.3)
        self.output_axes.legend()

        self.transfer_axes.set_title("NMOS Transfer Characteristic")
        self.transfer_axes.set_xlabel("Gate-source voltage VGS (V)")
        self.transfer_axes.set_ylabel("Drain current ID (A)")
        self.transfer_axes.plot(
            transfer_vgs,
            transfer_current,
            label=(
                f"VDS = {transfer_vds:g} V "
                f"({self._region_names(transfer_regions)})"
            ),
        )
        if transfer_vgs[0] <= threshold_voltage_v <= transfer_vgs[-1]:
            self.transfer_axes.axvline(
                threshold_voltage_v,
                color="gray",
                linestyle="--",
                label="Vth cutoff boundary",
            )
        self.transfer_axes.grid(True, alpha=0.3)
        self.transfer_axes.legend()
        for gate_voltage, drain_current, region in zip(
            transfer_vgs, transfer_current, transfer_regions
        ):
            self._csv_rows.append(
                (
                    "transfer",
                    float(gate_voltage),
                    transfer_vds,
                    float(drain_current),
                    str(region),
                )
            )

        self.output_figure.tight_layout()
        self.transfer_figure.tight_layout()
        self.output_canvas.draw_idle()
        self.transfer_canvas.draw_idle()
        self.beta_result_label.setText(f"Beta: {beta:.6g} A/V^2")
        self.maximum_current_label.setText(
            f"Maximum calculated drain current: {max_current_a:.6g} A"
        )
        self.operating_point_result.setText(
            f"Selected point: {operating_region} region; "
            f"VGS = {operating_vgs:g} V, VDS = {operating_vds:g} V, "
            f"ID = {float(operating_current):.6g} A"
        )
        self.export_button.setEnabled(bool(self._csv_rows))

    def _choose_export_path(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export MOSFET curve data", "mosfet_curves.csv", "CSV files (*.csv)"
        )
        if not path:
            return
        try:
            self.export_to_csv(path)
        except (OSError, ValueError) as exc:
            self.error_label.setText(str(exc))

    def export_to_csv(self, path: str | Path) -> None:
        """Write calculated output and transfer curves to a unit-labelled CSV."""
        if not self._csv_rows:
            raise ValueError("Calculate MOSFET curves before exporting.")
        with Path(path).open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(CSV_HEADERS)
            writer.writerows(self._csv_rows)
        self.error_label.clear()
        self.export_status_label.setText(f"Curve data exported to {path}.")
