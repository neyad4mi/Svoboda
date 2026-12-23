import unittest

from . import conftest_path  # noqa: F401
from anti_rkn.core.diagnose import explain_staged, is_bogon


class Bogon(unittest.TestCase):
    def test_bogon(self):
        for ip in ("10.0.0.1", "127.0.0.1", "192.168.1.1", "0.0.0.0", "224.0.0.1", "не-ip"):
            self.assertTrue(is_bogon(ip), ip)
        self.assertFalse(is_bogon("8.8.8.8"))


class Staged(unittest.TestCase):
    def test_ok(self):
        ok, msg = explain_staged("h", {"ip": "1.1.1.1", "real": "ok", "neutral": "ok"})
        self.assertTrue(ok)
        self.assertIn("1.1.1.1", msg)

    def test_no_ip(self):
        self.assertFalse(explain_staged("h", {"ip": None})[0])

    def test_tcp_failure_is_not_dpi(self):
        ok, msg = explain_staged("h", {"ip": "1.1.1.1", "real": "tcp_timeout", "neutral": "tcp_timeout"})
        self.assertFalse(ok)
        self.assertIn("IP-блокировка", msg)

    def test_sni_dpi(self):
        ok, msg = explain_staged("h", {"ip": "1.1.1.1", "real": "tls_reset", "neutral": "ok"})
        self.assertFalse(ok)
        self.assertIn("SNI-DPI", msg)


if __name__ == "__main__":
    unittest.main()
