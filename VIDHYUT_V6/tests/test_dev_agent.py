"""Tests for the Dev Agent core (pure Python, no Qt)."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import config                                   # noqa: E402
from core.dev_agent import backup, engine, safety, scaffold, scanner, tree   # noqa: E402

YES = lambda action, fields, note="": True                  # noqa: E731
NO = lambda action, fields, note="": False                  # noqa: E731


class DevAgentTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="vdev_")).resolve()
        self._bk = backup.BACKUP_ROOT
        backup.BACKUP_ROOT = Path(tempfile.mkdtemp(prefix="vbk_"))
        config._load().update(dev_auto_fix=True, dev_auto_tests=True, dev_git=False)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(backup.BACKUP_ROOT, ignore_errors=True)
        backup.BACKUP_ROOT = self._bk

    def w(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    # ---------------- safety
    def test_path_escape_blocked(self):
        for bad in ("../x.py", "/etc/passwd", "a/../../x"):
            with self.assertRaises(safety.SafetyError):
                safety.resolve(self.root, bad)

    def test_secret_files_blocked(self):
        for name in (".env", "creds/client_secret_1.json", "id_rsa", "server.pem", "tokens/a.json"):
            self.assertTrue(safety.is_secret_path(name), name)
        self.assertFalse(safety.is_secret_path(".env.example"))
        r = engine.apply_changes(self.root, {".env": "A=1"}, "x", YES)
        self.assertFalse(r.ok)
        self.assertIn("BLOCKED", r.message)

    def test_system_and_broad_workspace_refused(self):
        self.assertIsNotNone(safety.workspace_problem(Path.home()))
        self.assertIsNotNone(safety.workspace_problem(Path("/")))
        self.assertIsNotNone(safety.workspace_problem(Path("/usr/lib")))
        self.assertIsNotNone(safety.workspace_problem(config.DATA_DIR))
        self.assertIsNone(safety.workspace_problem(self.root))

    def test_secret_value_in_file_cannot_be_removed_or_redacted_back(self):
        key = "AIza" + "a" * 35
        self.w("cfg.py", f'API = "{key}"\nprint(1)\n')
        r = engine.apply_changes(self.root, {"cfg.py": 'API = "x"\nprint(2)\n'}, "edit", YES)
        self.assertFalse(r.ok)
        r = engine.apply_changes(self.root, {"cfg.py": 'API = "[REDACTED]"\n'}, "edit", YES)
        self.assertFalse(r.ok)
        self.assertNotIn(key, safety.redact(f'API = "{key}"'))
        # targeted edit keeps the key intact
        r = engine.replace_in_file(self.root, "cfg.py", "print(1)", "print(2)", "tweak", YES)
        self.assertTrue(r.ok, r.message)
        self.assertIn(key, (self.root / "cfg.py").read_text())

    def test_binary_and_script_types(self):
        self.assertFalse(engine.apply_changes(self.root, {"a.exe": "x"}, "x", YES).ok)
        self.assertFalse(engine.apply_changes(self.root, {"a.bat": "echo hi"}, "x", NO).ok)   # approval mandatory -> denied
        self.assertTrue(engine.apply_changes(self.root, {"a.bat": "echo hi"}, "x", YES, run_tests=False).ok)

    def test_core_files_always_need_approval(self):
        self.w("main.py", "print(1)\n")
        self.w("core/approvals.py", "x = 1\n")
        asked = []

        def spy(a, f, n=""):
            asked.append(n)
            return False
        r = engine.apply_changes(self.root, {"core/approvals.py": "x = 2\n"}, "tweak", spy, fix_error=True, trusted=True)
        self.assertFalse(r.ok)
        self.assertTrue(asked and "core automation" in asked[0])
        self.assertEqual((self.root / "core/approvals.py").read_text(), "x = 1\n")

    # ---------------- transaction / rollback
    def test_new_file_needs_no_approval(self):
        r = engine.apply_changes(self.root, {"hello.py": "print('hi')\n"}, "new", NO, run_tests=False)
        self.assertTrue(r.ok, r.message)

    def test_overwrite_needs_approval_and_denial_changes_nothing(self):
        self.w("a.py", "x = 1\n")
        r = engine.apply_changes(self.root, {"a.py": "x = 2\n"}, "edit", NO, run_tests=False)
        self.assertFalse(r.ok)
        self.assertEqual((self.root / "a.py").read_text(), "x = 1\n")

    def test_syntax_error_change_rolled_back(self):
        self.w("a.py", "x = 1\n")
        r = engine.apply_changes(self.root, {"a.py": "def broken(:\n"}, "edit", YES, run_tests=False)
        self.assertFalse(r.ok)
        self.assertTrue(r.rolled_back)
        self.assertEqual((self.root / "a.py").read_text(), "x = 1\n")

    def test_failing_tests_roll_back_new_file_too(self):
        self.w("calc.py", "def add(a, b):\n    return a + b\n")
        self.w("tests/test_calc.py", "import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(1, 2), 3)\n")
        r = engine.apply_changes(self.root, {"calc.py": "def add(a, b):\n    return a - b\n"}, "oops", YES)
        self.assertFalse(r.ok)
        self.assertTrue(r.rolled_back, r.message)
        self.assertIn("return a + b", (self.root / "calc.py").read_text())
        good = engine.apply_changes(self.root, {"calc.py": "def add(a, b):\n    return b + a\n"}, "ok", YES)
        self.assertTrue(good.ok, good.message)
        self.assertIn("Tests: PASS", good.message)

    def test_manual_rollback_removes_new_and_restores_old(self):
        self.w("a.py", "x = 1\n")
        r = engine.apply_changes(self.root, {"a.py": "x = 2\n", "pkg/new.py": "y = 1\n"}, "two", YES, run_tests=False)
        self.assertTrue(r.ok)
        ok, _ = backup.restore(r.backup_id, self.root)
        self.assertTrue(ok)
        self.assertEqual((self.root / "a.py").read_text(), "x = 1\n")
        self.assertFalse((self.root / "pkg").exists())

    # ---------------- auto fix on error (no approval)
    def test_fix_error_flag_only_works_on_really_broken_file(self):
        self.w("ok.py", "x = 1\n")
        self.w("bad.py", "def f(:\n    pass\n")
        r = engine.apply_changes(self.root, {"ok.py": "x = 5\n"}, "fake fix", NO, fix_error=True, run_tests=False)
        self.assertFalse(r.ok)                                   # healthy file -> still needs approval
        r = engine.apply_changes(self.root, {"bad.py": "def f():\n    pass\n"}, "fix", NO, fix_error=True, run_tests=False)
        self.assertTrue(r.ok, r.message)                         # broken file -> auto-fixed without asking

    def test_auto_fix_cleanups(self):
        self.w("m.py", "def f(x):\n    try:\n        return x == None\n    except:\n        return 0\n")
        out = engine.auto_fix(self.root, NO)
        text = (self.root / "m.py").read_text()
        self.assertIn("x is None", text)
        self.assertIn("except Exception:", text)
        self.assertIn("DONE", out)

    # ---------------- scanner / tree / scaffold
    def test_scanner_finds_issues(self):
        self.w("a.py", "import os\ndef f(a=[]):\n    pass\ndef f():\n    pass\n")
        self.w("b.json", "{bad json}")
        codes = {i.code for i in scanner.scan_project(self.root).issues}
        self.assertTrue({"W-MUTABLE-DEFAULT", "W-DUP-DEF", "I-UNUSED-IMPORT", "E-JSON"} <= codes, codes)

    def test_scaffold_every_language_and_python_project_runs(self):
        for lang in scaffold.languages_available():
            files, slug = scaffold.files_for(lang, "Demo")
            self.assertTrue(files, lang)
        files, _ = scaffold.files_for("python", "Calc App")
        r = engine.apply_changes(self.root, files, "scaffold", NO)
        self.assertTrue(r.ok, r.message)
        self.assertIn("Tests: PASS", r.message)
        self.assertIn("calc-app/", tree.render(self.root))


if __name__ == "__main__":
    unittest.main()
