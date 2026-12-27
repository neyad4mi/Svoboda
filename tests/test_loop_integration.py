"""Mock-интеграционные тесты shell-циклов BCW_LOOP и BC_LOOP.

Заглушки blockcheckw / blockcheck2.sh / systemctl / nft / pkill лежат во временном PATH.
Проверяются: поток событий, STOP/SKIP/lock, уборка процессов, отсутствие зависших tail.
"""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from . import conftest_path  # noqa: F401
from svoboda.core.scripts import BC_LOOP, BCW_LOOP
from svoboda.shell import q

BASH = shutil.which("bash")
STUBS = Path(__file__).resolve().parent / "fixtures" / "stubs"


@unittest.skipUnless(BASH, "нет bash")
class LoopBase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="svoboda-test-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for n in ("pkill", "systemctl", "nft", "blockcheckw"):
            shutil.copy(STUBS / n, self.bin / n)
            (self.bin / n).chmod(0o755)
        self.td, self.sd = self.root / "td", self.root / "sd"
        self.td.mkdir()
        self.sd.mkdir()
        self.log = self.root / "calls.log"
        self.env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ.get('PATH', '')}",
            "TEST_ROOT": str(self.root),
            "TEST_LOG": str(self.log),
            "TEST_SD": str(self.sd),
            "TEST_SLEEP": "0.03",
        }

    def run_bash(self, body, env=None, timeout=20):
        script = self.root / "run.sh"
        script.write_text('sleep() { command sleep "${TEST_SLEEP:-0.05}"; }\n'
                          f"TD={q(self.td)}\nSD={q(self.sd)}\n{body}\necho ALL_DONE\n")
        e = {**self.env, **(env or {})}
        return subprocess.run([BASH, str(script)], env=e, capture_output=True, text=True, timeout=timeout)

    def calls(self):
        return self.log.read_text(encoding="utf-8") if self.log.exists() else ""

    def alive(self):
        """Процессы, в командной строке которых остался путь теста (зависшие tail/заглушки)."""
        time.sleep(0.05)
        out, me = [], os.getpid()
        for p in os.listdir("/proc"):
            if not p.isdigit() or int(p) == me:
                continue
            try:
                with open(f"/proc/{p}/cmdline", "rb") as f:
                    cm = f.read().replace(b"\0", b" ").decode("utf-8", "ignore")
            except OSError:
                continue
            if str(self.root) in cm:
                out.append(cm)
        return out

    def bcw_script(self, body, deadline=30, dns="system"):
        frag = (BCW_LOOP.replace("@SD@", q(self.sd)).replace("@W@", "4")
                .replace("@PROTOS@", q("tls12,tls13")).replace("@DNS@", q(dns))
                .replace("@DEADLINE@", str(deadline)).replace("@TAKE@", "3")
                .replace("@PASSES@", "2"))
        return f"BCW={q(self.bin / 'blockcheckw')}\n" + frag + "\n" + body

    def bc_script(self, body, bcenv="IPVS='4' SCANLEVEL='standard'"):
        self.zdir = self.root / "zapret"
        self.zdir.mkdir(exist_ok=True)
        bc = self.zdir / "blockcheck2.sh"
        shutil.copy(STUBS / "blockcheck2.sh", bc)
        bc.chmod(0o755)
        frag = (BC_LOOP.replace("@STOP@", q(self.sd / "stop"))
                .replace("@SKIP@", q(self.sd / "skip")).replace("@BCENV@", bcenv))
        return f"ZDIR={q(self.zdir)}\n" + frag + "\n" + body


class BlockcheckwLoop(LoopBase):
    def test_normal_stream_and_cleanup(self):
        r = self.run_bash(self.bcw_script("bcw_dom srv1 discord.com 0"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ALL_DONE", r.stdout)
        self.assertIn("BCW_STREAM", r.stdout)
        self.assertIn("BCW_JOB|srv1|discord.com", r.stdout)
        self.assertIn("BCW_JSON_BEGIN|srv1|discord.com", r.stdout)
        self.assertIn("BCW_JSON_END", r.stdout)
        self.assertIn('"event": "working"', r.stdout)
        log = self.calls()
        scan = next(ln for ln in log.splitlines() if ln.startswith("blockcheckw scan"))
        check = next(ln for ln in log.splitlines() if ln.startswith("blockcheckw check"))
        self.assertIn("--embedded", scan)
        self.assertIn("--progress", scan)
        self.assertIn("--timeout 15", scan)
        self.assertLess(scan.index("scan"), scan.index("--timeout"))
        self.assertNotIn("--stream", scan)
        self.assertIn("--dns auto", scan)
        self.assertNotIn("--deadline", scan)
        self.assertIn("--embedded --stream --progress", check)
        self.assertLess(check.index("check"), check.index("--deadline"))
        dl = int(check.split("--deadline ", 1)[1].split()[0])
        self.assertGreaterEqual(dl, 1)
        self.assertLessEqual(dl, 30)
        self.assertIn("--take 3 --passes 2", check)
        self.assertEqual(self.alive(), [])

    def test_no_deadline(self):
        r = self.run_bash(self.bcw_script("bcw_dom srv1 discord.com 0", deadline=0))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("--deadline", self.calls())
        self.assertNotIn("--timeout", self.calls())

    def test_no_stream_help(self):
        r = self.run_bash(self.bcw_script("bcw_dom srv1 discord.com 0"), env={"TEST_STREAM": "0"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BCW_NOSTREAM", r.stdout)
        log = self.calls()
        scan = next(ln for ln in log.splitlines() if ln.startswith("blockcheckw scan"))
        check = next(ln for ln in log.splitlines() if ln.startswith("blockcheckw check"))
        self.assertNotIn("--embedded", scan)
        self.assertNotIn("--embedded", check)
        self.assertNotIn("--stream", check)
        self.assertNotIn("--progress", scan)
        self.assertNotIn("--progress", check)
        self.assertNotIn("--timeout", scan)
        self.assertNotIn("--deadline", check)
        self.assertIn("--dns system", scan)
        self.assertEqual(self.alive(), [])

    def test_progress_detected_separately_from_stream(self):
        r = self.run_bash(self.bcw_script("bcw_dom srv1 discord.com 0"),
                          env={"TEST_STREAM": "0", "TEST_PROGRESS": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BCW_NOSTREAM", r.stdout)
        log = self.calls()
        scan = next(ln for ln in log.splitlines() if ln.startswith("blockcheckw scan"))
        check = next(ln for ln in log.splitlines() if ln.startswith("blockcheckw check"))
        self.assertIn("--progress", scan)
        self.assertIn("--progress", check)
        self.assertNotIn("--embedded", scan)
        self.assertNotIn("--stream", check)
        self.assertEqual(self.alive(), [])

    def test_scan_without_strategies_skips_check(self):
        r = self.run_bash(self.bcw_script("bcw_dom srv1 discord.com 0"),
                          env={"TEST_SCAN_EMPTY": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        log = self.calls()
        self.assertIn("blockcheckw scan", log)
        self.assertNotIn("blockcheckw check", log)
        self.assertEqual(self.alive(), [])

    def test_skip_current_domain_then_next(self):
        r = self.run_bash(self.bcw_script("bcw_dom srv1 discord.com 0\nbcw_dom srv2 youtube.com 1"),
                          env={"TEST_TRIGGER": "skip:discord.com"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BCW_SKIPPING", r.stdout)
        self.assertIn("BCW_JOB|srv1|discord.com", r.stdout)
        self.assertIn("BCW_JOB|srv2|youtube.com", r.stdout)
        self.assertFalse((self.sd / "skip").exists())
        log = self.calls()
        self.assertIn("pkill -TERM -f", log)
        self.assertIn("nft list tables", log)
        self.assertEqual(self.alive(), [])

    def test_stop_all_domains(self):
        r = self.run_bash(self.bcw_script("bcw_dom srv1 discord.com 0\nbcw_dom srv2 youtube.com 1"),
                          env={"TEST_TRIGGER": "stop:discord.com"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BCW_STOPPING", r.stdout)
        self.assertIn("BCW_JOB|srv1|discord.com", r.stdout)
        self.assertNotIn("BCW_JOB|srv2|youtube.com", r.stdout)
        self.assertIn("nft list tables", self.calls())
        self.assertEqual(self.alive(), [])

    def test_existing_lock_skips_domain_without_job(self):
        (self.sd / "lock_srv1").touch()
        r = self.run_bash(self.bcw_script("bcw_dom srv1 discord.com 0"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("BCW_JOB", r.stdout)
        self.assertNotIn("blockcheckw check", self.calls())
        self.assertEqual(self.alive(), [])

    def test_lock_during_run_stops_and_cleans_up(self):
        r = self.run_bash(self.bcw_script("bcw_dom srv1 discord.com 0"),
                          env={"TEST_TRIGGER": "lock:discord.com:srv1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BCW_STOPPING", r.stdout)
        self.assertIn("nft list tables", self.calls())
        self.assertEqual(self.alive(), [])


class Blockcheck2Loop(LoopBase):
    def test_normal_passes_env_and_finding(self):
        r = self.run_bash(self.bc_script("run_dom srv1 discord.com"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BC_DOMAIN|srv1|discord.com", r.stdout)
        self.assertIn("ENV|BATCH=1|DOMAINS=discord.com|IPVS=4|SCANLEVEL=standard", r.stdout)
        self.assertIn("working strategy found", r.stdout)
        self.assertEqual(self.alive(), [])

    def test_skip_current_domain_then_next(self):
        r = self.run_bash(self.bc_script("run_dom srv1 discord.com\nrun_dom srv2 youtube.com"),
                          env={"TEST_TRIGGER_DOMAIN": "discord.com", "TEST_TRIGGER_KIND": "skip"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BC_SKIPPING", r.stdout)
        self.assertEqual(r.stdout.count("BC_DOMAIN|"), 2)
        self.assertFalse((self.sd / "skip").exists())
        self.assertIn("nft list tables", self.calls())
        self.assertEqual(self.alive(), [])

    def test_stop_prevents_next_domain(self):
        r = self.run_bash(self.bc_script("run_dom srv1 discord.com\nrun_dom srv2 youtube.com"),
                          env={"TEST_TRIGGER_DOMAIN": "discord.com", "TEST_TRIGGER_KIND": "stop"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BC_STOPPING", r.stdout)
        self.assertEqual(r.stdout.count("BC_DOMAIN|"), 1)
        self.assertIn("nft list tables", self.calls())
        self.assertEqual(self.alive(), [])


if __name__ == "__main__":
    unittest.main()
