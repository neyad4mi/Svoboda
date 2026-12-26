"""Загрузка и сохранение настроек (JSON) с миграцией старых версий."""

import copy
import json
import os
import sys

from .constants import DEFAULTS
from .paths import CFG_PATH, OLD_CFG_PATH

SETTINGS_VERSION = DEFAULTS["ver"]


def migrate(data):
    """Приводит настройки старых версий к текущей (изменяет и возвращает data)."""
    ver = data.get("ver", 1)
    if ver < 2:      # прежний «quick» мог пропускать рабочие стратегии
        data.pop("bc_env", None)
    if ver < 3:      # новое оформление по умолчанию
        if data.get("theme", "system") == "system":
            data["theme"] = "aurora"
        if data.get("accent", "#3daee9").lower() == "#3daee9":
            data["accent"] = "#a855f7"
    if ver < 5:      # быстрые проверки blockcheckw
        data["bcw_take"] = min(int(data.get("bcw_take", 3)), 3)
    data["ver"] = SETTINGS_VERSION
    data.pop("author", None)
    return data


def load_settings():
    """Настройки по умолчанию, поверх них — сохранённые (новый путь, затем файл прежнего «zapret2-launcher»)."""
    st = copy.deepcopy(DEFAULTS)
    for p in (CFG_PATH, OLD_CFG_PATH):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data:
            try:
                st.update(migrate(data))
            except (TypeError, ValueError):
                pass
            break
    return st


def save_settings(st):
    """Атомарная запись (временный файл + replace) с правами 0600: в настройках могут быть адреса прокси."""
    try:
        CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = CFG_PATH.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CFG_PATH)
    except (OSError, TypeError, ValueError) as e:
        print("settings save error:", e, file=sys.stderr)
