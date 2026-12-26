"""Константы: сервисы, пресеты стратегий, настройки по умолчанию."""


UA = "Mozilla/5.0 (X11; Linux x86_64) anti-rkn"


SERVICES = {
    "discord": {
        "title": "Discord",
        "probe": ["https://discord.com"],
        "bc_domains": ["discord.com"],
        "hosts": ["discord.com", "discord.gg", "discordapp.com", "discordapp.net",
                  "discord.media", "discordcdn.com"],
        "quic": False,
    },
    "youtube": {
        "title": "YouTube (+googlevideo)",
        "probe": ["https://www.youtube.com", "https://redirector.googlevideo.com/"],
        "bc_domains": ["www.youtube.com", "redirector.googlevideo.com"],
        "hosts": ["youtube.com", "googlevideo.com", "ytimg.com", "ggpht.com",
                  "youtu.be", "youtubei.googleapis.com"],
        "quic": True,
    },
    "rutracker": {
        "title": "RuTracker",
        "probe": ["https://rutracker.org/forum/index.php"],
        "bc_domains": ["rutracker.org"],
        "hosts": ["rutracker.org"],
        "quic": False,
    },
}


TAB_STATUS, TAB_TG, TAB_INSTALL, TAB_STRAT, TAB_LOG = 0, 1, 2, 3, 4


DOM_SVC = {d: k for k, v in SERVICES.items() for d in v["bc_domains"]}

# Результаты «пинга» стратегий устаревают: через неделю маршрут/DPI могли измениться.
PING_TTL_SEC = 7 * 24 * 3600

# Ограничения, чтобы поток blockcheckw за долгий поиск не раздувал память и settings.json.
FOUND_MAX = 500            # хранимых найденных стратегий всего
BCW_WORK_MAX = 500         # стратегий на один домен в рабочем словаре потока


# Стартовые пресеты. Это ОТПРАВНЫЕ ТОЧКИ: оптимальные стратегии зависят от провайдера,
# надёжнее всего их находит blockcheck2 (кнопка «Поиск через blockcheck2»).
TLS_PRESETS = [
    ("multisplit 1,midsld", "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld"),
    ("multisplit 1,sld", "--payload=tls_client_hello --lua-desync=multisplit:pos=1,sld"),
    ("multisplit midsld", "--payload=tls_client_hello --lua-desync=multisplit:pos=midsld"),
    ("multidisorder 1,midsld", "--payload=tls_client_hello --lua-desync=multidisorder:pos=1,midsld"),
    ("multidisorder 1,sld", "--payload=tls_client_hello --lua-desync=multidisorder:pos=1,sld"),
    ("fake md5 x6", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:tcp_md5:repeats=6"),
    ("fake md5 + multisplit", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:tcp_md5 --lua-desync=multisplit:pos=1,midsld"),
    ("fake md5 + multidisorder", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:tcp_md5 --lua-desync=multidisorder:pos=1,midsld"),
    ("fake md5 seq + multidisorder", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:tcp_md5:tcp_seq=-10000 --lua-desync=multidisorder:pos=1,midsld"),
    ("fakedsplit md5", "--payload=tls_client_hello --lua-desync=fakedsplit:pos=1:tcp_md5"),
    ("fakedsplit 1,midsld", "--payload=tls_client_hello --lua-desync=fakedsplit:pos=1,midsld"),
    ("fakeddisorder 1,midsld", "--payload=tls_client_hello --lua-desync=fakeddisorder:pos=1,midsld"),
    ("fake ts x6", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:tcp_ts=-1000:repeats=6"),
    ("fake ts + multisplit", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:tcp_ts=-1000 --lua-desync=multisplit:pos=1,midsld"),
    ("fake badseq x6", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:tcp_seq=-3000:repeats=6"),
    ("fake badseq + multidisorder", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:tcp_seq=-3000 --lua-desync=multidisorder:pos=1,midsld"),
    ("fake ttl4 x6", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:ip_ttl=4:repeats=6"),
    ("fake autottl + multisplit", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:ip_autottl=-2,3-20 --lua-desync=multisplit:pos=1,midsld"),
    ("fake autottl + multidisorder", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:ip_autottl=-2,3-20 --lua-desync=multidisorder:pos=1,midsld"),
    ("fake badsum + multisplit", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:badsum --lua-desync=multisplit:pos=1,midsld"),
    ("fake badsum + multidisorder", "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:badsum --lua-desync=multidisorder:pos=1,midsld"),
]


QUIC_PRESETS = [
    ("fake quic x6", "--payload=quic_initial --lua-desync=fake:blob=fake_default_quic:repeats=6"),
    ("fake quic x2", "--payload=quic_initial --lua-desync=fake:blob=fake_default_quic:repeats=2"),
    ("fake quic badsum x6", "--payload=quic_initial --lua-desync=fake:blob=fake_default_quic:badsum:repeats=6"),
    ("fake quic ttl4 x6", "--payload=quic_initial --lua-desync=fake:blob=fake_default_quic:ip_ttl=4:repeats=6"),
]


DEFAULTS = {
    "zdir": "/opt/zapret2",
    "service": "zapret2",
    "theme": "aurora",          # aurora (стеклянная) | system | dark | light
    "accent": "#a855f7",
    "opacity": 88,              # прозрачность окна в стеклянной теме, %
    "animations": True,
    "font_size": 10,
    "monitor": True,
    "interval": 30,
    "timeout": 8,
    "tray": True,
    "autostart": True,
    "preflight": True,          # диагностика сети перед поиском стратегий
    "bcw_workers": 64,          # blockcheckw: параллельные воркеры
    "bcw_take": 3,              # сколько проверенных стратегий брать на протокол (быстрее; остальное — «продолжить поиск»)
    "bcw_deadline": 600,        # лимит времени проверки одного домена, сек (0 — без лимита)
    "good_ping": 200,           # отклик (мс), при котором во время поиска предлагается использовать стратегию
    "bcw_autoapply": False,     # применять подходящую стратегию без вопроса
    "services": None,           # выбранные сервисы; None — ещё не выбирали (спросим при первом запуске)
    "tg_types": ["mtproto", "socks5"],
    "tg_auto": True,
    "tgp_port": 1443,           # локальный прокси tg-ws-proxy
    "tgp_autostart": True,
    "tgp_fallback": True,       # публичные прокси — запасными
    "tgp_fallbacks": [],
    "bcw_passes": 3,            # проходов верификации (check)
    "bcw_protocols": "tls12,tls13",
    "bcw_dns": "auto",
    "bc_autostop": True,        # blockcheck2: переходить к следующему домену, когда найдено достаточно
    "bc_stop_n": 2,             # сколько рабочих TLS-стратегий на домен считается «достаточно»
    "simple_mode": True,        # простой режим: скрыты вкладки «Установка» и «Стратегии»
    "good_ms": 1200,            # «отличный» отклик (мс): при нём автоподбор прерывается и применяет стратегию
    "ver": 5,
    "bc_env": "IPVS=4 ENABLE_HTTP=0 ENABLE_HTTPS_TLS12=1 ENABLE_HTTPS_TLS13=1 ENABLE_HTTP3=1 REPEATS=1 PARALLEL=1 SCANLEVEL=standard",
    "selected": {},             # {svc: {"tls": args, "quic": args}}
    "custom": [],               # [{"name","args","kind"}]
    "found": [],                # результаты blockcheck2
    "pings": {},                # {svc: {args: {"ok","ms","part","t"}}} — «пинг» стратегий
}
