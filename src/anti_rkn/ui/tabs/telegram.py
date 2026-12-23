"""Вкладка «Telegram»: локальный прокси и подбор публичных прокси."""

import subprocess
import threading

from ..qt import (QAbstractItemView, QApplication, QCheckBox, QGroupBox, QHBoxLayout, QHeaderView,
                  QLabel, QMessageBox, QTableWidget, QTableWidgetItem, QTimer, QVBoxLayout,
                  QWidget)

from ...constants import TAB_TG
from ...core.telegram import TG_TYPE_NAME, tg_link, tg_scan
from ...core.tgproxy import (TGP_FALLBACK_MAX, tgp_fallback_ok, tgp_install, tgp_link, tgp_start,
                             tgp_status, tgp_stop)
from ...paths import TGP_BIN, TGP_UNIT_NAME
from ...settings import save_settings
from ..bus import run_async


class TelegramMixin:
    """Вкладка «Telegram»: локальный прокси и подбор публичных прокси."""

    def _build_telegram(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        g = QGroupBox("Локальный прокси на вашем компьютере (рекомендуется)")
        gl = QVBoxLayout(g)
        gi = QLabel("Прокси tg-ws-proxy поднимается прямо у вас и ходит к Telegram по WebSocket — чужие серверы не нужны. "
                    "Если прямой путь заблокирован, он использует запасные: общие домены и найденные публичные прокси.")
        gi.setWordWrap(True)
        gl.addWidget(gi)
        self.tgp_status = QLabel("")
        self.tgp_status.setWordWrap(True)
        gl.addWidget(self.tgp_status)
        r1 = QHBoxLayout()
        self.b_tgp_on = self._btn("✨ Включить локальный прокси", self.tgp_enable)
        self.b_tgp_on.kind = "primary"
        r1.addWidget(self.b_tgp_on)
        r1.addWidget(self._btn("✈ Открыть в Telegram", self.tgp_open))
        r1.addWidget(self._btn("⏹ Выключить", self.tgp_off))
        r1.addStretch(1)
        gl.addLayout(r1)
        r2 = QHBoxLayout()
        self.tgp_auto = QCheckBox("Запускать при входе в систему")
        self.tgp_auto.setChecked(bool(self.st["tgp_autostart"]))
        self.tgp_auto.toggled.connect(lambda v: self._set("tgp_autostart", v))
        self.tgp_fb = QCheckBox("Публичные прокси — запасными (обновляются после поиска)")
        self.tgp_fb.setChecked(bool(self.st["tgp_fallback"]))
        self.tgp_fb.toggled.connect(lambda v: self._set("tgp_fallback", v))
        r2.addWidget(self.tgp_auto)
        r2.addWidget(self.tgp_fb)
        r2.addStretch(1)
        gl.addLayout(r2)
        lay.addWidget(g)
        self._tgp_busy, self._tg_fb_mode = False, False
        info = QLabel("Не работает локальный прокси? Ниже — подбор публичных прокси.\n\nTelegram не открывается? Программа возьмёт публичные прокси из открытых списков, проверит их "
                      "с вашей линии и покажет самые быстрые. Выберите прокси — Telegram предложит его включить.")
        info.setWordWrap(True)
        lay.addWidget(info)
        row = QHBoxLayout()
        self.b_tg_find = self._btn("🔎 Найти прокси для Telegram", self.tg_find)
        self.b_tg_find.kind = "primary"
        self.b_tg_stop = self._btn("⏹ Остановить", self.tg_stop_scan)
        self.b_tg_stop.setVisible(False)
        row.addWidget(self.b_tg_find)
        row.addWidget(self.b_tg_stop)
        row.addStretch(1)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        self.tg_chk = {}
        for key in ("mtproto", "socks5"):
            cb = QCheckBox(TG_TYPE_NAME[key] + (" (рекомендуется)" if key == "mtproto" else ""))
            cb.setChecked(key in self.st["tg_types"])
            cb.toggled.connect(lambda _v: self._set("tg_types", [k for k, c in self.tg_chk.items() if c.isChecked()]))
            self.tg_chk[key] = cb
            row2.addWidget(cb)
        self.tg_auto = QCheckBox("Сразу открыть лучший в Telegram")
        self.tg_auto.setChecked(bool(self.st["tg_auto"]))
        self.tg_auto.toggled.connect(lambda v: self._set("tg_auto", v))
        row2.addWidget(self.tg_auto)
        row2.addStretch(1)
        lay.addLayout(row2)
        self.tg_status = QLabel("")
        self.tg_status.setWordWrap(True)
        lay.addWidget(self.tg_status)
        self.tg_table = QTableWidget(0, 4)
        self.tg_table.setHorizontalHeaderLabels(["Тип", "Сервер", "Пинг", "Список"])
        self.tg_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tg_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tg_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tg_table.cellDoubleClicked.connect(lambda r, _c: self.tg_open(r))
        lay.addWidget(self.tg_table, 1)
        row3 = QHBoxLayout()
        row3.addWidget(self._btn("✈ Подключить выбранный", lambda: self.tg_open(self.tg_table.currentRow())))
        row3.addWidget(self._btn("📋 Копировать ссылку", self.tg_copy))
        row3.addStretch(1)
        lay.addLayout(row3)
        note = QLabel("Публичные прокси держат незнакомые люди: они видят, что вы подключаетесь к Telegram, но не "
                      "переписку — её шифрует сам Telegram. Пинг здесь — доступность адреса с вашей линии; "
                      "окончательно работоспособность покажет Telegram (✓ — прокси прошёл проверку ядром tg-ws-proxy).")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.tabs.addTab(w, "Telegram")
        self.tg_results, self.tg_prog, self.tg_stop, self.tg_running = [], {}, threading.Event(), False
        self.tg_timer = QTimer(self)
        self.tg_timer.setInterval(400)
        self.tg_timer.timeout.connect(self._tg_poll)
        self.tabs.currentChanged.connect(lambda i: self._tgp_refresh() if i == TAB_TG else None)
        QTimer.singleShot(800, self._tgp_refresh)

    def _tgp_refresh(self):
        port = int(self.st["tgp_port"])
        s = tgp_status(port)
        nfb = len(self.st["tgp_fallbacks"])
        if not s["installed"]:
            t = "Не установлен. Нажмите «Включить» — программа сама скачает tg-ws-proxy и запустит его."
        elif s["listening"]:
            t = f"Работает: 127.0.0.1:{port}" + (f" · запасных публичных прокси: {nfb}" if nfb else "")
        elif s["active"]:
            t = "Запущен, но порт не отвечает — смотрите журнал: journalctl --user -u " + TGP_UNIT_NAME
        else:
            t = "Установлен, но выключен."
        self.tgp_status.setText(t)
        self.b_tgp_on.setText("🔄 Перезапустить локальный прокси" if s["listening"] else "✨ Включить локальный прокси")

    def tgp_enable(self):
        if self._tgp_busy:
            return
        self._tgp_busy = True
        self.b_tgp_on.setEnabled(False)
        need = not TGP_BIN.exists()
        self.tgp_status.setText("Скачиваю tg-ws-proxy и проверяю контрольную сумму…" if need else "Запускаю…")
        port, auto, fbs = int(self.st["tgp_port"]), bool(self.st["tgp_autostart"]), list(self.st["tgp_fallbacks"])

        def work():
            ver = tgp_install() if need else ""
            ok, msg = tgp_start(port, auto, fbs)
            return ok, msg, ver

        def done(res):
            self._tgp_busy = False
            self.b_tgp_on.setEnabled(True)
            if isinstance(res, Exception):
                self.log(f"tg-ws-proxy: {res}")
                self._tgp_refresh()
                QMessageBox.warning(self, "Локальный прокси", f"Не удалось: {res}")
                return
            ok, msg, ver = res
            self._tgp_refresh()
            if not ok:
                self.log(f"tg-ws-proxy: {msg}")
                QMessageBox.warning(self, "Локальный прокси", msg)
                return
            self.log("tg-ws-proxy запущен" + (f" ({ver})" if ver else ""))
            self.tgp_open()
            if self.st["tgp_fallback"] and not self.st["tgp_fallbacks"] and not self.tg_running:
                self.log("Подбираю запасные публичные прокси…")
                self.tg_find(["mtproto"], fb=True)
        run_async(work, done)

    def tgp_open(self):
        link = tgp_link(self.st["tgp_port"])
        if not link:
            QMessageBox.information(self, "Локальный прокси", "Сначала включите локальный прокси.")
            return
        try:
            subprocess.Popen(["xdg-open", link], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            QApplication.clipboard().setText(link)
            QMessageBox.information(self, "Локальный прокси", "Не удалось открыть Telegram. Ссылка скопирована — "
                                                              "откройте её в Telegram.")

    def tgp_off(self):
        rc, out = tgp_stop()
        self.log("tg-ws-proxy выключен" if rc == 0 else f"tg-ws-proxy: {out}")
        self._tgp_refresh()

    def tgp_set_fallbacks(self, results):
        """Лучшие публичные MTProto-прокси (проверенные ядром — первыми) — запасными для локального прокси."""
        order = {"ok": 0, None: 1}
        good = sorted([r for r in results if r["type"] == "mtproto" and tgp_fallback_ok(r["secret"])
                       and r.get("check") != "fail"], key=lambda r: (order.get(r.get("check"), 1), r["ms"]))
        fbs = [f"{r['host']}:{r['port']}:{r['secret']}" for r in good[:TGP_FALLBACK_MAX]]
        if not fbs or set(fbs) == set(self.st["tgp_fallbacks"]):
            return
        self.st["tgp_fallbacks"] = fbs
        save_settings(self.st)
        self.log(f"Запасные прокси для локального прокси обновлены: {len(fbs)}")
        if tgp_status(self.st["tgp_port"])["active"]:
            port, auto = int(self.st["tgp_port"]), bool(self.st["tgp_autostart"])
            run_async(lambda: tgp_start(port, auto, fbs), lambda _r: self._tgp_refresh())
        else:
            self._tgp_refresh()

    def tg_find(self, types=None, fb=False):
        if self.tg_running:
            return
        self._tg_fb_mode = fb
        types = types or [k for k, c in self.tg_chk.items() if c.isChecked()]
        if not types:
            QMessageBox.information(self, "Telegram", "Отметьте хотя бы один тип прокси.")
            return
        self.tg_running = True
        self.tg_stop.clear()
        self.tg_prog = {"phase": "Загружаю списки прокси…", "done": 0, "total": 0, "found": 0, "results": [], "notes": []}
        self.tg_table.setRowCount(0)
        self.tg_results = []
        self.b_tg_find.setEnabled(False)
        self.b_tg_stop.setVisible(True)
        self.tg_timer.start()
        self.log("Telegram: поиск прокси — " + ", ".join(TG_TYPE_NAME[t] for t in types))
        run_async(lambda: tg_scan(types, self.tg_prog, self.tg_stop), self._tg_done)

    def tg_stop_scan(self):
        self.tg_stop.set()
        self.tg_status.setText("Останавливаю…")

    @staticmethod
    def _tg_sorted(results):
        order = {"ok": 0, None: 1, "fail": 2}
        return sorted(results, key=lambda r: (0 if r["type"] == "mtproto" else 1, order.get(r.get("check"), 1), r["ms"]))

    def _tg_fill(self, results):
        rows = self._tg_sorted(results)[:200]
        self.tg_results = rows
        self.tg_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            ping = {"ok": f"✓ {int(r['ms'])} мс", "fail": "✗ не прошёл"}.get(r.get("check"), f"{int(r['ms'])} мс")
            for j, t in enumerate((TG_TYPE_NAME[r["type"]], f"{r['host']}:{r['port']}", ping, r["src"])):
                self.tg_table.setItem(i, j, QTableWidgetItem(t))

    def _tg_poll(self):
        p = self.tg_prog
        if p.get("total"):
            self.tg_status.setText(f"{p['phase']} {p['done']}/{p['total']} · доступных: {p['found']}")
        else:
            self.tg_status.setText(p.get("phase", ""))
        res = list(p.get("results", []))
        if len(res) != len(self.tg_results) and len(res) <= 200:
            self._tg_fill(res)

    def _tg_done(self, res):
        self.tg_timer.stop()
        self.tg_running = False
        self.b_tg_find.setEnabled(True)
        self.b_tg_stop.setVisible(False)
        if isinstance(res, Exception):
            self.tg_status.setText(f"Не получилось: {res}")
            self.log(f"Telegram: ошибка поиска — {res}")
            return
        for n in self.tg_prog.get("notes", []):
            self.log("Telegram: " + n)
        self._tg_fill(res)
        fb, self._tg_fb_mode = self._tg_fb_mode, False
        if self.st["tgp_fallback"] and TGP_BIN.exists():
            self.tgp_set_fallbacks(res)
        if not self.tg_results:
            self.tg_status.setText("Доступных прокси не найдено. Списки могли не загрузиться (GitHub недоступен?) — "
                                   "смотрите журнал; попробуйте включить обход или повторить позже.")
            return
        self.tg_status.setText(f"Найдено доступных: {len(res)}. Лучший — в первой строке; двойной щелчок подключает.")
        self.tg_table.selectRow(0)
        if fb or self.tg_stop.is_set():
            return
        if self.st["tg_auto"] and not (TGP_BIN.exists() and tgp_status(self.st["tgp_port"])["listening"]):
            self.tg_open(0)

    def tg_open(self, row):
        if not (0 <= row < len(self.tg_results)):
            QMessageBox.information(self, "Telegram", "Выберите прокси в таблице.")
            return
        link = tg_link(self.tg_results[row])
        try:
            subprocess.Popen(["xdg-open", link], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.log(f"Telegram: открываю {link.split('&secret')[0]}")
        except OSError:
            QApplication.clipboard().setText(link)
            QMessageBox.information(self, "Telegram", "Не удалось открыть Telegram автоматически. Ссылка скопирована — "
                                                      "откройте её в Telegram.")

    def tg_copy(self):
        row = self.tg_table.currentRow()
        if 0 <= row < len(self.tg_results):
            QApplication.clipboard().setText(tg_link(self.tg_results[row]))
            self.tg_status.setText("Ссылка скопирована.")
