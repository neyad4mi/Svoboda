# Svoboda

GUI для обхода блокировок на базе [zapret2](https://github.com/bol-van/zapret2) (bol-van) для Arch Linux / CachyOS (KDE Plasma).
Создано, чтобы интернет стал хоть чуточку свободнее.

> [!WARNING]
> **Это вайбкодинговый проект!** Код в основном написан нейросетями и проверен лишь частично. Возможны
> ошибки, неожиданное поведение и проблемы с безопасностью. Используйте осознанно, проверяйте код
> и соблюдайте законодательство вашей страны.

Авторы: **d4_mi** ([neyad4mi](https://github.com/neyad4mi)) и **группа нейросетей** — Claude (Anthropic),
GigaChat 3 Ultra (Сбер) и DeepSeek. Лицензия: [MIT](LICENSE).

Программа не содержит собственных методов обхода: она управляет zapret2, blockcheckw и tg-ws-proxy, которые
скачиваются из официальных репозиториев GitHub, а привилегированные действия выполняет через `pkexec`.

## Установка

### Arch Linux / CachyOS — быстро, с иконкой в меню

Скачивается только PySide6 из репозитория (~10 МБ), Flatpak и его 400-мегабайтный runtime не нужны.
Скопируйте команды в терминал:

```sh
sudo pacman -S --needed git pyside6 polkit curl
git clone https://github.com/neyad4mi/Svoboda.git
cd Svoboda
./install.sh
```

`install.sh` кладёт приложение в `~/.local/share/svoboda-app`, лаунчер — в `~/.local/bin/svoboda`,
а ярлык с иконкой — в меню приложений (**Svoboda**), и обновляет кэш KDE. Если ярлык не появился сразу —
перезайдите в сеанс. Удалить приложение: `./install.sh --uninstall` (настройки и данные пользователя сохраняются).

### Flatpak (для других дистрибутивов)

> [!NOTE]
> Бандл весит ~54 МБ, а для запуска нужен runtime `org.kde.Platform` (`org.kde.Platform/x86_64/6.11`):
> ~413 МБ загрузки и ~1,1 ГБ на диске. На медленном соединении первая установка может занять долго.
> На Arch Linux / CachyOS быстрее способ выше.

Скопируйте команды целиком в терминал:

```sh
flatpak remote-add --if-not-exists --user flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak install --user -y flathub org.kde.Platform/x86_64/6.11
curl -fL -o /tmp/svoboda.flatpak https://github.com/neyad4mi/Svoboda/releases/latest/download/svoboda.flatpak
flatpak install --user -y --bundle /tmp/svoboda.flatpak
flatpak run ru.d4mi.svoboda
```

Для запуска из меню приложений найдите **Svoboda**. Если пункт меню или значок не появился:
перезайдите в сеанс (после первой установки Flatpak KDE должен увидеть `~/.local/share/flatpak/exports/share`)
и при необходимости выполните `kbuildsycoca6 --noincremental`.

Приложению нужен установленный на хосте `zapret2` (его можно поставить из вкладки «Установка» в самой
программе) и подтверждение `pkexec`.

### Сборка Flatpak вручную

Манифест `svoboda.yaml` рассчитан на `org.kde.Platform` / `org.kde.Sdk` 6.11 и ставит PySide6 из
закреплённых колёс с проверкой SHA-256. Метаданные приложения лежат в `data/`.

```sh
flatpak install flathub org.kde.Platform/x86_64/6.11 org.kde.Sdk/x86_64/6.11 org.flatpak.Builder
flatpak run org.flatpak.Builder --force-clean --repo=repo build-dir svoboda.yaml
flatpak build-bundle repo svoboda.flatpak ru.d4mi.svoboda master
flatpak install --user --bundle svoboda.flatpak
```

В песочнице приложение не имеет прямого доступа к `/etc`, `/proc` и системным утилитам (systemctl, nft, ip,
modprobe, pkexec). Они вызываются на хосте через `flatpak-spawn --host` (нужно разрешение
`--talk-name=org.freedesktop.Flatpak`), поэтому для работы обхода всё равно нужен установленный на хосте
zapret2 и подтверждение pkexec. Временные файлы кладутся в `~/.var/app/ru.d4mi.svoboda/data/svoboda/tmp`,
чтобы root-скрипты на хосте могли их читать. Сборка Flatpak и тесты запускаются в CI (`.github/workflows/flatpak.yml`).

## Благодарности и использованные проекты

Свобода не существовала бы без этих людей и их проектов. Огромная благодарность их авторам и сообществам —
мы очень уважаем их труд.

- **[zapret / zapret2](https://github.com/bol-van/zapret2)** (**bol-van**) — ядро обхода DPI: `nfqws2`,
  `blockcheck2` и методика подбора стратегий. Спасибо за фундамент, на котором всё держится.
- **[blockcheckw](https://github.com/rcd27/blockcheckw)** (**rcd27**) — быстрый параллельный поиск и проверка
  стратегий поверх `blockcheck2`. Спасибо за скорость и удобный поток результатов.
- **[tg-ws-proxy-rs](https://github.com/valnesfjord/tg-ws-proxy-rs)** (**valnesfjord**) — локальный прокси для
  Telegram (Rust-порт, MIT). Спасибо за лёгкий и надёжный прокси.
- **[tg-ws-proxy](https://github.com/Flowseal/tg-ws-proxy)** (**Flowseal**) — оригинальный проект и идея
  локального прокси Telegram. Спасибо за основу.
- **[Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/)** (**Qt Group**) и
  **[PyQt6](https://riverbankcomputing.com/software/pyqt/)** (**Riverbank Computing**) — графический интерфейс.
  Спасибо за отличный инструментарий.
- **[Python](https://www.python.org/)** (**Python Software Foundation**) — язык, на котором написано приложение.
  Спасибо за экосистему.
- **[Flatpak](https://flatpak.org/)** и **[KDE](https://www.kde.org/)** — упаковка и окружение
  `org.kde.Platform`. Спасибо за удобную доставку приложений в Linux.

Поддержка и внимание к этим проектам — лучшая благодарность их авторам: ставьте звёзды, сообщайте об ошибках
и помогайте развитию.

## Устройство кода

Правило одно: **логика не знает про Qt, окно не содержит логики поиска и установки**.

```
src/svoboda/
├── constants.py       сервисы, пресеты стратегий, настройки по умолчанию
├── paths.py           пути (XDG): настройки, данные, кэш, unit пользователя; prepare_runtime() для Flatpak
├── settings.py        загрузка/сохранение настроек, миграция версий
├── shell.py           q(), sh(), curl_run(), хелперы хоста (hsh, host_run, host_read/write, host_tool)
├── net.py             http_bytes / http_text / http_download (с SHA-256 и лимитом размера)
├── about.py           текст лицензии и страница «О программе»
├── app.py             main()
├── core/              без Qt — тестируется без GUI
│   ├── rootrun.py       запуск root-скриптов через pkexec с проверкой хеша
│   ├── scripts.py       shell-фрагменты, из которых собираются root-скрипты
│   ├── diagnose.py      диагностика сети (DNS, VPN, файрвол, конфликтующие средства)
│   ├── releases.py      скачивание zapret2 / blockcheckw, проверка контрольных сумм
│   ├── strategies.py    разбор стратегий nfqws2, правка config
│   ├── state.py         состояние службы, проверка доступности сервисов
│   ├── telegram.py      подбор публичных прокси
│   ├── tgproxy.py       локальный tg-ws-proxy (systemd --user)
│   └── report.py        отчёт для багрепорта: окружение, состояние, настройки без секретов
└── ui/                Qt
    ├── qt.py            единственное место, где выбирается PySide6/PyQt6
    ├── window.py        Main — собирается из миксинов ниже
    ├── tabs/            вкладки: status, telegram, install, strategies, settings, about
    ├── search/          presets (быстрый перебор), blockcheck2, blockcheckw
    ├── tasks.py         root-задачи, уборка временных файлов и состояние «занято»
    ├── diagnostics.py   диалоги диагностики
    ├── services.py, log.py, tray.py, appearance.py
    └── theme.py, widgets.py, dialogs.py, task.py, bus.py
data/                  desktop-файл, метаданные AppStream и SVG-иконка для Flatpak
```

`Main` — это набор миксинов: каждый файл в `ui/` отвечает за одну вкладку или одну функцию окна, методы
остались прежними, поэтому поведение не менялось. Следующий шаг рефакторинга — превращать миксины в
самостоятельные виджеты со своим состоянием (сейчас общее состояние живёт в `Main`).

На вкладке «О программе» есть кнопка «Собрать отчёт для багрепорта…»: сохраняет окружение, состояние,
настройки и хвост журнала, вырезая секреты Telegram-прокси и похожие hex-строки.

## Тесты

```sh
python3 -m unittest discover -s tests -t . -v
```

Покрыто: разбор стратегий, blockcheckw (JSON, ndjson и старые форматы, golden-фикстуры v0.12.1), Telegram-списки,
миграция настроек, проверка хеша в root-обёртке (включая подмену скрипта), контрольные суммы релизов,
синтаксис всех shell-фрагментов, mock-интеграция циклов `BCW_LOOP`/`BC_LOOP` (стоп/скип, уборка процессов),
уборка временных файлов и лимиты памяти GUI, хелперы хоста для Flatpak, отчёт для багрепорта,
отсутствие Qt в `core/`. Визуальная часть GUI автоматически не тестируется.

Проверка метаданных Flatpak:

```sh
appstreamcli validate --no-net data/ru.d4mi.svoboda.metainfo.xml
desktop-file-validate data/ru.d4mi.svoboda.desktop
```
