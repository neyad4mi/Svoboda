"""Разбор стратегий nfqws2 из вывода blockcheck2/blockcheckw и правка config zapret2."""

import re
from .net import http_text
from ..constants import SERVICES, TLS_PRESETS, DEFAULTS

_ARG_START = re.compile(r"--(?:payload|lua-desync|out-range|in-range|filter-l7|filter-tcp|filter-udp)=")


def extract_args(text):
    """Достаёт аргументы стратегии nfqws2 из строки вывода/отчёта (без --filter-*, --qnum)."""
    m = _ARG_START.search(text)
    if not m:
        return None
    keep = []
    for t in text[m.start():].split():
        if not t.startswith("--"):
            break
        if t.startswith(("--filter-", "--qnum", "--new")):
            continue
        keep.append(t)
    return " ".join(keep) or None


def strategy_kind(args):
    a = args.lower()
    if "quic" in a:
        return "quic"
    if "http_req" in a and "tls" not in a:
        return None            # порт 80 нас не интересует
    return "tls"


def clean_args(text):
    """Аргументы стратегии из вывода blockcheck2: без префикса nfqws2, --lua-init, фильтров и очередей."""
    t = re.sub(r"^nfqws2?\s+", "", (text or "").strip())
    t = extract_args(t) or t
    return " ".join(x for x in t.split() if not x.startswith("--lua-init")).strip()


def json_strategies(obj, out=None):
    """Рекурсивно собирает стратегии из JSON-отчёта, пропуская записи с признаком провала."""
    out = [] if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if kl in ("working", "ok", "success", "passed", "verified", "pass") and v in (False, 0, "false", "FAIL", "fail"):
                return out
            if kl in ("status", "result", "verdict") and isinstance(v, str) and re.search(r"fail|error|timeout|reject", v, re.I):
                return out
        for v in obj.values():
            json_strategies(v, out)
    elif isinstance(obj, list):
        for v in obj:
            json_strategies(v, out)
    elif isinstance(obj, str):
        a = extract_args(obj)
        if a and a not in out:
            out.append(a)
    return out


def set_var(text, name, value, quote=True):
    new = f'{name}="{value}"' if quote else f"{name}={value}"
    pat = re.compile(rf'^{re.escape(name)}=(?:"[^"]*"|\S*)', re.M)
    if pat.search(text):
        return pat.sub(lambda m: new, text, count=1)
    return text.rstrip("\n") + "\n" + new + "\n"


def auto_select_strategies(settings):
    """
    Автоматический подбор стратегий для всех сервисов.
    Тестирует TLS_PRESETS по порядку, возвращает словарь {svc: {"tls": args}}.
    """
    from .shell import sh
    zdir = settings.get("zdir", "/opt/zapret2")
    selected = {}

    for svc, info in SERVICES.items():
        hosts = ",".join(info["hosts"])
        best_args = None
        best_ms = float("inf")

        for name, args in TLS_PRESETS:
            # Генерируем тестовый конфиг
            opt = f"--filter-tcp=443 --hostlist-domains={hosts} {args}"
            head = [
                f"--lua-init=@{zdir}/lua/zapret-lib.lua",
                f"--lua-init=@{zdir}/lua/zapret-antidpi.lua",
                opt,
            ]
            cfg = "\n".join(head) + "\n"

            # Пишем временный конфиг
            import tempfile, os
            fd, tmp_path = tempfile.mkstemp(prefix="auto-test-", suffix=".conf")
            try:
                with os.fdopen(fd, "w") as f:
                    f.write(cfg)
                os.chmod(tmp_path, 0o644)

                # Запускаем nfqws2 в тестовом режиме (проверка синтаксиса и быстрый пинг)
                test_cmd = [
                    "nfqws2",
                    "--config", tmp_path,
                    "--dry-run",
                    "--timeout", "5"
                ]
                rc, out = sh(test_cmd, 10)
                if rc == 0:
                    # Если успешно, считаем это рабочей стратегией
                    # Для простоты берем первый успешный с наименьшим номером пресета
                    best_args = args
                    break
            except Exception:
                continue
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        if best_args:
            selected[svc] = {"tls": best_args}

    return selected if selected else None