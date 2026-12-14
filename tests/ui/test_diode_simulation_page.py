import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from semiconductor_analyzer.domain.models.diode import shockley_diode_current
from semiconductor_analyzer.ui.diode_simulation_page import DiodeSimulationPage


@pytest.fixture
def page() -> DiodeSimulationPage:
    app = QApplication.instance() or QApplication([])
    test_page = DiodeSimulationPage()
    test_page.show()
    app.processEvents()
    yield test_page
    test_page.close()
    app.processEvents()


def test_calculate_plots_results_from_domain_diode_model(
    page: DiodeSimulationPage,
) -> None:
    page.saturation_current_input.setText("1e-12")
    page.ideality_factor_input.setText("1.2")
    page.temperature_input.setText("300")
    page.minimum_voltage_input.setText("-0.1")
    page.maximum_voltage_input.setText("0.4")
    page.voltage_points_input.setValue(11)

    page.calculate_button.click()

    expected_voltage = np.linspace(-0.1, 0.4, 11)
    expected_current = shockley_diode_current(expected_voltage, 1e-12, 1.2, 300.0)
    plotted_line = page.axes.lines[0]

    np.testing.assert_array_equal(plotted_line.get_xdata(), expected_voltage)
    np.testing.assert_allclose(plotted_line.get_ydata(), expected_current)
    assert page.error_label.text() == ""
    assert "11 points" in page.summary_label.text()
    assert "current range" in page.summary_label.text()


def test_invalid_voltage_range_is_shown_in_interface(
    page: DiodeSimulationPage,
) -> None:
    page.minimum_voltage_input.setText("0.5")
    page.maximum_voltage_input.setText("0.5")

    page.calculate_button.click()

    assert page.error_label.text() == "Minimum voltage must be less than maximum voltage."
    assert not page.axes.lines
    assert page.summary_label.text() == ""


def test_invalid_diode_parameter_is_shown_in_interface(
    page: DiodeSimulationPage,
) -> None:
    page.saturation_current_input.setText("0")

    page.calculate_button.click()

    assert "saturation_current_a must be a finite positive number" in (
        page.error_label.text()
    )
    assert not page.axes.lines


def test_numerical_overflow_is_shown_in_interface(
    page: DiodeSimulationPage,
) -> None:
    page.maximum_voltage_input.setText("100")

    page.calculate_button.click()

    assert "float64 range" in page.error_label.text()
    assert not page.axes.lines
