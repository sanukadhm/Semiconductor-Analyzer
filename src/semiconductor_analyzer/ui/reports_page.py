"""Reports and export entry point using the existing Experimental Data workflow."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class ReportsPage(QWidget):
    open_experimental_requested = Signal()
    generate_report_requested = Signal()
    export_pdf_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        title = QLabel("Reports")
        title.setStyleSheet("font-size: 22px; font-weight: 700;")
        description = QLabel(
            "Generate traceable experimental analysis reports from the "
            "currently loaded Experimental Data analysis."
        )
        description.setWordWrap(True)

        self.status_label = QLabel(
            "Open Experimental Data, select columns and generate or export a report."
        )
        self.status_label.setObjectName("reports_status")
        self.status_label.setWordWrap(True)

        generate = QPushButton("Generate Experimental Report")
        generate.setObjectName("reports_generate_button")
        generate.clicked.connect(self.generate_report_requested.emit)
        export_pdf = QPushButton("Export PDF")
        export_pdf.setObjectName("reports_export_pdf_button")
        export_pdf.clicked.connect(self.export_pdf_requested.emit)
        open_experimental = QPushButton("Open Experimental Data")
        open_experimental.setObjectName("reports_open_experimental")
        open_experimental.clicked.connect(self.open_experimental_requested.emit)

        actions = QHBoxLayout()
        actions.addWidget(generate)
        actions.addWidget(export_pdf)
        actions.addWidget(open_experimental)
        actions.addStretch()

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(self.status_label)
        layout.addLayout(actions)
        layout.addStretch()
