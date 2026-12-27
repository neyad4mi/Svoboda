#!/bin/sh
# Установка Svoboda для текущего пользователя (Arch Linux / CachyOS и другие дистрибутивы
# с Python 3 и PySide6/PyQt6): код кладётся в ~/.local/share/svoboda-app,
# лаунчер — в ~/.local/bin/svoboda, .desktop и иконка — в XDG-каталоги,
# после чего обновляется кэш меню приложений.
# Удаление: ./install.sh --uninstall
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_DIR="${BIN_DIR:-$HOME/.local/bin}"
APP_DIR="$DATA_HOME/svoboda-app"
APPS_DIR="$DATA_HOME/applications"
ICON_DIR="$DATA_HOME/icons/hicolor/scalable/apps"
META_DIR="$DATA_HOME/metainfo"
DESKTOP_ID="ru.d4mi.svoboda"

refresh_caches() {
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
    fi
    if [ -f "$DATA_HOME/icons/hicolor/index.theme" ] && command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -f -t "$DATA_HOME/icons/hicolor" >/dev/null 2>&1 || true
    fi
    for tool in kbuildsycoca6 kbuildsycoca5; do
        if command -v "$tool" >/dev/null 2>&1; then
            "$tool" --noincremental >/dev/null 2>&1 || true
            break
        fi
    done
}

case "${1:-}" in
    --uninstall|-u)
        rm -f "$BIN_DIR/svoboda" "$APPS_DIR/$DESKTOP_ID.desktop" \
              "$ICON_DIR/$DESKTOP_ID.svg" "$META_DIR/$DESKTOP_ID.metainfo.xml"
        rm -rf "$APP_DIR"
        refresh_caches
        echo "Svoboda удалена (настройки в ~/.config/svoboda и данные в ~/.local/share/svoboda сохранены)."
        exit 0
        ;;
esac

if ! command -v python3 >/dev/null 2>&1; then
    echo "Ошибка: не найден python3." >&2
    exit 1
fi
if ! python3 -c 'import PySide6' >/dev/null 2>&1 && ! python3 -c 'import PyQt6' >/dev/null 2>&1; then
    echo "Ошибка: не найден PySide6 (или PyQt6). Установите зависимости (Arch/CachyOS):" >&2
    echo "  sudo pacman -S --needed pyside6 polkit curl" >&2
    exit 1
fi

mkdir -p "$BIN_DIR" "$APPS_DIR" "$ICON_DIR" "$META_DIR"
rm -rf "$APP_DIR"
mkdir -p "$APP_DIR"
cp -a "$ROOT/src" "$APP_DIR/src"
cp -a "$ROOT/data" "$APP_DIR/data"
find "$APP_DIR/src" -type d -name '__pycache__' -prune -exec rm -rf {} +

sh_quote() {
    printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"
}
SRC_Q=$(sh_quote "$APP_DIR/src")

cat > "$BIN_DIR/svoboda" <<EOF
#!/bin/sh
if [ -n "\${PYTHONPATH:-}" ]; then
    PYTHONPATH=$SRC_Q:"\$PYTHONPATH"
else
    PYTHONPATH=$SRC_Q
fi
export PYTHONPATH
exec python3 -m svoboda "\$@"
EOF
chmod 755 "$BIN_DIR/svoboda"

python3 - "$ROOT/data/$DESKTOP_ID.desktop" "$APPS_DIR/$DESKTOP_ID.desktop" "$BIN_DIR/svoboda" <<'PY'
import sys

src, dst, exe = sys.argv[1:4]
with open(src, encoding="utf-8") as f:
    lines = f.readlines()
out = []
for line in lines:
    if line.startswith("Exec="):
        if any(c in exe for c in ' \t"\'\\'):
            esc = exe.replace("\\", "\\\\").replace('"', '\\"')
            line = f'Exec="{esc}"\n'
        else:
            line = f"Exec={exe}\n"
    out.append(line)
with open(dst, "w", encoding="utf-8") as f:
    f.writelines(out)
PY

install -Dm644 "$ROOT/data/$DESKTOP_ID.svg" "$ICON_DIR/$DESKTOP_ID.svg"
install -Dm644 "$ROOT/data/$DESKTOP_ID.metainfo.xml" "$META_DIR/$DESKTOP_ID.metainfo.xml"
refresh_caches

echo "Готово: Svoboda установлена."
echo "  В меню приложений: значок «Svoboda» (если не появился — перезайдите в сеанс)."
echo "  Запуск из терминала: $BIN_DIR/svoboda"
case ":${PATH:-}:" in
    *":$BIN_DIR:"*) ;;
    *) echo "  Примечание: добавьте $BIN_DIR в PATH, чтобы работала команда svoboda." ;;
esac
