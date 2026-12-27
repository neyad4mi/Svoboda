"""Shell-фрагменты, которые GUI вставляет в root-скрипты, должны быть синтаксически корректны."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from . import conftest_path  # noqa: F401
from svoboda.core import scripts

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
        self.assertIn('check --from-file "$TD/s$3.json" -d "$2" --take @TAKE@ --passes @PASSES@ --dns "$DNSM" $DLC', loop)
        scan = next(ln for ln in loop.splitlines() if "--auto scan" in ln)
        check = next(ln for ln in loop.splitlines() if "--auto check" in ln)
        self.assertIn('scan -d "$2" -p @PROTOS@ --dns "$DNSM" $STO', scan)
        self.assertNotIn("deadline", scan)
        self.assertNotIn("$DL", scan)
        self.assertIn("$DLC", check)
        self.assertNotIn("$DL ", check)
        # --deadline/--timeout — флаги подкоманд: проверяются в их собственных --help
        self.assertIn('"$BCW" check --help', loop)
        self.assertIn('"$BCW" scan --help', loop)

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
            "import svoboda.constants, svoboda.paths, svoboda.shell, svoboda.net, svoboda.settings, svoboda.about\n"
            "import svoboda.core.state, svoboda.core.scripts, svoboda.core.diagnose, svoboda.core.releases\n"
            "import svoboda.core.strategies, svoboda.core.telegram, svoboda.core.tgproxy, svoboda.core.rootrun\n"
            "import svoboda.core.report\n")
        r = subprocess.run(["python3", "-c", code], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
