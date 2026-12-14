"""Desktop application entry point."""

import sys

from PySide6.QtWidgets import QApplication

from semiconductor_analyzer.ui.main_window import MainWindow


def main() -> int:
    """Create and run the desktop application."""
    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
