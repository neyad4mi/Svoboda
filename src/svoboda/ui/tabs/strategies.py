"""Вкладка «Стратегии»: выбор по сервисам, config, свои стратегии."""

import os
import time
from pathlib import Path

from ..qt import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout,
                  QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
                  QMessageBox, QPlainTextEdit, QTableWidget, QTimer, QVBoxLayout, QWidget, Qt)

from ...constants import PING_TTL_SEC, QUIC_PRESETS, SERVICES, TLS_PRESETS
from ...core.strategies import set_var
from ...settings import save_settings
from ...shell import host_read, q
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
        self.b_auto_pick = self._btn("🤖 Авто-подбор (минимум кликов)", self.auto_select)
        self.b_auto_pick.kind = "primary"
        for b in (self.b_bcw, self.b_bcw_status, self.b_import, self.b_auto_pick):
            row2.addWidget(b)
        row2.addStretch(1)
        lay.addLayout(row2)

        self.auto_status = QLabel("")
        self.auto_status.setWordWrap(True)
        lay.addWidget(self.auto_status)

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

    def auto_select(self):
        """Автоподбор: только реальная проверка через блокировку/обход (blockcheckw → blockcheck2 → пресеты)."""
        if self.busy or self._auto_flow:
            return
        if not self.state.get("installed"):
            QMessageBox.information(self, "Авто-подбор", "Сначала установите zapret2.")
            return
        self._auto_flow = True
        self.auto_status.setText("Автоподбор: проверяю сеть и запускаю поиск рабочих стратегий…")
        self.log("Авто-подбор: blockcheckw → blockcheck2 → пресеты (без фиктивного dry-run)")
        self.update_buttons()
        self.auto_search()

    def _end_auto_flow(self):
        self._auto_flow = False
        drop = getattr(self, "_drop_bcw_tmp", None)
        if drop:
            drop()
        self.auto_status.setText("")
        self.update_buttons()

    def _auto_progress(self, text):
        if getattr(self, "_auto_flow", False):
            self.auto_status.setText("Автоподбор: " + text)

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

    def _ping_get(self, svc, args):
        """Свежий результат пинга (старше PING_TTL_SEC считается устаревшим)."""
        r = self.st["pings"].get(svc, {}).get(args)
        if not r:
            return None
        t = r.get("t")
        if isinstance(t, (int, float)) and t and time.time() - t > PING_TTL_SEC:
            return None
        return r

    def _rank(self, svc, args):
        r = self._ping_get(svc, args)
        if not r:
            return (2, 0)
        if r.get("ok"):
            return (0, r.get("ms", 0))
        return (1, 0) if r.get("part") else (3, 0)

    def _ping_label(self, svc, args, name):
        r = self._ping_get(svc, args)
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

    def refresh_combos(self, svcs=None):
        """Обновляет списки стратегий; svcs — только указанные сервисы (точечное обновление)."""
        targets = self.sel_combo.items() if svcs is None else [
            (k, self.sel_combo[k]) for k in svcs if k in self.sel_combo]
        for k, (ct, cq) in targets:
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
                    r = self._ping_get(k, a) if kind == "tls" else None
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
        # --lua-init добавляет инициализация zapret2 (NFQWS2_OPT_BASE), дублировать его в config не нужно.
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
        lines = []
        for i, p in enumerate(profiles):
            if i:
                lines.append("--new")
            lines.append(p)
        return "\n".join(lines), tcp, udp

    def read_config(self):
        d = Path(self.st["zdir"])
        for n in ("config", "config.default"):
            try:
                return host_read(d / n)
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
        fd, tmp = self._mkstemp("zapret2-cfg-")
        with os.fdopen(fd, "w") as f:
            f.write(txt)
        os.chmod(tmp, 0o644)
        s = self.head() + (
            'BAK=""; HAD=0\n'
            'if [ -f "$ZDIR/config" ]; then HAD=1; BAK=$(mktemp); cp "$ZDIR/config" "$BAK"; '
            '[ -f "$ZDIR/config.launcher.bak" ] || cp "$ZDIR/config" "$ZDIR/config.launcher.bak"; fi\n')
        s += f'install -m 644 {q(tmp)} "$ZDIR/config"\n'
        if self.st["autostart"]:
            s += 'systemctl enable "$SVC" >/dev/null 2>&1 || true\n'
        s += ('systemctl restart "$SVC"\nsleep 3\n'
              'if systemctl is-active --quiet "$SVC" && pgrep -x nfqws2 >/dev/null; then echo APPLY_OK; '
              '[ -n "$BAK" ] && rm -f "$BAK"\n'
              'else echo APPLY_FAIL; '
              'if [ "$HAD" = 1 ]; then cp "$BAK" "$ZDIR/config"; else rm -f "$ZDIR/config"; fi; '
              '[ -n "$BAK" ] && rm -f "$BAK"; systemctl restart "$SVC"; exit 1; fi\n')
        self._save_selection()

        def done(code):
            self._drop_tmp(tmp)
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
        if not self.run_root(s, "Применение конфигурации", cb=done):
            self._drop_tmp(tmp)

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
