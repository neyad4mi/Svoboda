"""Точка входа: создание QApplication и главного окна."""

import sys

from .settings import load_settings
from .ui.bus import init_bus
from .ui.qt import QApplication
from .ui.window import Main


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("anti-rkn")
    app.setQuitOnLastWindowClosed(False)
    init_bus()
    win = Main(app, load_settings())
    win.show()
    sys.exit(app.exec())
