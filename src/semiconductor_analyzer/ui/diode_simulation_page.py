"""PySide6 interface for the Shockley diode simulation."""

import math

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from semiconductor_analyzer.domain.models.diode import shockley_diode_current


class DiodeSimulationPage(QWidget):
    """Collect diode parameters and display a model-calculated I-V curve."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        title = QLabel("Diode Simulation")
        title.setStyleSheet("font-size: 22px; font-weight: 700;")
        description = QLabel(
            "Calculate the ideal Shockley I-V characteristic in SI units."
        )
        description.setWordWrap(True)

        self.saturation_current_input = self._float_input("1e-12")
        self.ideality_factor_input = self._float_input("1.0")
        self.temperature_input = self._float_input("300.0")
        self.minimum_voltage_input = self._float_input("-0.2")
        self.maximum_voltage_input = self._float_input("0.8")

        self.voltage_points_input = QSpinBox()
        self.voltage_points_input.setObjectName("voltage_points_input")
        self.voltage_points_input.setRange(2, 100_000)
        self.voltage_points_input.setValue(501)

        inputs = QGroupBox("Simulation parameters")
        form = QFormLayout(inputs)
        form.addRow("Saturation current (A)", self.saturation_current_input)
        form.addRow("Ideality factor", self.ideality_factor_input)
        form.addRow("Temperature (K)", self.temperature_input)
        form.addRow("Minimum voltage (V)", self.minimum_voltage_input)
        form.addRow("Maximum voltage (V)", self.maximum_voltage_input)
        form.addRow("Number of voltage points", self.voltage_points_input)

        self.calculate_button = QPushButton("Calculate")
        self.calculate_button.setObjectName("calculate_button")
        self.calculate_button.clicked.connect(self.calculate)

        self.error_label = QLabel()
        self.error_label.setObjectName("error_label")
        self.error_label.setStyleSheet("color: #b42318;")
        self.error_label.setWordWrap(True)

        self.summary_label = QLabel("Enter parameters and select Calculate.")
        self.summary_label.setObjectName("summary_label")
        self.summary_label.setWordWrap(True)

        self.figure = Figure()
        self.axes = self.figure.add_subplot(111)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setMinimumHeight(300)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(inputs)
        layout.addWidget(self.calculate_button)
        layout.addWidget(self.error_label)
        layout.addWidget(self.summary_label)
        layout.addWidget(self.canvas, stretch=1)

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

    def calculate(self) -> None:
        """Validate inputs, call the domain model, and update the plot."""
        self.error_label.clear()
        self.axes.clear()
        self.summary_label.clear()

        try:
            saturation_current_a = self._read_finite_float(
                self.saturation_current_input, "Saturation current"
            )
            ideality_factor = self._read_finite_float(
                self.ideality_factor_input, "Ideality factor"
            )
            temperature_k = self._read_finite_float(
                self.temperature_input, "Temperature"
            )
            minimum_voltage_v = self._read_finite_float(
                self.minimum_voltage_input, "Minimum voltage"
            )
            maximum_voltage_v = self._read_finite_float(
                self.maximum_voltage_input, "Maximum voltage"
            )
            if minimum_voltage_v >= maximum_voltage_v:
                raise ValueError("Minimum voltage must be less than maximum voltage.")

            try:
                with np.errstate(over="raise", invalid="raise"):
                    voltage_v = np.linspace(
                        minimum_voltage_v,
                        maximum_voltage_v,
                        self.voltage_points_input.value(),
                    )
            except FloatingPointError as exc:
                raise ValueError(
                    "Voltage sweep is outside the representable float64 range."
                ) from exc

            current_a = shockley_diode_current(
                voltage_v,
                saturation_current_a,
                ideality_factor,
                temperature_k,
            )
        except (ValueError, OverflowError) as exc:
            self.summary_label.clear()
            self.error_label.setText(str(exc))
            self.canvas.draw_idle()
            return

        self.axes.plot(voltage_v, current_a)
        self.axes.set_title("Shockley Diode I-V Characteristic")
        self.axes.set_xlabel("Voltage (V)")
        self.axes.set_ylabel("Current (A)")
        self.axes.grid(True, alpha=0.3)
        self.figure.tight_layout()
        self.summary_label.setText(
            f"{voltage_v.size} points; current range: "
            f"{np.min(current_a):.6g} A to {np.max(current_a):.6g} A."
        )
        self.canvas.draw_idle()
