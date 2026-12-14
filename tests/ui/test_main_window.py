from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QTabWidget

from semiconductor_analyzer.app import main
from semiconductor_analyzer.ui.dashboard_page import DashboardPage
from semiconductor_analyzer.ui.reports_page import ReportsPage
from semiconductor_analyzer.ui.settings_page import SettingsPage
from semiconductor_analyzer.ui.diode_simulation_page import DiodeSimulationPage
from semiconductor_analyzer.ui.experimental_data_page import ExperimentalDataPage
from semiconductor_analyzer.ui.mosfet_simulation_page import MosfetSimulationPage
from semiconductor_analyzer.ui.main_window import MainWindow


def test_main_window_opens_and_closes() -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    window.show()
    app.processEvents()

    assert window.isVisible()
    assert window.windowTitle() == "Semiconductor Analyzer"
    assert window.pages.tabText(0) == "Dashboard"
    assert window.pages.tabText(1) == "Diode Simulation"
    assert window.pages.tabText(2) == "MOSFET Simulation"
    assert window.pages.tabText(3) == "Experimental Data"
    assert window.pages.tabText(4) == "Reports"
    assert window.pages.tabText(5) == "Settings"
    assert isinstance(window.dashboard_page, DashboardPage)
    assert isinstance(window.diode_page, DiodeSimulationPage)
    assert isinstance(window.mosfet_page, MosfetSimulationPage)
    assert isinstance(
        window.experimental_data_page, ExperimentalDataPage
    )
    assert isinstance(window.reports_page, ReportsPage)
    assert isinstance(window.settings_page, SettingsPage)
    assert window.centralWidget() is not None
    assert window.pages in [
        child
        for child in window.centralWidget().findChildren(QTabWidget)
    ]

    window.close()
    app.processEvents()

    assert not window.isVisible()


def test_application_entry_point_opens_and_closes_window() -> None:
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    result: dict[str, bool] = {}

    def close_window() -> None:
        try:
            windows = [
                widget
                for widget in QApplication.topLevelWidgets()
                if isinstance(widget, MainWindow) and widget.isVisible()
            ]
            result["opened"] = len(windows) == 1
            if windows:
                windows[0].close()
                app.processEvents()
                result["closed"] = not windows[0].isVisible()
        finally:
            app.quit()

    QTimer.singleShot(0, close_window)

    assert main() == 0
    assert result == {"opened": True, "closed": True}


def test_sidebar_navigation_and_dashboard_actions() -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    app.processEvents()

    window.navigate_to("MOSFET Simulation")
    assert window.pages.currentWidget() is window.mosfet_page
    assert window.header_title.text() == "MOSFET Simulation"

    window.navigate_to("Diode Simulation")
    assert window.pages.currentWidget() is window.diode_page

    window.navigate_to("Settings")
    assert window.pages.currentWidget() is window.settings_page

    window.navigate_to("Dashboard")
    window.dashboard_page.navigate_requested.emit("Experimental Data")
    app.processEvents()
    assert window.pages.currentWidget() is window.experimental_data_page

    window.close()


def test_theme_setting_persists_and_applies() -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.settings.clear()
    window._change_theme("Light")
    app.processEvents()

    window.settings_page.theme_combo.setCurrentIndex(
        window.settings_page.theme_combo.findData("Dark")
    )
    app.processEvents()

    assert window.theme_name == "Dark"
    assert window.settings.value("theme") == "Dark"

    window.navigate_to("Settings")
    window.settings_page.theme_combo.setCurrentIndex(
        window.settings_page.theme_combo.findData("Light")
    )
    app.processEvents()
    assert window.theme_name == "Light"
    assert window.settings.value("theme") == "Light"

    window.settings.clear()
    window.close()
