"""Запуск shell-скриптов от root через pkexec без гонки «проверили — подменили».

Раньше скрипт лежал в /tmp, и любой процесс того же пользователя мог переписать его, пока открыт диалог
пароля polkit: код выполнялся бы от root. Теперь root-обёртка сама копирует файл в /run (каталог root),
сверяет SHA-256 копии с хешем, который GUI посчитал заранее и передал в аргументах pkexec, и запускает
уже проверенную копию.
"""
import hashlib
import os
import re
import tempfile

from ..shell import in_flatpak

RUN_DIR = "/run"

_RUNNER = r'''
S=$(mktemp --suffix=.sh "@RUN@/anti-rkn-XXXXXX") || exit 1
cat -- "$1" > "$S" || { rm -f "$S"; exit 1; }
if ! echo "$2  $S" | sha256sum -c - >/dev/null 2>&1; then
  rm -f "$S"
  echo "Скрипт изменён после подготовки — выполнение отменено." >&2
  exit 126
fi
sh "$S"; rc=$?
rm -f "$S"
exit $rc
'''


def runner(run_dir=RUN_DIR):
    """Текст root-обёртки (аргументы: $1 — путь к скрипту, $2 — его SHA-256)."""
    return _RUNNER.replace("@RUN@", run_dir)


def write_script(script):
    """Записывает скрипт в личный временный файл (0600). Возвращает (путь, sha256 hex)."""
    data = script.encode("utf-8")
    fd, path = tempfile.mkstemp(prefix="anti-rkn-", suffix=".sh")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return path, hashlib.sha256(data).hexdigest()


def pkexec_argv(path, digest, run_dir=RUN_DIR):
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("некорректный SHA-256")
    argv = ["pkexec", "sh", "-c", runner(run_dir), "sh", path, digest]
    if in_flatpak():
        # pkexec нет в песочнице, а скрипт лежит в общем с хостом каталоге (см. paths.prepare_runtime)
        return ["flatpak-spawn", "--host"] + argv
    return argv


# Шаблон для pkill -f: процесс «sh /run/anti-rkn-XXXXXX.sh» (скрипт, запущенный обёрткой)
CANCEL_PATTERN = r"[a]nti-rkn-[A-Za-z0-9_]+\.sh$"
