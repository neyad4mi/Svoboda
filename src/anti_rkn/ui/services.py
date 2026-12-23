"""Выбор сервисов (Discord, YouTube, RuTracker), для которых ищется обход."""

from .qt import QCheckBox, QDialog, QHBoxLayout, QLabel, QVBoxLayout

from ..constants import SERVICES
from .widgets import GlowButton


class ServicesMixin:
    """Выбор сервисов (Discord, YouTube, RuTracker), для которых ищется обход."""

    def active_services(self):
        s = self.st.get("services")
        return [k for k in SERVICES if s is None or k in s] or list(SERVICES)

    def pick_services(self):
        sel = self.ask_services("Сервисы для разблокировки",
                                "Выберите, к чему нужен свободный доступ. Подбор будет искать способы только для них.",
                                "Сохранить", preset=self.active_services())
        if sel:
            self._set("services", sel)
            self.update_hero()

    def ask_services(self, title, text, btn="Запустить", preset=None):
        preset = preset or self.active_services()
        d = QDialog(self)
        d.setWindowTitle(title)
        lay = QVBoxLayout(d)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lay.addWidget(lab)
        boxes = {}
        for k, v in SERVICES.items():
            cb = QCheckBox(f"{v['title']}  ({', '.join(v['bc_domains'])})")
            cb.setChecked(k in preset)
            lay.addWidget(cb)
            boxes[k] = cb
        res = {"ok": False}
        row = QHBoxLayout()
        row.addStretch(1)
        bo, bc = GlowButton(btn), GlowButton("Отмена")
        bo.kind = "primary"
        bo.clicked.connect(lambda: (res.__setitem__("ok", True), d.accept()))
        bc.clicked.connect(d.reject)
        row.addWidget(bo)
        row.addWidget(bc)
        lay.addLayout(row)
        d.exec()
        if not res["ok"]:
            return None
        return [k for k, cb in boxes.items() if cb.isChecked()] or None
