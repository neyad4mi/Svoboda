"""Значок в системном трее."""

from .icons import app_icon
from .qt import QAction, QIcon, QMenu, QStyle, QSystemTrayIcon


class TrayMixin:
    """Значок в системном трее."""

    def _build_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = app_icon()
        if icon.isNull():
            icon = QIcon.fromTheme("security-high",
                                   self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        self.setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon, self)
        m = QMenu()
        for t, fn in (("Показать окно", self.showNormal),
                      ("Запустить", lambda: self.svc_action("start")),
                      ("Остановить", lambda: self.svc_action("stop")),
                      ("Перезапустить", lambda: self.svc_action("restart")),
                      ("Выход", self.quit_app)):
            a = QAction(t, m)
            a.triggered.connect(lambda _=False, f=fn: f())
            m.addAction(a)
        self._tray_menu = m
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.showNormal() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()
