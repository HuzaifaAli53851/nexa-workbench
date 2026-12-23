"""Launch the Nexa Compiler Workbench desktop application.

    python main.py
"""
import sys

from PySide6.QtWidgets import QApplication

from nexa.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Nexa Compiler Workbench")
    window = MainWindow()
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
