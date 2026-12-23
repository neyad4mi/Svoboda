"""Вкладка «Стратегии»: выбор по сервисам, config, свои стратегии."""

import os
import tempfile
import time
from pathlib import Path

from ..qt import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout,
                  QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
                  QMessageBox, QPlainTextEdit, QTableWidget, QTimer, QVBoxLayout, QWidget, Qt)

from ...constants import QUIC_PRESETS, SERVICES, TLS_PRESETS
from ...core.strategies import set_var
from ...settings import save_settings
from ...shell import q
from ..theme import GRAY, dot


class StrategiesMixin:
    """Вкладка «Стратегии»: выбор по сервисам, config, свои стратегии."""

    def _build_strategies(self):
        w = QWidget()
        lay = QVBoxLayout(w)

        g = QGroupBox("Выбор стратегий по сервисам")
        gl = QGridLayout(g)
        for j, h in enumerate(("", "Сервис", "TLS (TCP 443)", "QUIC (UDP 443)", "Доступность")):
            gl.addWidget(QLabel(f"<b>{h}</b>"), 0, j)
        self.st_av = {}
        for i, (k, v) in enumerate(SERVICES.items(), start=1):
            d, t = QLabel(dot(GRAY)), QLabel("—")
            d.setTextFormat(Qt.TextFormat.RichText)
            ct = QComboBox()
            ct.setMinimumWidth(340)
            cq = QComboBox()
            cq.setMinimumWidth(180)
            cq.setEnabled(v["quic"])
            ct.activated.connect(lambda _=0: self._save_selection())
            cq.activated.connect(lambda _=0: self._save_selection())
            gl.addWidget(d, i, 0)
            gl.addWidget(QLabel(v["title"]), i, 1)
            gl.addWidget(ct, i, 2)
            gl.addWidget(cq, i, 3)
            gl.addWidget(t, i, 4)
            self.sel_combo[k] = (ct, cq)
            self.st_av[k] = (d, t)
        lay.addWidget(g)
        hint = QLabel("«✓ 120 мс» — пинг (время HTTPS-отклика) до сайтов сервиса с этой стратегией, «✗» — не работает, "
                      "без значка — ещё не проверялась. Лучшие стратегии в списке идут первыми.")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        row = QHBoxLayout()
        self.b_scan = self._btn("⚡ Перебор и пинг стратегий", lambda: self.scan_presets(False))
        self.b_bc = self._btn("🔎 Поиск через blockcheck2", self.run_blockcheck)
        self.b_apply = self._btn("✔ Применить выбранное", lambda: self.apply_selection(False))
        self.b_show = self._btn("Показать конфиг", self.show_config)
        self.b_diag = self._btn("🩺 Диагностика сети", self.diagnose_now)
        self.b_apply.kind = self.b_scan.kind = "primary"
        for b in (self.b_scan, self.b_bc, self.b_apply, self.b_show, self.b_diag):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        self.b_bcw = self._btn("🚀 Поиск blockcheckw (быстро)", self.run_bcw)
        self.b_bcw_status = self._btn("📊 Статус блокировок (blockcheckw)", self.bcw_status)
        self.b_import = self._btn("📥 Импорт отчёта…", self.import_report)
        self.b_auto = self._btn("🤖 Авто-подбор (минимум кликов)", self.auto_select)
        self.b_auto.kind = "primary"
        for b in (self.b_bcw, self.b_bcw_status, self.b_import, self.b_auto):
            row2.addWidget(b)
        row2.addStretch(1)
        lay.addLayout(row2)

        self.b_auto_busy = False
        self.b_auto.setEnabled(True)
        self.auto_status = QLabel("")
        self.auto_status.setWordWrap(True)
        lay.addWidget(self.auto_status)

    def auto_select(self):
        if self.b_auto_busy:
            return
        self.b_auto_busy = True
        self.b_auto.setEnabled(False)
        self.b_auto.setText("🤖 Подбор...")

        def work():
            from ..core.strategies import auto_select_strategies
            return auto_select_strategies(self.st)

        def done(res):
            self.b_auto_busy = False
            self.b_auto.setEnabled(True)
            self.b_auto.setText("🤖 Авто-подбор (минимум кликов)")
            if isinstance(res, Exception):
                self.log(f"Авто-подбор: {res}")
                QMessageBox.warning(self, "Авто-подбор", f"Ошибка: {res}")
                return
            if not res:
                self.log("Авто-подбор: не найдено рабочих стратегий")
                QMessageBox.information(self, "Авто-подбор", "Не удалось найти рабочие стратегии.")
                return
            self.log(f"Авто-подбор: найдено {len(res)} стратегий")
            self.auto_status.setText("Стратегии найдены, применяю...")
            self.st["selected"] = res
            save_settings(self.st)
            self.refresh_combos()
            self.apply_selection(auto=True)

        from ..bus import run_async
        run_async(work, done)
        self.chk_autostop = QCheckBox("blockcheck2: переходить к следующему домену, когда найдены рабочие стратегии")
        self.chk_autostop.setChecked(bool(self.st["bc_autostop"]))
        self.chk_autostop.toggled.connect(lambda v: self._set("bc_autostop", v))
        lay.addWidget(self.chk_autostop)

        lay.addWidget(QLabel("Результаты перебора (двойной клик по строке — выбрать стратегию "
                             "для всех сервисов, где она сработала):"))
        self.mat = QTableWidget(0, 2 + len(SERVICES))
        self.mat.setHorizontalHeaderLabels(["Стратегия"] + [v["title"] for v in SERVICES.values()] + ["Итого"])
        self.mat.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.mat.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.mat.cellDoubleClicked.connect(self._matrix_pick)
        lay.addWidget(self.mat, 1)
        self.tabs.addTab(w, "Стратегии")
        self.refresh_combos()

    def strategies(self, kind):
        out = list(TLS_PRESETS if kind == "tls" else QUIC_PRESETS)
        out += [(c["name"], c["args"]) for c in self.st["custom"] if c["kind"] == kind]
        out += [(c["name"], c["args"]) for c in self.st["found"] if c["kind"] == kind]
        seen, res = set(), []
        for n, a in out:
            if a not in seen:
                seen.add(a)
                res.append((n, a))
        return res

    def _rank(self, svc, args):
        r = self.st["pings"].get(svc, {}).get(args)
        if not r:
            return (2, 0)
        if r.get("ok"):
            return (0, r.get("ms", 0))
        return (1, 0) if r.get("part") else (3, 0)

    def _ping_label(self, svc, args, name):
        r = self.st["pings"].get(svc, {}).get(args)
        if not r:
            return name
        if r.get("ok"):
            return f"✓ {r.get('ms', 0)} мс · {name}"
        return f"◐ {r['part']} · {name}" if r.get("part") else f"✗ · {name}"

    def _store_ping(self, svc, args, okc, n, ms):
        t = int(time.time())
        d = self.st["pings"].setdefault(svc, {})
        d[args] = ({"ok": True, "ms": ms, "t": t} if okc == n else
                   {"ok": False, "part": f"{okc}/{n}", "t": t} if okc else {"ok": False, "t": t})

    def refresh_combos(self):
        for k, (ct, cq) in self.sel_combo.items():
            cur = self.st["selected"].get(k, {})
            for combo, kind in ((ct, "tls"), (cq, "quic")):
                combo.clear()
                combo.addItem("— не использовать —", "")
                items = self.strategies(kind)
                if kind == "tls":
                    items = sorted(items, key=lambda it: self._rank(k, it[1]))
                for n, a in items:
                    combo.addItem(self._ping_label(k, a, n) if kind == "tls" else n, a)
                    tip = a
                    r = self.st["pings"].get(k, {}).get(a) if kind == "tls" else None
                    if r and r.get("t"):
                        tip += "\nПроверено: " + time.strftime("%d.%m %H:%M", time.localtime(r["t"]))
                    combo.setItemData(combo.count() - 1, tip, Qt.ItemDataRole.ToolTipRole)
                i = combo.findData(cur.get(kind, ""))
                combo.setCurrentIndex(max(0, i))

    def _save_selection(self):
        self.st["selected"] = {k: {"tls": ct.currentData() or "", "quic": cq.currentData() or ""}
                               for k, (ct, cq) in self.sel_combo.items()}
        save_settings(self.st)

    def _set_combo(self, k, kind, args):
        combo = self.sel_combo[k][0 if kind == "tls" else 1]
        combo.setCurrentIndex(max(0, combo.findData(args)))

    def current_selection(self):
        return {k: {"tls": ct.currentData() or "", "quic": cq.currentData() or ""}
                for k, (ct, cq) in self.sel_combo.items()}

    def build_opt(self, sel):
        z = self.st["zdir"]
        head = [f"--lua-init=@{z}/lua/zapret-lib.lua", f"--lua-init=@{z}/lua/zapret-antidpi.lua"]
        profiles, tcp, udp = [], False, False
        for k, c in sel.items():
            hosts = ",".join(SERVICES[k]["hosts"])
            if c.get("tls"):
                profiles.append(f"--filter-tcp=443 --hostlist-domains={hosts} {c['tls']}")
                tcp = True
            if c.get("quic"):
                profiles.append(f"--filter-udp=443 --hostlist-domains={hosts} {c['quic']}")
                udp = True
        if not profiles:
            return None, False, False
        lines = list(head)
        for i, p in enumerate(profiles):
            if i:
                lines.append("--new")
            lines.append(p)
        return "\n".join(lines), tcp, udp

    def read_config(self):
        d = Path(self.st["zdir"])
        for n in ("config", "config.default"):
            try:
                return (d / n).read_text(encoding="utf-8")
            except OSError:
                continue
        raise RuntimeError("Не удалось прочитать config zapret2")

    def make_config(self, base, sel):
        opt, tcp, udp = self.build_opt(sel)
        if opt is None:
            return None
        t = set_var(base, "NFQWS2_ENABLE", "1", quote=False)
        t = set_var(t, "NFQWS2_PORTS_TCP", "443" if tcp else "")
        t = set_var(t, "NFQWS2_PORTS_UDP", "443" if udp else "")
        return set_var(t, "NFQWS2_OPT", "\n" + opt + "\n")

    def show_config(self):
        try:
            txt = self.make_config(self.read_config(), self.current_selection())
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", str(e))
            return
        if txt is None:
            QMessageBox.information(self, "Конфиг", "Не выбрано ни одной стратегии.")
            return
        d = QDialog(self)
        d.setWindowTitle("Итоговый config (будет записан в " + self.st["zdir"] + "/config)")
        d.resize(820, 560)
        lay = QVBoxLayout(d)
        e = QPlainTextEdit(txt)
        e.setReadOnly(True)
        lay.addWidget(e)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.exec()

    def apply_selection(self, auto):
        try:
            txt = self.make_config(self.read_config(), self.current_selection())
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", str(e))
            return
        if txt is None:
            QMessageBox.information(self, "Применение", "Выберите хотя бы одну стратегию.")
            return
        if not auto and QMessageBox.question(
                self, "Применить", "Записать config и перезапустить службу?\n"
                "При ошибке запуска прежний config будет восстановлен."
        ) != QMessageBox.StandardButton.Yes:
            return
        fd, tmp = tempfile.mkstemp(prefix="zapret2-cfg-")
        with os.fdopen(fd, "w") as f:
            f.write(txt)
        os.chmod(tmp, 0o644)
        s = self.head() + 'cp "$ZDIR/config" "$ZDIR/config.launcher.bak"\n'
        s += f'install -m 644 {q(tmp)} "$ZDIR/config"\n'
        if self.st["autostart"]:
            s += 'systemctl enable "$SVC" >/dev/null 2>&1 || true\n'
        s += ('systemctl restart "$SVC"\nsleep 3\n'
              'if systemctl is-active --quiet "$SVC" && pgrep -x nfqws2 >/dev/null; then echo APPLY_OK\n'
              'else echo APPLY_FAIL; cp "$ZDIR/config.launcher.bak" "$ZDIR/config"; systemctl restart "$SVC"; exit 1; fi\n')
        self._save_selection()

        def done(code):
            try:
                os.unlink(tmp)
            except OSError:
                pass
            if code == 0:
                QTimer.singleShot(1500, self.check_now)
                self.log("Конфигурация применена. Проверьте доступность на вкладке «Статус».")
                if self._notify_ok:
                    self._notify_ok = False
                    QMessageBox.information(
                        self, "Готово ✓",
                        "Обход включён. Окно можно закрыть — программа свернётся в трей. Открывать её нужно, "
                        "только если что-то перестанет работать: нажмите «Подобрать заново».")
            else:
                QMessageBox.critical(self, "Не удалось применить",
                                     "Служба не запустилась с новым config — прежний восстановлен. "
                                     "Вероятно, синтаксис стратегии не подходит вашей версии zapret2. "
                                     "Смотрите журнал.")
        self.run_root(s, "Применение конфигурации", cb=done)

    def add_custom(self):
        name, ok = QInputDialog.getText(self, "Своя стратегия", "Название:")
        if not ok or not name.strip():
            return
        args, ok = QInputDialog.getText(
            self, "Своя стратегия", "Аргументы nfqws2 (без --lua-init и фильтров), например:\n"
            "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld", QLineEdit.EchoMode.Normal)
        if not ok or not args.strip():
            return
        kind, ok = QInputDialog.getItem(self, "Своя стратегия", "Тип:", ["tls", "quic"], 0, False)
        if ok:
            self.st["custom"].append({"name": name.strip(), "args": args.strip(), "kind": kind})
            save_settings(self.st)
            self.refresh_combos()

    def del_custom(self):
        names = [c["name"] for c in self.st["custom"]]
        if not names:
            QMessageBox.information(self, "Свои стратегии", "Список пуст.")
            return
        n, ok = QInputDialog.getItem(self, "Удалить", "Стратегия:", names, 0, False)
        if ok:
            self.st["custom"] = [c for c in self.st["custom"] if c["name"] != n]
            save_settings(self.st)
            self.refresh_combos()

    def clear_found(self):
        self.st["found"] = []
        self.st["pings"] = {}
        save_settings(self.st)
        self.refresh_combos()
