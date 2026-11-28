import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.dev_agent import self_updater


class SelfUpdaterTests(unittest.TestCase):
    def test_status_reports_source_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'main.py').write_text('print(1)', encoding='utf-8')
            (root / 'assets').mkdir()
            text = self_updater.status(root)
            self.assertIn('main.py present: True', text)
            self.assertIn('assets folder present: True', text)

    def test_handoff_waits_for_app_and_has_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            helper = base / 'update.cmd'
            self_updater._write_handoff(helper, 1234, base / 'VIDHYUT', base / 'stage', base / 'backup')
            text = helper.read_text(encoding='utf-8')
            self.assertIn('tasklist', text)
            self.assertIn('move "%INSTALL%" "%BACKUP%"', text)
            self.assertIn(':rollback', text)
            self.assertIn('Start-Process', text)

    @unittest.skipIf(sys.platform == 'win32', 'Non-Windows guard is tested on non-Windows hosts')
    def test_build_refuses_non_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self_updater.build_and_schedule(Path(tmp), lambda *a, **k: True)
            self.assertIn('only run on Windows', result)


if __name__ == '__main__':
    unittest.main()
