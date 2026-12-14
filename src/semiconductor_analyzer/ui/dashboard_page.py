"""Project overview and quick actions."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from semiconductor_analyzer import __version__


class DashboardPage(QWidget):
    navigate_requested = Signal(str)
    open_import_requested = Signal()
    generate_report_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        title = QLabel("Semiconductor Analyzer")
        title.setObjectName("dashboard_title")
        title.setStyleSheet("font-size: 24px; font-weight: 700;")
        subtitle = QLabel(
            "Scientific semiconductor simulation, experimental inspection, "
            "model comparison and reporting."
        )
        subtitle.setWordWrap(True)

        version = QLabel(f"Application version {__version__}")
        version.setObjectName("dashboard_version")

        welcome = QGroupBox("Welcome")
        welcome_layout = QVBoxLayout(welcome)
        welcome_layout.addWidget(title)
        welcome_layout.addWidget(subtitle)
        welcome_layout.addWidget(version)

        actions = QGroupBox("Quick actions")
        actions_layout = QGridLayout(actions)
        diode = QPushButton("Open Diode Simulation")
        diode.setObjectName("dashboard_diode_action")
        diode.clicked.connect(lambda: self.navigate_requested.emit("Diode"))
        mosfet = QPushButton("Open MOSFET Simulation")
        mosfet.setObjectName("dashboard_mosfet_action")
        mosfet.clicked.connect(lambda: self.navigate_requested.emit("MOSFET"))
        import_csv = QPushButton("Import Experimental Dataset")
        import_csv.setObjectName("dashboard_import_action")
        import_csv.clicked.connect(self.open_import_requested.emit)
        report = QPushButton("Generate Experimental Report")
        report.setObjectName("dashboard_report_action")
        report.clicked.connect(self.generate_report_requested.emit)
        actions_layout.addWidget(diode, 0, 0)
        actions_layout.addWidget(mosfet, 0, 1)
        actions_layout.addWidget(import_csv, 1, 0)
        actions_layout.addWidget(report, 1, 1)

        overview = QGroupBox("Project overview")
        overview_layout = QVBoxLayout(overview)
        overview_layout.addWidget(QLabel("Simulation models: Shockley diode; ideal long-channel NMOS"))
        overview_layout.addWidget(QLabel("Experimental workflow: import, inspection, I-V plotting, residual analysis"))
        overview_layout.addWidget(QLabel("Reporting: structured PDF and traceable CSV exports"))
        overview_layout.addWidget(QLabel(
            "Validation status: no automatic claim of experimental or industrial validation"
        ))

        activity = QGroupBox("Recent activity")
        activity_layout = QVBoxLayout(activity)
        activity_layout.addWidget(QLabel(
            "No recent activity is stored. Activity is not inferred or fabricated."
        ))
        activity_layout.addStretch()

        layout = QVBoxLayout(self)
        layout.addWidget(welcome)
        layout.addWidget(actions)
        layout.addWidget(overview)
        layout.addWidget(activity)
        layout.addStretch()
