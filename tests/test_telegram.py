import unittest

from . import conftest_path  # noqa: F401
from anti_rkn.core.telegram import tg_link, tg_parse

SECRET = "ee0123456789abcdef0123456789abcdef"


class TgParse(unittest.TestCase):
    def test_mtproto_links(self):
        text = f"tg://proxy?server=Example.com&port=443&secret={SECRET}\nhttps://t.me/proxy?server=1.2.3.4&port=8443&secret={SECRET}\n"
        self.assertEqual(tg_parse(text, "mtproto"),
                         [("example.com", 443, SECRET), ("1.2.3.4", 8443, SECRET)])

    def test_mtproto_rejects_short_secret_and_bad_port(self):
        text = "tg://proxy?server=a.com&port=443&secret=abc\ntg://proxy?server=b.com&port=99999&secret=" + SECRET
        self.assertEqual(tg_parse(text, "mtproto"), [])

    def test_socks5_plain_and_json(self):
        self.assertEqual(tg_parse("1.2.3.4:1080\nмусор\n", "socks5"), [("1.2.3.4", 1080, "")])
        self.assertEqual(tg_parse('[{"host":"5.6.7.8","port":"1081"}]', "socks5"), [("5.6.7.8", 1081, "")])

    def test_duplicates_removed(self):
        self.assertEqual(len(tg_parse("1.2.3.4:1080\n1.2.3.4:1080\n", "socks5")), 1)

    def test_links(self):
        self.assertEqual(tg_link({"type": "socks5", "host": "h", "port": 1}), "tg://socks?server=h&port=1")
        self.assertTrue(tg_link({"type": "mtproto", "host": "h", "port": 1, "secret": "s"}).endswith("&secret=s"))


if __name__ == "__main__":
    unittest.main()
