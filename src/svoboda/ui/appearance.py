"""Применение темы, акцента и анимаций появления."""

from .qt import (QColor, QColorDialog, QEasingCurve, QGraphicsOpacityEffect, QPalette,
                 QPropertyAnimation, QTimer)

from .theme import THEME, accent_pair, aurora_palette, build_qss, make_icons
from .widgets import GlowButton


class AppearanceMixin:
    """Применение темы, акцента и анимаций появления."""

    def pick_accent(self):
        c = QColorDialog.getColor(QColor(self.st["accent"]), self, "Акцентный цвет")
        if c.isValid():
            self._set("accent", c.name())
            self.b_accent.setText(c.name())
            self.apply_theme()

    def apply_theme(self):
        app, t = self.app, self.st["theme"]
        f = app.font()
        f.setPointSize(self.st["font_size"])
        app.setFont(f)
        a1, a2 = accent_pair(self.st["accent"])
        THEME.update(on=(t == "aurora"), a1=a1, a2=a2, anim=bool(self.st.get("animations", True)))
        if t == "system":
            app.setStyleSheet("")
            app.setStyle(self._orig_style)
            app.setPalette(self._orig_pal)
        elif t == "aurora":
            app.setStyle("Fusion")
            app.setPalette(aurora_palette(a1))
            app.setStyleSheet(build_qss(a1, a2, make_icons()))
        else:
            app.setStyleSheet("")
            app.setStyle("Fusion")
            R = QPalette.ColorRole
            pal = QPalette()
            if t == "dark":
                c = {R.Window: "#232629", R.WindowText: "#eff0f1", R.Base: "#1b1e20",
                     R.AlternateBase: "#2a2e32", R.ToolTipBase: "#31363b", R.ToolTipText: "#eff0f1",
                     R.Text: "#eff0f1", R.Button: "#31363b", R.ButtonText: "#eff0f1",
                     R.BrightText: "#ffffff", R.Link: self.st["accent"]}
            else:
                c = {R.Window: "#efefef", R.WindowText: "#232627", R.Base: "#ffffff",
                     R.AlternateBase: "#f5f5f5", R.ToolTipBase: "#ffffdc", R.ToolTipText: "#232627",
                     R.Text: "#232627", R.Button: "#e3e3e3", R.ButtonText: "#232627",
                     R.BrightText: "#000000", R.Link: self.st["accent"]}
            for role, col in c.items():
                pal.setColor(role, QColor(col))
            pal.setColor(R.Highlight, QColor(self.st["accent"]))
            pal.setColor(R.HighlightedText, QColor("#ffffff"))
            app.setPalette(pal)
        # окно: в стеклянной теме фон рисует GlassBackground, поэтому системный фон делаем прозрачным
        if THEME["on"]:
            wp = self.palette()
            wp.setColor(QPalette.ColorRole.Window, QColor(0, 0, 0, 0))
            self.setPalette(wp)
        else:
            self.setPalette(QPalette())
        self.bg.sync()
        self.pill.refresh()
        for b in self.findChildren(GlowButton):
            b.updateGeometry()
            b.update()
        self.update()

    def _fade_in(self, w, ms=240):
        if w is None:
            return
        self._fade_clear()
        eff = QGraphicsOpacityEffect(w)
        eff.setOpacity(0.0)
        w.setGraphicsEffect(eff)
        a = QPropertyAnimation(eff, b"opacity", self)
        a.setDuration(ms)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.Type.OutCubic)
        a.finished.connect(self._fade_clear)
        self._fade = (a, w)
        a.start()

    def _fade_clear(self):
        f, self._fade = self._fade, None
        if f:
            a, w = f
            a.stop()
            w.setGraphicsEffect(None)
            a.deleteLater()

    def _on_tab(self, i):
        if THEME["anim"] and self.isVisible():
            self._fade_in(self.tabs.widget(i))

    def showEvent(self, e):
        super().showEvent(e)
        if not self._shown:
            self._shown = True
            if THEME["anim"]:
                QTimer.singleShot(0, lambda: self._fade_in(self.tabs.currentWidget(), 500))
