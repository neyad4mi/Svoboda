"""Отчёт для багрепорта: окружение, состояние, настройки без секретов и хвост журнала."""

import copy
import json
import os
import platform
import re
import time

from .. import __version__
from ..shell import host_path_exists, hsh, in_flatpak

LOG_TAIL = 200
LOG_LINE_MAX = 500

_TG_LINK = re.compile(r"tg://[^\s]+")
_SECRET_PARAM = re.compile(r"(?i)(secret=)[^&\s]+")
_HEX_SECRET = re.compile(r"\b[0-9a-fA-F]{32,}\b")


def redact(text):
    """Скрывает секреты прокси и похожие на секреты hex-строки в тексте."""
    t = _TG_LINK.sub("tg://<скрыто>", str(text))
    t = _SECRET_PARAM.sub(r"\1<скрыто>", t)
    return _HEX_SECRET.sub("<hex>", t)


def sanitize_settings(st):
    """Копия настроек без длинных списков и секретов публичных прокси."""
    s = copy.deepcopy(st)
    if isinstance(s.get("found"), list):
        s["found"] = f"<{len(s['found'])} шт.>"
    if isinstance(s.get("custom"), list):
        s["custom"] = [{"name": c.get("name", ""), "kind": c.get("kind", "")}
                       for c in s["custom"] if isinstance(c, dict)]
    fbs = s.get("tgp_fallbacks")
    if isinstance(fbs, list):
        out = []
        for item in fbs:
            parts = str(item).split(":")
            out.append(":".join(parts[:-1] + ["<скрыто>"]) if len(parts) >= 3 else "<скрыто>")
        s["tgp_fallbacks"] = out
    if isinstance(s.get("pings"), dict):
        s["pings"] = {k: (f"<{len(v)}>" if isinstance(v, (dict, list)) else v)
                      for k, v in s["pings"].items()}
    return s


def _os_name():
    _rc, out = hsh(["sh", "-c", '. /etc/os-release 2>/dev/null; printf %s "$PRETTY_NAME"'], 5)
    return out.strip() or platform.platform()


def _host_tool_path(name):
    _rc, out = hsh(["sh", "-c", 'command -v "$1" || true', "sh", name], 5)
    return out.strip().splitlines()[0] if out.strip() else "нет"


def _tail(log_text):
    lines = [ln[:LOG_LINE_MAX] for ln in str(log_text or "").splitlines()]
    return redact("\n".join(lines[-LOG_TAIL:]))


def collect_report(st, log_text="", state=None, extra=None):
    """Текст отчёта (Markdown-подобный) для прикрепления к issue на GitHub."""
    fp = ("да (" + os.environ.get("FLATPAK_ID", "?") + ")") if in_flatpak() else "нет"
    zdir = str(st.get("zdir", "/opt/zapret2"))
    zinst = host_path_exists(zdir + "/install_easy.sh") or host_path_exists(zdir + "/blockcheck2.sh")
    lines = [
        f"# anti-rkn {__version__} — отчёт для багрепорта",
        f"Время: {time.strftime('%Y-%m-%d %H:%M:%S %z')}",
        "",
        "## Окружение",
        f"- ОС: {_os_name()}",
        f"- Ядро: {platform.system()} {platform.release()} ({platform.machine()})",
        f"- Python: {platform.python_version()}",
        f"- Flatpak: {fp}",
        f"- zapret2: {zdir} — {'установлен' if zinst else 'не установлен'}",
        f"- blockcheckw: {_host_tool_path('blockcheckw')}",
    ]
    for k, v in (extra or {}).items():
        lines.append(f"- {k}: {v}")
    if isinstance(state, dict):
        pids = state.get("pids")
        lines += [
            "",
            "## Состояние",
            f"- служба: {st.get('service', '?')}",
            f"- установлен: {state.get('installed')}, активна: {state.get('active')}, "
            f"автозапуск: {state.get('enabled')}, unit есть: {state.get('unit')}",
            f"- процессов nfqws2: {len(pids) if isinstance(pids, list) else pids}",
            f"- другие средства обхода: {state.get('foreign_units') or []}, "
            f"{state.get('foreign_procs') or []}",
        ]
    lines += [
        "",
        "## Настройки (без секретов)",
        "```json",
        json.dumps(sanitize_settings(st), ensure_ascii=False, indent=2, sort_keys=True),
        "```",
        "",
        f"## Журнал (последние {LOG_TAIL} строк)",
        "```",
        _tail(log_text),
        "```",
        "",
    ]
    return "\n".join(lines)
