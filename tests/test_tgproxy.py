import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import conftest_path  # noqa: F401
from svoboda.core import tgproxy

SECRET = "ab" * 16
FALLBACK_SECRET = "cd" * 16


class Fallback(unittest.TestCase):
    def test_secret_check(self):
        self.assertTrue(tgproxy.tgp_fallback_ok(SECRET))
        self.assertTrue(tgproxy.tgp_fallback_ok(SECRET.upper()))
        for bad in ("", "abc", "zz" * 16, SECRET + "\n"):
            self.assertFalse(tgproxy.tgp_fallback_ok(bad), bad)


class WriteConfig(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = self.tmp / "env"
        p1 = mock.patch.object(tgproxy, "TGP_ENV", self.env)
        p2 = mock.patch.object(tgproxy, "TGP_UNIT", self.tmp / "unit.service")
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def test_valid_and_fallbacks_filtered(self):
        good = f"proxy.example.com:443:{FALLBACK_SECRET}"
        tgproxy.tgp_write_config(1080, SECRET, [
            good, "bad entry", f"h.com:99999:{FALLBACK_SECRET}", f"h.com:0:{FALLBACK_SECRET}",
            "h.com:443:short", "h.com:443:secret\nINJECT=1"])
        text = self.env.read_text(encoding="utf-8")
        self.assertIn(f"TG_SECRET={SECRET}", text)
        self.assertIn("TG_MTPROTO_PROXY=" + good, text)
        self.assertNotIn("INJECT", text)
        self.assertEqual(text.count("\n"), 2)
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)
        unit = (self.tmp / "unit.service").read_text(encoding="utf-8")
        self.assertIn("--port 1080", unit)
        self.assertNotIn("--default-domains", unit)
        self.assertIn("--pinned-upstream mtproto,tcp", unit)

    def test_no_fallback_does_not_pin_mtproto(self):
        tgproxy.tgp_write_config(1443, SECRET, [])
        unit = (self.tmp / "unit.service").read_text(encoding="utf-8")
        self.assertIn("--port 1443", unit)
        self.assertNotIn("--default-domains", unit)
        self.assertNotIn("--pinned-upstream", unit)
        self.assertNotIn("TG_MTPROTO_PROXY", self.env.read_text(encoding="utf-8"))

    def test_invalid_port_or_secret_rejected(self):
        for port, secret in ((0, SECRET), (65536, SECRET), (443, "short"),
                             (443, SECRET + "\nX=1"), (443, "zz" * 16)):
            with self.subTest(port=port, secret=secret), self.assertRaises(ValueError):
                tgproxy.tgp_write_config(port, secret, [])
        self.assertFalse(self.env.exists())


class Start(unittest.TestCase):
    def test_disables_legacy_unit_before_start(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        binary = tmp / "tg-ws-proxy"
        binary.write_text("#!/bin/sh\n", encoding="utf-8")
        binary.chmod(0o755)
        calls = []

        def fake_hsh(args, timeout=10):
            calls.append(list(args))
            return 0, ""

        with mock.patch.object(tgproxy, "TGP_BIN", binary), \
                mock.patch.object(tgproxy, "TGP_ENV", tmp / "env"), \
                mock.patch.object(tgproxy, "tgp_write_config") as wc, \
                mock.patch.object(tgproxy, "tgp_port_open", return_value=True), \
                mock.patch.object(tgproxy, "hsh", side_effect=fake_hsh):
            ok, msg = tgproxy.tgp_start(1080, True, [f"h.com:443:{FALLBACK_SECRET}"])
        self.assertTrue(ok, msg)
        wc.assert_called_once()
        old = ["systemctl", "--user", "disable", "--now", "anti-rkn-tg-proxy.service"]
        self.assertIn(old, calls)
        self.assertLess(calls.index(old), calls.index(["systemctl", "--user", "daemon-reload"]))
        self.assertIn(["systemctl", "--user", "enable", "--now", "svoboda-tg-proxy.service"], calls)


class Link(unittest.TestCase):
    def test_link_requires_valid_secret(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        env = tmp / "env"
        with mock.patch.object(tgproxy, "TGP_ENV", env):
            env.write_text(f"TG_SECRET={SECRET}\n", encoding="utf-8")
            self.assertEqual(tgproxy.tgp_link(1080),
                             f"tg://proxy?server=127.0.0.1&port=1080&secret=dd{SECRET}")
            for bad in ("TG_SECRET=short\n", "TG_SECRET=zzzz\n", ""):
                with self.subTest(bad=bad):
                    env.write_text(bad, encoding="utf-8")
                    self.assertEqual(tgproxy.tgp_link(1080), "")


class Verify(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "tg-ws-proxy"

    def _verify(self, output, cands):
        self.bin.write_text("#!/bin/sh\ncat <<'EOF'\n" + output + "\nEOF\n", encoding="utf-8")
        self.bin.chmod(0o755)
        with mock.patch.object(tgproxy, "TGP_BIN", self.bin):
            return tgproxy.tgp_verify(cands, timeout=10)

    def test_parses_verdicts_strictly(self):
        output = "\n".join([
            "good.example:443 OK 42.5 ms",
            "\x1b[32mok.host:443 FAIL\x1b[0m",
            "timeout.example:443 timeout after 10s",
            "11.2.3.4:443 OK 1 ms",
            "5.6.7.8:4430 OK 1 ms",
            "missing.example:443 unexpected",
        ])
        cands = [("good.example", 443, "s"), ("ok.host", 443, "s"),
                 ("timeout.example", 443, "s"), ("1.2.3.4", 443, "s"),
                 ("5.6.7.8", 443, "s"), ("missing.example", 443, "s")]
        res = self._verify(output, cands)
        self.assertEqual(res[("good.example", 443)], ("ok", 42.5))
        self.assertEqual(res[("ok.host", 443)], ("fail", None))
        self.assertEqual(res[("timeout.example", 443)], ("fail", None))
        self.assertNotIn(("1.2.3.4", 443), res)       # не часть 11.2.3.4
        self.assertNotIn(("5.6.7.8", 443), res)       # не часть порта 4430
        self.assertNotIn(("missing.example", 443), res)

    def test_ok_without_latency_and_missing_binary(self):
        self.bin.write_text("#!/bin/sh\necho 'a.example:8443 OK'\n", encoding="utf-8")
        self.bin.chmod(0o755)
        with mock.patch.object(tgproxy, "TGP_BIN", self.bin):
            self.assertEqual(tgproxy.tgp_verify([("a.example", 8443, "s")]),
                             {("a.example", 8443): ("ok", None)})
        with mock.patch.object(tgproxy, "TGP_BIN", self.tmp / "missing"):
            self.assertEqual(tgproxy.tgp_verify([("a.example", 8443, "s")]), {})


if __name__ == "__main__":
    unittest.main()
