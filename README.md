# anti-rkn

GUI для обхода блокировок на базе [zapret2](https://github.com/bol-van/zapret2) (bol-van) для Arch Linux / CachyOS (KDE Plasma).
Создано, чтобы интернет стал хоть чуточку свободнее. Авторы: d4_mi и Claude (Anthropic). Лицензия: [MIT](LICENSE).

Программа не содержит собственных методов обхода: она управляет zapret2, blockcheckw и tg-ws-proxy, которые
скачиваются из официальных репозиториев GitHub, а привилегированные действия выполняет через `pkexec`.
Код написан ИИ и проверен лишь частично — используйте осознанно и соблюдайте законодательство вашей страны.

## Запуск

```sh
sudo pacman -S --needed pyside6 polkit curl
./bin/anti-rkn            # из клона репозитория
python -m anti_rkn        # то же самое, если src/ в PYTHONPATH
```

### Flatpak

Манифест `anti-rkn.yaml` рассчитан на `org.kde.Platform` / `org.kde.Sdk` 6.11 и ставит PySide6 из
закреплённых колёс с проверкой SHA-256. Метаданные приложения лежат в `data/`.

```sh
flatpak install flathub org.kde.Platform/x86_64/6.11 org.kde.Sdk/x86_64/6.11 org.flatpak.Builder
flatpak run org.flatpak.Builder --force-clean --repo=repo build-dir anti-rkn.yaml
flatpak build-bundle repo anti-rkn.flatpak ru.d4mi.anti-rkn master
flatpak install --user --bundle anti-rkn.flatpak
```

В песочнице приложение не имеет прямого доступа к `/etc`, `/proc` и системным утилитам (systemctl, nft, ip,
modprobe, pkexec). Они вызываются на хосте через `flatpak-spawn --host` (нужно разрешение
`--talk-name=org.freedesktop.Flatpak`), поэтому для работы обхода всё равно нужен установленный на хосте
zapret2 и подтверждение pkexec. Временные файлы кладутся в `~/.var/app/ru.d4mi.anti-rkn/data/anti-rkn/tmp`,
чтобы root-скрипты на хосте могли их читать. Сборка Flatpak и тесты запускаются в CI (`.github/workflows/flatpak.yml`).

## Устройство кода

Правило одно: **логика не знает про Qt, окно не содержит логики поиска и установки**.

```
src/anti_rkn/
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
appstreamcli validate --no-net data/ru.d4mi.anti-rkn.metainfo.xml
desktop-file-validate data/ru.d4mi.anti-rkn.desktop
```
