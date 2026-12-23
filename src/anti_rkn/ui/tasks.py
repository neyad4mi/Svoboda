"""Задачи с root-правами через pkexec и состояние «занято»."""

import os
import subprocess

from .qt import QMessageBox

from ..core.rootrun import CANCEL_PATTERN, pkexec_argv, write_script
from ..shell import q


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

        self.b_install.setEnabled(not busy and not inst)
        self.b_reinstall.setEnabled(not busy and inst)
        self.b_remove.setEnabled(not busy and inst)
        self.b_auto.setEnabled(not busy and inst)
        self.b_manual.setEnabled(not busy and inst)
        self.b_start.setEnabled(not busy and inst and not act)
        self.b_stop.setEnabled(not busy and inst and act)
        self.b_restart.setEnabled(not busy and inst)
        self.b_toggle_auto.setEnabled(not busy and s.get("unit", False))
        for b in (self.b_scan, self.b_bc, self.b_apply, self.b_bcw, self.b_bcw_status):
            b.setEnabled(not busy and inst)
        self.b_diag.setEnabled(not busy)
        self.b_import.setEnabled(not busy)
        self.b_bcw_install.setEnabled(not busy and inst)
        self.b_cancel.setEnabled(busy and self.task.running())
        self.b_stopbc.setVisible(self._bc_running)
        self.b_skipbc.setVisible(self._bc_running)
        self.b_stopbc.setEnabled(self._bc_running and not self._bc_stopping)
        self.b_skipbc.setEnabled(self._bc_running and not self._bc_stopping)
        self.update_hero()

    def run_root(self, script, title, cb=None, hook=None):
        if self.busy:
            QMessageBox.information(self, "Занято", "Дождитесь завершения текущей операции.")
            return
        path, digest = write_script(script)
        self._script, self._cb, self._hook = path, cb, hook
        self.log(f"▶ {title}")
        self.set_busy(True, title)
        self.task.start(pkexec_argv(path, digest))

    def _task_done(self, code):
        try:
            if self._script:
                os.unlink(self._script)
        except OSError:
            pass
        cb, self._cb, self._hook = self._cb, None, None
        self.log(f"■ завершено, код {code}")
        self.set_busy(False)
        if cb:
            cb(code)
        self.refresh_state()

    def cancel_task(self):
        self.log("Отмена операции…")
        subprocess.Popen(["pkexec", "sh", "-c",
                          f"pkill -f '[b]lockcheck2.sh'; pkill -x blockcheckw; pkill -f '{CANCEL_PATTERN}'"])
