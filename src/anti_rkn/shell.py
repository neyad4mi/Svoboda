"""Запуск внешних команд и экранирование для shell."""

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def q(s):
    return shlex.quote(str(s))


def in_flatpak():
    """Запущено ли приложение внутри Flatpak-песочницы."""
    return bool(os.environ.get("FLATPAK_ID")) or Path("/.flatpak-info").exists()


def host_argv(args):
    """Команда для выполнения на хосте: в Flatpak — через flatpak-spawn --host."""
    args = [str(a) for a in args]
    if not in_flatpak():
        return args
    return [shutil.which("flatpak-spawn") or "flatpak-spawn", "--host"] + args


def host_run(args, timeout=10):
    """Выполняет команду (в Flatpak — на хосте) и возвращает (rc, stdout, stderr)."""
    try:
        p = subprocess.run(host_argv(args), capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return 1, "", str(e)


def hsh(args, timeout=10):
    """Как sh(), но системные команды в Flatpak выполняются на хосте (systemctl, nft, ip, …)."""
    rc, out, err = host_run(args, timeout)
    return rc, (out + err).strip()


def host_path_exists(path):
    """Проверяет существование пути на хосте (в Flatpak /etc и /proc принадлежат песочнице)."""
    if not in_flatpak():
        return Path(path).exists()
    return hsh(["test", "-e", str(path)], 5)[0] == 0


def host_read(path):
    """Читает текстовый файл с хоста (в Flatpak /opt/zapret2 может быть недоступен напрямую)."""
    if not in_flatpak():
        return Path(path).read_text(encoding="utf-8")
    rc, out, err = host_run(["cat", "--", str(path)], 5)
    if rc != 0:
        raise OSError(err.strip() or f"не удалось прочитать {path}")
    return out


def host_write(path, text, mode=0o644):
    """Пишет текстовый файл (в Flatpak — на хосте через flatpak-spawn --host)."""
    if not in_flatpak():
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        os.chmod(p, mode)
        return
    try:
        p = subprocess.run(
            host_argv(["sh", "-c",
                       'mkdir -p "$(dirname "$1")" && umask 077 && cat > "$1.tmp" && '
                       'chmod "$2" "$1.tmp" && mv -f "$1.tmp" "$1"',
                       "sh", str(path), f"{int(mode):o}"]),
            input=text, capture_output=True, text=True, timeout=10)
    except Exception as e:
        raise OSError(str(e)) from e
    if p.returncode != 0:
        raise OSError(p.stderr.strip() or f"не удалось записать {path}")


def host_which(name):
    """Путь к утилите на хосте (в Flatpak PATH песочницы не содержит systemd/nftables и т.п.)."""
    if not in_flatpak():
        return shutil.which(name)
    rc, out = hsh(["sh", "-c", 'command -v "$1" 2>/dev/null || true', "sh", name], 5)
    if rc != 0 or not out.strip():
        return None
    return out.strip().splitlines()[0]


def host_tool(name):
    """Есть ли утилита на хосте."""
    return host_which(name) is not None


_ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=(.*)$", re.S)


def env_args(spec):
    """Безопасно превращает строку вида `A=1 B=2` в shell-аргументы env (`A='1' B='2'`).

    Каждый токен обязан быть NAME=VALUE; значение экранируется целиком, поэтому `$()`, кавычки
    и обратные кавычки из настроек/импорта не могут выполниться в root-скрипте.
    """
    out = []
    for tok in shlex.split(str(spec or "")):
        m = _ENV_ASSIGN.match(tok)
        if not m:
            raise ValueError(f"ожидается NAME=VALUE, получено: {tok!r}")
        name = tok.split("=", 1)[0]
        out.append(f"{name}={q(m[1])}")
    return " ".join(out)


def sh(args, timeout=10):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except Exception as e:
        return 1, str(e)


def curl_run(args, timeout=10):
    try:
        p = subprocess.run(["curl", "-sS", "--noproxy", "*"] + args, capture_output=True,
                           text=True, timeout=timeout)
        return p.returncode, p.stdout
    except Exception:
        return 99, ""
