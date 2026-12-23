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

## Устройство кода

Правило одно: **логика не знает про Qt, окно не содержит логики поиска и установки**.

```
src/anti_rkn/
├── constants.py       сервисы, пресеты стратегий, настройки по умолчанию
├── paths.py           пути (XDG): настройки, данные, unit пользователя
├── settings.py        загрузка/сохранение настроек, миграция версий
├── shell.py           q(), sh(), curl_run() — внешние команды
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
│   └── tgproxy.py       локальный tg-ws-proxy (systemd --user)
└── ui/                Qt
    ├── qt.py            единственное место, где выбирается PySide6/PyQt6
    ├── window.py        Main — собирается из миксинов ниже
    ├── tabs/            вкладки: status, telegram, install, strategies, settings, about
    ├── search/          presets (быстрый перебор), blockcheck2, blockcheckw
    ├── tasks.py         root-задачи и состояние «занято»
    ├── diagnostics.py   диалоги диагностики
    ├── services.py, log.py, tray.py, appearance.py
    └── theme.py, widgets.py, dialogs.py, task.py, bus.py
```

`Main` — это набор миксинов: каждый файл в `ui/` отвечает за одну вкладку или одну функцию окна, методы
остались прежними, поэтому поведение не менялось. Следующий шаг рефакторинга — превращать миксины в
самостоятельные виджеты со своим состоянием (сейчас общее состояние живёт в `Main`).

## Тесты

```sh
python3 -m unittest discover -s tests -t . -v
```

Покрыто: разбор стратегий и Telegram-списков, миграция настроек, проверка хеша в root-обёртке (включая подмену
скрипта), проверка контрольных сумм, синтаксис всех shell-фрагментов, отсутствие Qt в `core/`.
GUI автоматически не тестируется.
