import unittest

from . import conftest_path  # noqa: F401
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


if __name__ == "__main__":
    unittest.main()
