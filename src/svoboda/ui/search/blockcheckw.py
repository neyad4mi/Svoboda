"""Параллельный поиск и проверка стратегий через blockcheckw (rcd27)."""

import json
import os
import re
import time
from pathlib import Path

from ..qt import QFileDialog, QMessageBox, QTimer

from ...constants import BCW_WORK_MAX, FOUND_MAX, QUIC_PRESETS, SERVICES, TAB_LOG, TLS_PRESETS
from ...core.diagnose import BC_HOSTS
from ...core.releases import BCW_BIN, bcw_install_sh, fetch_bcw
from ...core.scripts import BCW_LOOP, POST_BASE
from ...core.strategies import clean_args, json_strategies, strategy_kind, text_strategies
from ...settings import save_settings
from ...shell import host_path_exists, host_which, q
from ..bus import run_async


class BlockcheckwMixin:
    """Параллельный поиск и проверка стратегий через blockcheckw (rcd27)."""

    def bcw_path(self):
        return host_which("blockcheckw") or (BCW_BIN if host_path_exists(BCW_BIN) else None)

    def _drop_bcw_tmp(self):
        tmp = getattr(self, "_bcw_tmp", None)
        if tmp:
            self._drop_tmp(tmp)
            self._bcw_tmp = None

    def install_bcw(self):
        if QMessageBox.question(
                self, "blockcheckw",
                "blockcheckw — сторонняя программа (автор rcd27, github.com/rcd27/blockcheckw).\n"
                "Будет скачан бинарный релиз с GitHub (SHA256 сверяется с файлом из того же релиза) "
                "и установлен в /usr/local/bin. Запускается от root через pkexec.\n\nПродолжить?"
        ) != QMessageBox.StandardButton.Yes:
            return
        tmp = self._mkdtemp("zapret2-bcw-")
        self.set_busy(True, "Загрузка blockcheckw…")

        def done(res):
            self.set_busy(False)
            if isinstance(res, Exception):
                self._drop_tmp(tmp)
                QMessageBox.critical(self, "blockcheckw", f"Не удалось скачать: {res}")
                return
            s = self.head() + bcw_install_sh(*res) + 'timeout 15 /usr/local/bin/blockcheckw --version || true\necho BCW_INSTALL_OK\n'

            def after(c):
                self._drop_tmp(tmp)
                self.log("blockcheckw установлен" if c == 0 else "Не удалось установить blockcheckw")
            if not self.run_root(s, "Установка blockcheckw", cb=after):
                self._drop_tmp(tmp)
        run_async(lambda: fetch_bcw(tmp), done)

    def _need_bcw(self):
        if self.bcw_path():
            return True
        if QMessageBox.question(self, "blockcheckw", "blockcheckw не установлен. Установить сейчас?"
                                ) == QMessageBox.StandardButton.Yes:
            self.install_bcw()
        return False

    def run_bcw(self):
        if not self._need_bcw():
            return
        sel = self.ask_services(
            "Поиск стратегий (blockcheckw)",
            "Выберите сервисы. blockcheckw параллельно перебирает тысячи стратегий и проверяет кандидатов "
            "реальной загрузкой (несколько проходов). Служба zapret2 на время поиска будет остановлена.")
        if not sel:
            return
        self.show_tab(TAB_LOG)
        self.with_preflight(lambda pre, post: self._bcw_go(sel, pre, post), True)

    @staticmethod
    def _ev_latency(ev):
        keys = ("median_latency_ms", "latency_ms", "median_latency", "latency")
        for d in [ev] + [v for v in ev.values() if isinstance(v, dict)]:
            for k in keys:
                v = d.get(k)
                if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
                    return float(v)
        return None

    def _bcw_flush(self, force=False):
        """Отложенная запись настроек и обновление списков (не чаще раза в секунду при потоке)."""
        if not getattr(self, "_bcw_dirty", False):
            return
        now = time.monotonic()
        if not force and now - getattr(self, "_bcw_last_flush", 0.0) < 1.0:
            return
        self._bcw_dirty = False
        self._bcw_last_flush = now
        svcs = getattr(self, "_bcw_dirty_svcs", None)
        self._bcw_dirty_svcs = set()
        save_settings(self.st)
        self.refresh_combos(svcs if svcs else None)

    def _bcw_event(self, ev):
        """Строка потока blockcheckw (--stream/--progress): стратегия подтверждена — добавляем сразу и предлагаем."""
        kind = ev.get("event")
        svc, dom = self._bcw_cur
        if kind == "progress":
            d, t = ev.get("done"), ev.get("total")
            if isinstance(d, (int, float)) and isinstance(t, (int, float)) and t:
                self.status_lbl.setText(f"Проверка {dom}: {int(d)}/{int(t)}, найдено: {len(self._bcw_work.get(svc, {}).get(dom, {}))}")
            self._bcw_flush()
            return
        proto = str(ev.get("protocol", "")).lower()
        if kind != "working" or not svc or ev.get("working") is False:
            return
        # blockcheckw отдаёт "HTTPS/TLS1.2"/"HTTPS/TLS1.3"; отбрасываем HTTP/QUIC.
        if "tls" not in proto or "http3" in proto or "quic" in proto:
            return
        args = clean_args(str(ev.get("args", "")))
        if not args or strategy_kind(args) != "tls":
            return
        lat = self._ev_latency(ev)
        work = self._bcw_work.setdefault(svc, {}).setdefault(dom, {})
        if args not in work and len(work) >= BCW_WORK_MAX:
            if not getattr(self, "_bcw_capped", False):
                self._bcw_capped = True
                self.log(f"Достигнут лимит {BCW_WORK_MAX} рабочих стратегий на домен — дальнейшие не записываются.")
            return
        work[args] = lat
        title = SERVICES[svc]["title"]
        self._add_found([args], f"bcw {title.split()[0]}", svc, save=False, refresh=False)
        if lat is not None:
            self.st["pings"].setdefault(svc, {})[args] = {"ok": True, "ms": int(lat), "t": int(time.time())}
        self._bcw_dirty = True
        self._bcw_dirty_svcs.add(svc)
        self._bcw_flush()                  # не чаще раза в секунду; иначе обновление только по progress/done
        self.log(f"✔ {title} ({dom}, {proto}): " + (f"{int(lat)} мс · " if lat is not None else "") + args[:90])
        doms = SERVICES[svc]["bc_domains"]
        if doms.index(dom) != len(doms) - 1:        # у сервиса несколько доменов — ждём последний
            return
        earlier = [self._bcw_work.get(svc, {}).get(d, {}) for d in doms[:-1]]
        if not all(args in w for w in earlier):
            return                                    # стратегия должна работать на всех доменах сервиса
        lats = [x for x in [lat] + [w[args] for w in earlier] if x is not None]
        lat = max(lats) if lats else None
        if svc not in self._bcw_picked:
            self._bcw_picked.add(svc)
            self._bcw_flush(force=True)
            self._set_combo(svc, "tls", args)
            self._save_selection()
        if self._offer_ok(svc, lat) and not any(o[0] == svc for o in self._offer_queue):
            self._offer_queue.append((svc, dom, args, lat))
            QTimer.singleShot(0, self._drain_offers)

    def _offer_ok(self, svc, lat):
        """Предлагать ли стратегию: отклик не хуже порога; после отказа — только если заметно быстрее прежней."""
        if svc in self._bcw_locked:
            return False
        old = self._bcw_declined.get(svc, "none")
        if old == "none":
            return lat is None or lat <= int(self.st["good_ping"])   # пинга нет — предлагаем один раз
        if old is None or lat is None:
            return False                              # уже отказались, сравнить не с чем
        return lat <= int(self.st["good_ping"]) and lat <= old * 0.6

    def _drain_offers(self):
        if self._offer_open:
            return
        self._offer_open = True
        try:
            while self._offer_queue and self._bc_running:
                svc, dom, args, lat = self._offer_queue.pop(0)
                if not self._offer_ok(svc, lat):
                    continue
                title = SERVICES[svc]["title"]
                if self.st["bcw_autoapply"]:
                    k = "use"
                else:
                    more = len([x for x in self._bcw_sel if x not in self._bcw_locked]) - 1
                    k = self.choose(
                        "Найдена подходящая стратегия",
                        f"{title}: найдена рабочая стратегия"
                        + (f" с откликом {int(lat)} мс." if lat is not None else ".")
                        + "\n\nИспользовать её или продолжить поиск (может найтись быстрее)?"
                        + ("\nПоиск для остальных сервисов продолжится." if more > 0 else ""),
                        [("use", "✅ Использовать", "primary"), ("more", "⏩ Продолжить поиск", "normal")])
                if k == "use":
                    self._bcw_lock(svc, args)
                else:
                    self._bcw_declined[svc] = lat
        finally:
            self._offer_open = False

    def _bcw_lock(self, svc, args):
        self._bcw_locked[svc] = args
        self._bcw_flush(force=True)
        self._set_combo(svc, "tls", args)
        if SERVICES[svc]["quic"] and QUIC_PRESETS and not self.sel_combo[svc][1].currentData():
            self._set_combo(svc, "quic", QUIC_PRESETS[0][1])
        self._save_selection()
        self.log(f"Выбрана стратегия для {SERVICES[svc]['title']}")
        if not self._stopdir:
            return
        try:
            Path(self._stopdir, "lock_" + svc).touch()
            Path(self._stopdir, "skip").touch()
            if all(k in self._bcw_locked for k in self._bcw_sel):
                Path(self._stopdir, "stop").touch()
                self._bcw_all_locked = self._bc_stopping = True
                self.update_buttons()
        except OSError as e:
            self.log(f"Не удалось остановить поиск: {e}")

    def _bcw_go(self, sel, pre, post, tar=None, auto=False):
        if self.busy:
            self._drop_bcw_tmp()
            self._end_auto_flow()
            QMessageBox.information(self, "Занято", "Дождитесь завершения текущей операции.")
            return
        bcw = BCW_BIN if tar else (self.bcw_path() or BCW_BIN)
        w, take, passes = self.st["bcw_workers"], self.st["bcw_take"], self.st["bcw_passes"]
        protos = self.st["bcw_protocols"].strip() or "tls12,tls13"
        dns = self.st["bcw_dns"]
        jobs = [(k, d) for k in sel for d in SERVICES[k]["bc_domains"]]
        self._stopdir = self._mkdtemp("svoboda-stop-")
        s = self.head() + 'WAS=0; systemctl is-active --quiet "$SVC" && WAS=1\nsystemctl stop "$SVC" 2>/dev/null\n'
        s += "post_fix() {\n" + POST_BASE + post + "\n:\n}\n"
        s += ('restore() { [ -n "${TP:-}" ] && kill "$TP" 2>/dev/null; post_fix; [ -n "$QOLD" ] && sysctl -qw net.netfilter.nf_queue_maxlen="$QOLD"; '
              '[ -n "$COLD" ] && sysctl -qw net.netfilter.nf_conntrack_max="$COLD"; '
              '[ "$WAS" = 1 ] && systemctl start "$SVC"; [ -n "$TD" ] && rm -rf "$TD"; }\n'
              "trap restore EXIT\ntrap 'exit 1' TERM INT\n")
        s += pre + "\n"
        if tar:
            s += bcw_install_sh(*tar)
        s += ('TD=$(mktemp -d); cd "$TD"\n'
              'QOLD=$(sysctl -n net.netfilter.nf_queue_maxlen 2>/dev/null); COLD=$(sysctl -n net.netfilter.nf_conntrack_max 2>/dev/null)\n'
              'sysctl -qw net.netfilter.nf_queue_maxlen=65536 net.netfilter.nf_conntrack_max=131072 2>/dev/null\n'
              f'BCW={q(bcw)}\n')
        s += (BCW_LOOP.replace("@SD@", q(self._stopdir)).replace("@W@", str(int(w)))
              .replace("@PROTOS@", q(protos)).replace("@DNS@", q(dns)).replace("@DEADLINE@", str(int(self.st["bcw_deadline"])))
              .replace("@TAKE@", str(int(take))).replace("@PASSES@", str(int(passes))))
        for n, (k, dom) in enumerate(jobs):
            s += f"bcw_dom {q(k)} {q(dom)} {n}\n"
        res, cur, buf = {}, {"key": None, "cap": False}, []
        self._bc_user_stop, self._bc_stopping, self._bc_running, self._bc_idx = False, False, True, 0
        self._bcw_cur, self._bcw_work, self._bcw_locked, self._bcw_declined = (None, None), {}, {}, {}
        self._bcw_picked, self._bcw_all_locked, self._bcw_sel = set(), False, list(sel)
        self._offer_queue, self._offer_open = [], False
        self._bcw_capped = False
        self._bcw_dirty, self._bcw_dirty_svcs, self._bcw_last_flush = False, set(), 0.0
        if not auto:
            self.show_tab(TAB_LOG)
        total = len(jobs)

        def hook(ln):
            m = re.match(r"BCW_JOB\|(\w+)\|(\S+)", ln)
            if m:
                self._bcw_cur = (m[1], m[2])
                self._bc_idx += 1
                self.log(f"→ blockcheckw: {m[2]} ({self._bc_idx}/{total})")
                self.status_lbl.setText(f"Поиск способа обхода: {m[2]} ({self._bc_idx}/{total})")
                self._auto_progress(f"blockcheckw: {m[2]} ({self._bc_idx}/{total})")
                return True
            if ln.startswith("BCW_STREAM"):
                return True
            if ln.startswith("BCW_NOSTREAM"):
                self.log("Эта версия blockcheckw не умеет отдавать результаты по ходу поиска — они появятся после "
                         "проверки каждого домена. Обновить: blockcheckw --upgrade")
                return True
            if ln.startswith("BCW_STOPPING"):
                self.log("Останавливаю перебор…")
                return True
            if ln.startswith("BCW_SKIPPING"):
                self.log("Перехожу к следующему домену…")
                return True
            m = re.match(r"BCW_JSON_BEGIN\|(\w+)\|(\S+)", ln)
            if m:
                cur["key"], cur["cap"] = (m[1], m[2]), True
                buf.clear()
                return True
            if ln.startswith("BCW_JSON_END"):
                raw = "\n".join(buf)
                try:
                    lst = json_strategies(json.loads(raw))
                except Exception:
                    lst = text_strategies(raw)
                lst = [clean_args(a) for a in lst]
                res[cur["key"]] = lst
                k = cur["key"][0]
                self._add_found(lst[:take], f"bcw {SERVICES[k]['title'].split()[0]}", k)
                self.log(f"[blockcheckw] {cur['key'][1]}: проверенных стратегий — {len(lst)}"
                         + ("" if lst else "  (если вывод есть, но стратегий 0 — пришлите журнал: формат отчёта мог измениться)"))
                cur["cap"] = False
                return True
            if cur["cap"]:
                buf.append(ln)
                return True
            if ln.startswith("{") and ln.rstrip().endswith("}"):
                try:
                    self._bcw_event(json.loads(ln))
                    return True
                except ValueError:
                    return False
            return False

        def done(code):
            self._bcw_flush(force=True)
            if self._stopdir:
                self._drop_tmp(self._stopdir)
            self._stopdir = None
            self._drop_bcw_tmp()
            self._bc_running = self._bc_stopping = False
            self._offer_queue.clear()
            self.update_buttons()
            for k in sel:                      # то, что пришло в итоговом отчёте домена, а не по потоку
                if k in self._bcw_locked or k in self._bcw_picked:
                    continue
                lists = []
                for d in SERVICES[k]["bc_domains"]:
                    l = res.get((k, d))
                    if not l:                  # отчёт не записан (обрыв по сроку/остановка) — берём поток
                        l = list(self._bcw_work.get(k, {}).get(d, {}))
                    lists.append(l)
                if not any(lists):
                    continue
                both = [a for a in lists[0] if all(a in l for l in lists[1:])]   # работает на всех доменах сервиса
                final = list(dict.fromkeys(both or [a for l in lists for a in l]))
                tls = [a for a in final if strategy_kind(a) == "tls"]
                if tls:
                    def _ms(a):
                        r = self._ping_get(k, a)
                        ms = r.get("ms") if isinstance(r, dict) and r.get("ok") else None
                        return ms if isinstance(ms, (int, float)) else float("inf")
                    tls.sort(key=_ms)
                    self._add_found(final[:take], f"bcw {SERVICES[k]['title'].split()[0]}", k)
                    self._set_combo(k, "tls", tls[0])
            self._save_selection()
            save_settings(self.st)
            if code in (126, 127) and not res and not self._bcw_work:
                self._end_auto_flow()
                QMessageBox.warning(self, "blockcheckw", "Не удалось получить права администратора (pkexec) "
                                                         "или запустить поиск. Смотрите журнал.")
                return
            have = [k for k in sel if self.sel_combo[k][0].currentData()]
            if self._auto_flow and self._bc_user_stop:
                self._end_auto_flow()
            elif self._bcw_all_locked or (self._auto_flow and len(have) == len(sel)):
                self._end_auto_flow()                  # всё выбрано — применяем
                self._notify_ok = True
                QTimer.singleShot(200, lambda: self.apply_selection(True))
                return
            elif self._auto_flow:                      # часть сервисов без стратегии — пробуем готовые пресеты
                QTimer.singleShot(200, lambda: self.scan_presets(True))
                return
            if not have:
                QMessageBox.information(self, "blockcheckw",
                                        "Проверенных стратегий не найдено. Подробности — в журнале "
                                        "(строки «[blockcheckw]»). Для IP-блокировок обход DPI не поможет.")
                return
            names = "\n".join(f"{SERVICES[k]['title']}: {self.sel_combo[k][0].currentText()}" for k in have)
            k = self.choose("blockcheckw",
                            ("Поиск остановлен. " if self._bc_user_stop else "Поиск завершён. ")
                            + f"Найдены проверенные стратегии:\n\n{names}\n\nЧто дальше?",
                            [("apply", "Применить выбранное", "primary"),
                             ("ping", "Проверить пинг и применить лучшие", "normal"),
                             ("keep", "Оставить как есть", "normal")])
            if k == "ping":
                QTimer.singleShot(200, lambda: self.scan_presets(True))
            elif k == "apply":
                QTimer.singleShot(200, lambda: self.apply_selection(True))
        self.run_root(s, "Поиск способа обхода (blockcheckw)", cb=done, hook=hook)

    def _found_cache(self):
        """Кэш множества известных стратегий: поток blockcheckw может присылать тысячи событий."""
        found = self.st["found"]
        cache = getattr(self, "_found_idx", None)
        if cache is None or cache["list"] is not found or cache["len"] != len(found):
            have = {c.get("args") for c in found} | {a for _, a in TLS_PRESETS + QUIC_PRESETS}
            cache = {"list": found, "len": len(found), "set": have}
            self._found_idx = cache
        return cache

    def _add_found(self, lst, label, svc=None, save=True, refresh=True):
        cache = self._found_cache()
        have, found = cache["set"], cache["list"]
        n = 0
        for a in lst:
            kind = strategy_kind(a)
            if not kind or a in have:
                continue
            if len(found) >= FOUND_MAX:
                break
            have.add(a)
            short = a.replace("--payload=", "").replace("--lua-desync=", "")[:58]
            found.append({"name": f"{label}: {short}", "args": a, "kind": kind, "svc": svc or ""})
            n += 1
        cache["len"] = len(found)
        if save:
            save_settings(self.st)
        if refresh:
            self.refresh_combos()
        return n

    def bcw_status(self):
        if self.busy:
            QMessageBox.information(self, "Занято", "Дождитесь завершения текущей операции.")
            return
        if not self._need_bcw():
            return
        fd, path = self._mkstemp("zapret2-domains-", ".txt")
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(BC_HOSTS) + "\n")
        os.chmod(path, 0o644)
        self.show_tab(TAB_LOG)
        s = self.head() + (f'TD=$(mktemp -d); cd "$TD"\ntimeout 180 {q(self.bcw_path() or BCW_BIN)} --auto status '
                           f'--domain-list {q(path)} --dns {q(self.st["bcw_dns"])} 2>&1\nrm -rf "$TD"\n')

        def done(code):
            self._drop_tmp(path)
            QMessageBox.information(self, "Статус блокировок",
                                    "Результат — в журнале: «SNI blocked» — DPI по SNI, обход возможен; "
                                    "«IP blocked» — обход DPI не поможет (нужен VPN/прокси).")
        try:
            if not self.run_root(s, "blockcheckw: статус блокировок", cb=done):
                self._drop_tmp(path)
        except Exception:
            self._drop_tmp(path)
            raise

    def import_report(self):
        p, _ = QFileDialog.getOpenFileName(self, "Отчёт blockcheckw / blockcheck2", "",
                                           "Отчёты (*.json *.txt);;Все файлы (*)")
        if not p:
            return
        raw = Path(p).read_text(encoding="utf-8", errors="replace")
        try:
            lst = json_strategies(json.loads(raw))
        except Exception:
            lst = text_strategies(raw)
        n = self._add_found(lst, "импорт")
        QMessageBox.information(self, "Импорт", f"Добавлено стратегий: {n} (найдено в файле: {len(lst)}).")
