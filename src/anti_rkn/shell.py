"""Запуск внешних команд и экранирование для shell."""

import re
import shlex
import subprocess


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def q(s):
    return shlex.quote(str(s))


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
