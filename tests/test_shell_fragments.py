"""Shell-фрагменты, которые GUI вставляет в root-скрипты, должны быть синтаксически корректны."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from . import conftest_path  # noqa: F401
from anti_rkn.core import scripts

SHELL = shutil.which("bash") or shutil.which("sh")


@unittest.skipUnless(SHELL, "нет bash/sh")
class Syntax(unittest.TestCase):
    def test_fragments_parse(self):
        for name in ("PREFLIGHT_FULL", "PREFLIGHT_LIGHT", "POST_BASE", "BCW_LOOP", "BC_LOOP"):
            with self.subTest(name):
                with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False, encoding="utf-8") as f:
                    f.write(getattr(scripts, name))
                self.addCleanup(Path(f.name).unlink)
                r = subprocess.run([SHELL, "-n", f.name], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)


class Loops(unittest.TestCase):
    def test_skip_and_stop_are_distinguished(self):
        self.assertIn("BCW_SKIPPING", scripts.BCW_LOOP)
        self.assertIn("BC_SKIPPING", scripts.BC_LOOP)

    def test_deadline_is_passed_to_check_only(self):
        loop = scripts.BCW_LOOP
        self.assertIn('check -d "$2" --take @TAKE@ --passes @PASSES@ --dns "$DNSM" $DL', loop)
        self.assertNotIn('scan -d "$2" -p @PROTOS@ --dns "$DNSM" $DL', loop)

    def test_tail_pid_is_guarded(self):
        self.assertIn('[ -n "${TP:-}" ]', scripts.BCW_LOOP)
        self.assertNotIn("kill $TP", scripts.BCW_LOOP)


class Layering(unittest.TestCase):
    def test_core_does_not_import_qt(self):
        """Логика (core, settings, net, ...) не должна тянуть Qt — иначе её нельзя тестировать без GUI."""
        code = (
            "import sys\n"
            "for m in ('PySide6', 'PyQt6'): sys.modules[m] = None\n"
            f"sys.path.insert(0, {str(Path(conftest_path.__file__).resolve().parents[1] / 'src')!r})\n"
            "import anti_rkn.constants, anti_rkn.paths, anti_rkn.shell, anti_rkn.net, anti_rkn.settings, anti_rkn.about\n"
            "import anti_rkn.core.state, anti_rkn.core.scripts, anti_rkn.core.diagnose, anti_rkn.core.releases\n"
            "import anti_rkn.core.strategies, anti_rkn.core.telegram, anti_rkn.core.tgproxy, anti_rkn.core.rootrun\n"
            "import anti_rkn.core.report\n")
        r = subprocess.run(["python3", "-c", code], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
