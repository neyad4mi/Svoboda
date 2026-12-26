import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import conftest_path  # noqa: F401
from anti_rkn.core import releases
from anti_rkn.core.releases import BCW_BIN, bcw_install_sh, pick_asset, verified_copy_sh

SHA = "a" * 64


class PickAsset(unittest.TestCase):
    def test_prefers_versioned_tarball(self):
        assets = [{"name": "zapret2-openwrt-embedded.tar.gz"}, {"name": "zapret2-v0.3.1.tar.gz"}]
        self.assertEqual(pick_asset(assets)["name"], "zapret2-v0.3.1.tar.gz")

    def test_fallback_skips_openwrt_and_windows(self):
        assets = [{"name": "zapret2-openwrt.tar.gz"}, {"name": "win64.tar.gz"}, {"name": "zapret2-src.tar.gz"}]
        self.assertEqual(pick_asset(assets)["name"], "zapret2-src.tar.gz")

    def test_none(self):
        self.assertIsNone(pick_asset([{"name": "readme.txt"}]))


class VerifiedCopy(unittest.TestCase):
    def test_contains_hash_check_on_root_copy(self):
        s = verified_copy_sh("/tmp/my dir/a.tar.gz", SHA)
        self.assertIn("sha256sum -c -", s)
        self.assertIn(f'echo "{SHA}  $TDI/a.tar.gz"', s)
        self.assertIn("'/tmp/my dir/a.tar.gz'", s)          # путь экранирован

    def test_rejects_non_hex_hash(self):
        for bad in ("", "xyz", SHA + "; rm -rf /", SHA.upper()):
            with self.assertRaises(ValueError):
                verified_copy_sh("/tmp/a", bad)

    def test_bcw_install_uses_verified_copy(self):
        s = bcw_install_sh("/tmp/a.tar.gz", SHA)
        self.assertLess(s.index("sha256sum -c"), s.index("tar -xzf"))
        self.assertIn(BCW_BIN, s)


class FetchBcw(unittest.TestCase):
    NAME = "blockcheckw-linux-x86_64.tar.gz"

    def _fetch(self, sums, data=None, arch="x86_64"):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        data = data if data is not None else b"bcw-archive"
        calls = []

        def fake_download(url, path, timeout=60, limit=200_000_000):
            calls.append((url, limit))
            if url.endswith("SHA256SUMS.txt"):
                Path(path).write_text(sums, encoding="utf-8")
                return hashlib.sha256(sums.encode()).hexdigest()
            Path(path).write_bytes(data)
            return hashlib.sha256(data).hexdigest()

        with mock.patch.object(releases.platform, "machine", return_value=arch), \
                mock.patch.object(releases, "http_download", side_effect=fake_download):
            return releases.fetch_bcw(str(tmp)), calls, data

    def test_matches_sums_and_limits_download(self):
        data = b"bcw-archive"
        sha = hashlib.sha256(data).hexdigest()
        for line in (f"{sha}  {self.NAME}\n", f"{sha.upper()} *{self.NAME}\n"):
            with self.subTest(line=line):
                (path, got), calls, _ = self._fetch(line)
                self.assertEqual(got, sha)
                self.assertTrue(Path(path).exists())
                sums_call = [c for c in calls if c[0].endswith("SHA256SUMS.txt")]
                self.assertEqual(sums_call[0][1], 1_000_000)

    def test_mismatch_or_wrong_name_fails(self):
        data = b"bcw-archive"
        sha = hashlib.sha256(data).hexdigest()
        for sums in (f"{'0' * 64}  {self.NAME}\n",
                     f"{sha}  x{self.NAME}\n",
                     f"{sha}  other.tar.gz\n",
                     ""):
            with self.subTest(sums=sums), self.assertRaises(RuntimeError):
                self._fetch(sums)

    def test_unsupported_arch(self):
        with mock.patch.object(releases.platform, "machine", return_value="mips64"):
            with self.assertRaises(RuntimeError):
                releases.fetch_bcw("/tmp")


if __name__ == "__main__":
    unittest.main()
