"""Launch the Nexa Compiler Workbench desktop application.

    python main.py

A splash screen builds the grammar and every parsing table, then fades into the window.
"""
import sys

from PySide6.QtWidgets import QApplication

from nexa.ui.main_window import build_main_window
from nexa.ui.splash import StartupController
from nexa.ui.theme import apply_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Nexa Compiler Workbench")
    apply_theme(app)            # white theme, even when Windows is in dark mode
    startup = StartupController(build_main_window, show_window=lambda w: w.showMaximized())
    startup.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
