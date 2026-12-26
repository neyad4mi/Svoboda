"""Состояние службы zapret2 и проверка доступности сервисов."""

import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..constants import SERVICES, UA
from .diagnose import DPI_PROCS, DPI_UNIT
from ..shell import host_path_exists, hsh


def get_state(st, deep=False):
    zdir, svc = Path(st["zdir"]), st["service"]
    s = {"installed": host_path_exists(zdir / "install_easy.sh") or host_path_exists(zdir / "blockcheck2.sh")}
    s["active"] = hsh(["systemctl", "is-active", svc])[1].strip() == "active"
    s["enabled"] = hsh(["systemctl", "is-enabled", svc])[1].strip() == "enabled"
    s["unit"] = hsh(["systemctl", "cat", svc])[0] == 0
    rc, out = hsh(["pgrep", "-x", "nfqws2"])
    s["pids"] = out.split() if rc == 0 else []
    s["foreign_units"], s["foreign_procs"] = [], []
    if deep:     # другие средства обхода DPI (zapret v1, tpws, byedpi…) — только при старте приложения
        own = svc + ".service"
        lst = hsh(["systemctl", "list-units", "--type=service", "--state=active", "--no-legend",
                   "--plain", "--no-pager"], 15)[1]
        s["foreign_units"] = [u for u in (l.split()[0] for l in lst.splitlines() if l.split())
                              if DPI_UNIT.match(u) and u != own]
        s["foreign_procs"] = [n for n in DPI_PROCS if hsh(["pgrep", "-x", n])[0] == 0]
    return s


def do_probes(timeout):
    jobs = [(k, u) for k, v in SERVICES.items() for u in v["probe"]]

    def one(j):
        k, u = j
        try:
            p = subprocess.run(
                ["curl", "-sS", "--noproxy", "*", "-o", "/dev/null", "-m", str(timeout), "--connect-timeout",
                 str(min(5, timeout)), "-A", UA, "-w", "%{http_code} %{time_total}", u],
                capture_output=True, text=True, timeout=timeout + 5)
            code, t = (p.stdout.split() + ["000", "0"])[:2]
            return k, u, code, float(t)
        except Exception:
            return k, u, "000", 0.0

    with ThreadPoolExecutor(len(jobs)) as ex:
        rs = list(ex.map(one, jobs))
    out = {}
    for k in SERVICES:
        r = [x for x in rs if x[0] == k]
        out[k] = {"ok": all(x[2] != "000" for x in r),
                  "ms": int(max(x[3] for x in r) * 1000)}
    return out
