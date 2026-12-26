"""Лимиты памяти и кэш известных стратегий в потоке blockcheckw."""

import unittest
from unittest.mock import patch

from . import conftest_path  # noqa: F401
from anti_rkn.constants import TLS_PRESETS
import anti_rkn.ui.search.blockcheckw as bcw_mod
from anti_rkn.ui.search.blockcheckw import BlockcheckwMixin


def arg(n):
    return f"--payload=tls_client_hello --lua-desync=multisplit:pos={n}"


class Obj(BlockcheckwMixin):
    def __init__(self, found=None):
        self.st = {"found": list(found or []), "pings": {}, "good_ping": 200}
        self.logs = []

    def log(self, msg):
        self.logs.append(msg)


class FoundCache(unittest.TestCase):
    def test_cache_tracks_presets_and_new_items(self):
        o = Obj()
        cache = o._found_cache()
        self.assertIn(TLS_PRESETS[0][1], cache["set"])
        n = o._add_found([arg(1), arg(1)], "x", save=False, refresh=False)
        self.assertEqual(n, 1)
        self.assertIn(arg(1), cache["set"])
        # повторный вызов использует тот же кэш, а не пересобирает множество
        self.assertIs(o._found_cache(), cache)
        self.assertEqual(o._add_found([arg(1)], "x", save=False, refresh=False), 0)

    def test_cache_invalidated_on_external_change(self):
        o = Obj()
        cache = o._found_cache()
        o.st["found"].append({"name": "e", "args": arg(2), "kind": "tls", "svc": ""})
        cache2 = o._found_cache()
        self.assertIsNot(cache2, cache)
        self.assertIn(arg(2), cache2["set"])
        o.st["found"] = []
        self.assertIsNot(o._found_cache(), cache2)

    def test_found_limit(self):
        with patch.object(bcw_mod, "FOUND_MAX", 3):
            o = Obj([{"name": "a", "args": arg(10), "kind": "tls", "svc": ""},
                     {"name": "b", "args": arg(11), "kind": "tls", "svc": ""}])
            n = o._add_found([arg(12), arg(13), arg(14)], "x", save=False, refresh=False)
            self.assertEqual(n, 1)
            self.assertEqual(len(o.st["found"]), 3)
            added = [c["args"] for c in o.st["found"]]
            self.assertEqual(added[-1], arg(12))


class EventCap(unittest.TestCase):
    def _obj(self):
        o = Obj()
        o._bcw_cur = ("youtube", "www.youtube.com")   # первый из двух доменов: события не доходят до предложения
        o._bcw_work = {}
        o._bcw_capped = False
        o._bcw_dirty = False
        o._bcw_dirty_svcs = set()
        o._bcw_last_flush = 0.0
        o._bcw_flush = lambda force=False: None
        return o

    @staticmethod
    def _ev(n):
        return {"event": "working", "working": True, "protocol": "HTTPS/TLS1.2",
                "args": arg(n), "median_latency_ms": 10}

    def test_work_dict_capped_per_domain(self):
        o = self._obj()
        with patch.object(bcw_mod, "BCW_WORK_MAX", 2):
            for i in range(4):
                o._bcw_event(self._ev(i))
        work = o._bcw_work["youtube"]["www.youtube.com"]
        self.assertEqual(len(work), 2)
        self.assertEqual(sum("лимит" in s.lower() for s in o.logs), 1)
        self.assertTrue(o._bcw_capped)

    def test_non_tls_and_malformed_events_ignored(self):
        o = self._obj()
        o._bcw_event({"event": "working", "working": True, "protocol": "HTTP", "args": arg(1)})
        o._bcw_event({"event": "working", "working": True, "protocol": "HTTPS/HTTP3",
                      "args": "--payload=quic_initial --lua-desync=fake"})
        o._bcw_event({"event": "working", "working": False, "protocol": "HTTPS/TLS1.2", "args": arg(2)})
        self.assertEqual(o._bcw_work, {})


if __name__ == "__main__":
    unittest.main()
