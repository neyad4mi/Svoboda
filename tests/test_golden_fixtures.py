"""Golden-фикстуры внешних форматов blockcheckw и blockcheck2.

Фикстуры лежат в tests/fixtures/ и повторяют реальные отчёты/строки вывода:
- blockcheckw v0.12.1: ScanReport, CheckReport, UniversalReport, --stream ndjson;
- старый JSON-отчёт blockcheckw (results[].ok / strategy_args + stats.successes);
- вывод blockcheck2.sh (сообщения о находках, итоговые строки report_print, служебные строки).
"""
import json
import unittest
from pathlib import Path

from . import conftest_path  # noqa: F401
from anti_rkn.core.strategies import (clean_args, json_strategies, parse_blockcheck2_line,
                                      strategy_kind, text_strategies)

FIX = Path(__file__).resolve().parent / "fixtures"


def _json(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


class BlockcheckwFixtures(unittest.TestCase):
    def test_scan_report(self):
        self.assertEqual(json_strategies(_json("blockcheckw_v0121_scan_report.json")), [
            "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld",
            "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:repeats=6",
        ])

    def test_check_report_only_working(self):
        self.assertEqual(json_strategies(_json("blockcheckw_v0121_check_report.json")), [
            "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld",
            "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:repeats=6",
        ])

    def test_universal_report(self):
        self.assertEqual(json_strategies(_json("blockcheckw_v0121_universal_report.json")), [
            "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld",
            "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:repeats=6",
            "--payload=tls_client_hello --lua-desync=split2",
        ])

    def test_old_report(self):
        self.assertEqual(json_strategies(_json("blockcheckw_old_report.json")), [
            "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld",
            "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:repeats=6",
        ])

    def test_stream_ndjson(self):
        lines = [json.loads(ln) for ln in
                 (FIX / "blockcheckw_v0121_stream.ndjson").read_text(encoding="utf-8").splitlines()
                 if ln.strip()]
        events = [e["event"] for e in lines]
        self.assertEqual(events, ["progress", "working", "working", "working", "progress", "neighbours"])
        # progress/neighbours не содержат стратегий
        self.assertEqual(json_strategies([e for e in lines if e["event"] == "progress"]), [])
        self.assertEqual(json_strategies([e for e in lines if e["event"] == "neighbours"]), [])
        # из working берутся только TLS (HTTP отбрасывается по kind при добавлении в список)
        working = [e for e in lines if e["event"] == "working"]
        tls = [clean_args(e["args"]) for e in working if strategy_kind(e["args"]) == "tls"]
        self.assertEqual(tls, [
            "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld",
            "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:repeats=6",
        ])

    def test_stream_lines_through_text_fallback(self):
        raw = (FIX / "blockcheckw_v0121_stream.ndjson").read_text(encoding="utf-8")
        got = text_strategies(raw)
        self.assertIn("--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld", got)


class Blockcheck2Fixture(unittest.TestCase):
    def _parse(self):
        raw = (FIX / "blockcheck2_output.txt").read_text(encoding="utf-8")
        out = []
        for ln in raw.splitlines():
            p = parse_blockcheck2_line(ln)
            if p:
                test, dom, kind, args = p
                out.append((test, dom, kind, clean_args(args)))
        return out

    def test_only_real_findings(self):
        got = self._parse()
        self.assertEqual(got, [
            ("curl_test_https_tls12", "discord.com", "tls",
             "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld"),
            ("curl_test_https_tls12", "discord.com", "tls",
             "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:repeats=6"),
            ("curl_test_http3", "www.youtube.com", "quic",
             "--payload=quic_initial --lua-desync=fake:blob=fake_default_quic"),
            ("curl_test_https_tls12", "discord.com", "tls",
             "--payload=tls_client_hello --lua-desync=multisplit:pos=1,midsld"),
            ("curl_test_https_tls13", "discord.com", "tls",
             "--payload=tls_client_hello --lua-desync=fake:blob=fake_default_tls:repeats=6"),
            ("curl_test_http3", "www.youtube.com", "quic",
             "--payload=quic_initial --lua-desync=fake:blob=fake_default_quic"),
        ])

    def test_not_working_summary_with_daemon_name(self):
        self.assertIsNone(parse_blockcheck2_line(
            "curl_test_https_tls12 ipv4 discord.com : nfqws2 not working"))
        self.assertIsNone(parse_blockcheck2_line(
            "curl_test_http3 ipv4 www.youtube.com : nfqws2 not working"))


if __name__ == "__main__":
    unittest.main()
