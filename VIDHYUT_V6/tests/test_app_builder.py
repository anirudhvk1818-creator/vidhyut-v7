"""Tests for Vidhyut website/app generation and delivery helpers."""
import sys, tempfile, unittest, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.dev_agent import app_builder

class AppBuilderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='vapp_')
        self.root = Path(self.tmp.name).resolve()
    def tearDown(self):
        self.tmp.cleanup()
    def test_static_website_has_frontend_assets(self):
        files = app_builder.create_web_project(self.root, 'My Demo Site', 'A demo', 'static')
        self.assertIn('my-demo-site/index.html', files)
        self.assertIn('my-demo-site/style.css', files)
        self.assertIn('my-demo-site/app.js', files)
    def test_fullstack_project_has_backend_database_and_tests(self):
        files = app_builder.create_web_project(self.root, 'Notes App', 'A small notes app', 'fullstack')
        self.assertIn('notes-app/app.py', files)
        self.assertIn('notes-app/frontend/index.html', files)
        self.assertIn('notes-app/requirements.txt', files)
        self.assertIn('notes-app/tests/test_app.py', files)
        compile(files['notes-app/app.py'], 'app.py', 'exec')
        self.assertIn('sqlite3', files['notes-app/app.py'])
        self.assertIn('@app.post("/api/notes")', files['notes-app/app.py'])
    def test_zip_export_requires_approval_and_excludes_secrets(self):
        project = self.root / 'sample'; project.mkdir()
        (project / 'main.py').write_text('print(1)', encoding='utf-8')
        (project / '.env').write_text('API_KEY=do-not-export', encoding='utf-8')
        (project / 'token.json').write_text('{"token":"secret"}', encoding='utf-8')
        (project / 'node_modules' / 'pkg').mkdir(parents=True)
        (project / 'node_modules' / 'pkg' / 'a.js').write_text('skip', encoding='utf-8')
        denied = app_builder.export_zip(self.root, 'sample', 'denied', lambda *a, **k: False)
        self.assertIn('DENIED', denied)
        self.assertFalse((self.root / 'exports' / 'denied.zip').exists())
        approved = app_builder.export_zip(self.root, 'sample', 'approved', lambda *a, **k: True)
        self.assertIn('ZIP exported', approved)
        with zipfile.ZipFile(self.root / 'exports' / 'approved.zip') as zf:
            names = zf.namelist()
        self.assertIn('sample/main.py', names)
        self.assertFalse(any('.env' in n or 'token.json' in n or 'node_modules' in n for n in names))
    def test_browser_test_refuses_missing_html(self):
        (self.root / 'sample').mkdir()
        self.assertIn('requires an HTML entry file', app_builder.browser_test(self.root, 'sample', 'missing.html'))

if __name__ == '__main__':
    unittest.main()
