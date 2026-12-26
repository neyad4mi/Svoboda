"""Диагностика сети: показ проблем, исправления, preflight перед поиском."""

import re

from .qt import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QTimer,
                 QVBoxLayout, Qt)

from ..core.diagnose import diagnose
from ..core.scripts import PREFLIGHT_FULL, PREFLIGHT_LIGHT
from .bus import run_async
from .widgets import GlowButton


class DiagnosticsMixin:
    """Диагностика сети: показ проблем, исправления, preflight перед поиском."""

    LEVEL_ICON = {"auto": "🔧", "ask": "⚠️", "manual": "✋", "info": "ℹ️"}

    def _run_diag(self, cb):
        st = dict(self.st)
        self.status_lbl.setText("Диагностика сети…")
        self.progress.show()

        def done(res):
            self.progress.setVisible(self.busy)
            if not self.busy:
                self.status_lbl.setText("")
            cb(res)
        run_async(lambda: diagnose(st), done)

    def log_issues(self, issues):
        for i in issues:
            self.log(f"[диагностика/{i['level']}] {i['title']}" + (f" — {i['detail']}" if i["detail"] else ""))

    def apply_pyfix(self, name):
        if name == "disable_http3":
            env = self.st["bc_env"]
            v = re.sub(r"(?<!\S)ENABLE_HTTP3\s*=\s*(?:\"[^\"]*\"|'[^']*'|\S+)", "ENABLE_HTTP3=0", env)
            if not re.search(r"(?<!\S)ENABLE_HTTP3=", v):
                v = (v.rstrip() + " ENABLE_HTTP3=0").strip()
            self._set("bc_env", v)
            self.e_bcenv.setText(v)
            self.log("В настройках выставлено ENABLE_HTTP3=0")

    def issue_dialog(self, issues, standalone):
        d = QDialog(self)
        d.setWindowTitle("Диагностика сети")
        d.resize(820, 560)
        lay = QVBoxLayout(d)
        hint = ("Отмеченное будет исправлено. Временные меры (остановка VPN и т.п.) применяются "
                "автоматически на время поиска стратегий." if standalone else
                "Найдены проблемы, мешающие поиску стратегий. Отмеченное будет исправлено автоматически.")
        lab = QLabel(hint)
        lab.setWordWrap(True)
        lay.addWidget(lab)
        lw = QListWidget()
        lw.setWordWrap(True)
        lay.addWidget(lw, 1)
        items = []
        for i in issues:
            temp_only = standalone and i["level"] == "ask" and i["pre"] and not i["persist"]
            title = f"{self.LEVEL_ICON[i['level']]} {i['title']}" + (" (применится на время поиска)" if temp_only else "")
            it = QListWidgetItem(title + (f"\n{i['detail']}" if i["detail"] else ""))
            if i["level"] in ("auto", "ask") and not temp_only:
                it.setCheckState(Qt.CheckState.Checked if (i["checked"] or i["level"] == "auto")
                                 else Qt.CheckState.Unchecked)
                if i["level"] == "auto":
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
            lw.addItem(it)
            items.append(it)
        res = {"code": 0}
        row = QHBoxLayout()
        row.addStretch(1)
        spec = ([("Исправить выбранное", 1)] if standalone else
                [("Исправить и продолжить", 1), ("Продолжить без исправлений", 2)])
        for text, code in spec:
            b = GlowButton(text)
            b.kind = "primary" if code == 1 else "normal"
            b.clicked.connect(lambda _=False, c=code: (res.__setitem__("code", c), d.accept()))
            row.addWidget(b)
        lay.addLayout(row)
        d.exec()
        code = res["code"]
        if code == 0:
            return None
        chosen = []
        for i, it in zip(issues, items):
            if i["level"] == "auto":
                chosen.append(i)
            elif i["level"] == "ask" and code == 1 and it.checkState() == Qt.CheckState.Checked:
                chosen.append(i)
        return chosen

    def compose(self, chosen, full):
        pre, post = [], []
        for i in chosen:
            if i["pyfix"]:
                self.apply_pyfix(i["pyfix"])
            if i["persist"]:
                pre.append(i["persist"])
        for i in chosen:
            if i["pre"]:
                pre.append(i["pre"])
            if i["post"]:
                post.append(i["post"])
        return "\n".join(pre) + "\n" + (PREFLIGHT_FULL if full else PREFLIGHT_LIGHT), "\n".join(post)

    def with_preflight(self, cb, full=True):
        """Диагностика сети → (диалог) → cb(pre_sh, post_sh) для вставки в root-скрипт."""
        if not self.st["preflight"]:
            cb("", "")
            return

        def done(issues):
            if isinstance(issues, Exception):
                self.log(f"Диагностика не удалась: {issues}")
                cb("", "")
                return
            self.log_issues(issues)
            chosen = [i for i in issues if i["level"] == "auto"]
            if any(i["level"] in ("ask", "manual") for i in issues):
                chosen = self.issue_dialog(issues, False)
                if chosen is None:
                    self.log("Операция отменена пользователем после диагностики")
                    if getattr(self, "_auto_flow", False):
                        self._end_auto_flow()
                    return
            pre, post = self.compose(chosen, full)
            cb(pre, post)
        self._run_diag(done)

    def diagnose_now(self):
        if self.busy:
            return

        def done(issues):
            if isinstance(issues, Exception):
                QMessageBox.warning(self, "Диагностика", f"Ошибка: {issues}")
                return
            self.log_issues(issues)
            chosen = self.issue_dialog(issues, True)
            if not chosen:
                return
            for i in chosen:
                if i["pyfix"]:
                    self.apply_pyfix(i["pyfix"])
            script = "\n".join(i["persist"] for i in chosen if i["persist"])
            if script:
                self.run_root(self.head() + script, "Исправление сетевых настроек",
                              cb=lambda c: QTimer.singleShot(1500, self.check_now))
        self._run_diag(done)
