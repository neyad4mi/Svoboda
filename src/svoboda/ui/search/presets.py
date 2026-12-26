"""Автонастройка и быстрый перебор пресетов с «пингом» до сайтов."""

import os
import re
from pathlib import Path

from ..qt import QColor, QMessageBox, QTableWidgetItem, QTimer

from ...constants import QUIC_PRESETS, SERVICES, TAB_LOG, TAB_STRAT
from ...core.releases import fetch_bcw
from ...core.scripts import POST_BASE
from ...settings import save_settings
from ...shell import host_path_exists, q
from ..bus import run_async


class PresetSearchMixin:
    """Автонастройка и быстрый перебор пресетов с «пингом» до сайтов."""

    def auto_setup(self):
        s = self.head() + (
            '[ -f "$ZDIR/config" ] || cp "$ZDIR/config.default" "$ZDIR/config"\n'
            'UNIT="/etc/systemd/system/$SVC.service"\n'
            'if [ ! -f "$UNIT" ]; then\n'
            '  if [ -f "$ZDIR/init.d/systemd/zapret2.service" ]; then cp "$ZDIR/init.d/systemd/zapret2.service" "$UNIT"\n'
            '  else\n'
            '    cat > "$UNIT" <<EOF\n[Unit]\nDescription=zapret2 DPI bypass\nAfter=network-online.target\nWants=network-online.target\n\n'
            '[Service]\nType=forking\nRemainAfterExit=no\nKillMode=none\nGuessMainPID=no\nTimeoutSec=30\n'
            'ExecStart=$ZDIR/init.d/sysv/zapret2 start\nExecStop=$ZDIR/init.d/sysv/zapret2 stop\n\n'
            '[Install]\nWantedBy=multi-user.target\nEOF\n'
            '  fi\n  systemctl daemon-reload\nfi\necho UNIT_READY\n')
        self.run_root(s, "Подготовка службы",
                      cb=lambda c: self.auto_search() if c == 0 else
                      QMessageBox.critical(self, "Ошибка", "Не удалось подготовить службу. Смотрите журнал."))

    def auto_search(self):
        """Автоподбор: blockcheckw (скачивается при необходимости) → пинг найденного → установка лучшего.
        Если blockcheckw недоступен — blockcheck2, а если нет и его — перебор готовых пресетов."""
        self._auto_flow = True
        self.update_buttons()
        sel = self.active_services()

        def go(tar):
            self.with_preflight(lambda pre, post: self._bcw_go(sel, pre, post, tar=tar, auto=True), True)

        def fallback(why):
            self.log(f"{why} — использую blockcheck2")
            if host_path_exists(Path(self.st["zdir"]) / "blockcheck2.sh"):
                self.with_preflight(lambda pre, post: self._blockcheck_go(sel, pre, post), True)
            else:
                self.scan_presets(True)
        if self.bcw_path():
            go(None)
            return
        self._drop_bcw_tmp()
        tmp = self._bcw_tmp = self._mkdtemp("zapret2-bcw-")
        self.set_busy(True, "Загрузка blockcheckw (быстрый поиск стратегий)…")
        self.log("Загрузка blockcheckw (rcd27)…")

        def done(res):
            self.set_busy(False)
            if isinstance(res, Exception):
                self._drop_bcw_tmp()
                fallback(f"blockcheckw скачать не удалось ({res})")
            else:
                go(res)
        run_async(lambda: fetch_bcw(tmp), done)

    def scan_presets(self, auto):
        if not self._auto_flow:
            self.show_tab(TAB_STRAT)
        self.with_preflight(lambda pre, post: self._scan_go(auto, pre, post), False)

    def scan_candidates(self, limit=40):
        tls = self.strategies("tls")
        found = {c["args"] for c in self.st["found"]}
        return ([x for x in tls if x[1] in found] + [x for x in tls if x[1] not in found])[:limit]

    def _scan_go(self, auto, pre="", post=""):
        cands = self.scan_candidates()
        if not cands:
            if auto:
                self._end_auto_flow()
                QMessageBox.information(self, "Перебор стратегий",
                                        "Нет доступных стратегий для проверки — выберите сервисы в настройках.")
            return
        try:
            base = self.read_config()
        except Exception as e:
            if auto:
                self._end_auto_flow()
            QMessageBox.warning(self, "Ошибка", str(e))
            return
        act = self.active_services()
        if not act:
            if auto:
                self._end_auto_flow()
            QMessageBox.information(self, "Перебор стратегий", "Не выбрано ни одного сервиса.")
            return

        tmpd = self._mkdtemp("zapret2-scan-")
        os.chmod(tmpd, 0o755)

        def sel_for(a):      # в автоподборе конфиг-кандидат сразу полный (с QUIC): победитель остаётся как есть
            return {k: {"tls": a, "quic": (QUIC_PRESETS[0][1] if (auto and v["quic"] and QUIC_PRESETS) else "")}
                    for k, v in SERVICES.items() if k in act}
        good = int(self.st["good_ms"]) if auto else 0
        need = sum(len(SERVICES[k]["probe"]) for k in act)
        opts = []
        for i, (_, args) in enumerate(cands):
            sel = sel_for(args)
            cfg = self.make_config(base, sel)
            opt = self.build_opt(sel)[0]
            if cfg is None or opt is None:
                self._drop_tmp(tmpd)
                if auto:
                    self._end_auto_flow()
                QMessageBox.warning(self, "Перебор стратегий", "Нет стратегии для проверки — выберите сервисы.")
                return
            opts.append(opt)
            p = Path(tmpd) / f"cand_{i}.conf"
            p.write_text(cfg, encoding="utf-8")
            p.chmod(0o644)
        to = self.st["timeout"]
        s = self.head() + (
            f'TMP={q(tmpd)}\nBAK=$(mktemp)\nHAD=0\n'
            'if [ -f "$ZDIR/config" ]; then HAD=1; cp "$ZDIR/config" "$BAK"; fi\n'
            'WAS=0; systemctl is-active --quiet "$SVC" && WAS=1\n'
        )
        s += "post_fix() {\n" + POST_BASE + post + "\n:\n}\n"
        s += ('EARLY=; KEEP=0; UP=0\n'
              'restore() { if [ "$KEEP" != 1 ]; then '
              'if [ "$HAD" = 1 ]; then cp "$BAK" "$ZDIR/config"; else rm -f "$ZDIR/config"; fi; '
              'if [ "$WAS" = 1 ]; then systemctl restart "$SVC"; else systemctl stop "$SVC"; fi; fi; '
              'rm -rf "$TMP"; rm -f "$BAK"; post_fix; }\n'
              "trap restore EXIT\ntrap 'exit 1' TERM INT\n")
        s += pre + "\n"
        _o = " ".join(q(tok) for tok in opts[0].split())
        s += ('BIN="$ZDIR/nfq2/nfqws2"; [ -x "$BIN" ] || BIN=$(find "$ZDIR" -name nfqws2 -type f -perm -u+x 2>/dev/null | head -n1)\n'
              'echo "NFQWS2|bin=$BIN"\n"$BIN" --version 2>&1 | head -n 2 | sed "s/^/    version: /"\n'
              'DR=$("$BIN" --dry-run --qnum=200 ' + _o + ' 2>&1); echo "DRYRUN|rc=$?"\n'
              'printf "%s\n" "$DR" | head -n 15 | sed "s/^/    dry-run: /"\n')
        for i in range(len(cands)):
            _a = " ".join(q(tok) for tok in opts[i].split())
            s += (f'if [ -z "$EARLY" ]; then\necho "STRAT|{i}"\nDR=$("$BIN" --dry-run --qnum=200 {_a} 2>&1); RC=$?\n'
                  f'if [ "$RC" -ne 0 ]; then echo "SVC|{i}|bad"; printf "%s\n" "$DR" | head -n 6 | sed "s/^/    dry-run: /"; else\n')
            s += f'cp "$TMP/cand_{i}.conf" "$ZDIR/config"\nsystemctl restart "$SVC" || true\nsleep 2\n'
            s += (f'if systemctl is-active --quiet "$SVC" && pgrep -x nfqws2 >/dev/null; then UP=1; echo "SVC|{i}|up"; '
                  f'else UP=0; echo "SVC|{i}|down"; journalctl -u "$SVC" -n 12 --no-pager 2>&1 | sed "s/^/    journal: /"; fi\n'
                  f'NR=$(nft list ruleset 2>/dev/null | grep -ciE "queue|nfqueue"); '
                  f'IR=$(iptables-save 2>/dev/null | grep -ciE "NFQUEUE|queue-num"); '
                  f'echo "RULES|{i}|$(( ${{NR:-0}} + ${{IR:-0}} ))"\n')
            for k, v in ((k, SERVICES[k]) for k in act):
                for j, url in enumerate(v["probe"]):
                    s += (f'( c=$(curl -sS --noproxy "*" -o /dev/null -m {to} --connect-timeout {min(5, to)} -A Mozilla/5.0 '
                          f'-w "%{{http_code}} %{{time_total}}" {q(url)} 2>/dev/null || true); '
                          f'echo "RES|{i}|{k}|${{c:-000 0}}" > "$TMP/r_{i}_{k}_{j}" ) &\n')
            s += f'wait\ncat "$TMP"/r_{i}_* 2>/dev/null\n'
            if good:
                s += (f'if [ "$UP" = 1 ] && cat "$TMP"/r_{i}_* 2>/dev/null | awk -F\'[| ]\' -v g={good} -v need={need} '
                      f'\'BEGIN{{ok=1}} {{n++; if ($4=="000" || $5*1000>g) ok=0}} END{{exit !(ok && n==need)}}\'; then\n'
                      f'  echo "SCAN_EARLY|{i}"; EARLY=1; KEEP=1\n'
                      '  if [ "$HAD" = 1 ] && [ ! -f "$ZDIR/config.launcher.bak" ]; '
                      'then cp "$BAK" "$ZDIR/config.launcher.bak"; fi\n'
                      + ('  systemctl enable "$SVC" >/dev/null 2>&1 || true\n' if self.st["autostart"] else '') + 'fi\n')
            s += 'fi\nfi\n'
        s += 'echo SCAN_DONE\n'

        self.scan_cands, self.scan_res, self.scan_ms = cands, {}, {}
        self.scan_early = None
        self.scan_svc, self.scan_rules, self.scan_score = {}, {}, {}
        self.mat.setRowCount(0)

        def hook(ln):
            m = re.match(r"RES\|(\d+)\|(\w+)\|(\d+) ([\d.]+)", ln)
            if m:
                self.scan_res.setdefault((int(m[1]), m[2]), []).append((m[3], float(m[4])))
            m = re.match(r"SVC\|(\d+)\|(up|down|bad)", ln)
            if m:
                self.scan_svc[int(m[1])] = m[2]
            m = re.match(r"RULES\|(\d+)\|(\d+)", ln)
            if m:
                self.scan_rules[int(m[1])] = int(m[2])
            m = re.match(r"SCAN_EARLY\|(\d+)", ln)
            if m:
                self.scan_early = int(m[1])
                self.log("Найдена стратегия с отличным откликом — перебор прерван")
            m = re.match(r"STRAT\|(\d+)", ln)
            if m:
                self.status_lbl.setText(f"Перебор стратегий: {int(m[1]) + 1}/{len(cands)}")
                self._auto_progress(f"перебор стратегий: {int(m[1]) + 1}/{len(cands)}")

        def done(code):
            self._drop_tmp(tmpd)
            if code in (126, 127) and not self.scan_svc:
                self._end_auto_flow()
                QMessageBox.warning(self, "Перебор стратегий", "Не удалось получить права администратора (pkexec).")
                return
            self._fill_matrix()
            if self._scan_report():
                return
            if auto and self.scan_early is not None:
                self._finish_early(self.scan_early)
            elif auto:
                self._auto_pick()
        if not self.run_root(s, "Подбор: проверка стратегий и пинга", cb=done, hook=hook):
            self._drop_tmp(tmpd)
            if auto:
                self._end_auto_flow()

    def _finish_early(self, i):
        name, args = self.scan_cands[i]
        for k, v in ((k, SERVICES[k]) for k in self.active_services()):
            self._set_combo(k, "tls", args)
            if v["quic"] and QUIC_PRESETS:
                self._set_combo(k, "quic", QUIC_PRESETS[0][1])
        self._save_selection()
        ms = [self.scan_ms[(i, k)] for k in self.active_services() if (i, k) in self.scan_ms]
        self._end_auto_flow()
        QTimer.singleShot(1500, self.check_now)
        self.log(f"Применено автоматически: {name}")
        QMessageBox.information(
            self, "Готово ✓",
            f"Обход включён и работает (отклик около {int(sum(ms) / len(ms)) if ms else '—'} мс).\n\n"
            "Окно можно закрыть — программа свернётся в трей. Открывать её нужно, только если что-то "
            "перестанет работать: нажмите «Подобрать заново».")

    def _scan_report(self):
        n = len(self.scan_cands)
        if not n:
            return False
        down = [i for i in range(n) if self.scan_svc.get(i) in ("down", "bad")]
        norules = [i for i in range(n) if self.scan_svc.get(i) == "up" and self.scan_rules.get(i, 1) == 0]
        if len(down) == n:
            QMessageBox.critical(self, "Служба не запускается",
                                 "Ни с одной стратегией служба/nfqws2 не поднялась — перебор не имеет смысла, "
                                 "дело не в подборе стратегий. Причина — в строках «journal:» и «dry-run:» "
                                 "на вкладке «Журнал» (синтаксис параметров, бинарник, права).")
            self.show_tab(TAB_LOG)
            self._end_auto_flow()
            return True
        if len(norules) == n:
            QMessageBox.critical(self, "Нет правил nfqueue",
                                 "Служба запущена, но в nftables нет правил перенаправления в очередь — трафик "
                                 "не доходит до nfqws2. Проверьте FWTYPE в config и вывод службы в журнале.")
            self.show_tab(TAB_LOG)
            self._end_auto_flow()
            return True
        return False

    def _fill_matrix(self):
        self.mat.setRowCount(len(self.scan_cands))
        for i, (name, args) in enumerate(self.scan_cands):
            sv = self.scan_svc.get(i)
            it = QTableWidgetItem(name + {"down": "  [служба не стартовала]",
                                          "bad": "  [неверные параметры]"}.get(sv, ""))
            it.setToolTip(args)
            self.mat.setItem(i, 0, it)
            oks = 0
            for j, k in enumerate(SERVICES, start=1):
                r = self.scan_res.get((i, k))
                if not r:
                    item = QTableWidgetItem("—")
                else:
                    n = len(r)
                    okc = sum(1 for c, _ in r if c != "000")
                    ms = int(sum(t for c, t in r if c != "000") / okc * 1000) if okc else 0
                    if okc == n:
                        item = QTableWidgetItem(f"✓ {ms} мс")
                        item.setBackground(QColor(46, 160, 67, 90))
                        oks += 1
                        self.scan_ms[(i, k)] = ms
                    elif okc:
                        item = QTableWidgetItem(f"◐ {okc}/{n}")
                        item.setBackground(QColor(220, 170, 30, 90))
                    else:
                        item = QTableWidgetItem("✗")
                        item.setBackground(QColor(200, 60, 60, 90))
                    if okc:
                        self.scan_score[(i, k)] = (okc, ms)
                    if sv == "up":
                        self._store_ping(k, args, okc, n, ms)
                self.mat.setItem(i, j, item)
            n_act = sum(1 for k in SERVICES if k in self.active_services())
            self.mat.setItem(i, len(SERVICES) + 1, QTableWidgetItem(f"{oks}/{n_act}"))
        save_settings(self.st)
        self.refresh_combos()

    def _matrix_pick(self, row, _col):
        if row >= len(self.scan_cands):
            return
        args = self.scan_cands[row][1]
        for k in SERVICES:
            if (row, k) in self.scan_score:
                self._set_combo(k, "tls", args)
        self._save_selection()

    def _auto_pick(self):
        picked = 0
        for k in self.active_services():
            best = min(((-okc, ms, i) for (i, kk), (okc, ms) in self.scan_score.items() if kk == k), default=None)
            if best:
                self._set_combo(k, "tls", self.scan_cands[best[2]][1])
                picked += 1
        if (SERVICES["youtube"]["quic"] and QUIC_PRESETS and self.sel_combo["youtube"][0].currentData()
                and not self.sel_combo["youtube"][1].currentData()):
            self._set_combo("youtube", "quic", QUIC_PRESETS[0][1])
        self._save_selection()
        flow = self._auto_flow
        self._end_auto_flow()
        if picked == 0 and flow:
            k = self.choose("Не удалось подобрать обход",
                            "Ни один способ не открыл сервисы. Возможно, у провайдера блокировка по IP-адресу "
                            "(обход DPI тут не поможет — нужен VPN или прокси) либо нужен более глубокий поиск.",
                            [("bc2", "Искать глубже (blockcheck2, долго)", "normal"),
                             ("close", "Закрыть", "primary")])
            if k == "bc2":
                self.run_blockcheck()
            return
        if flow:
            self._notify_ok = True
            QTimer.singleShot(200, lambda: self.apply_selection(True))
            return
        if picked == 0:
            if QMessageBox.question(
                    self, "Стратегии не найдены",
                    "Ни один пресет не открыл сервисы. Запустить blockcheck2 для точного подбора "
                    "(может занять 10–30 минут)?") == QMessageBox.StandardButton.Yes:
                self.run_blockcheck()
            return
        names = [f"{SERVICES[k]['title']}: "
                 f"{self.sel_combo[k][0].currentText()}" for k in SERVICES if self.sel_combo[k][0].currentData()]
        r = QMessageBox.question(self, "Применить найденное?",
                                 "Найдены рабочие стратегии:\n\n" + "\n".join(names) +
                                 "\n\nПрименить и включить службу?")
        if r == QMessageBox.StandardButton.Yes:
            QTimer.singleShot(200, lambda: self.apply_selection(True))
