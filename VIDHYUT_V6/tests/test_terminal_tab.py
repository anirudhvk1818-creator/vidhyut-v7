"""TERMINAL tab: runs commands, keeps cwd/env for the session, masks secrets, can be stopped."""
import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from PyQt6.QtWidgets import QApplication
    from ui.terminal_tab import TerminalTab
except ImportError as exc:                              # pragma: no cover
    raise unittest.SkipTest(f"PyQt6 not available: {exc}")

_app = QApplication.instance() or QApplication([])


def pump(term, seconds=3.0):
    end = time.time() + seconds
    while time.time() < end:
        _app.processEvents()
        if not term.running():
            break
        time.sleep(0.01)
    _app.processEvents()


class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.t = TerminalTab()

    def tearDown(self):
        self.t.shutdown()

    def run_cmd(self, line, wait=3.0):
        self.t.input.setText(line)
        self.t._submit()
        pump(self.t, wait)
        return self.t.out.toPlainText()

    def test_runs_a_command(self):
        self.assertIn("hello-vidhyut", self.run_cmd("echo hello-vidhyut"))

    def test_cd_changes_folder(self):
        target = Path.home()
        self.run_cmd(f'cd "{target}"')
        self.assertEqual(self.t.cwd, target.resolve())
        self.assertIn("cannot find the path", self.run_cmd("cd definitely_missing_folder_xyz"))

    def test_set_variable_and_mask_secrets(self):
        self.run_cmd("set VIDHYUT_TEST_VAR=abc")
        self.assertIn("VIDHYUT_TEST_VAR=abc", self.run_cmd("env"))
        self.run_cmd("set MY_API_KEY=supersecret123")
        text = self.run_cmd("env")
        self.assertIn("MY_API_KEY=********", text)
        self.assertNotIn("supersecret123", text.split("env")[-1])

    def test_stop_kills_running_program(self):
        cmd = "ping -n 30 127.0.0.1" if os.name == "nt" else "sleep 30"
        self.t.input.setText(cmd)
        self.t._submit()
        pump(self.t, 0.4)
        self.assertTrue(self.t.running())
        self.t.stop()
        pump(self.t, 3)
        self.assertFalse(self.t.running())

    def test_clear_and_history(self):
        self.run_cmd("echo one")
        self.assertEqual(self.t.history[-1], "echo one")
        self.run_cmd("cls")
        self.assertEqual(self.t.out.toPlainText().strip(), "")


if __name__ == "__main__":
    unittest.main()
