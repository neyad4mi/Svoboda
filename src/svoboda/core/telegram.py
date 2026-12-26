"""Telegram: подбор публичных прокси (MTProto / SOCKS5) и проверка их с вашей линии."""

import html
import ipaddress
import json
import random
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from .tgproxy import tgp_fallback_ok, tgp_verify
from ..net import http_text
from ..paths import TGP_BIN


TG_SOURCES = {
    "mtproto": [
        ("SoliSpirit", "https://raw.githubusercontent.com/SoliSpirit/mtproto/master/all_proxies.txt"),
        ("kort0881 (RU)", "https://raw.githubusercontent.com/kort0881/telegram-proxy-collector/main/proxy_all_mtproto.txt"),
        ("ALIILAPRO", "https://raw.githubusercontent.com/ALIILAPRO/MTProtoProxy/main/mtproto.txt"),
        ("hookzof", "https://raw.githubusercontent.com/hookzof/socks5_list/master/tg/mtproto.json"),
    ],
    "socks5": [
        ("hookzof", "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt"),
        ("hookzof (tg)", "https://raw.githubusercontent.com/hookzof/socks5_list/master/tg/socks.json"),
        ("monosans", "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt"),
        ("TheSpeedX", "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/socks5.txt"),
    ],
}


TG_DC = ("149.154.167.51", 443)          # дата-центр Telegram: через SOCKS5-прокси пробуем дойти именно до него


TG_LIMIT = {"mtproto": 1200, "socks5": 500}


TG_TYPE_NAME = {"mtproto": "MTProto", "socks5": "SOCKS5"}


def tg_parse(text, typ):
    """Достаёт (host, port, secret) из списка: ссылки tg://proxy, t.me/proxy, JSON, строки ip:port."""
    out = []
    if typ == "mtproto":
        for m in re.finditer(r"(?:tg://proxy|https?://t\.me/proxy)\?[^\s\"'<>]+", text):
            query = html.unescape(m.group(0)).split("?", 1)[1]
            kv = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
            out.append((kv.get("server", ""), kv.get("port", ""), kv.get("secret", "")))
    try:
        data = json.loads(text)
    except ValueError:
        data = None

    def walk(o):
        if isinstance(o, dict):
            h = o.get("host") or o.get("server") or o.get("ip") or o.get("address")
            p, sec = o.get("port"), o.get("secret") or ""
            if h and p and (bool(sec) == (typ == "mtproto")):
                out.append((str(h), str(p), str(sec)))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    if data is not None:
        walk(data)
    if typ == "socks5":
        for m in re.finditer(r"(?m)^\s*(?:socks5h?://)?((?:\d{1,3}\.){3}\d{1,3}):(\d{2,5})\s*$", text):
            out.append((m[1], m[2], ""))
    res, seen = [], set()
    for h, p, sec in out:
        try:
            p = int(p)
        except ValueError:
            continue
        h = h.strip().lower()
        if not (1 <= p <= 65535) or not re.fullmatch(r"[a-z0-9.\-]{1,253}", h):
            continue
        if typ == "mtproto" and not re.fullmatch(r"[A-Za-z0-9_\-=+/%]{16,}", sec):
            continue
        if (h, p) not in seen:
            seen.add((h, p))
            res.append((h, p, sec))
    return res


def _tg_connect(host, port, timeout):
    """TCP-соединение; адреса не из публичного интернета (локальная сеть и т. п.) отвергаются."""
    try:
        ip = str(ipaddress.ip_address(host))
    except ValueError:
        ip = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
    if not ipaddress.ip_address(ip).is_global:
        raise OSError("не публичный адрес")
    t = time.monotonic()
    s = socket.create_connection((ip, port), timeout)
    return s, (time.monotonic() - t) * 1000


def tg_ping_mtproto(host, port, timeout=4.0):
    """MTProto-прокси: время TCP-соединения (лучшее из двух). Это доступность адреса с вашей линии, а не
    гарантия работы — настоящий ответ даст сам Telegram после подключения."""
    best = None
    for _ in range(2):
        try:
            s, ms = _tg_connect(host, port, timeout)
            s.close()
            best = ms if best is None else min(best, ms)
        except (OSError, UnicodeError):
            if best is None:
                return None
    return best


def _recv_exact(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise OSError("обрыв")
        buf += chunk
    return buf


def tg_check_socks5(host, port, timeout=5.0):
    """SOCKS5 без пароля: рукопожатие + CONNECT к дата-центру Telegram. Возвращает время, мс."""
    t0 = time.monotonic()
    try:
        s, _ = _tg_connect(host, port, timeout)
    except (OSError, UnicodeError):
        return None
    try:
        s.settimeout(timeout)
        s.sendall(b"\x05\x01\x00")
        if _recv_exact(s, 2) != b"\x05\x00":
            return None
        s.sendall(b"\x05\x01\x00\x01" + bytes(int(x) for x in TG_DC[0].split(".")) + TG_DC[1].to_bytes(2, "big"))
        r = _recv_exact(s, 4)
        if r[0] != 5 or r[1] != 0:
            return None
        return (time.monotonic() - t0) * 1000
    except (OSError, IndexError):
        return None
    finally:
        s.close()


def tg_link(r):
    if r["type"] == "mtproto":
        return f"tg://proxy?server={r['host']}&port={r['port']}&secret={r['secret']}"
    return f"tg://socks?server={r['host']}&port={r['port']}"


def tg_scan(types, prog, stop):
    """Качает публичные списки и проверяет прокси с вашей линии. prog — словарь для показа хода (читает GUI)."""
    prog.update(phase="Загружаю списки прокси…", done=0, total=0, found=0, results=[], notes=[])
    cands = []
    for typ in types:
        got = {}
        for name, url in TG_SOURCES[typ]:
            if stop.is_set():
                return prog["results"]
            try:
                text = http_text(url)
            except Exception as e:  # noqa
                prog["notes"].append(f"{name}: список не загрузился ({e.__class__.__name__})")
                continue
            for h, p, sec in tg_parse(text, typ):
                got.setdefault((h, p), (typ, h, p, sec, name))
        items = list(got.values())
        random.shuffle(items)
        cands += items[:TG_LIMIT[typ]]
        prog["notes"].append(f"{TG_TYPE_NAME[typ]}: в списках {len(got)}, проверяю {min(len(got), TG_LIMIT[typ])}")
    prog.update(phase="Проверяю доступность с вашей линии…", total=len(cands))

    def work(c):
        if stop.is_set():
            return None
        typ, h, p, sec, name = c
        ms = tg_ping_mtproto(h, p) if typ == "mtproto" else tg_check_socks5(h, p)
        return None if ms is None else {"type": typ, "host": h, "port": p, "secret": sec, "ms": ms, "src": name}
    with ThreadPoolExecutor(max_workers=120) as ex:
        for f in as_completed([ex.submit(work, c) for c in cands]):
            prog["done"] += 1
            r = f.result()
            if r:
                prog["results"].append(r)
                prog["found"] = len(prog["results"])
    mt = sorted([r for r in prog["results"] if r["type"] == "mtproto" and tgp_fallback_ok(r["secret"])],
                key=lambda r: r["ms"])[:15]
    if mt and TGP_BIN.exists() and not stop.is_set():
        prog.update(phase="Проверяю лучшие прокси ядром tg-ws-proxy…", done=0, total=0)
        chk = tgp_verify([(r["host"], r["port"], r["secret"]) for r in mt])
        for r in mt:
            v = chk.get((r["host"], r["port"]))
            if v:
                r["check"] = v[0]
                if v[0] == "ok" and v[1]:
                    r["ms"] = v[1]
    return prog["results"]
