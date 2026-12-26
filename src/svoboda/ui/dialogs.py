"""Диалог выбора из нескольких кнопок."""

from .qt import (QApplication, QColor, QDialog, QEasingCurve, QFrame, QGraphicsDropShadowEffect,
                 QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPropertyAnimation, QPushButton,
                 QVBoxLayout, QWidget, Qt)

from .theme import THEME
from .widgets import GlowButton


class ChoiceDialog(QDialog):
    """Диалог выбора действия без «лишних» кнопок: закрыть можно крестиком или Esc (key = None)."""

    def __init__(self, parent, title, text, options):
        super().__init__(parent)
        self.setObjectName("choiceDlg")
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumWidth(500)
        self.key = None
        self._fx = None
        self._fade = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(30, 30, 30, 30)
        self.card = QFrame()
        self.card.setObjectName("glassCard")
        if THEME["on"]:
            bg = "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1d0d36, stop:1 #34145f)"
            bd = "rgba(255,255,255,55)"
        else:
            pal = QApplication.palette()
            bg, bd = pal.window().color().name(), pal.mid().color().name()
        self.card.setStyleSheet(
            f"#glassCard {{ background: {bg}; border: 1px solid {bd}; border-radius: 20px; }}")
        sh = QGraphicsDropShadowEffect(self.card)
        sh.setBlurRadius(42)
        sh.setOffset(0, 8)
        sh.setColor(QColor(0, 0, 0, 170))
        self.card.setGraphicsEffect(sh)
        outer.addWidget(self.card)

        self.content = QWidget(self.card)
        cl = QVBoxLayout(self.card)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self.content)
        lay = QVBoxLayout(self.content)
        lay.setContentsMargins(26, 20, 26, 24)
        lay.setSpacing(14)

        head = QHBoxLayout()
        t = QLabel(title)
        tf = t.font()
        tf.setPointSize(tf.pointSize() + 3)
        tf.setBold(True)
        t.setFont(tf)
        x = QPushButton("✕")
        x.setCursor(Qt.CursorShape.PointingHandCursor)
        x.setFixedSize(30, 30)
        x.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 15px; "
                        "font-size: 13pt; } QPushButton:hover { background: rgba(255,255,255,40); }")
        x.clicked.connect(self.reject)
        head.addWidget(t, 1)
        head.addWidget(x)
        lay.addLayout(head)
        msg = QLabel(text)
        msg.setWordWrap(True)
        lay.addWidget(msg)
        for key, label, kind in options:
            b = GlowButton(label)
            b.kind = kind
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            lay.addWidget(b)

    def _pick(self, key):
        self.key = key
        self.accept()

    def mousePressEvent(self, e):          # окно без рамки — таскаем за любое свободное место
        if e.button() == Qt.MouseButton.LeftButton:
            wh = self.windowHandle()
            if wh is not None:
                try:
                    wh.startSystemMove()
                except Exception:  # noqa
                    pass
        super().mousePressEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        if THEME["anim"] and self._fx is None:
            self._fx = QGraphicsOpacityEffect(self.content)
            self._fx.setOpacity(0.0)
            self.content.setGraphicsEffect(self._fx)
            self._fade = QPropertyAnimation(self._fx, b"opacity", self)
            self._fade.setDuration(260)
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._fade.finished.connect(lambda: self.content.setGraphicsEffect(None))
            self._fade.start()
