import os
import shutil
import subprocess
import tempfile
import unittest

from . import conftest_path  # noqa: F401
from anti_rkn.core import rootrun


@unittest.skipUnless(all(shutil.which(x) for x in ("sh", "mktemp", "sha256sum")), "нужны sh, mktemp, sha256sum")
class RootRunner(unittest.TestCase):
    def setUp(self):
        self.run_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.run_dir, True)

    def argv(self, path, digest):
        return rootrun.pkexec_argv(path, digest, self.run_dir)[1:]       # без pkexec: проверяем саму обёртку

    def test_runs_verified_script_and_cleans_up(self):
        path, digest = rootrun.write_script('echo "привет"\nexit 7\n')
        self.addCleanup(os.unlink, path)
        r = subprocess.run(self.argv(path, digest), capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (7, "привет"))
        self.assertEqual(os.listdir(self.run_dir), [])

    def test_tampered_script_is_refused(self):
        path, digest = rootrun.write_script("echo ok\n")
        self.addCleanup(os.unlink, path)
        with open(path, "a") as f:
            f.write("echo PWNED\n")
        r = subprocess.run(self.argv(path, digest), capture_output=True, text=True)
        self.assertEqual(r.returncode, 126)
        self.assertEqual(r.stdout, "")
        self.assertEqual(os.listdir(self.run_dir), [])

    def test_script_file_is_private(self):
        path, _ = rootrun.write_script("true\n")
        self.addCleanup(os.unlink, path)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_bad_digest_rejected(self):
        with self.assertRaises(ValueError):
            rootrun.pkexec_argv("/tmp/x.sh", "x; rm -rf /")


if __name__ == "__main__":
    unittest.main()
