"""Пути к настройкам и данным пользователя (по спецификации XDG)."""
import os
import tempfile
from pathlib import Path

APP = "anti-rkn"
LEGACY_APP = "zapret2-launcher"          # прежнее имя: настройки подхватываются при первом запуске


def _xdg(var, fallback):
    base = os.environ.get(var, "")
    return Path(base) if base and os.path.isabs(base) else Path.home() / fallback


_CONFIG_HOME = _xdg("XDG_CONFIG_HOME", ".config")
CONFIG_DIR = _CONFIG_HOME / APP
DATA_DIR = _xdg("XDG_DATA_HOME", ".local/share") / APP
CACHE_DIR = _xdg("XDG_CACHE_HOME", ".cache") / APP

CFG_PATH = CONFIG_DIR / "settings.json"
OLD_CFG_PATH = _CONFIG_HOME / LEGACY_APP / "settings.json"

# локальный прокси Telegram (tg-ws-proxy) — всё в каталогах пользователя, root не нужен
TGP_DIR = DATA_DIR / "tg-ws-proxy"
TGP_BIN = TGP_DIR / "tg-ws-proxy"
TGP_ENV = CONFIG_DIR / "tg-proxy.env"
TGP_UNIT_NAME = "anti-rkn-tg-proxy.service"


def in_flatpak():
    """Запущено ли приложение внутри Flatpak-песочницы."""
    return bool(os.environ.get("FLATPAK_ID")) or Path("/.flatpak-info").exists()


def _tgp_unit():
    """В Flatpak XDG_CONFIG_HOME указывает в каталог приложения, а systemd --user на хосте ищет unit в ~/.config."""
    base = Path.home() / ".config" if in_flatpak() else _CONFIG_HOME
    return base / "systemd" / "user" / TGP_UNIT_NAME


TGP_UNIT = _tgp_unit()


def prepare_runtime():
    """Готовит окружение запуска. В Flatpak временные файлы кладём в ~/.var/app/<id>/data/anti-rkn/tmp:
    этот путь виден и на хосте, поэтому root-скрипты (pkexec) могут читать скачанные архивы и рабочие каталоги."""
    if not in_flatpak():
        return
    tmp = DATA_DIR / "tmp"
    tmp.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(tmp, 0o700)
    os.environ["TMPDIR"] = str(tmp)
    tempfile.tempdir = None          # tempfile кэширует каталог при первом использовании
