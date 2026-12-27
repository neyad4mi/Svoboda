"""Локальный прокси Telegram: tg-ws-proxy (Rust-порт valnesfjord) как служба systemd --user."""

import hashlib
import io
import json
import os
import platform
import re
import secrets
import socket
import subprocess
import tarfile
import time

from ..net import http_bytes
from ..paths import TGP_BIN, TGP_DIR, TGP_ENV, TGP_UNIT, TGP_UNIT_NAME
from ..shell import host_write, hsh, sh


TGP_API = "https://api.github.com/repos/valnesfjord/tg-ws-proxy-rs/releases/latest"


TGP_TARGETS = {"x86_64": "x86_64-unknown-linux-musl", "amd64": "x86_64-unknown-linux-musl",
               "aarch64": "aarch64-unknown-linux-musl", "arm64": "aarch64-unknown-linux-musl",
               "armv7l": "armv7-unknown-linux-musleabihf"}


TGP_FALLBACK_MAX = 5
TGP_OLD_UNIT_NAME = "anti-rkn-tg-proxy.service"     # служба прежнего имени до ребрендинга


def tgp_install():
    """Скачивает свежий tg-ws-proxy из релизов GitHub, сверяет SHA-256 и кладёт в каталог пользователя."""
    target = TGP_TARGETS.get(platform.machine().lower())
    if not target:
        raise RuntimeError(f"архитектура {platform.machine()} не поддерживается")
    rel = json.loads(http_bytes(TGP_API, 5_000_000).decode("utf-8", "replace"))
    assets = {a.get("name"): a for a in rel.get("assets", [])}
    name = f"tg-ws-proxy-{target}.tar.gz"
    a = assets.get(name)
    if not a:
        raise RuntimeError(f"в релизе {rel.get('tag_name', '?')} нет файла {name}")
    expected = str(a.get("digest") or "").removeprefix("sha256:").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected) and "SHA256SUMS" in assets:   # запасной путь — файл сумм
        for line in http_bytes(assets["SHA256SUMS"]["browser_download_url"], 1_000_000).decode().splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1].lstrip("*") == name:
                expected = parts[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise RuntimeError("не удалось получить контрольную сумму релиза — установка отменена")
    data = http_bytes(a["browser_download_url"])
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError("контрольная сумма не совпала — файл не установлен")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        m = next((x for x in tf.getmembers() if x.isfile() and os.path.basename(x.name) == "tg-ws-proxy"), None)
        if not m:
            raise RuntimeError("в архиве нет tg-ws-proxy")
        blob = tf.extractfile(m).read()
    TGP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = TGP_BIN.with_suffix(".new")
    tmp.write_bytes(blob)
    tmp.chmod(0o755)
    rc, out = sh([str(tmp), "--version"], 10)
    if rc != 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("скачанный файл не запускается: " + out[:200])
    os.replace(tmp, TGP_BIN)
    return out.strip() or rel.get("tag_name", "")


def tgp_read_env():
    d = {}
    try:
        for line in TGP_ENV.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                d[k.strip()] = v.strip()
    except OSError:
        pass
    return d


def tgp_fallback_ok(secret):
    return bool(re.fullmatch(r"[0-9a-fA-F]{32,}", secret or ""))


_FB_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9.\-]{0,252}):(\d{1,5}):([A-Za-z0-9_\-=+/%]{16,})$")


def _safe_fallback(entry):
    """Проверяет запись host:port:secret для env-файла службы (без пробелов/переводов строк)."""
    m = _FB_RE.fullmatch(entry) if isinstance(entry, str) else None
    return bool(m and 1 <= int(m[2]) <= 65535)


def tgp_write_config(port, secret, fallbacks):
    port = int(port)
    if not 1 <= port <= 65535:
        raise ValueError("некорректный порт локального прокси")
    if not isinstance(secret, str) or not re.fullmatch(r"[0-9a-fA-F]{32,}", secret):
        raise ValueError("некорректный секрет локального прокси")
    safe = [f for f in (fallbacks or []) if _safe_fallback(f)]
    TGP_ENV.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"TG_SECRET={secret}"]
    if safe:
        lines.append("TG_MTPROTO_PROXY=" + ",".join(safe))
    fd = os.open(TGP_ENV, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(TGP_ENV, 0o600)
    # --default-domains тянет за собой Cloudflare-домены, которые в РФ часто недоступны:
    # каждый коннект зависает на минуты, так и не дойдя до рабочих MTProto-прокси.
    # Без него лестница идёт ws → mtproto → tcp; при наличии проверенных прокси
    # явно закрепляем mtproto,tcp, чтобы не тратить время на недоступный прямой путь.
    args = [f'"{TGP_BIN}"', "--host", "127.0.0.1", "--port", str(int(port)), "--link-ip", "127.0.0.1"]
    if safe:
        args += ["--pinned-upstream", "mtproto,tcp"]
    host_write(
        TGP_UNIT,
        "[Unit]\nDescription=Svoboda: локальный прокси Telegram (tg-ws-proxy)\nAfter=network-online.target\n\n"
        f"[Service]\nExecStart={' '.join(args)}\n"
        f"EnvironmentFile={TGP_ENV}\nRestart=on-failure\nRestartSec=5\n\n[Install]\nWantedBy=default.target\n",
        mode=0o644)


def tgp_port_open(port, timeout=0.4):
    try:
        socket.create_connection(("127.0.0.1", int(port)), timeout).close()
        return True
    except OSError:
        return False


def tgp_start(port, autostart, fallbacks):
    """Пишет конфиг и запускает службу пользователя (systemd --user). Возвращает (успех, сообщение)."""
    if not TGP_BIN.exists():
        return False, "tg-ws-proxy не установлен"
    secret = tgp_read_env().get("TG_SECRET") or secrets.token_hex(16)
    tgp_write_config(port, secret, fallbacks)
    # Старая служба прежнего имени могла остаться включённой на другом порту.
    hsh(["systemctl", "--user", "disable", "--now", TGP_OLD_UNIT_NAME], 30)
    rc, out = hsh(["systemctl", "--user", "daemon-reload"], 20)
    if rc != 0:
        return False, "systemd --user недоступен: " + out[:200]
    if autostart:
        rc, out = hsh(["systemctl", "--user", "enable", "--now", TGP_UNIT_NAME], 30)
        if rc == 0:
            hsh(["systemctl", "--user", "restart", TGP_UNIT_NAME], 30)    # подхватить новый конфиг, если уже работала
    else:
        hsh(["systemctl", "--user", "disable", TGP_UNIT_NAME], 20)
        rc, out = hsh(["systemctl", "--user", "restart", TGP_UNIT_NAME], 30)
    if rc != 0:
        return False, out[:300]
    for _ in range(25):
        if tgp_port_open(port):
            return True, "ok"
        time.sleep(0.3)
    return False, f"служба запущена, но порт не отвечает — смотрите: journalctl --user -u {TGP_UNIT_NAME}"


def tgp_stop():
    return hsh(["systemctl", "--user", "disable", "--now", TGP_UNIT_NAME], 30)


def tgp_status(port):
    d = {"installed": TGP_BIN.exists(), "active": False, "enabled": False, "listening": False}
    if d["installed"]:
        d["active"] = hsh(["systemctl", "--user", "is-active", TGP_UNIT_NAME], 10)[1].strip() == "active"
        d["enabled"] = hsh(["systemctl", "--user", "is-enabled", TGP_UNIT_NAME], 10)[1].strip() == "enabled"
        d["listening"] = tgp_port_open(port)
    return d


def tgp_link(port):
    sec = tgp_read_env().get("TG_SECRET", "")
    if not tgp_fallback_ok(sec):
        return ""
    return f"tg://proxy?server=127.0.0.1&port={int(port)}&secret=dd{sec}"


_VERDICT_FAIL = re.compile(r"\b(?:fail(?:ed)?|error|timeout|unreachable|refused|dead)\b", re.I)
_VERDICT_OK = re.compile(r"\bok\b", re.I)
_LATENCY_MS = re.compile(r"(\d+(?:\.\d+)?)\s*ms\b", re.I)


def tgp_verify(cands, timeout=90):
    """Проверка публичных MTProto-прокси самим ядром (tg-ws-proxy --check): {(host, port): ('ok', мс) | ('fail', None)}.
    Формат вывода разбираем осторожно: строка с точным host:port и словом OK/FAIL; нераспознанное считаем непроверенным."""
    if not TGP_BIN.exists() or not cands:
        return {}
    env = dict(os.environ, TG_MTPROTO_PROXY=",".join(f"{h}:{p}:{s}" for h, p, s in cands))
    for k in ("TG_SECRET", "TG_DEFAULT_DOMAINS", "TG_CF_DOMAIN", "TG_CF_WORKER_DOMAIN"):
        env.pop(k, None)
    try:
        out = subprocess.run([str(TGP_BIN), "--check"], env=env, capture_output=True, text=True, timeout=timeout)
        text = (out.stdout or "") + "\n" + (out.stderr or "")
    except subprocess.TimeoutExpired as e:
        text = "".join(x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "") for x in (e.stdout, e.stderr))
    except OSError:
        return {}
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    lines = text.splitlines()
    res = {}
    for h, p, _s in cands:
        token = re.escape(f"{h}:{p}")
        token_re = re.compile(rf"(?<![A-Za-z0-9.\-]){token}(?!\d)", re.I)
        for line in lines:
            m = token_re.search(line)
            if not m:
                continue
            # Убираем сам адрес из строки, чтобы «ok» в имени хоста не считался вердиктом.
            rest = line[:m.start()] + " " + line[m.end():]
            if _VERDICT_FAIL.search(rest):
                res[(h, p)] = ("fail", None)
                break
            if _VERDICT_OK.search(rest):
                lm = _LATENCY_MS.search(rest)
                res[(h, p)] = ("ok", float(lm[1]) if lm else None)
                break
    return res
