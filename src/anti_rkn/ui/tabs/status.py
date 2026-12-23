"""Вкладка «Статус»: состояние службы, монитор доступности, управление службой."""

import time

from ..qt import (QCheckBox, QFont, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                  QSystemTrayIcon, QTimer, QVBoxLayout, QWidget, Qt)

from ...constants import SERVICES
from ...core.state import do_probes, get_state
from ..bus import run_async
from ..theme import GRAY, GREEN, RED, dot


class StatusMixin:
    """Вкладка «Статус»: состояние службы, монитор доступности, управление службой."""

    def update_hero(self):
        s, res = self.state, self.last_probe
        key, btn = None, ""
        if self.busy:
            title, text = "Подождите, идёт работа…", "Ход выполнения — в строке внизу. Окно можно свернуть."
        elif not s:
            title, text = "Проверяю состояние…", ""
        elif not s.get("installed"):
            title, key, btn = "Обход блокировок не установлен", "install", "✨ Установить и настроить"
            text = ("Нажмите кнопку — программа сама скачает zapret2, подберёт рабочий способ обхода для "
                    "Discord, YouTube и RuTracker и включит его. Понадобится пароль администратора.")
        elif not s.get("active"):
            if s.get("unit"):
                title, key, btn, text = "Обход выключен", "start", "▶ Включить", "Нажмите, чтобы запустить обход."
            else:
                title, key, btn = "Обход не настроен", "auto", "✨ Настроить автоматически"
                text = "Программа сама подберёт рабочий способ обхода и включит его."
        else:
            act = self.active_services()
            bad = [SERVICES[k]["title"] for k, r in (res or {}).items() if not r["ok"] and k in act]
            if res and not bad:
                title, text = "Всё работает ✓", ("Discord, YouTube и RuTracker открываются. Больше ничего делать не нужно — "
                                                "окно можно закрыть, программа свернётся в трей.")
                key, btn = "auto", "🔄 Подобрать заново"
            elif bad:
                title, key, btn = "Обход включён, но не всё открывается", "auto", "🔧 Подобрать заново"
                text = "Не открывается: " + ", ".join(bad) + ". Программа попробует подобрать другой способ."
            else:
                title, key, btn, text = "Обход включён", "auto", "🔄 Подобрать заново", "Проверяю доступность сервисов…"
        self.hero_title.setText(title)
        self.hero_text.setText(text)
        self.hero_text.setVisible(bool(text))
        self.hero_key = key
        self.b_hero.setText(btn)
        self.b_hero.setVisible(bool(key) and not self.busy)

    def hero_action(self):
        k = self.hero_key
        if k == "install":
            self.install(False)
        elif k == "start":
            self.svc_action("start")
        elif k == "auto":
            self.auto_setup()

    def _build_status(self):
        w = QWidget()
        lay = QVBoxLayout(w)

        h = QGroupBox("Состояние")
        hl = QVBoxLayout(h)
        self.hero_title, self.hero_text = QLabel(), QLabel()
        hf = QFont()
        hf.setPointSize(16)
        hf.setBold(True)
        self.hero_title.setFont(hf)
        self.hero_text.setWordWrap(True)
        self.b_hero = self._btn("", self.hero_action)
        self.b_hero.kind = "primary"
        for x in (self.hero_title, self.hero_text, self.b_hero):
            hl.addWidget(x)
        lay.addWidget(h)

        g = QGroupBox("Служба zapret2")
        f = QFormLayout(g)
        self.lbl_inst, self.lbl_svc = QLabel(), QLabel()
        self.lbl_auto, self.lbl_pid = QLabel(), QLabel()
        for t, l in (("Установлен:", self.lbl_inst), ("Состояние:", self.lbl_svc),
                     ("Автозапуск:", self.lbl_auto), ("Процесс nfqws2:", self.lbl_pid)):
            l.setTextFormat(Qt.TextFormat.RichText)
            f.addRow(t, l)
        lay.addWidget(g)

        row = QHBoxLayout()
        self.b_start = self._btn("▶ Запустить", lambda: self.svc_action("start"))
        self.b_stop = self._btn("■ Остановить", lambda: self.svc_action("stop"))
        self.b_restart = self._btn("⟳ Перезапустить", lambda: self.svc_action("restart"))
        self.b_toggle_auto = self._btn("Автозапуск вкл/выкл", self.toggle_autostart)
        for b in (self.b_start, self.b_stop, self.b_restart, self.b_toggle_auto):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        g2 = QGroupBox("Доступность сервисов (монитор)")
        gl = QGridLayout(g2)
        self.av = {}
        for i, (k, v) in enumerate(SERVICES.items()):
            d, t = QLabel(dot(GRAY)), QLabel("не проверялось")
            d.setTextFormat(Qt.TextFormat.RichText)
            gl.addWidget(d, i, 0)
            gl.addWidget(QLabel(v["title"]), i, 1)
            gl.addWidget(t, i, 2)
            self.av[k] = (d, t)
        gl.setColumnStretch(2, 1)
        lay.addWidget(g2)

        row2 = QHBoxLayout()
        self.b_check = self._btn("Проверить сейчас", self.check_now)
        self.chk_monitor = QCheckBox("Автоматический мониторинг")
        self.chk_monitor.setChecked(self.st["monitor"])
        self.chk_monitor.toggled.connect(lambda v: self._set("monitor", v))
        self.lbl_last = QLabel("")
        row2.addWidget(self.b_check)
        row2.addWidget(self.chk_monitor)
        row2.addWidget(self.lbl_last)
        row2.addStretch(1)
        lay.addLayout(row2)
        note = QLabel("Проверка = доступность HTTPS через curl. Для googlevideo это не гарантирует "
                      "отсутствие замедления видео — проверьте воспроизведение вручную.")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch(1)
        self.tabs.addTab(w, "Статус")

    def refresh_state(self, then=None, deep=False):
        st = dict(self.st)

        def done(s):
            if isinstance(s, Exception):
                return
            self._on_state(s)
            if then:
                then(s)
        run_async(lambda: get_state(st, deep), done)

    def _on_state(self, s):
        self.state = s
        self.lbl_inst.setText(dot(GREEN) + " да" if s["installed"] else dot(RED) + " нет")
        self.lbl_svc.setText(dot(GREEN) + " работает" if s["active"] else dot(RED) + " остановлена")
        self.lbl_auto.setText("включён" if s["enabled"] else ("выключен" if s["unit"] else "служба не создана"))
        self.lbl_pid.setText(", ".join(s["pids"]) if s["pids"] else "—")
        if self.prev_active and not s["active"] and self.tray:
            self.tray.showMessage("anti-rkn", "Служба zapret2 остановлена", QSystemTrayIcon.MessageIcon.Warning, 4000)
        self.prev_active = s["active"]
        if not s["installed"]:
            self.pill.set_state("Не установлен", GRAY, False)
        elif s["active"]:
            self.pill.set_state("Работает", GREEN, True)
        else:
            self.pill.set_state("Остановлена", RED, False)
        self.update_buttons()

    def tick(self):
        self.refresh_state()
        if self.st["monitor"] and not self.busy:
            self.check_now(silent=True)

    def check_now(self, silent=False):
        if self._probing:
            return
        self._probing = True
        if not silent:
            self.status_lbl.setText("Проверка доступности…")
        to = self.st["timeout"]

        def done(res):
            self._probing = False
            if not silent and not self.busy:
                self.status_lbl.setText("")
            if isinstance(res, Exception):
                self.log(f"Ошибка проверки: {res}")
                return
            self.last_probe = res
            self.update_hero()
            for k, r in res.items():
                col = GREEN if r["ok"] else RED
                txt = f"доступен, {r['ms']} мс" if r["ok"] else "недоступен"
                for d, t in (self.av[k], self.st_av[k]):
                    d.setText(dot(col))
                    t.setText(txt)
            self.lbl_last.setText("Последняя проверка: " + time.strftime("%H:%M:%S"))
        run_async(lambda: do_probes(to), done)

    def svc_action(self, act):
        script = self.head() + f'systemctl {act} "$SVC"\nsleep 1\nsystemctl --no-pager -l status "$SVC" | head -n 12\n'
        titles = {"start": "Запуск службы", "stop": "Остановка службы", "restart": "Перезапуск службы"}
        self.run_root(script, titles[act],
                      cb=(lambda c: QTimer.singleShot(3000, self.check_now)) if act != "stop" else None)

    def toggle_autostart(self):
        act = "disable" if self.state.get("enabled") else "enable"
        self.run_root(self.head() + f'systemctl {act} "$SVC"\n', f"Автозапуск: {act}")
