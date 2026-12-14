"""Central application themes and persisted settings."""

from dataclasses import dataclass

from PySide6.QtGui import QPalette, QColor
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class ThemePalette:
    name: str
    accent: str
    window: str
    panel: str
    field: str
    text: str
    muted_text: str
    border: str


DARK_THEME = ThemePalette(
    name="Dark",
    accent="#3B82F6",
    window="#111827",
    panel="#1F2937",
    field="#111827",
    text="#F8FAFC",
    muted_text="#CBD5E1",
    border="#374151",
)

LIGHT_THEME = ThemePalette(
    name="Light",
    accent="#2563EB",
    window="#F1F5F9",
    panel="#FFFFFF",
    field="#FFFFFF",
    text="#0F172A",
    muted_text="#64748B",
    border="#CBD5E1",
)


def theme_style(theme: ThemePalette) -> str:
    return f"""
    QMainWindow, QWidget {{
        background-color: {theme.window};
        color: {theme.text};
        font-family: "Segoe UI";
        font-size: 10pt;
    }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ height: 0px; width: 0px; padding: 0px; margin: 0px; }}
    QGroupBox {{
        background-color: {theme.panel};
        border: 1px solid {theme.border};
        border-radius: 7px;
        margin-top: 10px;
        padding: 9px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 5px;
        color: {theme.text};
    }}
    QLineEdit, QComboBox, QSpinBox {{
        background-color: {theme.field};
        color: {theme.text};
        border: 1px solid {theme.border};
        border-radius: 5px;
        padding: 5px;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border: 1px solid {theme.accent};
    }}
    QPushButton {{
        background-color: {theme.accent};
        color: white;
        border: none;
        border-radius: 5px;
        padding: 7px 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{ background-color: {theme.accent}; }}
    QPushButton:disabled {{ background-color: {theme.border}; color: {theme.muted_text}; }}
    QTableWidget {{
        background-color: {theme.panel};
        alternate-background-color: {theme.field};
        gridline-color: {theme.border};
        border: 1px solid {theme.border};
    }}
    QHeaderView::section {{
        background-color: {theme.panel};
        color: {theme.text};
        border: none;
        border-bottom: 1px solid {theme.border};
        padding: 6px;
        font-weight: 600;
    }}
    QLabel {{ background: transparent; }}
    QStatusBar {{
        background-color: {theme.panel};
        color: {theme.muted_text};
        border-top: 1px solid {theme.border};
    }}
    QListWidget {{
        background-color: {theme.panel};
        border: 1px solid {theme.border};
        border-radius: 6px;
        padding: 4px;
    }}
    QListWidget::item {{
        color: {theme.text};
        border-radius: 5px;
        padding: 8px;
    }}
    QListWidget::item:selected {{
        background-color: {theme.accent};
        color: white;
    }}
    QListWidget::item:hover {{
        background-color: {theme.border};
    }}
    #application_sidebar, #application_header {{
        background-color: {theme.panel};
        border-right: 1px solid {theme.border};
    }}
    #application_header {{
        border-right: none;
        border-bottom: 1px solid {theme.border};
    }}
    QSplitter::handle {{ background: {theme.border}; }}
    """


def apply_theme(app: QApplication, theme_name: str) -> ThemePalette:
    theme = DARK_THEME if theme_name.lower() == "dark" else LIGHT_THEME
    app.setStyleSheet(theme_style(theme))
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(theme.window))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(theme.text))
    palette.setColor(QPalette.ColorRole.Base, QColor(theme.field))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(theme.panel))
    palette.setColor(QPalette.ColorRole.Text, QColor(theme.text))
    palette.setColor(QPalette.ColorRole.Button, QColor(theme.panel))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(theme.text))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(theme.accent))
    app.setPalette(palette)
    return theme
