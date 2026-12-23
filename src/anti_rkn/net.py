"""HTTP-загрузки через urllib: общий User-Agent, ограничение размера, проверка SHA-256 «на лету»."""
import hashlib
import urllib.request
from pathlib import Path

from .constants import UA


def _open(url, timeout):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout)


def http_bytes(url, limit=60_000_000, timeout=60):
    """Тело ответа целиком; больше limit байт — ошибка (защита от случайно огромных файлов)."""
    with _open(url, timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError("файл слишком большой")
    return data


def http_text(url, timeout=15, limit=6_000_000):
    """Текст ответа (UTF-8, ошибки декодирования заменяются); лишнее сверх limit отбрасывается."""
    with _open(url, timeout) as r:
        return r.read(limit).decode("utf-8", "replace")


def http_download(url, path, timeout=60, limit=200_000_000):
    """Скачивает url в файл path. Возвращает SHA-256 скачанного (hex)."""
    h, size = hashlib.sha256(), 0
    with _open(url, timeout) as r, open(path, "wb") as f:
        while chunk := r.read(1 << 16):
            size += len(chunk)
            if size > limit:
                Path(path).unlink(missing_ok=True)
                raise RuntimeError("файл слишком большой")
            h.update(chunk)
            f.write(chunk)
    return h.hexdigest()
