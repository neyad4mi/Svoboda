"""Вкладка «Установка»: установка, удаление, диалоги при запуске."""

from pathlib import Path

from ..qt import QLabel, QMessageBox, QProcess, QTimer, QVBoxLayout, QWidget

from ...constants import SERVICES, TAB_LOG, TAB_STRAT
from ...core.releases import fetch_release, verified_copy_sh
from ...shell import host_argv, host_path_exists, host_tool, q
from ..bus import run_async


class InstallMixin:
    """Вкладка «Установка»: установка, удаление, диалоги при запуске."""

    def _build_install(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        info = QLabel(
            "Установка скачивает последний релиз bol-van/zapret2 в каталог из настроек "
            "(по умолчанию /opt/zapret2). Привилегии запрашиваются через pkexec (polkit).\n\n"
            "• Автоматическая настройка: подготовка службы → перебор стратегий → применение лучших.\n"
            "• Ручная настройка: запускает диалоговый install_easy.sh в терминале.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.b_install = self._btn("⬇ Установить zapret2", lambda: self.install(False))
        self.b_reinstall = self._btn("↻ Переустановить", lambda: self.install(True))
        self.b_remove = self._btn("🗑 Удалить", self.uninstall)
        self.b_auto = self._btn("⚙ Автоматическая настройка", self.auto_setup)
        self.b_manual = self._btn("🖥 Ручная настройка (install_easy.sh)", self.manual_install)
        self.b_bcw_install = self._btn("⬇ Установить/обновить blockcheckw (rcd27)", self.install_bcw)
        for b in (self.b_install, self.b_reinstall, self.b_remove, self.b_auto, self.b_manual,
                  self.b_bcw_install):
            lay.addWidget(b)
        self.b_install.kind = self.b_auto.kind = "primary"
        self.b_remove.kind = "danger"
        self.b_cancel = self._btn("Отменить текущую операцию", self.cancel_task)
        self.b_cancel.setEnabled(False)
        lay.addWidget(self.b_cancel)
        lay.addStretch(1)
        self.tabs.addTab(w, "Установка")

    def startup_check(self):
        if self.st["services"] is None:      # первый запуск: к чему нужен доступ?
            sel = self.ask_services("Добро пожаловать в anti-rkn",
                                    "Что вы хотите разблокировать? Программа подберёт способ обхода именно для "
                                    "выбранных сервисов — так быстрее. Изменить выбор можно позже в «Настройках».",
                                    "Продолжить", preset=list(SERVICES))
            self._set("services", sel or list(SERVICES))
        self.refresh_state(then=self._startup_dialog, deep=True)
        self.check_now(silent=True)

    def _stop_all_script(self, s):
        sc = self.head() + 'systemctl stop "$SVC" 2>/dev/null\n'
        for u in s.get("foreign_units", []):
            sc += f"systemctl stop {q(u)} 2>/dev/null\n"
        for n in s.get("foreign_procs", []):
            sc += f"pkill -x {q(n)} 2>/dev/null\n"
        return sc + "sleep 1\npkill -x nfqws2 2>/dev/null\ntrue\n"

    def _stop_running(self, s):
        self.run_root(self._stop_all_script(s), "Остановка обхода блокировок",
                      cb=lambda c: QTimer.singleShot(1500, self.check_now))

    def _reinstall_running(self, s):
        if s.get("foreign_units") or s.get("foreign_procs"):
            self.run_root(self._stop_all_script(s), "Остановка найденных средств обхода",
                          cb=lambda c: QTimer.singleShot(200, lambda: self.install(bool(s["installed"]))))
        else:
            self.install(True)

    def _startup_dialog(self, s):
        zrun = s["installed"] and (s["active"] or bool(s["pids"]))
        other = list(s.get("foreign_units", [])) + list(s.get("foreign_procs", []))
        if zrun or other:
            lines = []
            if zrun:
                lines.append(f"• zapret2 установлен и работает (служба «{self.st['service']}»)")
            if other:
                lines.append("• другие средства обхода DPI: " + ", ".join(other))
            k = self.choose("anti-rkn", "Найден уже работающий обход блокировок:\n\n" + "\n".join(lines)
                            + "\n\nЧто сделать?",
                            [("stop", "Остановить", "normal"),
                             ("reinstall", "Переустановить" if s["installed"] else "Установить zapret2 (остановив найденное)",
                              "normal"),
                             ("keep", "Оставить как есть", "primary")])
        elif s["installed"]:
            k = self.choose("anti-rkn", "zapret2 установлен, но служба не запущена.",
                            [("start", "Запустить", "primary"),
                             ("auto", "Автонастройка", "normal"),
                             ("reinstall", "Переустановить", "normal"),
                             ("remove", "Удалить", "danger")])
        else:
            k = self.choose("anti-rkn", "zapret2 не найден. Установить сейчас?",
                            [("install", "Установить и настроить автоматически", "primary")])
        if k == "stop":
            self._stop_running(s)
        elif k == "start":
            self.svc_action("start")
        elif k == "auto":
            self.auto_setup()
        elif k == "reinstall":
            self._reinstall_running(s)
        elif k == "remove":
            self.uninstall()
        elif k == "install":
            self.install(False)
        elif k == "keep":
            self.log("Работающий обход оставлен без изменений")

    def install(self, reinstall):
        keep = False
        if reinstall:
            k = self.choose("Переустановка", "Что сделать с текущим файлом config (ваши настройки)?",
                            [("keep", "Сохранить настройки", "primary"),
                             ("reset", "Сбросить к настройкам по умолчанию", "normal")])
            if k is None:
                return
            keep = k == "keep"
        if not self._safe_dir():
            return
        self.tmpdl = self._mkdtemp("zapret2-dl-")
        self.set_busy(True, "Загрузка релиза zapret2…")
        self.log("Загрузка последнего релиза bol-van/zapret2…")

        def done(res):
            self.set_busy(False)
            if isinstance(res, Exception):
                self._drop_download()
                QMessageBox.critical(self, "Загрузка не удалась",
                                     f"{res}\n\nПроверьте подключение (GitHub может быть недоступен без обхода — "
                                     "тогда скачайте архив вручную и распакуйте в каталог zapret2).")
                return
            path, tag, sha = res
            self.log(f"Скачано: {path} ({tag}), SHA-256 {sha[:16]}…")
            s = self.head() + "set -e\n"
            s += verified_copy_sh(path, sha)       # до любых изменений на диске: битый архив ничего не сломает
            s += "pacman -S --needed --noconfirm curl nftables tar gzip bind nmap\n"
            s += 'systemctl stop "$SVC" 2>/dev/null || true\n'
            s += 'KEEP=/root/.zapret2-config.keep\nrm -f "$KEEP"\n'
            if keep:
                s += '[ -f "$ZDIR/config" ] && cp "$ZDIR/config" "$KEEP" || true\n'
            s += ('if [ -d "$ZDIR" ]; then\n'
                  '  [ -x "$ZDIR/init.d/sysv/zapret2" ] && "$ZDIR/init.d/sysv/zapret2" stop 2>/dev/null || true\n'
                  '  rm -rf "$ZDIR"\nfi\nmkdir -p "$ZDIR"\n')
            s += 'tar -xzf "$TDI/a.tar.gz" -C "$ZDIR" --strip-components=1\nrm -rf "$TDI"\n'
            s += ('[ -f "$KEEP" ] && cp "$KEEP" "$ZDIR/config" || true\n'
                  '[ -f "$ZDIR/config" ] || cp "$ZDIR/config.default" "$ZDIR/config"\n'
                  'find "$ZDIR" -name "*.sh" -exec chmod +x {} +\n'
                  'chmod +x "$ZDIR/init.d/sysv/zapret2" 2>/dev/null || true\n'
                  'sh "$ZDIR/install_bin.sh" || echo "WARN: install_bin.sh завершился с ошибкой — проверьте бинарники nfqws2"\n'
                  'find "$ZDIR" -maxdepth 3 -name "nfqws2*" -type f\n'
                  'echo INSTALL_OK\n')
            self.run_root(s, f"Установка zapret2 {tag}", cb=self._after_install)
        run_async(lambda: fetch_release(self.tmpdl), done)

    def _safe_dir(self):
        d = Path(self.st["zdir"])
        if "zapret" not in d.name.lower() or len(d.parts) < 3:
            QMessageBox.warning(self, "Небезопасный путь",
                                f"Каталог «{d}» выглядит небезопасно для установки/удаления.\n"
                                "Имя каталога должно содержать «zapret» (например /opt/zapret2).")
            return False
        return True

    def _drop_download(self):
        """Удаляет каталог со скачанным архивом (он больше не нужен после установки или ошибки)."""
        if self.tmpdl:
            self._drop_tmp(self.tmpdl)
            self.tmpdl = None

    def _after_install(self, code):
        self._drop_download()
        if code != 0:
            QMessageBox.critical(self, "Ошибка установки", "Установка завершилась с ошибкой. Смотрите журнал.")
            self.show_tab(TAB_LOG)
            return
        self.log("zapret2 установлен — запускаю автоматическую настройку")
        QTimer.singleShot(200, self.auto_setup)

    def uninstall(self):
        if not self._safe_dir():
            return
        if QMessageBox.question(self, "Удаление",
                                f"Остановить службу и удалить {self.st['zdir']} вместе с настройками?"
                                ) != QMessageBox.StandardButton.Yes:
            return
        s = self.head() + (
            'systemctl disable --now "$SVC" 2>/dev/null\n'
            '[ -x "$ZDIR/init.d/sysv/zapret2" ] && "$ZDIR/init.d/sysv/zapret2" stop 2>/dev/null\n'
            'pkill -x nfqws2 2>/dev/null\n'
            'rm -f "/etc/systemd/system/$SVC.service"\nsystemctl daemon-reload\n'
            'nft list tables 2>/dev/null | grep -i zapret | while read -r _ fam name; do nft delete table $fam $name; done\n'
            'rm -rf "$ZDIR"\necho UNINSTALL_OK\n')
        self.run_root(s, "Удаление zapret2")

    TERMS = [("konsole", ["--nofork", "-e"]), ("kitty", []), ("alacritty", ["-e"]),
             ("foot", []), ("gnome-terminal", ["--wait", "--"]), ("xterm", ["-e"])]

    def manual_install(self):
        script = Path(self.st["zdir"]) / "install_easy.sh"
        if not host_path_exists(script):
            QMessageBox.warning(self, "Нет install_easy.sh", "Сначала установите zapret2.")
            return
        for b, pre in self.TERMS:
            if host_tool(b):
                cmd = (f"sudo sh {q(script)}; echo; "
                       'read -r -p "Готово. Нажмите Enter, чтобы закрыть…" _')
                self.log(f"Открываю {b} для install_easy.sh")
                self.term = QProcess(self)
                self.term.finished.connect(self._manual_done)
                argv = host_argv([b] + pre + ["bash", "-c", cmd])
                self.term.start(argv[0], argv[1:])
                self.set_busy(True, "Идёт ручная установка в терминале…")
                self.b_cancel.setEnabled(False)
                return
        QMessageBox.warning(self, "Терминал не найден", "Установите konsole или другой эмулятор терминала.")

    def _manual_done(self, *_):
        self.set_busy(False)
        self.refresh_state()
        QTimer.singleShot(1500, self.check_now)
        if QMessageBox.question(self, "Ручная настройка завершена",
                                "Проверить доступность сервисов и подобрать стратегии?"
                                ) == QMessageBox.StandardButton.Yes:
            self.show_tab(TAB_STRAT)
