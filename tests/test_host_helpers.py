"""Хелперы выполнения команд на хосте и работы с путями (в том числе в Flatpak)."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import conftest_path  # noqa: F401
from anti_rkn import shell


class HostHelpers(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_non_flatpak_paths_and_write(self):
        with mock.patch.object(shell, "in_flatpak", return_value=False):
            p = self.tmp / "sub" / "f.txt"
            self.assertFalse(shell.host_path_exists(p))
            shell.host_write(p, "привет\n", mode=0o600)
            self.assertTrue(shell.host_path_exists(p))
            self.assertEqual(shell.host_read(p), "привет\n")
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            self.assertTrue(shell.host_tool("sh"))
            self.assertFalse(shell.host_tool("anti-rkn-no-such-tool-xyz"))

    def test_host_argv_prepends_spawn_only_in_flatpak(self):
        with mock.patch.object(shell, "in_flatpak", return_value=False):
            self.assertEqual(shell.host_argv(["id"]), ["id"])
        with mock.patch.object(shell, "in_flatpak", return_value=True), \
                mock.patch.object(shell.shutil, "which", return_value="/usr/bin/flatpak-spawn"):
            self.assertEqual(shell.host_argv(["id"]), ["/usr/bin/flatpak-spawn", "--host", "id"])

    def test_host_which(self):
        with mock.patch.object(shell, "in_flatpak", return_value=False):
            self.assertIsNotNone(shell.host_which("sh"))
            self.assertIsNone(shell.host_which("anti-rkn-no-such-tool-xyz"))
        with mock.patch.object(shell, "in_flatpak", return_value=True), \
                mock.patch.object(shell, "hsh", return_value=(0, "/usr/local/bin/blockcheckw")):
            self.assertEqual(shell.host_which("blockcheckw"), "/usr/local/bin/blockcheckw")
            self.assertTrue(shell.host_tool("blockcheckw"))
        with mock.patch.object(shell, "in_flatpak", return_value=True), \
                mock.patch.object(shell, "hsh", return_value=(0, "")):
            self.assertIsNone(shell.host_which("nft"))
            self.assertFalse(shell.host_tool("nft"))

    def test_host_run_returns_rc_out_err(self):
        with mock.patch.object(shell, "in_flatpak", return_value=False):
            rc, out, err = shell.host_run(["sh", "-c", "echo o; echo e >&2; exit 3"])
            self.assertEqual((rc, out.strip(), err.strip()), (3, "o", "e"))
            self.assertEqual(shell.hsh(["sh", "-c", "echo x"])[1], "x")

    def test_flatpak_host_write_uses_spawn(self):
        p = self.tmp / "f"
        fake = mock.Mock(returncode=0, stderr="")
        with mock.patch.object(shell, "in_flatpak", return_value=True), \
                mock.patch.object(shell, "host_argv", side_effect=lambda a: ["spawn", "--host"] + a), \
                mock.patch.object(shell.subprocess, "run", return_value=fake) as run:
            shell.host_write(p, "txt", mode=0o600)
        argv = run.call_args.args[0]
        self.assertEqual(argv[:2], ["spawn", "--host"])
        self.assertEqual(argv[-1], "600")
        self.assertIn(str(p), argv)
        self.assertEqual(run.call_args.kwargs["input"], "txt")

    def test_flatpak_host_write_error_raises(self):
        fake = mock.Mock(returncode=1, stderr="диск переполнен")
        with mock.patch.object(shell, "in_flatpak", return_value=True), \
                mock.patch.object(shell, "host_argv", side_effect=lambda a: ["spawn"] + a), \
                mock.patch.object(shell.subprocess, "run", return_value=fake):
            with self.assertRaises(OSError):
                shell.host_write(self.tmp / "f", "x")

    def test_paths_flatpak_tgp_unit(self):
        import anti_rkn.paths as paths
        with mock.patch.object(paths, "in_flatpak", return_value=True):
            unit = paths._tgp_unit()
            self.assertEqual(unit, Path.home() / ".config" / "systemd" / "user"
                             / "anti-rkn-tg-proxy.service")
        with mock.patch.object(paths, "in_flatpak", return_value=False):
            unit = paths._tgp_unit()
            self.assertEqual(unit, paths._CONFIG_HOME / "systemd" / "user"
                             / "anti-rkn-tg-proxy.service")

    def test_prepare_runtime_sets_tmpdir_in_flatpak(self):
        import anti_rkn.paths as paths
        data = self.tmp / "data"
        with mock.patch.object(paths, "in_flatpak", return_value=True), \
                mock.patch.object(paths, "DATA_DIR", data), \
                mock.patch.dict(os.environ, {}, clear=False):
            paths.prepare_runtime()
            self.assertEqual(os.environ.get("TMPDIR"), str(data / "tmp"))
            self.assertTrue((data / "tmp").is_dir())
        os.environ.pop("TMPDIR", None)


if __name__ == "__main__":
    unittest.main()
