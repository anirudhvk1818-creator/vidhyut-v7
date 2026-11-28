"""The Dev Agent scanner must report names that are used but never defined (the bug class behind NameError)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.dev_agent import scanner


def codes(src):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "m.py").write_text(src, encoding="utf-8")
        return [(i.code, i.message) for i in scanner.scan_project(root).issues]


class UndefinedNameTests(unittest.TestCase):
    def test_reports_listed_but_undefined_function(self):
        src = "def a():\n    return 1\n\ndef all_tools():\n    return [a, b_is_missing]\n"
        found = codes(src)
        self.assertTrue(any(c == "E-UNDEFINED-NAME" and "b_is_missing" in m for c, m in found), found)

    def test_no_false_positives_for_normal_code(self):
        src = ("import os\nfrom pathlib import Path as P\n\nclass K:\n    x = 1\n    def f(self, *a, **k):\n"
               "        try:\n            pass\n        except Exception as exc:\n            print(exc, __file__, a, k)\n"
               "        return [i for i in range(3) if i], {n: 1 for n in 'ab'}, (lambda q: q)(1), P, os\n"
               "def g():\n    global late\n    late = 1\n\nwith open('x') as fh:\n    data = fh.read()\n"
               "match data:\n    case [first, *rest]:\n        print(first, rest)\n    case _:\n        pass\n")
        self.assertFalse([c for c, _ in codes(src) if c == "E-UNDEFINED-NAME"])

    def test_star_import_is_not_judged(self):
        self.assertFalse([c for c, _ in codes("from os.path import *\nprint(join('a', 'b'))\n") if c == "E-UNDEFINED-NAME"])


if __name__ == "__main__":
    unittest.main()
