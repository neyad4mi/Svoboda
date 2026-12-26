"""Главное окно anti-rkn."""

from .qt import (QFont, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPalette, QTabWidget,
                 QTimer, QVBoxLayout, Qt)

from ..constants import TAB_INSTALL, TAB_STRAT
from ..settings import save_settings
from .appearance import AppearanceMixin
from .diagnostics import DiagnosticsMixin
from .dialogs import ChoiceDialog
from .log import LogMixin
from .search.blockcheck2 import Blockcheck2Mixin
from .search.blockcheckw import BlockcheckwMixin
from .search.presets import PresetSearchMixin
from .services import ServicesMixin
from .tabs.about import AboutMixin
from .tabs.install import InstallMixin
from .tabs.settings import SettingsMixin
from .tabs.status import StatusMixin
from .tabs.strategies import StrategiesMixin
from .tabs.telegram import TelegramMixin
from .task import Task
from .tasks import RootTasksMixin
from .tray import TrayMixin
from .widgets import BusyBar, GlassBackground, GlowButton, StatusPill


class Main(
    StatusMixin,
    TelegramMixin,
    InstallMixin,
    StrategiesMixin,
    PresetSearchMixin,
    Blockcheck2Mixin,
    BlockcheckwMixin,
    ServicesMixin,
    DiagnosticsMixin,
    LogMixin,
    SettingsMixin,
    AboutMixin,
    TrayMixin,
    AppearanceMixin,
    RootTasksMixin,
    QMainWindow,
):
    """Главное окно: собирает вкладки-миксины и хранит общее состояние."""

    def __init__(self, app, st):
        super().__init__()
        self.app, self.st = app, st
        self._orig_style = app.style().objectName()
        self._orig_pal = QPalette(app.palette())
        self.state, self.prev_active = {}, None
        self.busy = False
        self._temp_paths = set()
        self._stopdir = None
        self._bcw_tmp = None
        self.tmpdl = None            # каталог со скачанным архивом zapret2 (временный)
        self._script = None
        self._cb = None
        self._hook = None
        self._probing = False
        self.scan_cands, self.scan_res, self.scan_ms, self.scan_score = [], {}, {}, {}
        self.bc_found = []
        self.sel_combo = {}
        self._bc_running, self._bc_stopping = False, False
        self._auto_flow, self._notify_ok, self.last_probe, self.scan_early = False, False, None, None
        self.hero_key = None
        self.b_stopbc = self._btn("⏹ Остановить поиск", self.stop_search)
        self.b_skipbc = self._btn("⏭ След. домен", self.skip_domain)
        self.b_stopbc.kind = "danger"
        self.b_stopbc.setVisible(False)
        self.b_skipbc.setVisible(False)
        self.setWindowTitle("anti-rkn")

        self.task = Task(self)
        self.task.line.connect(self._on_line)
        self.task.done.connect(self._task_done)
        self.task.partial.connect(self._on_partial)

        self._fade = None
        self._shown = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(1020, 740)

        self.bg = GlassBackground(self.st)
        self.setCentralWidget(self.bg)
        root = QVBoxLayout(self.bg)
        root.setContentsMargins(18, 14, 18, 10)
        root.setSpacing(8)

        head = QHBoxLayout()
        self.title_lbl = QLabel("anti-<span style='font-weight:300'>rkn</span>")
        self.title_lbl.setObjectName("appTitle")
        tf = QFont()
        tf.setPointSize(20)
        tf.setBold(True)
        self.title_lbl.setFont(tf)
        self.pill = StatusPill()
        head.addWidget(self.title_lbl)
        head.addStretch(1)
        head.addWidget(self.pill)
        root.addLayout(head)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self._build_status()
        self._build_telegram()
        self._build_install()
        self._build_strategies()
        self._build_log()
        self._build_settings()
        self._build_about()
        self.apply_mode()

        self.progress = BusyBar()
        self.progress.hide()
        self.status_lbl = QLabel("")
        bottom = QHBoxLayout()
        bottom.addWidget(self.status_lbl, 1)
        bottom.addWidget(self.b_skipbc)
        bottom.addWidget(self.b_stopbc)
        bottom.addWidget(self.progress)
        root.addLayout(bottom)

        self._build_tray()
        self.apply_theme()
        self.tabs.currentChanged.connect(self._on_tab)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(self.st["interval"] * 1000)
        QTimer.singleShot(300, self.startup_check)
        self.app.aboutToQuit.connect(self._cleanup_temps)

    def show_tab(self, i):
        if self.tabs.isTabVisible(i):
            self.tabs.setCurrentIndex(i)

    def apply_mode(self):
        adv = not self.st["simple_mode"]
        for i in (TAB_INSTALL, TAB_STRAT):    # «Установка», «Стратегии» — только в расширенном режиме
            self.tabs.setTabVisible(i, adv)
        if not self.tabs.isTabVisible(self.tabs.currentIndex()):
            self.tabs.setCurrentIndex(0)

    def _btn(self, text, fn):
        b = GlowButton(text)
        b.clicked.connect(lambda _=False: fn())
        return b

    def _set(self, k, v):
        self.st[k] = v
        save_settings(self.st)

    def choose(self, title, text, options):
        """Диалог выбора действия. options = [(key, подпись, normal|primary|danger)].
        Возвращает key или None (закрыт крестиком/Esc) — отдельная кнопка «Позже/Закрыть» не нужна."""
        d = ChoiceDialog(self, title, text, options)
        d.exec()
        return d.key

    def closeEvent(self, e):
        if self.st["tray"] and self.tray and self.tray.isVisible():
            self.hide()
            e.ignore()
        else:
            self.quit_app()

    def quit_app(self):
        if self.busy and QMessageBox.question(
                self, "Выход", "Выполняется операция. Всё равно выйти?") != QMessageBox.StandardButton.Yes:
            return
        save_settings(self.st)
        if self.tray:
            self.tray.hide()
        self._cleanup_temps()
        self.app.quit()
