"""Иконка приложения и настройка поиска иконок (в Flatpak и на хосте).

Внутри Flatpak у PySide6 из wheel нет KDE-платформенной темы, поэтому
QIcon.themeSearchPaths() содержит только «:/icons»: QIcon.fromTheme() не находит
ни иконку Svoboda, ни системные иконки. Добавляем XDG-каталоги иконок, берём
тему из kdeglobals и fallback hicolor.
"""

import os
import sys
from pathlib import Path

from .qt import QIcon

APP_ID = "ru.d4mi.svoboda"


def _xdg_home(var, fallback):
    base = os.environ.get(var, "")
    return Path(base) if base and os.path.isabs(base) else Path.home() / fallback


def _data_home():
    return _xdg_home("XDG_DATA_HOME", ".local/share")


def _data_dirs():
    raw = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [Path(p) for p in raw.split(":") if p and os.path.isabs(p)]


def _kde_icon_theme():
    """Тема иконок из kdeglobals хоста (в Flatpak файл доступен через --filesystem)."""
    seen = set()
    for base in (Path.home() / ".config", _xdg_home("XDG_CONFIG_HOME", ".config")):
        path = base / "kdeglobals"
        if path in seen:
            continue
        seen.add(path)
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        section = ""
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
            elif section == "Icons" and line.startswith("Theme="):
                theme = line.split("=", 1)[1].strip()
                if theme:
                    return theme
    return ""


def _icon_theme_dirs():
    dirs = []
    for base in (_data_home(), *_data_dirs()):
        path = base / "icons"
        if path.is_dir() and str(path) not in dirs:
            dirs.append(str(path))
    return dirs


def init_icons():
    """Настраивает поиск иконок: XDG-каталоги, тема KDE и fallback hicolor."""
    try:
        paths = list(QIcon.themeSearchPaths())
        dirs = _icon_theme_dirs()
        for d in dirs:
            if d not in paths:
                paths.append(d)
        QIcon.setThemeSearchPaths(paths)
        QIcon.setFallbackThemeName("hicolor")
        if not QIcon.themeName():
            theme = _kde_icon_theme()
            if not theme:
                has_breeze = any((Path(d) / "breeze").is_dir() for d in dirs)
                theme = "breeze" if has_breeze else "hicolor"
            QIcon.setThemeName(theme)
    except Exception as e:  # noqa: BLE001
        print("icons init error:", e, file=sys.stderr)


def _icon_candidates():
    names = (f"{APP_ID}.svg", f"{APP_ID}.png")
    sizes = ("scalable", "128x128", "256x256", "64x64", "48x48", "32x32")
    for base in (_data_home(), *_data_dirs()):
        for size in sizes:
            for name in names:
                yield base / "icons" / "hicolor" / size / "apps" / name
    # запуск из исходников/установки ./install.sh: <root>/data/ru.d4mi.svoboda.svg
    yield Path(__file__).resolve().parents[3] / "data" / f"{APP_ID}.svg"


def app_icon():
    """Иконка Svoboda: из темы, иначе файлом из XDG-каталогов или репозитория."""
    try:
        icon = QIcon.fromTheme(APP_ID)
        if not icon.isNull():
            return icon
        for path in _icon_candidates():
            if path.is_file():
                icon = QIcon(str(path))
                if not icon.isNull():
                    return icon
    except Exception as e:  # noqa: BLE001
        print("icons error:", e, file=sys.stderr)
    return QIcon()
