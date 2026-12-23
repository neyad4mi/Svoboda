"""Пути к настройкам и данным пользователя (по спецификации XDG)."""
import os
from pathlib import Path

APP = "anti-rkn"
LEGACY_APP = "zapret2-launcher"          # прежнее имя: настройки подхватываются при первом запуске


def _xdg(var, fallback):
    base = os.environ.get(var, "")
    return Path(base) if base and os.path.isabs(base) else Path.home() / fallback


_CONFIG_HOME = _xdg("XDG_CONFIG_HOME", ".config")
CONFIG_DIR = _CONFIG_HOME / APP
DATA_DIR = _xdg("XDG_DATA_HOME", ".local/share") / APP

CFG_PATH = CONFIG_DIR / "settings.json"
OLD_CFG_PATH = _CONFIG_HOME / LEGACY_APP / "settings.json"

# локальный прокси Telegram (tg-ws-proxy) — всё в каталогах пользователя, root не нужен
TGP_DIR = DATA_DIR / "tg-ws-proxy"
TGP_BIN = TGP_DIR / "tg-ws-proxy"
TGP_ENV = CONFIG_DIR / "tg-proxy.env"
TGP_UNIT_NAME = "anti-rkn-tg-proxy.service"
TGP_UNIT = _CONFIG_HOME / "systemd" / "user" / TGP_UNIT_NAME
