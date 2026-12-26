"""Единая точка импорта Qt: PySide6, а при его отсутствии — PyQt6 (API у них совместим).

Весь остальной код берёт классы Qt только отсюда, поэтому выбор биндинга меняется в одном месте.
"""
try:
    from PySide6.QtCore import (Qt, QObject, QProcess, QTimer, Signal, QEasingCurve, QPointF,
                                QPropertyAnimation, QRectF, QSize, QVariantAnimation)
    from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter,
                               QPainterPath, QPalette, QPen, QPixmap, QRadialGradient)
    from PySide6.QtWidgets import (
        QApplication, QCheckBox, QColorDialog, QComboBox, QFormLayout, QFrame,
        QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QGridLayout,
        QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
        QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
        QScrollArea, QSlider, QSpinBox, QStyle, QSystemTrayIcon, QTableWidget, QTableWidgetItem,
        QTabWidget, QVBoxLayout, QWidget, QDialog, QDialogButtonBox,
        QAbstractItemView, QFileDialog, QListWidget, QListWidgetItem)
    QT_API = "PySide6"
except ImportError:  # запасной вариант: PyQt6
    from PyQt6.QtCore import (Qt, QObject, QProcess, QTimer, pyqtSignal as Signal, QEasingCurve,
                              QPointF, QPropertyAnimation, QRectF, QSize, QVariantAnimation)
    from PyQt6.QtGui import (QAction, QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter,
                             QPainterPath, QPalette, QPen, QPixmap, QRadialGradient)
    from PyQt6.QtWidgets import (
        QApplication, QCheckBox, QColorDialog, QComboBox, QFormLayout, QFrame,
        QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QGridLayout,
        QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
        QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
        QScrollArea, QSlider, QSpinBox, QStyle, QSystemTrayIcon, QTableWidget, QTableWidgetItem,
        QTabWidget, QVBoxLayout, QWidget, QDialog, QDialogButtonBox,
        QAbstractItemView, QFileDialog, QListWidget, QListWidgetItem)
    QT_API = "PyQt6"

__all__ = [
    "QT_API", "Qt", "QObject", "QProcess", "QTimer", "Signal", "QEasingCurve", "QPointF",
    "QPropertyAnimation", "QRectF", "QSize", "QVariantAnimation",
    "QAction", "QBrush", "QColor", "QFont", "QIcon", "QLinearGradient", "QPainter", "QPainterPath",
    "QPalette", "QPen", "QPixmap", "QRadialGradient",
    "QApplication", "QCheckBox", "QColorDialog", "QComboBox", "QFormLayout", "QFrame",
    "QGraphicsDropShadowEffect", "QGraphicsOpacityEffect", "QGridLayout", "QGroupBox", "QHBoxLayout",
    "QHeaderView", "QInputDialog", "QLabel", "QLineEdit", "QMainWindow", "QMenu", "QMessageBox",
    "QPlainTextEdit", "QPushButton", "QScrollArea", "QSlider", "QSpinBox", "QStyle", "QSystemTrayIcon",
    "QTableWidget", "QTableWidgetItem", "QTabWidget", "QVBoxLayout", "QWidget", "QDialog",
    "QDialogButtonBox", "QAbstractItemView", "QFileDialog", "QListWidget", "QListWidgetItem",
]
