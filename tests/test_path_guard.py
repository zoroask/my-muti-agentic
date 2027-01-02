"""Tests for the path_guard PreToolUse hook.

Runs the real script as a subprocess with crafted stdin. PATH_GUARD_ROOT and
PATH_GUARD_MEMORY point it at temp trees so nothing depends on this machine's
actual project location.

Exit code 2 means blocked; 0 means allowed through.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from agent_runtime import audit, registry

HOOK = registry.project_root() / ".claude" / "hooks" / "path_guard.py"
BLOCKED = 2
ALLOWED = 0

ON_WINDOWS = os.name == "nt"
posix_only = unittest.skipIf(ON_WINDOWS, "the POSIX shell scan runs only off Windows")


class PathGuardTests(unittest.TestCase):
    def setUp(self):
        self.project = tempfile.TemporaryDirectory()
        self.memory = tempfile.TemporaryDirectory()
        self.addCleanup(self.project.cleanup)
        self.addCleanup(self.memory.cleanup)
        self.project_root = Path(self.project.name)
        self.memory_root = Path(self.memory.name)

    def run_hook(self, tool_input, raw_stdin=None):
        payload = raw_stdin if raw_stdin is not None else json.dumps({"tool_input": tool_input})
        result = subprocess.run(
            [sys.executable, str(HOOK)],
            input=payload,
            capture_output=True,
            text=True,
            timeout=30,
            env={
                **os.environ,
                "PATH_GUARD_ROOT": str(self.project_root),
                "PATH_GUARD_MEMORY": str(self.memory_root),
            },
        )
        return result.returncode, result.stderr

    # --- default roots ---------------------------------------------------

    def run_default(self, path, **extra):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("PATH_GUARD_") and k != "CLAUDE_PROJECT_DIR"}
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"tool_input": {"file_path": str(path)}}),
                              capture_output=True, text=True, timeout=30, env={**env, **extra}).returncode

    def test_project_dir_variable_sets_the_root(self):
        root = str(self.project_root)
        self.assertEqual(self.run_default(self.project_root / "a.py", CLAUDE_PROJECT_DIR=root), ALLOWED)
        self.assertEqual(self.run_default(HOOK, CLAUDE_PROJECT_DIR=root), BLOCKED)

    def test_without_variables_the_root_is_the_project_of_the_hook(self):
        self.assertEqual(self.run_default(HOOK), ALLOWED)
        self.assertEqual(self.run_default(self.project_root / "a.py"), BLOCKED)

    def test_default_memory_folder_matches_the_audit(self):
        root = self.project_root.resolve()
        memory = audit.default_memory_dir(root)
        self.assertEqual(self.run_default(memory / "MEMORY.md", CLAUDE_PROJECT_DIR=str(root)), ALLOWED)
        self.assertEqual(self.run_default(memory.parent / "x.jsonl", CLAUDE_PROJECT_DIR=str(root)), BLOCKED)

    # --- allowed ---------------------------------------------------------

    def test_path_inside_the_project_is_allowed(self):
        code, _ = self.run_hook({"file_path": str(self.project_root / "app.py")})
        self.assertEqual(code, ALLOWED)

    def test_relative_path_resolves_against_the_project(self):
        code, _ = self.run_hook({"file_path": "agent_runtime/state.py"})
        self.assertEqual(code, ALLOWED)

    def test_memory_root_is_allowed(self):
        code, _ = self.run_hook({"file_path": str(self.memory_root / "note.md")})
        self.assertEqual(code, ALLOWED)

    def test_tool_with_no_path_passes_through(self):
        code, _ = self.run_hook({"pattern": "TODO", "output_mode": "content"})
        self.assertEqual(code, ALLOWED)

    def test_malformed_stdin_fails_closed(self):
        code, _ = self.run_hook(None, raw_stdin="not json")
        self.assertEqual(code, BLOCKED)

    def test_non_object_stdin_fails_closed(self):
        code, _ = self.run_hook(None, raw_stdin="[]")
        self.assertEqual(code, BLOCKED)

    def test_device_prefix_outside_path_is_blocked(self):
        code, _ = self.run_hook({"file_path": r"\\?\C:\outside-area\x.txt"})
        self.assertEqual(code, BLOCKED)

    @unittest.skipUnless(os.name == "nt", "a device prefix only works on a Windows path")
    def test_device_prefix_inside_the_project_is_allowed(self):
        code, _ = self.run_hook({"file_path": "\\\\?\\" + str(self.project_root / "app.py")})
        self.assertEqual(code, ALLOWED)

    def test_device_paths_that_are_not_drive_or_unc_are_blocked(self):
        for path in (r"\\?\GLOBALROOT\Device\x", r"\\.\pipe\x", r"\\?\Volume{1}\a"):
            with self.subTest(path=path):
                code, _ = self.run_hook({"file_path": path})
                self.assertEqual(code, BLOCKED)

    def test_device_unc_path_in_a_command_is_blocked(self):
        code, _ = self.run_hook({"command": r"type \\?\UNC\srv\share\a"})
        self.assertEqual(code, BLOCKED)

    @unittest.skipUnless(os.name == "nt", "drive letters are case-insensitive on Windows")
    def test_drive_letter_case_does_not_matter(self):
        path = str(self.project_root / "app.py")
        swapped = path[0].swapcase() + path[1:]
        code, _ = self.run_hook({"file_path": swapped})
        self.assertEqual(code, ALLOWED)

    def test_artifact_tool_paths_are_checked(self):
        outside = r"C:\outside-area\secret.html"
        for tool_input in (
            {"file_path": outside},
            {"file_paths": [outside]},
            {"files": {"page.css": outside}},
            {"files": {"page.css": {"from": outside}}},
            {"files": [{"path": outside}]},
            {"file_path": "page.html", "out_dir": outside},
        ):
            with self.subTest(tool_input=tool_input):
                code, _ = self.run_hook(tool_input)
                self.assertEqual(code, BLOCKED)

    def test_artifact_tool_paths_inside_the_project_are_allowed(self):
        inside = str(self.project_root / "demo.html")
        code, _ = self.run_hook({"file_path": inside, "files": {"a.css": inside}, "file_paths": [inside]})
        self.assertEqual(code, ALLOWED)

    def test_paths_that_expand_elsewhere_are_blocked(self):
        for path in (
            "~/notes.txt", "~", r"~\notes.txt", "$HOME/notes.txt", "${HOME}/x",
            "$env:USERPROFILE/x", r"%USERPROFILE%\notes.txt", "%TEMP%/x",
        ):
            with self.subTest(path=path):
                code, _ = self.run_hook({"file_path": path})
                self.assertEqual(code, BLOCKED)

    def test_plain_names_that_start_with_a_tilde_are_allowed(self):
        """An Office lock file such as ~$notes.docx is a name, not a shortcut."""
        for tool_input in ({"file_path": "~$notes.docx"}, {"path": "~report.txt"}):
            with self.subTest(tool_input=tool_input):
                code, _ = self.run_hook(tool_input)
                self.assertEqual(code, ALLOWED)

    def test_tool_input_that_is_not_an_object_fails_closed(self):
        code, _ = self.run_hook(None, raw_stdin='{"tool_input": "text"}')
        self.assertEqual(code, BLOCKED)

    def test_regex_escape_in_a_command_is_not_a_unc_path(self):
        code, _ = self.run_hook({"command": r"python -c \"re.compile('\\(ab\\d+')\""})
        self.assertEqual(code, ALLOWED)

    def test_regex_flag_group_in_a_command_is_not_a_drive_path(self):
        code, stderr = self.run_hook({"command": r"python -c \"re.compile('(?i:\bword)')\""})
        self.assertEqual(code, ALLOWED, stderr)
        code, _ = self.run_hook({"command": r"type (C:\Windows\win.ini)"})
        self.assertEqual(code, BLOCKED)

    def test_command_with_only_relative_paths_is_allowed(self):
        code, _ = self.run_hook({"command": "python -m agent_runtime audit"})
        self.assertEqual(code, ALLOWED)

    def test_registry_path_is_not_mistaken_for_a_drive_path(self):
        """Without the lookbehind, HKCU:\\Software matches on U:\\Software."""
        code, stderr = self.run_hook({"command": "reg query HKCU:\\Software\\Classes"})
        self.assertEqual(code, ALLOWED, stderr)

    def test_env_var_path_is_not_caught(self):
        """Documents the known limit: a variable defeats the shell scan."""
        code, _ = self.run_hook({"command": "Get-Content $env:LOCALAPPDATA\\thing.txt"})
        self.assertEqual(code, ALLOWED)

    # --- blocked ---------------------------------------------------------

    def test_absolute_path_outside_is_blocked(self):
        code, stderr = self.run_hook({"file_path": "C:\\Windows\\System32\\drivers\\etc\\hosts"})
        self.assertEqual(code, BLOCKED)
        self.assertIn("outside the project root", stderr)

    def test_parent_directory_escape_is_blocked(self):
        code, _ = self.run_hook({"file_path": "../secrets.txt"})
        self.assertEqual(code, BLOCKED)

    def test_notebook_path_is_checked(self):
        """notebook_path was never inspected before this change."""
        code, stderr = self.run_hook({"notebook_path": "C:\\elsewhere\\book.ipynb"})
        self.assertEqual(code, BLOCKED)
        self.assertIn("book.ipynb", stderr)

    def test_grep_path_is_checked(self):
        """Glob and Grep use `path`, which was never inspected before."""
        code, _ = self.run_hook({"pattern": "secret", "path": "C:\\Users\\someone"})
        self.assertEqual(code, BLOCKED)

    def test_glob_pattern_outside_the_project_is_blocked(self):
        payload = json.dumps({"tool_name": "Glob", "tool_input": {"pattern": "C:/Users/**/*.pem"}})
        code, _ = self.run_hook(None, raw_stdin=payload)
        self.assertEqual(code, BLOCKED)

    def test_grep_glob_field_is_checked(self):
        code, _ = self.run_hook({"pattern": "x", "glob": "C:/Users/**/*.pem"})
        self.assertEqual(code, BLOCKED)

    def test_grep_regex_pattern_is_not_treated_as_a_path(self):
        payload = json.dumps({"tool_name": "Grep", "tool_input": {"pattern": "C:/Users/x"}})
        code, _ = self.run_hook(None, raw_stdin=payload)
        self.assertEqual(code, ALLOWED)

    def test_batch_edit_targets_are_checked(self):
        code, _ = self.run_hook({"edits": [{"file_path": "C:\\Windows\\win.ini"}]})
        self.assertEqual(code, BLOCKED)

    def test_literal_outside_path_in_a_shell_command_is_blocked(self):
        code, stderr = self.run_hook({"command": 'Get-Content "C:\\Windows\\win.ini"'})
        self.assertEqual(code, BLOCKED)
        self.assertIn("named in this command", stderr)

    def test_forward_slash_absolute_path_is_blocked(self):
        code, _ = self.run_hook({"command": "cat C:/Windows/win.ini"})
        self.assertEqual(code, BLOCKED)

    def test_unc_path_is_blocked(self):
        code, _ = self.run_hook({"command": "copy \\\\server\\share\\file.txt ."})
        self.assertEqual(code, BLOCKED)

    def test_first_offending_path_of_several_is_reported(self):
        code, stderr = self.run_hook(
            {"file_path": str(self.project_root / "ok.py"), "path": "C:\\Windows"}
        )
        self.assertEqual(code, BLOCKED)
        self.assertIn("Windows", stderr)

    @posix_only
    def test_posix_lookalikes_in_a_command_are_allowed(self):
        """Redirects, program paths, URLs, slash commands, HTML and patterns are not outside paths."""
        for command in (
            "ls 2>/dev/null",
            "echo hi > /dev/stderr",
            "/usr/bin/env python3 -V",
            "/usr/local/bin/tool --help",
            "curl -sS https://example.com/etc/x",
            "sed -e 's/etc/b/' f",
            'python -c "print(7 // 2, 7 / 2)"',
            "grep -c '</div>' page.html",
            "grep -c '</var>' page.html",
            "cat <notes.txt",
            "echo run /list-skills then /auto-process",
            f"cat {self.project_root / 'notes.txt'}",
            f"ls {self.project_root}",
        ):
            code, stderr = self.run_hook({"command": command})
            self.assertEqual(code, ALLOWED, f"{command}: {stderr}")

    @posix_only
    def test_posix_system_paths_in_a_command_are_blocked(self):
        for command in (
            "cat /etc/hosts",
            'cat "/etc/passwd"',
            "cat '/root/.bashrc'",
            "ls /etc",
            "cp x /tmp/out.txt",
            "head < /proc/cpuinfo",
            "cat </etc/hostname",
            "wc -l 0</var/log/syslog",
            "diff <(cat a) </tmp/b",
            "x=$(cat /home/other/secret)",
            "cat /usr/share/dict/words",
            "cat /Users/someone/notes.txt",
            "cat /usr/bin/../../etc/shadow",
        ):
            code, stderr = self.run_hook({"command": command})
            self.assertEqual(code, BLOCKED, command)
            self.assertIn("named in this command", stderr)


if __name__ == "__main__":
    unittest.main()
