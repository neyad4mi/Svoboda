import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import conftest_path  # noqa: F401
from anti_rkn import settings
from anti_rkn.constants import DEFAULTS


class Migrate(unittest.TestCase):
    def test_v1_drops_bc_env_and_switches_theme(self):
        d = settings.migrate({"theme": "system", "accent": "#3DAEE9", "bc_env": "X=1", "author": "x", "bcw_take": 9})
        self.assertNotIn("bc_env", d)
        self.assertNotIn("author", d)
        self.assertEqual((d["theme"], d["accent"], d["bcw_take"]), ("aurora", "#a855f7", 3))
        self.assertEqual(d["ver"], settings.SETTINGS_VERSION)

    def test_current_version_untouched(self):
        d = settings.migrate({"ver": 5, "theme": "dark", "bcw_take": 7})
        self.assertEqual((d["theme"], d["bcw_take"]), ("dark", 7))


class LoadSave(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.new, self.old = self.tmp / "new" / "settings.json", self.tmp / "old" / "settings.json"
        p1 = mock.patch.object(settings, "CFG_PATH", self.new)
        p2 = mock.patch.object(settings, "OLD_CFG_PATH", self.old)
        p1.start(), p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def test_defaults_when_nothing_saved(self):
        self.assertEqual(settings.load_settings(), DEFAULTS)

    def test_defaults_not_shared_between_calls(self):
        a = settings.load_settings()
        a["custom"].append("x")
        self.assertEqual(settings.load_settings()["custom"], [])

    def test_roundtrip_atomic_and_private(self):
        st = settings.load_settings()
        st["tgp_port"] = 2000
        settings.save_settings(st)
        self.assertEqual(stat.S_IMODE(self.new.stat().st_mode), 0o600)
        self.assertFalse(self.new.with_suffix(".tmp").exists())
        self.assertEqual(settings.load_settings()["tgp_port"], 2000)

    def test_legacy_file_is_picked_up(self):
        self.old.parent.mkdir(parents=True)
        self.old.write_text(json.dumps({"ver": 5, "interval": 99}), encoding="utf-8")
        self.assertEqual(settings.load_settings()["interval"], 99)

    def test_broken_json_falls_back(self):
        self.new.parent.mkdir(parents=True)
        self.new.write_text("{не json", encoding="utf-8")
        self.assertEqual(settings.load_settings(), DEFAULTS)


if __name__ == "__main__":
    unittest.main()
