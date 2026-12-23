import unittest

from . import conftest_path  # noqa: F401
from anti_rkn.core.strategies import clean_args, extract_args, json_strategies, set_var, strategy_kind


class ExtractArgs(unittest.TestCase):
    def test_strips_filters_and_queue(self):
        line = ("working strategy found for ipv4 discord.com : nfqws2 --qnum=200 "
                "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld --filter-tcp=443")
        self.assertEqual(extract_args(line), "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld")

    def test_no_strategy(self):
        self.assertIsNone(extract_args("ничего похожего"))

    def test_clean_args_drops_lua_init_and_prefix(self):
        raw = ("nfqws2 --lua-init=@x.lua --payload=tls_client_hello "
               "--lua-desync=fake:blob=fake_default_tls:repeats=6 --filter-l7=tls")
        self.assertEqual(clean_args(raw), "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:repeats=6")


class Kind(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(strategy_kind("--payload=quic_initial --lua-desync=fake"), "quic")
        self.assertEqual(strategy_kind("--payload=tls_client_hello"), "tls")
        self.assertIsNone(strategy_kind("--payload=http_req --lua-desync=x"))


class JsonStrategies(unittest.TestCase):
    def test_failed_entries_skipped(self):
        obj = {"results": [
            {"ok": True, "cmd": "nfqws2 --payload=tls_client_hello --lua-desync=multisplit:pos=1"},
            {"ok": False, "cmd": "nfqws2 --payload=tls_client_hello --lua-desync=bad"}]}
        self.assertEqual(json_strategies(obj), ["--payload=tls_client_hello --lua-desync=multisplit:pos=1"])


class SetVar(unittest.TestCase):
    def test_replace_and_append(self):
        self.assertEqual(set_var('A="1"\nB=2\n', "B", "7", quote=False), 'A="1"\nB=7\n')
        self.assertEqual(set_var('A="1"\n', "C", "x"), 'A="1"\nC="x"\n')

    def test_value_with_backslash_is_literal(self):
        self.assertEqual(set_var('A="1"\n', "A", r"\1x"), 'A="\\1x"\n')


if __name__ == "__main__":
    unittest.main()
