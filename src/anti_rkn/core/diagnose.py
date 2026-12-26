"""Диагностика сети перед поиском стратегий: DNS, VPN, файрвол, конфликтующие средства."""

import ipaddress
import json
import os
import platform
import re
import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from itertools import combinations
from pathlib import Path

from ..shell import (curl_run, host_path_exists, host_run, host_tool, hsh, in_flatpak, q)


BC_HOSTS = ["discord.com", "www.youtube.com", "redirector.googlevideo.com", "rutracker.org"]


HOST_GROUPS = {"discord": ["discord.com"],
               "youtube": ["www.youtube.com", "redirector.googlevideo.com"],
               "rutracker": ["rutracker.org"]}


VPN_IF = re.compile(r"^(tun\d*|tap\d*|wg[\w-]*|awg[\w-]*|tailscale\d*|warp|zt\w+|ppp\d+|nekoray\S*|"
                    r"sing-tun|singbox\S*|Meta|clash\S*|mihomo\S*|utun\d*|proton\d*|nordlynx|mullvad\S*|"
                    r"vpn\S*|hiddify\S*|v2ray\S*|xray\S*|outline\S*)$", re.I)


VPN_UNIT = re.compile(r"(wg-quick@|openvpn|tailscaled|v2ray|xray|sing-box|singbox|hysteria|clash|mihomo|"
                      r"warp-svc|nekoray|shadowsocks|ss-local|trojan|zerotier|hiddify|amnezia|outline|"
                      r"wireproxy|cloudflare-warp)", re.I)


DPI_UNIT = re.compile(r"^(zapret(?!2)|tpws|nfqws|byedpi|ciadpi|spoofdpi|dpi-tunnel|goodbyedpi)", re.I)


DPI_PROCS = ("nfqws", "tpws", "ciadpi", "spoofdpi", "byedpi")


DNS_DROPIN = "/etc/systemd/resolved.conf.d/anti-rkn.conf"


DNS_DROPIN_OLD = "/etc/systemd/resolved.conf.d/zapret2-launcher.conf"


def mk(id_, level, title, detail="", pre="", post="", persist="", pyfix="", checked=True):
    return dict(id=id_, level=level, title=title, detail=detail, pre=pre, post=post,
                persist=persist, pyfix=pyfix, checked=checked)


def is_bogon(ip):
    try:
        a = ipaddress.ip_address(ip)
        return a.is_private or a.is_loopback or a.is_link_local or a.is_unspecified or a.is_multicast
    except ValueError:
        return True


def resolve_sys(host):
    try:
        return sorted({a[4][0] for a in socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)})
    except Exception:
        return []


_DOH = (
    ("cloudflare-dns.com", "1.1.1.1", "https://cloudflare-dns.com/dns-query?name=%s&type=A"),
    ("dns.google", "8.8.8.8", "https://dns.google/resolve?name=%s&type=A"),
)


def resolve_doh(host):
    """DNS-over-HTTPS без системного DNS: имя и IP жёстко связаны через --resolve."""
    for name, ip, url in _DOH:
        rc, out = curl_run(["-m", "6", "--connect-timeout", "3", "--resolve", f"{name}:443:{ip}",
                            "-H", "accept: application/dns-json", url % host], 10)
        if rc != 0:
            continue
        try:
            j = json.loads(out)
            ans = sorted(a["data"] for a in j.get("Answer", []) if a.get("type") == 1)
            if ans:
                return ans
        except Exception:
            continue
    return None


def tls_try(ip, sni, timeout=5):
    """Возвращает: ok | tls_alert | tls_timeout | tls_reset | tcp_timeout | tcp_err:<текст> | tls_err."""
    try:
        sk = socket.create_connection((ip, 443), timeout=timeout)
    except socket.timeout:
        return "tcp_timeout"
    except OSError as e:
        return "tcp_err:" + (e.strerror or str(e))
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        sk.settimeout(timeout)
        with ctx.wrap_socket(sk, server_hostname=sni):
            return "ok"
    except socket.timeout:
        return "tls_timeout"
    except ConnectionResetError:
        return "tls_reset"
    except ssl.SSLEOFError:
        return "tls_reset"
    except ssl.SSLError as e:
        return "tls_timeout" if "timed out" in str(e).lower() else "tls_alert"
    except OSError:
        return "tls_err"
    finally:
        try:
            sk.close()
        except OSError:
            pass


def staged_probe(host, ips):
    ip = next((i for i in ips if not is_bogon(i)), None)
    if not ip:
        return {"ip": None}
    return {"ip": ip, "real": tls_try(ip, host), "neutral": tls_try(ip, "example.com")}


def explain_staged(host, r):
    if not r.get("ip"):
        return False, "нет пригодного IP (DNS не вернул адрес)"
    ip, real, neu = r["ip"], r["real"], r["neutral"]
    if real == "ok":
        return True, f"доступен без обхода ({ip})"
    if real.startswith("tcp_"):
        return False, (f"TCP-соединение с {ip}:443 не устанавливается ({real}): IP-блокировка, подмена DNS, "
                       "маршрут или файрвол. Этим тестом DPI не подтверждён — если вы проверили DPI другим "
                       "способом, сравните IP (возможно, DNS отдаёт не те адреса)")
    if neu in ("ok", "tls_alert"):
        return False, (f"TCP до {ip} проходит, TLS с SNI {host} ломается ({real}), а с нейтральным SNI сервер "
                       "отвечает — это SNI-DPI, обход возможен")
    return False, (f"TCP до {ip} проходит, но TLS не завершается ни с SNI {host} ({real}), ни с нейтральным "
                   f"({neu}) — DPI по IP/всему HTTPS-трафику либо блокировка по IP на уровне HTTPS")


def diagnose(st):
    zdir, svc = Path(st["zdir"]), st["service"]
    out = []

    # 1. утилиты
    pk = {"curl": "curl", "nft": "nftables", "ip": "iproute2", "pgrep": "procps-ng", "awk": "gawk", "sed": "sed",
          "dig": "bind", "ncat": "nmap"}   # зависимости zapret2 по данным AUR-пакета
    miss = [c for c in pk if not host_tool(c)]
    if miss:
        pkgs = " ".join(sorted({pk[c] for c in miss}))
        out.append(mk("tools", "auto", "Не хватает утилит: " + ", ".join(miss),
                      "Будут установлены через pacman: " + pkgs,
                      persist=f"pacman -S --needed --noconfirm {pkgs}\n"))

    # 2. бинарник nfqws2
    if host_path_exists(zdir):
        ok_bin = host_path_exists(zdir / "nfq2" / "nfqws2")
        if not ok_bin:
            arch = platform.machine()
            if in_flatpak():
                _rc, _out, _err = host_run(
                    ["find", str(zdir), "-name", "nfqws2", "-type", "f", "-executable"], 10)
                ok_bin = any(arch in ln for ln in _out.splitlines())
            else:
                ok_bin = any(p.is_file() and os.access(p, os.X_OK) and arch in str(p)
                             for p in zdir.rglob("nfqws2"))
        if not ok_bin:
            out.append(mk("bin", "auto", "Не найден исполняемый nfqws2 для вашей архитектуры",
                          "Будет выполнен install_bin.sh.", persist='sh "$ZDIR/install_bin.sh"\n'))
        if not host_path_exists(zdir / "blockcheck2.sh"):
            out.append(mk("nobc", "manual", "В каталоге zapret2 нет blockcheck2.sh", "Переустановите zapret2."))

    # 3. модуль очереди
    if not host_path_exists("/proc/net/netfilter/nfnetlink_queue"):
        out.append(mk("modq", "auto", "Модуль ядра nfnetlink_queue не загружен",
                      "Будет загружен через modprobe.", persist="modprobe nfnetlink_queue\n"))

    # 4. маршрут, Интернет, время
    if not hsh(["ip", "-4", "route", "show", "default"])[1].strip():
        out.append(mk("noroute", "manual", "Нет IPv4-маршрута по умолчанию", "Проверьте подключение к сети."))
    hdr, net_ok = "", False
    for u in ("http://connectivitycheck.gstatic.com/generate_204", "http://www.msftconnecttest.com/connecttest.txt"):
        rc, hdr = curl_run(["-sI", "-m", "6", u], 10)
        if rc == 0:
            net_ok = True
            break
    if not net_ok:
        out.append(mk("noinet", "manual", "Нет выхода в Интернет (HTTP-проверка не прошла)",
                      "Без работающей сети поиск стратегий невозможен: проверьте кабель/Wi-Fi и DNS."))
    else:
        m = re.search(r"(?im)^date:\s*(.+?)\s*$", hdr)
        try:
            skew = abs(parsedate_to_datetime(m[1]).timestamp() - time.time()) if m else 0
        except Exception:
            skew = 0
        if skew > 120:
            out.append(mk("time", "ask", f"Системное время расходится с реальным на {int(skew)} с",
                          "Из-за этого TLS-проверки падают и выглядят как блокировка. "
                          "Будет включена синхронизация времени (NTP).",
                          persist=("timedatectl set-ntp true 2>/dev/null\n"
                                   "systemctl restart systemd-timesyncd 2>/dev/null || true\n"
                                   'for i in 1 2 3 4 5; do [ "$(timedatectl show -p NTPSynchronized --value 2>/dev/null)" = yes ] && break; sleep 2; done\n'
                                   "date\n")))

    # 5. DNS
    with ThreadPoolExecutor(8) as ex:
        f_sys = {h: ex.submit(resolve_sys, h) for h in BC_HOSTS}
        f_doh = {h: ex.submit(resolve_doh, h) for h in BC_HOSTS}
        sysr = {h: f.result() for h, f in f_sys.items()}
        doh = {h: f.result() for h, f in f_doh.items()}
    reasons = []
    for h, ips in sysr.items():
        if not ips:
            if doh[h]:
                reasons.append(f"{h}: системный DNS не отвечает, а DoH отвечает")
        elif any(is_bogon(i) for i in ips):
            reasons.append(f"{h}: DNS вернул служебный адрес {', '.join(i for i in ips if is_bogon(i))}")
    sets = {g: {i for h in hs for i in sysr[h]} for g, hs in HOST_GROUPS.items()}
    for a, b in combinations(sets, 2):
        if sets[a] & sets[b]:
            reasons.append(f"разные сервисы ({a}, {b}) получили одинаковый IP {sorted(sets[a] & sets[b])[0]} — признак подмены")
    rt, drt = sysr["rutracker.org"], doh["rutracker.org"]
    if rt and drt and not set(rt) & set(drt):
        reasons.append(f"rutracker.org: адрес системного DNS ({rt[0]}) не совпал с DoH ({drt[0]})")
    if reasons:
        resolved = hsh(["systemctl", "is-active", "systemd-resolved"])[1].strip() == "active"
        if in_flatpak():
            rpath = hsh(["readlink", "-f", "/etc/resolv.conf"])[1]
        else:
            rpath = os.path.realpath("/etc/resolv.conf")
        stub = "systemd/resolve" in rpath
        title = "DNS возвращает подозрительные ответы (возможна подмена провайдером)"
        detail = "; ".join(reasons)
        if resolved and stub:
            out.append(mk("dns", "ask", title,
                          detail + ". Будет включён DNS-over-TLS (Cloudflare/Google/Quad9) через systemd-resolved; "
                          "если порт 853 заблокирован — автоматический откат.",
                          persist=(
                              "mkdir -p /etc/systemd/resolved.conf.d\n"
                              f"cat > {DNS_DROPIN} <<'EOF'\n[Resolve]\n"
                              "DNS=1.1.1.1#cloudflare-dns.com 8.8.8.8#dns.google 9.9.9.9#dns.quad9.net\n"
                              "Domains=~.\nDNSOverTLS=yes\nDNSSEC=no\nEOF\n"
                              "systemctl restart systemd-resolved\nsleep 2\n"
                              "if ! getent ahostsv4 example.com >/dev/null 2>&1; then\n"
                              '  echo "DNS-over-TLS недоступен (порт 853 блокируется?) — откат"\n'
                              f"  rm -f {DNS_DROPIN}; systemctl restart systemd-resolved\nfi\n")))
        else:
            out.append(mk("dns", "manual", title,
                          detail + ". Автоисправление доступно только при systemd-resolved с stub-resolv.conf. "
                          "Настройте DNS-over-HTTPS/TLS вручную (например, 1.1.1.1 / 8.8.8.8)."))
    if host_path_exists(DNS_DROPIN) or host_path_exists(DNS_DROPIN_OLD):
        out.append(mk("dnsundo", "ask", "Ранее приложение включило DNS-over-TLS (drop-in resolved)",
                      "Отметьте, чтобы вернуть прежние настройки DNS.",
                      persist=f"rm -f {DNS_DROPIN} {DNS_DROPIN_OLD}; systemctl restart systemd-resolved\n",
                      checked=False))

    # 6. маршрутизация через VPN/TUN, конфликтующие службы
    ips = {"1.1.1.1"} | {i for v in sysr.values() for i in v if not is_bogon(i)}
    devs = {}
    for ip in ips:
        rc, o = hsh(["ip", "-4", "route", "get", ip])
        m = re.search(r"\bdev (\S+)", o)
        if rc == 0 and m:
            devs[ip] = m[1]
    tun_routes = sorted({d for d in devs.values() if VPN_IF.match(d)})
    links = []
    for ln in hsh(["ip", "-o", "link"])[1].splitlines():
        parts = ln.split(":")
        if len(parts) > 1:
            links.append(parts[1].strip().split("@")[0])
    tun_ifs = [l for l in links if VPN_IF.match(l)]
    rc, o = hsh(["systemctl", "list-units", "--type=service", "--state=active", "--no-legend",
                 "--plain", "--no-pager"], 15)
    units = [l.split()[0] for l in o.splitlines() if l.split()]
    own = svc + ".service"
    vpn_units = [u for u in units if VPN_UNIT.search(u) and u != own]
    dpi_units = [u for u in units if DPI_UNIT.match(u) and u != own]
    nm_vpn = []
    if host_tool("nmcli"):
        for ln in hsh(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"])[1].splitlines():
            if ":" in ln:
                name, typ = ln.rsplit(":", 1)
                if typ in ("vpn", "wireguard", "tun"):
                    nm_vpn.append(name.replace("\\:", ":"))
    if tun_routes:
        pre, post = "", ""
        for u in vpn_units:
            pre += f"systemctl stop {q(u)} 2>/dev/null\n"
            post += f"systemctl start {q(u)} 2>/dev/null || true\n"
        for n in nm_vpn:
            pre += f"nmcli connection down id {q(n)} 2>/dev/null || true\n"
            post += f"nmcli connection up id {q(n)} 2>/dev/null || true\n"
        names = ", ".join(vpn_units + nm_vpn) or "служба не определена"
        title = f"Трафик идёт через VPN/прокси-туннель ({', '.join(tun_routes)})"
        if pre:
            out.append(mk("vpn", "ask", title,
                          f"blockcheck2 проверял бы туннель, а не вашего провайдера. На время поиска будут "
                          f"остановлены: {names}; после завершения — запущены снова "
                          "(для VPN из NetworkManager может понадобиться ручное переподключение).",
                          pre=pre + "sleep 3\n", post=post))
        else:
            out.append(mk("vpn", "manual", title,
                          "Служба не найдена — закройте VPN/прокси-клиент вручную (Nekoray, v2rayN, Hiddify, "
                          "Clash Verge, WARP и т.п.) и повторите."))
    elif tun_ifs or vpn_units:
        out.append(mk("vpninfo", "info", "Обнаружены VPN/прокси-интерфейсы или службы, но маршруты их не используют",
                      "Интерфейсы: " + (", ".join(tun_ifs) or "—") + "; службы: " + (", ".join(vpn_units) or "—")))
    procs = [n for n in DPI_PROCS if hsh(["pgrep", "-x", n])[0] == 0]
    if dpi_units or procs:
        pre, post = "", ""
        for u in dpi_units:
            pre += f"systemctl stop {q(u)} 2>/dev/null\n"
            post += f"systemctl start {q(u)} 2>/dev/null || true\n"
        for n in procs:
            pre += f"pkill -x {q(n)} 2>/dev/null\n"
        out.append(mk("dpi", "ask", "Работают другие средства обхода DPI",
                      "Они искажают результаты blockcheck2. Будут остановлены: "
                      + ", ".join(dpi_units + procs) + (" (службы запустятся снова после поиска; "
                                                        "отдельные процессы не восстанавливаются)" if procs else ""),
                      pre=pre + "sleep 1\n", post=post))
    px = [k for k in os.environ if k.lower() in ("http_proxy", "https_proxy", "all_proxy")]
    if px:
        out.append(mk("proxyenv", "info", "В окружении заданы proxy-переменные: " + ", ".join(px),
                      "Лаунчер и скрипты поиска игнорируют их (curl --noproxy, unset)."))

    # 7. curl и HTTP/3
    rc, o = curl_run(["-V"], 5)
    if rc == 0 and "HTTP3" not in o and "ENABLE_HTTP3=1" in st["bc_env"]:
        out.append(mk("http3", "auto", "Ваш curl собран без HTTP/3",
                      "QUIC-тесты blockcheck2 не сработают; в настройках будет выставлено ENABLE_HTTP3=0.",
                      pyfix="disable_http3"))

    # 8. базовая доступность без обхода: TCP -> TLS с реальным SNI -> TLS с нейтральным SNI
    ipmap = {h: (sysr[h] if sysr[h] and not any(is_bogon(i) for i in sysr[h]) else (doh[h] or sysr[h]))
             for h in BC_HOSTS}
    with ThreadPoolExecutor(len(BC_HOSTS)) as ex:
        base = {h: f.result() for h, f in
                {h: ex.submit(staged_probe, h, ipmap[h]) for h in BC_HOSTS}.items()}
    lines, all_ok = [], True
    for h in BC_HOSTS:
        ok, msg = explain_staged(h, base[h])
        all_ok &= ok
        lines.append(f"{h}: {msg}")
    head = ("Все проверенные домены уже доступны без обхода — blockcheck2 не найдёт «нужных» стратегий."
            if all_ok else "Базовая проверка доступности (без обхода)")
    out.append(mk("base", "info", head, "\n".join(lines)))
    return out
