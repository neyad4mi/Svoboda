"""Точка входа: создание QApplication и главного окна."""

import sys

from . import __version__
from .paths import prepare_runtime
from .settings import load_settings
from .ui.bus import init_bus
from .ui.qt import QApplication
from .ui.window import Main


def main():
    prepare_runtime()
    app = QApplication(sys.argv)
    app.setApplicationName("anti-rkn")
    app.setApplicationDisplayName("anti-rkn")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("ru.d4mi.anti-rkn")
    app.setQuitOnLastWindowClosed(False)
    init_bus()
    win = Main(app, load_settings())
    win.show()
    sys.exit(app.exec())
