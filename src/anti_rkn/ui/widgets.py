"""Собственные виджеты: фон-стекло, кнопка со свечением, индикатор занятости, плашка статуса."""

import math

from .qt import (QApplication, QBrush, QColor, QEasingCurve, QLinearGradient, QPainter,
                 QPainterPath, QPalette, QPen, QPointF, QPushButton, QRadialGradient, QRectF,
                 QSize, QTimer, QVariantAnimation, QWidget, Qt)

from .theme import THEME


class GlassBackground(QWidget):
    """Центральный виджет: полупрозрачный фиолетовый градиент с медленно плывущими светящимися пятнами."""

    def __init__(self, st):
        super().__init__()
        self.st = st
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._step)

    def sync(self):
        if THEME["on"] and THEME["anim"] and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        self.sync()

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _step(self):
        self._t += 0.04
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        if not THEME["on"]:
            p.fillRect(rect, QApplication.palette().color(QPalette.ColorRole.Window))
            return
        w, h = rect.width(), rect.height()
        k = max(0.15, min(1.0, float(self.st.get("opacity", 88)) / 100.0))
        al = int(255 * k)
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0.0, QColor(22, 9, 42, al))
        g.setColorAt(0.55, QColor(33, 12, 62, al))
        g.setColorAt(1.0, QColor(48, 14, 80, al))
        p.fillRect(rect, QBrush(g))
        t = self._t
        blobs = ((THEME["a1"], 0.22, 0.18, 0.0, 0.62),
                 (THEME["a2"], 0.80, 0.30, 2.1, 0.55),
                 (QColor(THEME["a1"]).darker(140).name(), 0.52, 0.90, 4.2, 0.60))
        for col, fx, fy, ph, rr in blobs:
            cx = w * (fx + 0.12 * math.sin(t * 0.55 + ph))
            cy = h * (fy + 0.10 * math.cos(t * 0.43 + ph * 1.3))
            c0, c1 = QColor(col), QColor(col)
            c0.setAlpha(int(120 * k))
            c1.setAlpha(0)
            rg = QRadialGradient(QPointF(cx, cy), max(w, h) * rr)
            rg.setColorAt(0.0, c0)
            rg.setColorAt(1.0, c1)
            p.fillRect(rect, QBrush(rg))


class GlowButton(QPushButton):
    """Кнопка с плавной подсветкой при наведении. В стеклянной теме рисует себя сама."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.kind = "normal"        # normal | primary | danger
        self._h = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(200)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_h)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _on_h(self, v):
        self._h = float(v)
        self.update()

    def _go(self, to):
        if not (THEME["on"] and THEME["anim"]):
            self._h = float(to)
            self.update()
            return
        self._anim.stop()
        self._anim.setStartValue(self._h)
        self._anim.setEndValue(float(to))
        self._anim.start()

    def enterEvent(self, e):
        self._go(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._go(0.0)
        super().leaveEvent(e)

    def sizeHint(self):
        if not THEME["on"]:
            return super().sizeHint()
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 40, 38)

    def minimumSizeHint(self):
        if not THEME["on"]:
            return super().minimumSizeHint()
        return self.sizeHint()

    def paintEvent(self, e):
        if not THEME["on"]:
            super().paintEvent(e)
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 11, 11)
        h = self._h
        if self.isEnabled():
            if self.kind == "danger":
                a1, a2 = QColor("#ef4444"), QColor("#f43f5e")
            else:
                a1, a2 = QColor(THEME["a1"]), QColor(THEME["a2"])
            lo = {"primary": 150, "danger": 80}.get(self.kind, 42)
            al = int(lo + (235 - lo) * h)
            a1.setAlpha(al)
            a2.setAlpha(max(0, al - 25))
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0.0, a1)
            g.setColorAt(1.0, a2)
            p.fillPath(path, QBrush(g))
            gl = QLinearGradient(r.topLeft(), QPointF(r.left(), r.center().y()))
            gl.setColorAt(0.0, QColor(255, 255, 255, int(36 + 24 * h)))
            gl.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillPath(path, QBrush(gl))
            if self.isDown():
                p.fillPath(path, QBrush(QColor(0, 0, 0, 60)))
            bd = QColor(255, 255, 255, min(255, int(50 + 90 * h + (60 if self.hasFocus() else 0))))
            txt = QColor(255, 255, 255, 245)
        else:
            p.fillPath(path, QBrush(QColor(255, 255, 255, 12)))
            bd = QColor(255, 255, 255, 22)
            txt = QColor(243, 232, 255, 85)
        p.setPen(QPen(bd, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setPen(txt)
        p.setFont(self.font())
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.text())


class BusyBar(QWidget):
    """Неопределённый индикатор занятости: бегущий градиентный блик."""

    def __init__(self):
        super().__init__()
        self._x = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._step)
        self.setFixedHeight(8)
        self.setMinimumWidth(140)

    def setRange(self, *_):      # совместимость с QProgressBar
        pass

    def showEvent(self, e):
        self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _step(self):
        self._x = (self._x + 0.022) % 1.0
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        track = QPainterPath()
        track.addRoundedRect(r, r.height() / 2, r.height() / 2)
        p.fillPath(track, QBrush(QColor(255, 255, 255, 30)))
        p.setClipPath(track)
        wd = r.width() * 0.4
        x = -wd + (r.width() + wd) * self._x
        c1, c2 = QColor(THEME["a1"]), QColor(THEME["a2"])
        c0 = QColor(THEME["a1"])
        c0.setAlpha(0)
        g = QLinearGradient(x, 0, x + wd, 0)
        g.setColorAt(0.0, c0)
        g.setColorAt(0.5, c1)
        g.setColorAt(1.0, c2)
        p.fillRect(QRectF(x, 0, wd, r.height()), QBrush(g))


class StatusPill(QWidget):
    """Плашка состояния службы с пульсирующей точкой."""

    def __init__(self):
        super().__init__()
        self._text, self._col, self._pulse = "Проверка…", "#7f8c8d", False
        self._p = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(1700)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setLoopCount(-1)
        self._anim.valueChanged.connect(self._tick)
        self.setFixedHeight(32)

    def _tick(self, v):
        self._p = float(v)
        self.update()

    def set_state(self, text, color, pulse):
        self._text, self._col, self._pulse = text, color, pulse
        self.refresh()

    def refresh(self):
        on = self._pulse and THEME["anim"] and self.isVisible()
        if on:
            if self._anim.state() != QVariantAnimation.State.Running:
                self._anim.start()
        else:
            self._anim.stop()
            self._p = 0.0
        self.updateGeometry()
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def hideEvent(self, e):
        self._anim.stop()
        super().hideEvent(e)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self._text) + 58, 32)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, r.height() / 2, r.height() / 2)
        base = QColor(self._col)
        bg = QColor(base)
        bg.setAlpha(36)
        p.fillPath(path, QBrush(bg))
        bd = QColor(base)
        bd.setAlpha(120)
        p.setPen(QPen(bd, 1))
        p.drawPath(path)
        cx, cy = r.left() + 18, r.center().y()
        p.setPen(Qt.PenStyle.NoPen)
        if self._pulse and THEME["anim"]:
            ring = QColor(base)
            ring.setAlpha(int(150 * (1.0 - self._p)))
            rad = 5 + 8 * self._p
            p.setBrush(QBrush(ring))
            p.drawEllipse(QPointF(cx, cy), rad, rad)
        p.setBrush(QBrush(base))
        p.drawEllipse(QPointF(cx, cy), 5.0, 5.0)
        p.setPen(QApplication.palette().color(QPalette.ColorRole.WindowText))
        p.drawText(QRectF(r.left() + 32, r.top(), r.width() - 38, r.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._text)
