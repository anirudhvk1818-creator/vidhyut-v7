"""Every tool exposed to Gemini must exist, be unique, be documented and be accepted by the Gemini SDK.

Regression test for: NameError "name 'v6_create_workflow' is not defined" which broke EVERY chat message because
all_tools() is called when the chat session is created.
"""
import collections
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class ToolRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from tools.registry import all_tools
        except ImportError as exc:                      # optional GUI / Google libs missing on this machine
            raise unittest.SkipTest(f"dependencies missing: {exc}")
        cls.tools = all_tools()                          # raises NameError if a tool is listed but not defined

    def test_v6_workflow_tools_exist(self):
        names = {t.__name__ for t in self.tools}
        self.assertIn("v6_create_workflow", names)
        self.assertIn("v6_run_workflow", names)

    def test_names_unique(self):
        dup = [n for n, c in collections.Counter(t.__name__ for t in self.tools).items() if c > 1]
        self.assertEqual(dup, [])

    def test_every_tool_has_description(self):
        self.assertEqual([t.__name__ for t in self.tools if not (t.__doc__ or "").strip()], [])

    def test_gemini_accepts_every_tool_schema(self):
        try:
            from google.genai import types
        except ImportError:
            self.skipTest("google-genai not installed")
        bad = []
        for t in self.tools:
            try:
                types.FunctionDeclaration.from_callable_with_api_option(callable=t, api_option="GEMINI_API")
            except Exception as exc:                    # noqa
                bad.append((t.__name__, str(exc)[:100]))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
