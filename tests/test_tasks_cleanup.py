"""Уборка временных ресурсов GUI (RootTasksMixin): трекинг, удаление, аварийная очистка."""

import os
import unittest
from pathlib import Path

from . import conftest_path  # noqa: F401
from anti_rkn.ui.tasks import RootTasksMixin


def make_mixin():
    """Экземпляр без Qt-окна: проверяются только файловые helper-методы."""
    obj = RootTasksMixin.__new__(RootTasksMixin)
    obj._temp_paths = set()
    obj._stopdir = None
    obj._bcw_tmp = None
    obj.tmpdl = None
    obj._script = None
    obj._bc_running = True
    obj.busy = False
    obj.killed = []
    obj._kill_root = lambda extra="": obj.killed.append(extra)
    return obj


class TempHelpers(unittest.TestCase):
    def test_mkstemp_tracked_and_drop(self):
        o = make_mixin()
        fd, p = o._mkstemp("anti-rkn-test-", ".tmp")
        with os.fdopen(fd, "w") as f:
            f.write("x")
        self.assertTrue(Path(p).exists())
        self.assertIn(p, o._temp_paths)
        o._drop_tmp(p)
        self.assertFalse(Path(p).exists())
        self.assertNotIn(p, o._temp_paths)

    def test_mkdtemp_tracked_and_drop(self):
        o = make_mixin()
        d = o._mkdtemp("anti-rkn-test-")
        (Path(d) / "f").write_text("x", encoding="utf-8")
        self.assertIn(d, o._temp_paths)
        o._drop_tmp(d)
        self.assertFalse(Path(d).exists())
        self.assertNotIn(d, o._temp_paths)

    def test_drop_missing_is_safe(self):
        o = make_mixin()
        o._drop_tmp("/nonexistent/anti-rkn-test-xyz")
        o._forget_tmp(None)
        o._track_tmp(None)
        self.assertEqual(o._temp_paths, set())

    def test_cleanup_idle_removes_all_and_resets(self):
        o = make_mixin()
        sd = o._mkdtemp("anti-rkn-stop-")
        o._stopdir = sd
        o._bcw_tmp = o._mkdtemp("zapret2-bcw-")
        o.tmpdl = o._mkdtemp("zapret2-dl-")
        fd, sp = o._mkstemp("anti-rkn-")
        os.close(fd)
        o._script = sp
        o.busy = False
        o._cleanup_temps()
        self.assertEqual(o.killed, [])
        self.assertFalse(Path(sd).exists())
        self.assertFalse(Path(o._bcw_tmp or "/nonexistent").exists())
        self.assertFalse(Path(o.tmpdl or "/nonexistent").exists())
        self.assertEqual(o._temp_paths, set())
        self.assertIsNone(o._stopdir)
        self.assertIsNone(o._bcw_tmp)
        self.assertIsNone(o.tmpdl)
        self.assertIsNone(o._script)
        self.assertFalse(o._bc_running)
        self.assertFalse(o.busy)

    def test_cleanup_busy_stops_root_and_keeps_stopdir_for_it(self):
        o = make_mixin()
        sd = o._mkdtemp("anti-rkn-stop-")
        o._stopdir = sd
        fd, other = o._mkstemp("anti-rkn-")
        os.close(fd)
        o.busy = True
        o._cleanup_temps()
        # root-скрипту дают шанс корректно завершиться: stop/skip созданы, stopdir не удалён нами
        self.assertTrue((Path(sd) / "stop").exists())
        self.assertTrue((Path(sd) / "skip").exists())
        self.assertTrue(Path(sd).exists())
        self.assertEqual(len(o.killed), 1)
        self.assertIn("rm -rf", o.killed[0])
        self.assertIn(sd, o.killed[0])
        # обычные временные файлы всё равно удаляются
        self.assertFalse(Path(other).exists())
        self.assertEqual(o._temp_paths, set())
        self.assertIsNone(o._stopdir)
        self.assertFalse(o.busy)
        # второй вызов (aboutToQuit после quit_app) ничего не делает
        o._cleanup_temps()
        self.assertEqual(len(o.killed), 1)

    def test_cleanup_busy_without_stopdir(self):
        o = make_mixin()
        o.busy = True
        o._cleanup_temps()
        self.assertEqual(o.killed, [""])


if __name__ == "__main__":
    unittest.main()
