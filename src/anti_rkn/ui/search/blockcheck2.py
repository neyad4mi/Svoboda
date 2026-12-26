"""Поиск стратегий через blockcheck2 (zapret2)."""

import os
import re
import time
from pathlib import Path

from ..qt import QMessageBox, QTimer

from ...constants import DOM_SVC, SERVICES, TAB_LOG
from ...core.scripts import BC_LOOP, POST_BASE
from ...core.strategies import clean_args, env_is_zero, parse_blockcheck2_line, strategy_kind
from ...settings import save_settings
from ...shell import env_args, host_path_exists, q


class Blockcheck2Mixin:
    """Поиск стратегий через blockcheck2 (zapret2)."""

    @staticmethod
    def _env_zero(env, name):
        return env_is_zero(env, name)

    def run_blockcheck(self):
        bc = Path(self.st["zdir"]) / "blockcheck2.sh"
        if not host_path_exists(bc):
            QMessageBox.warning(self, "Нет blockcheck2.sh", "blockcheck2.sh не найден в каталоге zapret2.")
            return
        sel = self.ask_services(
            "Поиск через blockcheck2",
            "Выберите сервисы. Служба zapret2 на время поиска будет остановлена, потом запущена снова. "
            "Найденные рабочие стратегии добавляются в список автоматически; поиск можно остановить "
            "в любой момент кнопкой «Остановить поиск» — найденное сохранится.")
        if not sel:
            return
        self.with_preflight(lambda pre, post: self._blockcheck_go(sel, pre, post), True)

    def stop_search(self):
        if not self._stopdir:
            return
        try:
            Path(self._stopdir, "stop").touch()
        except OSError as e:
            self.log(f"Не удалось остановить поиск: {e}")
            return
        self._bc_stopping = self._bc_user_stop = True
        self.log("Остановка поиска по запросу; найденные стратегии сохранятся…")
        self.update_buttons()

    def skip_domain(self):
        if self._stopdir:
            try:
                Path(self._stopdir, "skip").touch()
                self.log("Пропускаю текущий домен…")
            except OSError:
                pass

    def _bc_flush(self, force=False):
        """Отложенная запись настроек и обновление только затронутых списков (не чаще раза в секунду)."""
        if not getattr(self, "_bc_dirty", False):
            return
        now = time.monotonic()
        if not force and now - getattr(self, "_bc_last_flush", 0.0) < 1.0:
            return
        self._bc_dirty = False
        self._bc_last_flush = now
        svcs = getattr(self, "_bc_dirty_svcs", None)
        self._bc_dirty_svcs = set()
        save_settings(self.st)
        self.refresh_combos(svcs if svcs else None)

    def _bc_got(self, svc, dom, test, kind, args):
        args = clean_args(args)
        if not svc or not args or strategy_kind(args) is None:
            return
        cls = self._bc_dom.setdefault(dom, {"tls": set(), "tls13": set(), "quic": set()})
        cls["quic" if kind == "quic" else "tls"].add(args)
        if kind == "tls" and "tls13" in test:
            cls["tls13"].add(args)
        key = (svc, kind, args)
        if key not in self._bc_seen:
            self._bc_seen.add(key)
            self.bc_found.append((dom, kind, args))
            if self._add_found([args], "bc " + SERVICES[svc]["title"].split()[0], svc, save=False, refresh=False):
                self._bc_new += 1
            self._bc_dirty = True
            self._bc_dirty_svcs.add(svc)
            if (svc, kind) not in self._bc_picked and (kind == "tls" or SERVICES[svc]["quic"]):
                self._bc_picked.add((svc, kind))
                self._bc_flush(force=True)
                self._set_combo(svc, kind, args)
                self._save_selection()
            self._bc_flush()
            self.status_lbl.setText(f"blockcheck2: найдено стратегий — {len(self.bc_found)}")
            self.log(f"✔ {SERVICES[svc]['title']} ({dom}): {args[:100]}")
        self._bc_maybe_skip(svc, dom)

    def _bc_maybe_skip(self, svc, dom):
        """Автоостановка: для домена найдено достаточно рабочих стратегий — идём к следующему."""
        if not self.st["bc_autostop"] or self._bc_stopping or dom in self._bc_skipped or not self._stopdir:
            return
        c = self._bc_dom.get(dom)
        if not c or len(c["tls"]) < max(1, int(self.st["bc_stop_n"])):
            return
        env = self.st["bc_env"]
        if not self._env_zero(env, "ENABLE_HTTPS_TLS13") and not c["tls13"]:
            return
        if SERVICES[svc]["quic"] and not self._env_zero(env, "ENABLE_HTTP3") and not c["quic"]:
            return
        self._bc_skipped.add(dom)
        try:
            Path(self._stopdir, "skip").touch()
        except OSError:
            return
        self.log(f"Для {dom} найдено достаточно стратегий — перехожу к следующему домену")

    def _blockcheck_go(self, sel, pre, post):
        if self.busy:
            self._end_auto_flow()
            QMessageBox.information(self, "Занято", "Дождитесь завершения текущей операции.")
            return
        try:
            bc_env = env_args(self.st["bc_env"])
        except ValueError as e:
            if self._auto_flow:
                self._end_auto_flow()
            QMessageBox.warning(self, "blockcheck2", f"Неверные переменные blockcheck2: {e}")
            return
        jobs = [(k, d) for k in sel for d in SERVICES[k]["bc_domains"]]
        self._stopdir = self._mkdtemp("anti-rkn-stop-")
        s = self.head() + 'WAS=0; systemctl is-active --quiet "$SVC" && WAS=1\n'
        s += 'systemctl stop "$SVC" 2>/dev/null\n'
        s += "post_fix() {\n" + POST_BASE + post + "\n:\n}\n"
        s += ('restore() { post_fix; [ "$WAS" = 1 ] && systemctl start "$SVC"; }\n'
              "trap restore EXIT\ntrap 'exit 1' TERM INT\n")
        s += pre + "\n"
        s += (BC_LOOP.replace("@STOP@", q(os.path.join(self._stopdir, "stop")))
              .replace("@SKIP@", q(os.path.join(self._stopdir, "skip")))
              .replace("@BCENV@", bc_env))
        for k, d in jobs:
            s += f"run_dom {q(k)} {q(d)}\n"
        s += "echo BC_FINISHED\n"
        self.bc_found, self._bc_seen, self._bc_dom = [], set(), {}
        self._bc_picked, self._bc_skipped, self._bc_new, self._bc_idx = set(), set(), 0, 0
        self._bc_dirty, self._bc_dirty_svcs, self._bc_last_flush = False, set(), 0.0
        self._bc_user_stop, self._bc_stopping, self._bc_running = False, False, True
        if not self._auto_flow:
            self.show_tab(TAB_LOG)
        total = len(jobs)

        def hook(ln):
            m = re.match(r"BC_DOMAIN\|(\w+)\|(\S+)", ln)
            if m:
                self._bc_idx += 1
                self.log(f"→ blockcheck2: {m[2]} ({self._bc_idx}/{total})")
                self.status_lbl.setText(f"blockcheck2: {m[2]} ({self._bc_idx}/{total}), найдено: {len(self.bc_found)}")
                self._auto_progress(f"blockcheck2: {m[2]} ({self._bc_idx}/{total})")
                return True
            if ln.startswith("BC_STOPPING"):
                self.log("Останавливаю blockcheck2…")
                return True
            if ln.startswith("BC_SKIPPING"):
                self.log("Перехожу к следующему домену…")
                return True
            if ln.startswith("BC_FINISHED"):
                return True
            parsed = parse_blockcheck2_line(ln)
            if not parsed:
                return False
            test, dom, kind, args = parsed
            self._bc_got(DOM_SVC.get(dom), dom, test, kind, args)
            return False

        def done(code):
            self._bc_flush(force=True)
            if self._stopdir:
                self._drop_tmp(self._stopdir)
            self._stopdir = None
            self._bc_running = self._bc_stopping = False
            self.update_buttons()
            total_found, new = len(self.bc_found), self._bc_new
            self.log(f"blockcheck2: найдено стратегий — {total_found}, новых в списке — {new}")
            if code in (126, 127) and not total_found:
                self._end_auto_flow()
                QMessageBox.warning(self, "blockcheck2", "Не удалось получить права (pkexec) или запустить поиск.")
                return
            if self._auto_flow and not self._bc_user_stop:
                QTimer.singleShot(200, lambda: self.scan_presets(True))
                return
            if self._auto_flow:
                self._end_auto_flow()
            if not total_found:
                QMessageBox.information(self, "blockcheck2",
                                        "Рабочие стратегии не найдены или не распознаны. Посмотрите журнал: "
                                        "для IP-блокировок обход DPI не поможет, а формат вывода другой "
                                        "версии blockcheck2 мог отличаться.")
                return
            names = "\n".join(f"{SERVICES[k]['title']}: {self.sel_combo[k][0].currentText()}"
                              for k in SERVICES if self.sel_combo[k][0].currentData())
            k = self.choose(
                "blockcheck2",
                ("Поиск остановлен. " if self._bc_user_stop else "Поиск завершён. ")
                + f"Найдено рабочих стратегий: {total_found}, добавлено в список: {new}.\n\n"
                + (f"Выбраны:\n{names}\n\n" if names else "") + "Что дальше?",
                [("ping", "Проверить пинг и применить лучшие", "primary"),
                 ("apply", "Применить выбранное сразу", "normal"),
                 ("keep", "Оставить как есть", "normal")])
            if k == "ping":
                QTimer.singleShot(200, lambda: self.scan_presets(True))
            elif k == "apply":
                QTimer.singleShot(200, lambda: self.apply_selection(True))
        if not self.run_root(s, "blockcheck2 (поиск стратегий)", cb=done, hook=hook):
            if self._stopdir:
                self._drop_tmp(self._stopdir)
            self._stopdir = None
            self._bc_running = False
            self.update_buttons()
            if self._auto_flow:
                self._end_auto_flow()
