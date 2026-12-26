"""Вкладка «О программе»."""

from pathlib import Path

from ..qt import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
                  QPlainTextEdit, QVBoxLayout, QWidget, Qt, QT_API)

from ...about import LICENSE_TEXT, about_html
from ...core.report import collect_report


class AboutMixin:
    """Вкладка «О программе»."""

    def _build_about(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lbl = QLabel(about_html())
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setWordWrap(True)
        lbl.setOpenExternalLinks(True)
        lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(lbl)
        row = QHBoxLayout()
        row.addWidget(self._btn("Текст лицензии (MIT)…", self.show_license))
        row.addWidget(self._btn("Собрать отчёт для багрепорта…", self.collect_bugreport))
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        self.tabs.addTab(w, "О программе")

    def show_license(self):
        d = QDialog(self)
        d.setWindowTitle("Лицензия — MIT")
        d.resize(680, 460)
        lay = QVBoxLayout(d)
        e = QPlainTextEdit(LICENSE_TEXT)
        e.setReadOnly(True)
        lay.addWidget(e)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.exec()

    def collect_bugreport(self):
        log_text = self.log_view.toPlainText() if hasattr(self, "log_view") else ""
        try:
            text = collect_report(self.st, log_text, state=getattr(self, "state", None),
                                  extra={"Qt": QT_API})
        except Exception as e:
            QMessageBox.warning(self, "Отчёт для багрепорта", f"Не удалось собрать отчёт: {e}")
            return
        p, _ = QFileDialog.getSaveFileName(self, "Сохранить отчёт для багрепорта",
                                           "anti-rkn-report.txt", "Текст (*.txt)")
        if not p:
            return
        try:
            Path(p).write_text(text, encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, "Отчёт для багрепорта", f"Не удалось сохранить файл: {e}")
            return
        QMessageBox.information(
            self, "Отчёт сохранён",
            f"Отчёт сохранён в:\n{p}\n\nПеред отправкой просмотрите файл: журнал и настройки "
            "очищены от секретов прокси, но стоит убедиться, что там нет личных данных.")
