"""The syntax hook must report a broken file back to Claude (exit 2)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "syntax_check.py"


class SyntaxCheckTest(unittest.TestCase):
    def check(self, content):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "a.py"
            target.write_bytes(content)
            payload = json.dumps({"tool_input": {"file_path": str(target)}})
            return subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True,
                                  text=True, timeout=30)

    def test_syntax_error_is_fed_back(self):
        result = self.check(b"def f(:\n")
        self.assertEqual(result.returncode, 2)
        self.assertIn("SYNTAX ERROR", result.stderr)

    def test_valid_files_pass_even_with_a_bom(self):
        for content in (b"x = 1\n", b"\xef\xbb\xbfx = 1\n"):
            with self.subTest(content):
                self.assertEqual(self.check(content).returncode, 0)


if __name__ == "__main__":
    unittest.main()
