"""Задачи с root-правами через pkexec и состояние «занято»."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .qt import QMessageBox

from ..core.rootrun import CANCEL_PATTERN, pkexec_argv, write_script
from ..shell import host_argv, q


class RootTasksMixin:
    """Задачи с root-правами через pkexec и состояние «занято»."""

    def head(self):
        return (f"ZDIR={q(self.st['zdir'])}\nSVC={q(self.st['service'])}\n"
                "unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY\n")

    def set_busy(self, on, text=""):
        self.busy = on
        self.progress.setVisible(on)
        self.status_lbl.setText(text if on else "")
        self.update_buttons()

    def update_buttons(self):
        s, busy = self.state, self.busy
        inst, act = s.get("installed", False), s.get("active", False)
        # показываем только те кнопки, которые имеют смысл в текущем состоянии
        self.b_install.setVisible(not inst)
        for b in (self.b_reinstall, self.b_remove, self.b_auto, self.b_manual, self.b_bcw_install):
            b.setVisible(inst)
        self.b_start.setVisible(inst and not act)
        self.b_stop.setVisible(inst and act)
        self.b_restart.setVisible(inst)
        self.b_toggle_auto.setVisible(s.get("unit", False))
        self.b_toggle_auto.setText("Отключить автозапуск" if s.get("enabled") else "Включить автозапуск")

        flow = getattr(self, "_auto_flow", False)
        self.b_install.setEnabled(not busy and not inst)
        self.b_reinstall.setEnabled(not busy and inst)
        self.b_remove.setEnabled(not busy and inst)
        self.b_auto.setEnabled(not busy and inst and not flow)
        self.b_manual.setEnabled(not busy and inst)
        self.b_start.setEnabled(not busy and inst and not act)
        self.b_stop.setEnabled(not busy and inst and act)
        self.b_restart.setEnabled(not busy and inst)
        self.b_toggle_auto.setEnabled(not busy and s.get("unit", False))
        for b in (self.b_scan, self.b_bc, self.b_bcw):
            b.setEnabled(not busy and inst and not flow)
        for b in (self.b_apply, self.b_bcw_status):
            b.setEnabled(not busy and inst)
        self.b_auto_pick.setEnabled(not busy and inst and not flow)
        self.b_diag.setEnabled(not busy)
        self.b_import.setEnabled(not busy)
        self.b_bcw_install.setEnabled(not busy and inst)
        self.b_cancel.setEnabled(busy and self.task.running())
        self.b_stopbc.setVisible(self._bc_running)
        self.b_skipbc.setVisible(self._bc_running)
        self.b_stopbc.setEnabled(self._bc_running and not self._bc_stopping)
        self.b_skipbc.setEnabled(self._bc_running and not self._bc_stopping)
        self.update_hero()

    def _track_tmp(self, path):
        if not hasattr(self, "_temp_paths"):
            self._temp_paths = set()
        if path:
            self._temp_paths.add(str(path))
        return path

    def _forget_tmp(self, path):
        if path:
            getattr(self, "_temp_paths", set()).discard(str(path))

    @staticmethod
    def _rm_path(path):
        if not path:
            return
        p = Path(path)
        try:
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink()
        except OSError:
            pass

    def _mkdtemp(self, prefix):
        return self._track_tmp(tempfile.mkdtemp(prefix=prefix))

    def _mkstemp(self, prefix, suffix=""):
        fd, path = tempfile.mkstemp(prefix=prefix, suffix=suffix)
        return fd, self._track_tmp(path)

    def _drop_tmp(self, path):
        self._rm_path(path)
        self._forget_tmp(path)

    def _kill_root(self, extra=""):
        """Просит root-процессы поиска завершиться (используется при отмене/выходе)."""
        cmd = (f"pkill -f '[b]lockcheck2.sh'; pkill -x blockcheckw; "
               f"pkill -f '{CANCEL_PATTERN}'")
        if extra:
            cmd += "; " + extra
        try:
            subprocess.Popen(host_argv(["pkexec", "sh", "-c", cmd]))
        except OSError:
            pass

    def _cleanup_temps(self):
        """Аварийная уборка временных файлов/каталогов GUI (выход, ошибка запуска, сигнал)."""
        sd = getattr(self, "_stopdir", None)
        if sd:
            for n in ("stop", "skip"):
                try:
                    (Path(sd) / n).touch()
                except OSError:
                    pass
        if getattr(self, "busy", False):
            self._kill_root(f"rm -rf {q(sd)}" if sd else "")
        for p in sorted(getattr(self, "_temp_paths", set()), key=len, reverse=True):
            if sd and str(p) == str(sd) and getattr(self, "busy", False):
                continue                      # root-процесс удалит stop-каталог сам после остановки
            self._rm_path(p)
        self._temp_paths = set()
        self._stopdir = None
        self._bcw_tmp = None
        self.tmpdl = None
        self._script = None
        self._bc_running = False
        self.busy = False                # повторный вызов (quit_app + aboutToQuit) безопасен

    def run_root(self, script, title, cb=None, hook=None):
        if self.busy:
            QMessageBox.information(self, "Занято", "Дождитесь завершения текущей операции.")
            return False
        path, digest = write_script(script)
        self._track_tmp(path)
        self._script, self._cb, self._hook = path, cb, hook
        self.log(f"▶ {title}")
        self.set_busy(True, title)
        self.task.start(pkexec_argv(path, digest))
        return True

    def _task_done(self, code):
        try:
            if self._script:
                os.unlink(self._script)
        except OSError:
            pass
        self._forget_tmp(getattr(self, "_script", None))
        self._script = None
        cb, self._cb, self._hook = self._cb, None, None
        self.log(f"■ завершено, код {code}")
        self.set_busy(False)
        if cb:
            cb(code)
        self.refresh_state()

    def cancel_task(self):
        self.log("Отмена операции…")
        self._kill_root()
