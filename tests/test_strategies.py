import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from . import conftest_path  # noqa: F401
from svoboda.core.strategies import (clean_args, env_is_zero, extract_args, json_strategies,
                                      parse_blockcheck2_line, set_var, strategy_kind,
                                      text_strategies)
from svoboda.shell import env_args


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

    def test_json_quotes_and_commas_are_stripped(self):
        line = '{"args": "--payload=tls_client_hello --lua-desync=multisplit:pos=1"}'
        self.assertEqual(extract_args(line), "--payload=tls_client_hello --lua-desync=multisplit:pos=1")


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

    def test_old_strategy_args_with_stats(self):
        obj = {"results": [
            {"strategy_args": ["--lua-init=@x.lua", "--payload=tls_client_hello",
                               "--lua-desync=fake:repeats=2"], "stats": {"successes": 2}},
            {"strategy_args": ["--payload=tls_client_hello", "--lua-desync=bad"],
             "stats": {"successes": 0}}]}
        self.assertEqual(json_strategies(obj),
                         ["--payload=tls_client_hello --lua-desync=fake:repeats=2"])

    def test_scan_report(self):
        obj = {"schema": 2, "outcome": "found", "working": 2, "total": 10,
               "protocols": [{"protocol": "HTTPS/TLS1.2", "total": 5, "strategies": [
                   "nfqws2 --payload=tls_client_hello --lua-desync=multisplit:pos=1"]}],
               "strategies": [
                   {"protocol": "HTTPS/TLS1.2",
                    "args": "--payload=tls_client_hello --lua-desync=fake:repeats=2", "coverage": 1}]}
        self.assertEqual(json_strategies(obj), [
            "--payload=tls_client_hello --lua-desync=multisplit:pos=1",
            "--payload=tls_client_hello --lua-desync=fake:repeats=2"])

    def test_check_report_skips_not_working_and_keeps_counter(self):
        obj = {"schema": 2, "outcome": "found", "working": 1, "total": 2,
               "strategies": [
                   {"protocol": "HTTPS/TLS1.2", "args": "--payload=tls_client_hello --lua-desync=ok1",
                    "working": True, "observed": "Bytes", "admits": ["Good"], "median_latency_ms": 120},
                   {"protocol": "HTTPS/TLS1.2", "args": "--payload=tls_client_hello --lua-desync=bad1",
                    "working": False, "observed": "NoConnect", "admits": ["Mirage"]}]}
        self.assertEqual(json_strategies(obj),
                         ["--payload=tls_client_hello --lua-desync=ok1"])

    def test_universal_report(self):
        obj = {"protocols": [{"protocol": "HTTPS/TLS1.2", "strategies": [
                   {"args": "--payload=tls_client_hello --lua-desync=u1", "coverage": 3}]}],
               "strategies": [{"protocol": "HTTPS/TLS1.2",
                               "args": "--payload=tls_client_hello --lua-desync=u2", "coverage": 2}]}
        self.assertEqual(json_strategies(obj), [
            "--payload=tls_client_hello --lua-desync=u1",
            "--payload=tls_client_hello --lua-desync=u2"])

    def test_outcomes_do_not_discard_working_rows(self):
        for outcome in ("nothing_works", "censored", "broken", "not_blocked"):
            with self.subTest(outcome=outcome):
                obj = {"outcome": outcome, "working": 1,
                       "strategies": [
                           {"args": "--payload=tls_client_hello --lua-desync=ok",
                            "working": True},
                           {"args": "--payload=tls_client_hello --lua-desync=bad",
                            "working": False}]}
                self.assertEqual(json_strategies(obj),
                                 ["--payload=tls_client_hello --lua-desync=ok"])

    def test_deadline_report_keeps_partial_strategies(self):
        obj = {"outcome": "found", "stopped_at": "deadline", "working": 1, "total": 2,
               "strategies": [
                   {"args": "--payload=tls_client_hello --lua-desync=partial",
                    "working": True},
                   {"args": "--payload=tls_client_hello --lua-desync=bad",
                    "working": False}]}
        self.assertEqual(json_strategies(obj),
                         ["--payload=tls_client_hello --lua-desync=partial"])
        self.assertEqual(json_strategies({"outcome": "censored", "limit": "deadline",
                                          "strategies": []}), [])

    def test_text_fallback_parses_json_report_regardless_of_outcome(self):
        raw = ('{"outcome": "censored", "limit": "deadline", "strategies": ['
               '{"args": "--payload=tls_client_hello --lua-desync=x", "working": true},'
               '{"args": "--payload=tls_client_hello --lua-desync=y", "working": false}]}')
        self.assertEqual(text_strategies(raw),
                         ["--payload=tls_client_hello --lua-desync=x"])

    def test_text_fallback_keeps_strategy_when_outcome_word_in_header(self):
        raw = "\n".join([
            "Summary for discord.com — outcome: not_blocked",
            "not_blocked check: nfqws2 --payload=tls_client_hello --lua-desync=good2",
            "outcome: not_blocked nfqws2 --payload=tls_client_hello --lua-desync=nb",
            "outcome: censored",
            "outcome: nothing_works",
        ])
        self.assertEqual(text_strategies(raw),
                         ["--payload=tls_client_hello --lua-desync=good2"])

    def test_flat_stream_event(self):
        ev = ('{"event":"working","protocol":"HTTPS/TLS1.2",'
              '"args":"--payload=tls_client_hello --lua-desync=s1","working":true,"passes_ok":3}')
        self.assertEqual(json_strategies([ev]), ["--payload=tls_client_hello --lua-desync=s1"])
        progress = json_strategies(["{\"event\":\"progress\",\"phase\":\"scan\",\"done\":1,\"total\":2}"])
        self.assertEqual(progress, [])

    def test_text_fallback_skips_failures(self):
        raw = '\n'.join([
            '{"working": false, "args": "--payload=tls_client_hello --lua-desync=bad"}',
            'test failed: nfqws2 --payload=tls_client_hello --lua-desync=bad1',
            'outcome: not_blocked nfqws2 --payload=tls_client_hello --lua-desync=nb',
            '{"args": "--payload=tls_client_hello --lua-desync=good1"}',
            '✗ nfqws2 --payload=tls_client_hello --lua-desync=bad2',
        ])
        self.assertEqual(text_strategies(raw),
                         ["--payload=tls_client_hello --lua-desync=good1"])


class Blockcheck2Parser(unittest.TestCase):
    ARGS = "--payload=tls_client_hello --lua-desync=multisplit:pos=1"

    def test_found_line(self):
        ln = (f"!!!!! curl_test_https_tls12: working strategy found for ipv4 discord.com : "
              f"nfqws2 {self.ARGS} !!!!!")
        self.assertEqual(parse_blockcheck2_line(ln),
                         ("curl_test_https_tls12", "discord.com", "tls", self.ARGS))

    def test_summary_line(self):
        ln = f"curl_test_https_tls13 ipv4 discord.com : nfqws2 {self.ARGS}"
        self.assertEqual(parse_blockcheck2_line(ln),
                         ("curl_test_https_tls13", "discord.com", "tls", self.ARGS))

    def test_http3_is_kept_as_quic(self):
        qargs = "--payload=quic_initial --lua-desync=fake:blob=fake_default_quic"
        for ln in (f"!!!!! curl_test_http3: working strategy found for ipv4 www.youtube.com : nfqws2 {qargs} !!!!!",
                   f"curl_test_http3 ipv4 www.youtube.com : nfqws2 {qargs}"):
            with self.subTest(ln=ln):
                self.assertEqual(parse_blockcheck2_line(ln),
                                 ("curl_test_http3", "www.youtube.com", "quic", qargs))

    def test_plain_http_and_non_results_are_ignored(self):
        for ln in (
            "!!!!! curl_test_http: working strategy found for ipv4 discord.com : nfqws2 --payload=http_req --lua-desync=x !!!!!",
            "curl_test_http ipv4 discord.com : nfqws2 --payload=http_req --lua-desync=x",
            f"- curl_test_https_tls12 ipv4 discord.com : nfqws2 {self.ARGS}",
            "curl_test_https_tls12 ipv4 discord.com : working without bypass",
            "curl_test_https_tls12 ipv4 discord.com : not working",
            "test aborted, no reason to continue...",
            "",
        ):
            with self.subTest(ln=ln):
                self.assertIsNone(parse_blockcheck2_line(ln))


class EnvZero(unittest.TestCase):
    def test_zero_forms(self):
        for env, name in (('ENABLE_HTTPS_TLS13="0" ENABLE_HTTP3=1', "ENABLE_HTTPS_TLS13"),
                          ("ENABLE_HTTP3='0'", "ENABLE_HTTP3"),
                          ("ENABLE_HTTP3=0", "ENABLE_HTTP3"),
                          ("A=1 ENABLE_HTTP3=0", "ENABLE_HTTP3")):
            with self.subTest(env=env):
                self.assertTrue(env_is_zero(env, name))

    def test_not_zero_and_prefix_names(self):
        self.assertFalse(env_is_zero('ENABLE_HTTP3="1"', "ENABLE_HTTP3"))
        self.assertFalse(env_is_zero('ENABLE_HTTP3="00"', "ENABLE_HTTP3"))
        self.assertFalse(env_is_zero("X_ENABLE_HTTP3=0", "ENABLE_HTTP3"))
        self.assertFalse(env_is_zero("", "ENABLE_HTTP3"))


class SetVar(unittest.TestCase):
    def test_replace_and_append(self):
        self.assertEqual(set_var('A="1"\nB=2\n', "B", "7", quote=False), 'A="1"\nB=7\n')
        self.assertEqual(set_var('A="1"\n', "C", "x"), 'A="1"\nC="x"\n')

    def test_value_with_backslash_is_literal(self):
        self.assertEqual(set_var('A="1"\n', "A", r"\1x"), 'A="\\1x"\n')

    def test_shell_metacharacters_are_escaped(self):
        self.assertEqual(set_var('A="1"\n', "A", "$(id) `id` \"q\" \\"),
                         'A="\\$(id) \\`id\\` \\\"q\\\" \\\\"\n')

    @unittest.skipUnless(shutil.which("bash"), "нет bash")
    def test_sourced_values_roundtrip(self):
        vals = ["$(touch /tmp/svoboda-pwn)", "`id`", 'a"b', r"\1x", "x\\", "$HOME", "a\nb", "\\$(id)"]
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        for i, val in enumerate(vals):
            with self.subTest(val=val):
                p = tmp / f"cfg{i}"
                p.write_text(set_var("", "A", val), encoding="utf-8")
                r = subprocess.run(["bash", "-c", 'source "$1"; printf "%s" "$A"', "_", str(p)],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout, val)


class EnvArgs(unittest.TestCase):
    def test_default_env_quoting(self):
        self.assertEqual(env_args("IPVS=4 ENABLE_HTTP=0 SCANLEVEL=standard"),
                         "IPVS=4 ENABLE_HTTP=0 SCANLEVEL=standard")

    @unittest.skipUnless(shutil.which("bash"), "нет bash")
    def test_dangerous_values_do_not_execute(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        marker = tmp / "pwn"
        spec = f"FOO=$(touch${{IFS}}{marker}) BAR=`touch${{IFS}}{marker}`"
        a = env_args(spec)
        r = subprocess.run(["bash", "-c", f"export {a}; printf '%s|%s' \"$FOO\" \"$BAR\""],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, f"$(touch${{IFS}}{marker})|`touch${{IFS}}{marker}`")
        self.assertFalse(marker.exists())

    def test_rejects_injection_tokens(self):
        for bad in ("X=1; touch /tmp/x", "rm -rf /", "A=1 B", "=x"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                env_args(bad)

    def test_empty(self):
        self.assertEqual(env_args(""), "")
        self.assertEqual(env_args("   "), "")


if __name__ == "__main__":
    unittest.main()
