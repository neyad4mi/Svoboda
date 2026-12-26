"""Загрузка релизов zapret2 и blockcheckw с GitHub и проверка контрольных сумм."""

import json
import platform
import re
from pathlib import Path

from ..net import http_download, http_text
from ..shell import q

ZAPRET_API = "https://api.github.com/repos/bol-van/zapret2/releases/latest"
BCW_REPO = "rcd27/blockcheckw"
BCW_BIN = "/usr/local/bin/blockcheckw"

_SHA256 = re.compile(r"[0-9a-f]{64}")


def verified_copy_sh(src, sha):
    """Root-фрагмент: копирует файл в каталог root ($TDI) как a.tar.gz и сверяет SHA-256 копии.

    Установка идёт из копии, а не из пользовательского каталога: подменить архив между скачиванием
    и запуском от root уже нельзя. Вызывающий скрипт должен выполняться под ``set -e``.
    """
    if not _SHA256.fullmatch(sha):
        raise ValueError("некорректный SHA-256")
    return ('TDI=$(mktemp -d)\n'
            f'cp {q(src)} "$TDI/a.tar.gz"\n'
            f'echo "{sha}  $TDI/a.tar.gz" | sha256sum -c -\n')


def fetch_bcw(dest_dir):
    """Скачивает релиз blockcheckw и проверяет SHA256 по SHA256SUMS.txt из того же релиза."""
    arch = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "arm64", "arm64": "arm64",
            "i686": "x86", "i386": "x86"}.get(platform.machine())
    if not arch:
        raise RuntimeError(f"Неподдерживаемая архитектура: {platform.machine()}")
    name = f"blockcheckw-linux-{arch}.tar.gz"
    base = f"https://github.com/{BCW_REPO}/releases/latest/download/"
    tar, sums = Path(dest_dir) / name, Path(dest_dir) / "SHA256SUMS.txt"
    got = http_download(base + name, tar)
    http_download(base + "SHA256SUMS.txt", sums, limit=1_000_000)
    want = None
    for ln in sums.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = ln.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == name:
            want = parts[0].lower()
            break
    if not want or want != got:
        raise RuntimeError("Контрольная сумма архива не совпала с SHA256SUMS.txt")
    return str(tar), got


def bcw_install_sh(tar, sha):
    """Root-фрагмент: копирует архив в root-каталог, сверяет SHA256 копии и ставит blockcheckw."""
    return ("set -e\n" + verified_copy_sh(tar, sha)
            + 'tar -xzf "$TDI/a.tar.gz" -C "$TDI"\n'
            + f'install -m 755 "$TDI/blockcheckw" {BCW_BIN}\nrm -rf "$TDI"\nset +e\n')


def pick_asset(assets):
    """Выбирает архив релиза zapret2: сначала zapret2-vX.Y.tar.gz, затем любой tar.gz не для OpenWrt/Windows."""
    for a in assets:
        if re.match(r"^zapret2-v[\d.]+\.tar\.gz$", a["name"]):
            return a
    for a in assets:
        n = a["name"].lower()
        if n.endswith(".tar.gz") and not any(x in n for x in ("openwrt", "embedded", "win")):
            return a
    return None


def fetch_release(dest_dir):
    """Скачивает последний релиз zapret2 с GitHub. Возвращает (путь, тег, sha256 файла).

    Если GitHub указал контрольную сумму ассета (поле digest) — она сверяется. Возвращённый хеш затем
    проверяется ещё раз уже от root (см. verified_copy_sh).
    """
    rel = json.loads(http_text(ZAPRET_API, 20, limit=5_000_000))
    pick = pick_asset(rel.get("assets", []))
    if not pick:
        raise RuntimeError("В последнем релизе не найден подходящий tar.gz")
    path = Path(dest_dir) / pick["name"]
    got = http_download(pick["browser_download_url"], path)
    want = str(pick.get("digest") or "").removeprefix("sha256:").lower()
    if _SHA256.fullmatch(want) and want != got:
        raise RuntimeError("Контрольная сумма релиза не совпала с указанной на GitHub — файл повреждён или подменён")
    return str(path), rel.get("tag_name", "?"), got
