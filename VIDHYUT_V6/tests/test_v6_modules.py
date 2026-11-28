import json, tempfile, unittest, zipfile
from unittest.mock import patch
from pathlib import Path
from core.v6 import database, knowledge, files, runtime, tasks, auth, security

class V6Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=str(Path.home()))
        self.root=Path(self.tmp.name)
        self.src=self.root/"source"; self.src.mkdir()
        (self.src/"hello.txt").write_text("hello",encoding="utf-8")
    def tearDown(self): self.tmp.cleanup()
    def test_knowledge_roundtrip(self):
        note_id=database.add_note("testtopic","alpha beta")
        self.assertTrue(note_id>0)
        self.assertIn("alpha beta",knowledge.search("alpha"))
        self.assertTrue(database.delete_note(note_id))
    def test_zip_and_extract(self):
        archive=self.root/"out.zip"; out=self.root/"out"
        self.assertIn("ZIP created",files.zip_folder(str(self.src),str(archive)))
        self.assertIn("Extracted",files.unzip(str(archive),str(out)))
        self.assertEqual((out/"source"/"hello.txt").read_text(),"hello")
    def test_zip_slip_rejected(self):
        archive=self.root/"bad.zip"
        with zipfile.ZipFile(archive,"w") as z:z.writestr("../escape.txt","bad")
        with self.assertRaises(ValueError): files.unzip(str(archive),str(self.root/"dest"))
        self.assertFalse((self.root/"escape.txt").exists())
    def test_no_overwrite_copy(self):
        dest=self.root/"copy"; dest.mkdir()
        self.assertIn("already exists",files.copy(str(self.src),str(dest)))
    def test_emergency_stop(self):
        runtime.emergency_stop()
        with self.assertRaises(RuntimeError): runtime.check_stop()
        runtime.resume(); runtime.check_stop()
    def test_workflow_allowlist(self):
        bad=tasks.create_from_json("bad",json.dumps([{"action":"shell","args":{"cmd":"whoami"}}]))
        self.assertIn("Unsupported",bad)
        good=tasks.create_from_json("safe",json.dumps([{"action":"system_status","args":{}}]))
        self.assertIn("Created V6 workflow",good)
    def test_security_scan_syntax(self):
        hits=security.inspect_text("def x(:\\n pass","x.py")
        self.assertTrue(any("syntax error" in x.lower() for x in hits))
    def test_pin_hash_and_verify(self):
        secrets={}
        def set_secret(k,v): secrets[k]=v
        def get_secret(k): return secrets.get(k,"")
        from unittest.mock import patch
        with patch("core.v6.auth.config.set_secret",side_effect=set_secret), patch("core.v6.auth.config.get_secret",side_effect=get_secret):
            ok,msg=auth.set_pin("123456")
            self.assertTrue(ok,msg); self.assertTrue(auth.verify_pin("123456"))
            self.assertFalse(auth.verify_pin("000000"))
if __name__=="__main__": unittest.main()
