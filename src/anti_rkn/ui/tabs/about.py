"""Вкладка «О программе»."""

from ..qt import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout,
                  QWidget, Qt)

from ...about import LICENSE_TEXT, about_html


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
