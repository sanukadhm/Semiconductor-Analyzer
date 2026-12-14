"""Local application settings."""

import sys

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from semiconductor_analyzer import __version__


class SettingsPage(QWidget):
    theme_changed = Signal(str)

    def __init__(
        self,
        theme_name: str = "Light",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        title = QLabel("Settings")
        title.setStyleSheet("font-size: 22px; font-weight: 700;")

        preferences = QGroupBox("Preferences")
        form = QFormLayout(preferences)
        self.theme_combo = QComboBox()
        self.theme_combo.setObjectName("settings_theme_combo")
        self.theme_combo.addItem("Light", "Light")
        self.theme_combo.addItem("Dark", "Dark")
        index = self.theme_combo.findData(theme_name)
        if index >= 0:
            self.theme_combo.setCurrentIndex(index)
        self.theme_combo.currentIndexChanged.connect(
            lambda: self.theme_changed.emit(self.theme_combo.currentData())
        )
        form.addRow("Theme", self.theme_combo)

        about = QGroupBox("About")
        about_layout = QFormLayout(about)
        about_layout.addRow("Application", QLabel("Semiconductor Analyzer"))
        about_layout.addRow("Version", QLabel(__version__))
        about_layout.addRow("Platform", QLabel(sys.platform))
        about_layout.addRow(
            "Purpose",
            QLabel("Scientific simulation, data inspection and transparent reporting"),
        )
        about_layout.addRow(
            "Scientific notice",
            QLabel(
                "Calculated comparisons and residual flags are "
                "not experimental validation"
            ),
        )

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(preferences)
        layout.addWidget(about)
        layout.addStretch()
