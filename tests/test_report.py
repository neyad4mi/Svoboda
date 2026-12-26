"""Сбор отчёта для багрепорта и очистка секретов."""

import json
import unittest

from . import conftest_path  # noqa: F401
from anti_rkn.core.report import collect_report, redact, sanitize_settings


class Redact(unittest.TestCase):
    def test_tg_link_and_secret_param(self):
        t = redact("ссылка tg://proxy?server=1.2.3.4&port=443&secret=abcdef "
                   "secret=deadbeef host:443:" + "ab" * 16)
        self.assertNotIn("1.2.3.4", t)
        self.assertNotIn("deadbeef", t)
        self.assertNotIn("ab" * 16, t)
        self.assertIn("tg://<скрыто>", t)
        self.assertIn("secret=<скрыто>", t)


class Settings(unittest.TestCase):
    def test_sanitize(self):
        st = {
            "zdir": "/opt/zapret2",
            "found": [{"args": "a"}, {"args": "b"}],
            "custom": [{"name": "n", "kind": "tls", "args": "--payload=tls", "extra": 1}],
            "tgp_fallbacks": ["proxy.example:443:" + "cd" * 16, "bad"],
            "pings": {"discord": {"a": {"ok": True}, "b": {"ok": False}}},
            "selected": {"discord": {"tls": "--payload=x", "quic": ""}},
        }
        s = sanitize_settings(st)
        self.assertEqual(s["found"], "<2 шт.>")
        self.assertEqual(s["custom"], [{"name": "n", "kind": "tls"}])
        self.assertEqual(s["tgp_fallbacks"], ["proxy.example:443:<скрыто>", "<скрыто>"])
        self.assertEqual(s["pings"], {"discord": "<2>"})
        self.assertEqual(s["selected"], st["selected"])
        # исходный словарь не изменён
        self.assertEqual(len(st["found"]), 2)
        self.assertIn("cd" * 16, st["tgp_fallbacks"][0])


class Report(unittest.TestCase):
    def test_report_contains_sections_and_no_secrets(self):
        secret = "ef" * 16
        st = {
            "zdir": "/opt/zapret2", "service": "zapret2",
            "found": [{"args": "x"}],
            "tgp_fallbacks": ["proxy.example:443:" + secret],
            "selected": {},
        }
        log = "\n".join([f"строка {i} tg://proxy?secret={secret}" for i in range(300)])
        txt = collect_report(st, log, state={"installed": True, "active": False, "enabled": False,
                                             "unit": True, "pids": [], "foreign_units": [],
                                             "foreign_procs": []},
                             extra={"Qt": "PySide6"})
        self.assertIn("# anti-rkn", txt)
        self.assertIn("## Окружение", txt)
        self.assertIn("## Состояние", txt)
        self.assertIn("## Настройки", txt)
        self.assertIn("## Журнал", txt)
        self.assertIn("Qt: PySide6", txt)
        self.assertNotIn(secret, txt)
        self.assertIn("<скрыто>", txt)
        # хвост журнала ограничен 200 строками — первые строки не попали
        self.assertNotIn("строка 0 ", txt)
        self.assertIn("строка 299 ", txt)

    def test_settings_block_is_valid_json(self):
        st = {"zdir": "/opt/zapret2", "selected": {}, "found": [], "tgp_fallbacks": []}
        txt = collect_report(st, "", state=None)
        start = txt.index("```json\n") + len("```json\n")
        end = txt.index("\n```", start)
        self.assertIsInstance(json.loads(txt[start:end]), dict)


if __name__ == "__main__":
    unittest.main()
