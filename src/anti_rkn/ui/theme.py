"""Оформление: «стеклянная» тема, акцентные цвета, QSS и иконки."""

import sys
from pathlib import Path

from .qt import QColor, QPainter, QPalette, QPen, QPixmap, QPointF, Qt

from ..paths import APP


GREEN, RED, YELLOW, GRAY = "#2ecc71", "#e74c3c", "#f1c40f", "#7f8c8d"


def dot(color):
    return f'<span style="color:{color}; font-size:15pt">●</span>'


THEME = {"on": False, "a1": "#a855f7", "a2": "#ec4899", "anim": True}


def accent_pair(accent):
    """Акцент и парный к нему пурпурный оттенок (сдвиг по тону)."""
    c = QColor(accent)
    h, sat, val, _a = c.getHsv()
    if h < 0:
        h = 275
    c2 = QColor.fromHsv((h + 48) % 360, max(sat, 150), max(val, 210))
    return c.name(), c2.name()


def rgba(color, a):
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{a})"


def make_icons():
    """Рисует маленькие PNG (галочка, стрелки) для QSS и кладёт в ~/.cache."""
    out = {}
    try:
        d = Path.home() / ".cache" / APP
        d.mkdir(parents=True, exist_ok=True)
        specs = {
            "check": (18, [((4.5, 9.5), (7.6, 12.6)), ((7.6, 12.6), (13.6, 5.8))]),
            "down": (12, [((3.0, 4.8), (6.0, 7.8)), ((6.0, 7.8), (9.0, 4.8))]),
            "up": (12, [((3.0, 7.2), (6.0, 4.2)), ((6.0, 4.2), (9.0, 7.2))]),
        }
        for name, (n, segs) in specs.items():
            pm = QPixmap(n * 2, n * 2)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.scale(2, 2)
            pen = QPen(QColor(255, 255, 255, 235), 1.9)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            for a, b in segs:
                p.drawLine(QPointF(*a), QPointF(*b))
            p.end()
            path = d / f"{name}.png"
            if pm.save(str(path), "PNG"):
                out[name] = str(path)
    except Exception as e:  # noqa
        print("icons error:", e, file=sys.stderr)
    return out


QSS_AURORA = """
QMainWindow { background: transparent; }
QDialog, QMessageBox { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1a0b30, stop:1 #32135c); }
#choiceDlg { background: transparent; }
QLabel { background: transparent; }
#appTitle { color: #f5e9ff; }
QToolTip { background-color: #2a1450; color: #f5e9ff; border: 1px solid @A1@;
           border-radius: 6px; padding: 5px 8px; }

QTabWidget::pane { border: none; background: transparent; top: 8px; }
QTabWidget::tab-bar { left: 2px; }
QTabBar { background: transparent; }
QTabBar::tab { background: rgba(255,255,255,16); color: rgba(243,232,255,170);
               padding: 9px 20px; margin: 0 6px 0 0; border-radius: 13px;
               border: 1px solid rgba(255,255,255,22); }
QTabBar::tab:hover { background: rgba(255,255,255,34); color: #ffffff; }
QTabBar::tab:selected { color: #ffffff; border: 1px solid rgba(255,255,255,80);
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 @A1@, stop:1 @A2@); }

QGroupBox { background: rgba(255,255,255,16); border: 1px solid rgba(255,255,255,36);
            border-radius: 16px; margin-top: 16px; padding: 18px 12px 12px 12px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left;
                   left: 18px; padding: 0 8px; color: @A1L@; }

QPushButton { background: rgba(255,255,255,22); color: #f8f0ff;
              border: 1px solid rgba(255,255,255,50); border-radius: 10px;
              padding: 7px 18px; min-height: 18px; }
QPushButton:hover { background: @A1T@; border: 1px solid rgba(255,255,255,110); }
QPushButton:pressed { background: @A2T@; }
QPushButton:disabled { color: rgba(243,232,255,90); background: rgba(255,255,255,10);
                       border: 1px solid rgba(255,255,255,18); }
QPushButton:default { border: 1px solid @A1@; }

QLineEdit { background: rgba(10,4,24,120); border: 1px solid rgba(255,255,255,40);
            border-radius: 10px; padding: 6px 10px; selection-background-color: @A1@; }
QLineEdit:focus { border: 1px solid @A1@; background: rgba(10,4,24,160); }

QComboBox { background: rgba(10,4,24,120); border: 1px solid rgba(255,255,255,40);
            border-radius: 10px; padding: 5px 10px; min-height: 20px; combobox-popup: 0; }
QComboBox:hover, QComboBox:focus { border: 1px solid @A1@; }
QComboBox:disabled { color: rgba(243,232,255,90); }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: url("@DOWN@"); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: #1d0f35; border: 1px solid rgba(255,255,255,45);
    selection-background-color: @A1@; selection-color: #ffffff; outline: 0; padding: 4px; }

QSpinBox { background: rgba(10,4,24,120); border: 1px solid rgba(255,255,255,40);
           border-radius: 10px; padding: 5px 8px; min-height: 20px; }
QSpinBox:hover, QSpinBox:focus { border: 1px solid @A1@; }
QSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right;
                      width: 22px; border: none; background: transparent; }
QSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right;
                        width: 22px; border: none; background: transparent; }
QSpinBox::up-arrow { image: url("@UP@"); width: 10px; height: 10px; }
QSpinBox::down-arrow { image: url("@DOWN@"); width: 10px; height: 10px; }

QCheckBox { spacing: 10px; background: transparent; }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 6px;
                       border: 1px solid rgba(255,255,255,90); background: rgba(10,4,24,120); }
QCheckBox::indicator:hover { border: 1px solid @A1@; }
QCheckBox::indicator:checked { border: 1px solid rgba(255,255,255,140); image: url("@CHECK@");
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 @A1@, stop:1 @A2@); }

QSlider::groove:horizontal { height: 6px; background: rgba(255,255,255,30); border-radius: 3px; }
QSlider::sub-page:horizontal { border-radius: 3px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 @A1@, stop:1 @A2@); }
QSlider::handle:horizontal { width: 16px; height: 16px; margin: -5px 0; border-radius: 8px;
                             background: #ffffff; border: 2px solid @A1@; }

QTableWidget, QPlainTextEdit, QListWidget { background: rgba(10,4,24,120);
    border: 1px solid rgba(255,255,255,34); border-radius: 14px; padding: 4px;
    gridline-color: rgba(255,255,255,16); selection-background-color: @A1T@;
    selection-color: #ffffff; outline: 0; }
QTableWidget::item { padding: 4px 8px; }
QTableWidget::item:selected { background: @A1T@; }
QListWidget::item { padding: 6px; border-radius: 8px; }
QListWidget::item:hover { background: rgba(255,255,255,18); }
QListWidget::item:selected { background: @A1T@; }
QHeaderView { background: transparent; }
QHeaderView::section { background: rgba(255,255,255,24); color: @A1L@; border: none;
                       padding: 8px 10px; font-weight: 600; }
QTableCornerButton::section { background: transparent; border: none; }

QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,60); border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: @A1@; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: rgba(255,255,255,60); border-radius: 4px; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: @A1@; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QMenu { background: #1d0f35; border: 1px solid rgba(255,255,255,45); border-radius: 6px; padding: 6px; }
QMenu::item { padding: 7px 24px; border-radius: 6px; }
QMenu::item:selected { background: @A1@; color: #ffffff; }
QMenu::separator { height: 1px; background: rgba(255,255,255,30); margin: 4px 8px; }
"""


def build_qss(a1, a2, icons):
    rep_map = {
        "@A1@": a1, "@A2@": a2, "@A1T@": rgba(a1, 150), "@A2T@": rgba(a2, 150),
        "@A1L@": QColor(a1).lighter(150).name(),
        "@CHECK@": icons.get("check", ""), "@UP@": icons.get("up", ""), "@DOWN@": icons.get("down", ""),
    }
    out = QSS_AURORA
    for k, v in rep_map.items():
        out = out.replace(k, v)
    return out


def aurora_palette(accent):
    R, G = QPalette.ColorRole, QPalette.ColorGroup
    pal = QPalette()
    cols = {R.Window: "#1a0b2e", R.WindowText: "#f3e8ff", R.Base: "#150a26", R.AlternateBase: "#20103a",
            R.ToolTipBase: "#2a1450", R.ToolTipText: "#f5e9ff", R.Text: "#f3e8ff", R.Button: "#2a1650",
            R.ButtonText: "#f8f0ff", R.BrightText: "#ffffff", R.Link: "#d8b4fe", R.LinkVisited: "#f0abfc",
            R.Highlight: accent, R.HighlightedText: "#ffffff"}
    for role, col in cols.items():
        pal.setColor(role, QColor(col))
    dis = QColor(243, 232, 255, 95)
    for role in (R.WindowText, R.Text, R.ButtonText):
        pal.setColor(G.Disabled, role, dis)
    pal.setColor(R.PlaceholderText, QColor(243, 232, 255, 110))
    return pal
