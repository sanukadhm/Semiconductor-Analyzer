"""Main application shell."""

from PySide6.QtCore import QSize, Qt, QSettings
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QApplication,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from semiconductor_analyzer import __version__
from semiconductor_analyzer.ui.dashboard_page import DashboardPage
from semiconductor_analyzer.ui.diode_simulation_page import DiodeSimulationPage
from semiconductor_analyzer.ui.experimental_data_page import ExperimentalDataPage
from semiconductor_analyzer.ui.mosfet_simulation_page import MosfetSimulationPage
from semiconductor_analyzer.ui.reports_page import ReportsPage
from semiconductor_analyzer.ui.settings_page import SettingsPage


class MainWindow(QMainWindow):
    """Application shell with sidebar navigation and hidden internal tabs."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Semiconductor Analyzer")
        self.setMinimumSize(1120, 820)
        self.resize(1500, 920)

        self.settings = QSettings(
            "SemiconductorAnalyzer",
            "SemiconductorAnalyzer",
        )
        self.theme_name = str(self.settings.value("theme", "Light"))
        from semiconductor_analyzer.ui.theme import apply_theme
        apply_theme(QApplication.instance(), self.theme_name)

        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QWidget()
        sidebar.setObjectName("application_sidebar")
        sidebar.setFixedWidth(220)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(14, 14, 14, 14)

        brand = QLabel("SEMICONDUCTOR\nANALYZER")
        brand.setObjectName("application_brand")
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.setStyleSheet("font-size: 15px; font-weight: 800; letter-spacing: 1px;")
        sidebar_layout.addWidget(brand)

        version = QLabel(f"Version {__version__}")
        version.setObjectName("sidebar_version")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version.setStyleSheet("font-size: 9pt;")
        sidebar_layout.addWidget(version)

        self.sidebar = QListWidget()
        self.sidebar.setObjectName("application_navigation")
        self.sidebar.setIconSize(QSize(18, 18))
        for label in (
            "Dashboard",
            "Diode Simulation",
            "MOSFET Simulation",
            "Experimental Data",
            "Reports",
            "Settings",
        ):
            item = QListWidgetItem(label)
            item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            item.setSizeHint(QSize(190, 44))
            self.sidebar.addItem(item)
        self.sidebar.currentRowChanged.connect(self._navigate_by_row)
        sidebar_layout.addWidget(self.sidebar)
        sidebar_layout.addStretch()
        root_layout.addWidget(sidebar)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        header = QWidget()
        header.setObjectName("application_header")
        header.setFixedHeight(64)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(22, 8, 22, 8)
        self.header_title = QLabel("Dashboard")
        self.header_title.setObjectName("application_header_title")
        self.header_title.setStyleSheet("font-size: 18px; font-weight: 700;")
        header_layout.addWidget(self.header_title)
        header_layout.addStretch()
        scientific_label = QLabel("Scientific analysis workspace")
        scientific_label.setObjectName("application_header_status")
        scientific_label.setStyleSheet("font-size: 9pt;")
        header_layout.addWidget(scientific_label)
        content_layout.addWidget(header)

        self.pages = QTabWidget()
        self.pages.tabBar().hide()

        self.dashboard_page = DashboardPage()
        self.diode_page = DiodeSimulationPage()
        self.mosfet_page = MosfetSimulationPage()
        self.experimental_data_page = ExperimentalDataPage()
        self.reports_page = ReportsPage()
        self.settings_page = SettingsPage(theme_name=self.theme_name)

        self.pages.addTab(self.dashboard_page, "Dashboard")
        self.pages.addTab(self.diode_page, "Diode Simulation")
        self.pages.addTab(self.mosfet_page, "MOSFET Simulation")
        self.pages.addTab(self.experimental_data_page, "Experimental Data")
        self.pages.addTab(self.reports_page, "Reports")
        self.pages.addTab(self.settings_page, "Settings")
        content_layout.addWidget(self.pages, stretch=1)
        root_layout.addWidget(content, stretch=1)
        self.setCentralWidget(root)

        self.statusBar().showMessage("Ready")
        self.sidebar.setCurrentRow(0)
        self._connect_actions()

    def _connect_actions(self) -> None:
        self.dashboard_page.navigate_requested.connect(self.navigate_to)
        self.dashboard_page.open_import_requested.connect(
            self._open_experimental_import
        )
        self.dashboard_page.generate_report_requested.connect(
            self._generate_experimental_report
        )
        self.reports_page.open_experimental_requested.connect(
            lambda: self.navigate_to("Experimental Data")
        )
        self.reports_page.generate_report_requested.connect(
            self._generate_experimental_report
        )
        self.reports_page.export_pdf_requested.connect(
            self._export_experimental_pdf
        )
        self.settings_page.theme_changed.connect(self._change_theme)
        self.pages.currentChanged.connect(self._on_page_changed)

    def _navigate_by_row(self, row: int) -> None:
        if row < 0:
            return
        titles = (
            "Dashboard",
            "Diode Simulation",
            "MOSFET Simulation",
            "Experimental Data",
            "Reports",
            "Settings",
        )
        if row < len(titles):
            self.navigate_to(titles[row])

    def navigate_to(self, title: str) -> None:
        for index in range(self.pages.count()):
            if self.pages.tabText(index) == title:
                self.pages.setCurrentIndex(index)
                row = self.sidebar.findItems(title, Qt.MatchFlag.MatchExactly)
                if row:
                    self.sidebar.setCurrentRow(
                        self.sidebar.row(row[0])
                    )
                self.header_title.setText(title)
                self.statusBar().showMessage(f"{title} selected")
                return

    def _on_page_changed(self, index: int) -> None:
        title = self.pages.tabText(index)
        self.header_title.setText(title)
        self.statusBar().showMessage(f"{title} selected")

    def _open_experimental_import(self) -> None:
        self.navigate_to("Experimental Data")
        self.experimental_data_page.choose_csv()

    def _generate_experimental_report(self) -> None:
        self.navigate_to("Experimental Data")
        report = self.experimental_data_page.generate_report()
        if report is None:
            self.statusBar().showMessage(
                "Report could not be generated"
            )
            return
        self.statusBar().showMessage("Experimental report generated")
        self.reports_page.status_label.setText(
            self.experimental_data_page.report_status_label.text()
        )

    def _export_experimental_pdf(self) -> None:
        self.navigate_to("Experimental Data")
        result = self.experimental_data_page.export_pdf()
        self.reports_page.status_label.setText(
            self.experimental_data_page.report_status_label.text()
        )
        if result is not None:
            self.statusBar().showMessage("PDF report exported")

    def _change_theme(self, theme_name: str) -> None:
        self.theme_name = theme_name
        self.settings.setValue("theme", theme_name)
        self.settings.sync()
        from semiconductor_analyzer.ui.theme import apply_theme
        apply_theme(QApplication.instance(), theme_name)
        self.statusBar().showMessage(f"{theme_name} theme applied")
