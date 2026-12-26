"""Текст лицензии и страница «О программе» (без зависимости от Qt)."""

from svoboda import __version__


LICENSE_TEXT = """MIT License

Copyright (c) 2026 d4_mi

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def about_html():
    return (
        f"<h2>Svoboda</h2><p>Версия {__version__} · GUI для обхода блокировок на Arch Linux / CachyOS (KDE Plasma)</p>"
        "<p><i>Создано, чтобы интернет стал хоть чуточку свободнее.</i></p>"
        "<h3>Создатели</h3><ul>"
        "<li><b>d4_mi</b> (<a href='https://github.com/neyad4mi'>github.com/neyad4mi</a>) — идея, постановка "
        "задач, тестирование и направление проекта.</li>"
        "<li><b>Группа нейросетей</b> — Claude (Anthropic), GigaChat 3 Ultra (Сбер) и DeepSeek: написали код, "
        "тесты и документацию, помогли с рефакторингом и сборкой Flatpak.</li></ul>"
        "<h3>Важное предупреждение</h3>"
        "<p style='color:#e74c3c'><b>Это вайбкодинговый проект!</b> Код в основном сгенерирован нейросетями и "
        "проверен лишь частично. Возможны ошибки, неожиданное поведение и проблемы с безопасностью. "
        "Используйте осознанно, проверяйте код и соблюдайте законодательство вашей страны.</p>"
        "<h3>На чьих плечах</h3><ul>"
        "<li><b>zapret / zapret2, blockcheck2, nfqws2</b> — автор <b>bol-van</b>: сама идея и реализация обхода DPI "
        "и методика подбора стратегий. "
        "<a href='https://github.com/bol-van/zapret2'>github.com/bol-van/zapret2</a></li>"
        "<li><b>tg-ws-proxy-rs</b> — локальный прокси для Telegram (Rust-порт, <b>valnesfjord</b>, лицензия MIT; "
        "оригинал — <b>Flowseal</b>). <a href='https://github.com/valnesfjord/tg-ws-proxy-rs'>"
        "github.com/valnesfjord/tg-ws-proxy-rs</a> · <a href='https://github.com/Flowseal/tg-ws-proxy'>"
        "github.com/Flowseal/tg-ws-proxy</a></li>"
        "<li><b>blockcheckw</b> — быстрый параллельный поиск и проверка стратегий (обёртка над blockcheck2) — "
        "автор <b>rcd27</b>. <a href='https://github.com/rcd27/blockcheckw'>github.com/rcd27/blockcheckw</a></li></ul>"
        "<h3>Лицензия</h3><p><b>MIT</b> — свободная лицензия. Можно использовать, изменять, распространять "
        "и встраивать в свои проекты при условии сохранения уведомления об авторстве и текста лицензии. "
        "Программа предоставляется «как есть», без каких-либо гарантий.</p>"
        "<p>Собственных методов обхода в программе нет: она управляет перечисленными сторонними инструментами, "
        "у которых свои лицензии. Они скачиваются из официальных репозиториев GitHub и запускаются от root "
        "через pkexec. Код написан ИИ и проверен лишь частично — используйте осознанно и соблюдайте "
        "законодательство вашей страны. Приложение не связано с авторами zapret2 и blockcheckw.</p>")
