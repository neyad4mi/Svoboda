"""Вкладка «Журнал»."""

import time
from pathlib import Path

from .qt import QFileDialog, QFont, QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget


class LogMixin:
    """Вкладка «Журнал»."""

    def _build_log(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(10000)
        fnt = QFont("monospace")
        fnt.setStyleHint(QFont.StyleHint.Monospace)
        self.log_view.setFont(fnt)
        lay.addWidget(self.log_view)
        row = QHBoxLayout()
        row.addWidget(self._btn("Очистить", self.log_view.clear))
        row.addWidget(self._btn("Сохранить в файл…", self.save_log))
        row.addStretch(1)
        lay.addLayout(row)
        self.tabs.addTab(w, "Журнал")

    def log(self, text):
        text = str(text)
        if len(text) > 8000:
            text = text[:8000] + " …"
        self.log_view.appendPlainText(f"[{time.strftime('%H:%M:%S')}] {text}")

    def save_log(self):
        p, _ = QFileDialog.getSaveFileName(self, "Сохранить журнал", "anti-rkn.log")
        if p:
            Path(p).write_text(self.log_view.toPlainText(), encoding="utf-8")

    def _on_line(self, ln):
        if not (self._hook and self._hook(ln)):     # хук может «проглотить» строку (возвращает True)
            self.log(ln)

    def _on_partial(self, text):
        if self.busy:
            self.status_lbl.setText(text[:140])
