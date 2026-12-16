"""Application entry point."""

import sys

from PyQt6.QtWidgets import QApplication

from ui.main_window import OperationWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")  # draws the stylesheet the same way on every system

    window = OperationWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
