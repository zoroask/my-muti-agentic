"""Tests for count_lines.py."""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import count_lines  # noqa: E402

SCRIPT = Path(count_lines.__file__).resolve()


class CountLinesTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def make(self, data: bytes, name: str = "sample.txt") -> Path:
        path = self.folder / name
        path.write_bytes(data)
        return path

    def run_cli(self, path: Path | str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )

    def assert_error(self, result: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_three_lines_cli(self) -> None:  # R1
        result = self.run_cli(self.make(b"one\ntwo\nthree\n"))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "3\n", ""))

    def test_line_rules(self) -> None:  # R2
        cases = {b"a\n\nb\n": 3, b"a\nb": 2, b"": 0, b"\n": 1, b"\n\n": 2, b"a": 1}
        for data, expected in cases.items():
            with self.subTest(data=data):
                self.assertEqual(count_lines.count_lines(self.make(data)), expected)

    def test_larger_than_one_chunk(self) -> None:  # R2
        lines = count_lines.CHUNK_SIZE
        path = self.make(b"ab\n" * lines + b"end")
        self.assertGreater(path.stat().st_size, count_lines.CHUNK_SIZE)
        self.assertEqual(count_lines.count_lines(path), lines + 1)

    def test_newline_at_chunk_boundary(self) -> None:  # R2
        data = b"a" * (count_lines.CHUNK_SIZE - 1) + b"\n"
        self.assertEqual(count_lines.count_lines(self.make(data)), 1)

    def test_thai_crlf_cli(self) -> None:  # R4
        text = "\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35\r\n\u0e42\u0e25\u0e01\r\n"
        result = self.run_cli(self.make(text.encode("utf-8")))
        self.assertEqual((result.returncode, result.stdout), (0, "2\n"))

    def test_source_file_unchanged(self) -> None:  # R5
        path = self.make(b"a\r\nb")
        self.run_cli(path)
        self.assertEqual(path.read_bytes(), b"a\r\nb")
        self.assertEqual(list(self.folder.iterdir()), [path])

    def test_missing_file_cli(self) -> None:  # R3
        self.assert_error(self.run_cli(self.folder / "absent.txt"))

    def test_folder_cli(self) -> None:  # R3
        self.assert_error(self.run_cli(self.folder))

    def test_file_named_as_folder_cli(self) -> None:  # R3
        self.assert_error(self.run_cli(f"{self.make(b'a')}/"))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs named pipes")
    def test_pipe_cli(self) -> None:  # R3, must not wait for a writer
        pipe = self.folder / "pipe"
        os.mkfifo(pipe)
        self.assert_error(self.run_cli(pipe))

    def test_unreadable_file(self) -> None:  # R3, mocked because root ignores chmod
        path = self.make(b"a\n")
        out, err = io.StringIO(), io.StringIO()
        denied = PermissionError(13, "Permission denied")
        with mock.patch("builtins.open", side_effect=denied):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = count_lines.main([str(path)])
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(len(err.getvalue().splitlines()), 1)
        self.assertIn("Permission denied", err.getvalue())


if __name__ == "__main__":
    unittest.main()
