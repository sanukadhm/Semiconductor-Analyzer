import csv

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from semiconductor_analyzer.domain.models.mosfet import (
    nmos_beta,
    nmos_drain_current,
)
from semiconductor_analyzer.ui.mosfet_simulation_page import (
    CSV_HEADERS,
    MosfetSimulationPage,
)


@pytest.fixture
def page() -> MosfetSimulationPage:
    app = QApplication.instance() or QApplication([])
    test_page = MosfetSimulationPage()
    test_page.show()
    app.processEvents()
    yield test_page
    test_page.close()
    app.processEvents()


def _set_small_sweeps(page: MosfetSimulationPage) -> None:
    page.output_gate_voltages_input.setText("0.4, 1.0, 1.5")
    page.output_drain_minimum_input.setText("0")
    page.output_drain_maximum_input.setText("1.5")
    page.output_points_input.setValue(7)
    page.transfer_drain_voltage_input.setText("0.5")
    page.transfer_gate_minimum_input.setText("0")
    page.transfer_gate_maximum_input.setText("2.0")
    page.transfer_points_input.setValue(5)
    page.operating_gate_voltage_input.setText("1.5")
    page.operating_drain_voltage_input.setText("0.25")


def test_page_plots_curves_using_domain_model(page: MosfetSimulationPage) -> None:
    _set_small_sweeps(page)

    page.calculate_button.click()

    beta = nmos_beta(0.05, 1e-3, 1e-5, 1e-6)
    output_vds = np.linspace(0.0, 1.5, 7)
    assert "A/V^2" in page.beta_result_label.text()
    assert f"{beta:.6g}" in page.beta_result_label.text()
    assert len(page.output_axes.lines) == 3
    for line, gate_voltage in zip(page.output_axes.lines, (0.4, 1.0, 1.5)):
        expected_current = nmos_drain_current(
            gate_voltage, output_vds, 0.5, 0.05, 1e-3, 1e-5, 1e-6
        )
        np.testing.assert_array_equal(line.get_xdata(), output_vds)
        np.testing.assert_allclose(line.get_ydata(), expected_current)
    assert "cutoff" in page.output_axes.lines[0].get_label()
    assert "linear" in page.output_axes.lines[1].get_label()
    assert "saturation" in page.output_axes.lines[1].get_label()

    transfer_vgs = np.linspace(0.0, 2.0, 5)
    expected_transfer = nmos_drain_current(
        transfer_vgs, 0.5, 0.5, 0.05, 1e-3, 1e-5, 1e-6
    )
    np.testing.assert_array_equal(
        page.transfer_axes.lines[0].get_xdata(), transfer_vgs
    )
    np.testing.assert_allclose(
        page.transfer_axes.lines[0].get_ydata(), expected_transfer
    )
    assert "linear region" in page.operating_point_result.text()
    assert "ID =" in page.operating_point_result.text()
    assert page.error_label.text() == ""


def test_maximum_current_summary_uses_calculated_curves(
    page: MosfetSimulationPage,
) -> None:
    _set_small_sweeps(page)

    page.calculate_button.click()

    expected_output = np.concatenate(
        [
            np.asarray(
                nmos_drain_current(
                    gate_voltage,
                    np.linspace(0.0, 1.5, 7),
                    0.5,
                    0.05,
                    1e-3,
                    1e-5,
                    1e-6,
                )
            )
            for gate_voltage in (0.4, 1.0, 1.5)
        ]
    )
    expected_transfer = np.asarray(
        nmos_drain_current(
            np.linspace(0.0, 2.0, 5), 0.5, 0.5, 0.05, 1e-3, 1e-5, 1e-6
        )
    )
    expected_maximum = max(np.max(expected_output), np.max(expected_transfer))

    assert f"{expected_maximum:.6g} A" in page.maximum_current_label.text()


def test_csv_export_contains_unit_labelled_curve_data(
    page: MosfetSimulationPage, tmp_path
) -> None:
    _set_small_sweeps(page)
    page.output_gate_voltages_input.setText("0.4, 1.5")
    page.output_points_input.setValue(3)
    page.transfer_points_input.setValue(3)
    page.calculate_button.click()
    csv_path = tmp_path / "curves.csv"

    page.export_to_csv(csv_path)

    with csv_path.open(newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        rows = list(reader)
    assert tuple(reader.fieldnames) == CSV_HEADERS
    assert len(rows) == 9
    assert {row["curve_type"] for row in rows} == {"output", "transfer"}
    assert {row["operating_region"] for row in rows} >= {"cutoff", "linear"}
    assert rows[0]["drain_current_A"] != ""
    assert page.export_status_label.text()


def test_invalid_parameters_are_reported_and_clear_stale_curves(
    page: MosfetSimulationPage,
) -> None:
    _set_small_sweeps(page)
    page.calculate_button.click()
    assert page.output_axes.lines
    page.threshold_voltage_input.setText("0")

    page.calculate_button.click()

    assert "threshold_voltage_v" in page.error_label.text()
    assert not page.output_axes.lines
    assert not page.transfer_axes.lines
    assert not page.export_button.isEnabled()


def test_duplicate_gate_voltage_values_are_rejected(page: MosfetSimulationPage) -> None:
    page.output_gate_voltages_input.setText("1.0, 1.0")

    page.calculate_button.click()

    assert "must be unique" in page.error_label.text()
