"""Tests for the env_guard PreToolUse hook.

The hook is the project's only security control, so these run the real script as
a subprocess with crafted stdin rather than importing around it. ENV_GUARD_ROOT
points it at a scratch repo so nothing touches the real index.

Exit code 2 means blocked; 0 means allowed through.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from agent_runtime import registry

HOOK = registry.project_root() / ".claude" / "hooks" / "env_guard.py"
BLOCKED = 2
ALLOWED = 0


def run_hook(command, root, raw_stdin=None):
    """Feed the hook a tool_input payload and return (exit code, stderr)."""
    payload = raw_stdin
    if payload is None:
        payload = json.dumps({"tool_input": {"command": command}})
    environment = {**os.environ, "ENV_GUARD_ROOT": str(root)}
    result = subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload,
        capture_output=True,
        text=True,
        timeout=30,
        env=environment,
    )
    return result.returncode, result.stderr


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True)


class EnvGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

        git(self.root, "init", "-q")
        git(self.root, "config", "user.email", "test@example.com")
        git(self.root, "config", "user.name", "Test")
        (self.root / ".gitignore").write_text(".env\n", encoding="utf-8")
        (self.root / "app.py").write_text("x = 1\n", encoding="utf-8")
        git(self.root, "add", ".gitignore", "app.py")
        git(self.root, "commit", "-q", "-m", "init")

    def add_secret(self):
        (self.root / ".env").write_text("TOKEN=super-secret\n", encoding="utf-8")

    # --- commands that must pass straight through ------------------------

    def test_non_git_command_is_allowed(self):
        code, _ = run_hook("ls -la", self.root)
        self.assertEqual(code, ALLOWED)

    def test_malformed_stdin_fails_closed(self):
        code, _ = run_hook(None, self.root, raw_stdin="not json at all")
        self.assertEqual(code, BLOCKED)

    def test_empty_stdin_fails_closed(self):
        code, _ = run_hook(None, self.root, raw_stdin="")
        self.assertEqual(code, BLOCKED)

    def test_tool_input_that_is_not_an_object_fails_closed(self):
        code, _ = run_hook(None, self.root, raw_stdin='{"tool_input": "text"}')
        self.assertEqual(code, BLOCKED)

    def test_command_that_is_not_a_string_fails_closed(self):
        code, _ = run_hook(None, self.root, raw_stdin='{"tool_input": {"command": ["git", "commit"]}}')
        self.assertEqual(code, BLOCKED)

    def test_non_object_stdin_fails_closed(self):
        code, _ = run_hook(None, self.root, raw_stdin="[]")
        self.assertEqual(code, BLOCKED)

    def test_ordinary_add_is_allowed(self):
        code, _ = run_hook("git add app.py", self.root)
        self.assertEqual(code, ALLOWED)

    def test_commit_with_clean_index_is_allowed(self):
        code, _ = run_hook("git commit -m ok", self.root)
        self.assertEqual(code, ALLOWED)

    # --- the things it exists to stop ------------------------------------

    def test_force_adding_a_named_env_is_blocked(self):
        code, stderr = run_hook("git add -f .env", self.root)
        self.assertEqual(code, BLOCKED)
        self.assertIn("force-adds a .env", stderr)

    def test_force_add_variants_are_blocked(self):
        """Option, case and extension variants must not slip past the guard."""
        for command in (
            "git -C . add -f .env",
            "git.exe add -f .env",
            "git -c x=1 add --force .env",
            "git add -fA .env",
            "GIT add -f .env",
            "Git add -f .env",
            'git add -f ".env"',
            "git add -f .env*",
        ):
            with self.subTest(command=command):
                code, _ = run_hook(command, self.root)
                self.assertEqual(code, BLOCKED)

    def test_nested_shell_and_subshell_force_adds_are_blocked(self):
        for command in (
            'cmd /c "git add -f .env"',
            "bash -c 'git add -f .env'",
            'powershell -Command "git add -f .env"',
            "echo $(git add -f .env)",
            "echo `git add -f .env`",
            "git add -f \\\n .env",
            "git add -f `\n .env",
            "git add --forc .env",
        ):
            with self.subTest(command=command):
                code, _ = run_hook(command, self.root)
                self.assertEqual(code, BLOCKED)

    def test_git_stage_alias_force_add_is_blocked(self):
        for command in ("git stage -f .env", "git -C . stage --force .env", "GIT STAGE -fA .env"):
            with self.subTest(command=command):
                code, _ = run_hook(command, self.root)
                self.assertEqual(code, BLOCKED)

    def test_commit_message_without_a_force_add_is_allowed(self):
        code, _ = run_hook('git commit -m "update docs"', self.root)
        self.assertEqual(code, ALLOWED)

    def test_commit_variants_with_a_staged_env_are_blocked(self):
        self.add_secret()
        git(self.root, "add", "-f", ".env")
        for command in ("Git commit -m x", "GIT PUSH origin main", "git.exe -C . commit -m x"):
            with self.subTest(command=command):
                code, _ = run_hook(command, self.root)
                self.assertEqual(code, BLOCKED)

    def test_harmless_git_and_look_alike_commands_are_allowed(self):
        for command in ("git add -n app.py", "git -C . status", "echo git add -f", "git add app.py && ls --force"):
            with self.subTest(command=command):
                code, _ = run_hook(command, self.root)
                self.assertEqual(code, ALLOWED)

    def test_force_adding_a_directory_that_hides_an_env_is_blocked(self):
        """`git add -f .` names no .env but defeats .gitignore anyway."""
        self.add_secret()
        code, stderr = run_hook("git add -f .", self.root)
        self.assertEqual(code, BLOCKED)
        self.assertIn(".env", stderr)

    def test_force_adding_a_directory_with_no_secret_present_is_allowed(self):
        code, _ = run_hook("git add -f .", self.root)
        self.assertEqual(code, ALLOWED)

    def test_committing_a_staged_env_is_blocked(self):
        self.add_secret()
        git(self.root, "add", "-f", ".env")
        code, stderr = run_hook("git commit -m sneaky", self.root)
        self.assertEqual(code, BLOCKED)
        self.assertIn(".env", stderr)

    def test_global_git_option_does_not_bypass_the_commit_check(self):
        self.add_secret()
        git(self.root, "add", "-f", ".env")
        for command in ("git -C . commit -m x", "git -c user.name=x push origin main"):
            code, _ = run_hook(command, self.root)
            self.assertEqual(code, BLOCKED, command)

    def test_pushing_a_staged_env_is_blocked(self):
        self.add_secret()
        git(self.root, "add", "-f", ".env")
        code, _ = run_hook("git push origin master", self.root)
        self.assertEqual(code, BLOCKED)

    def test_env_example_is_not_treated_as_a_secret(self):
        (self.root / ".env.example").write_text("TOKEN=\n", encoding="utf-8")
        git(self.root, "add", ".env.example")
        code, _ = run_hook("git commit -m docs", self.root)
        self.assertEqual(code, ALLOWED)

    def test_env_variant_is_treated_as_a_secret(self):
        (self.root / ".gitignore").write_text(".env\n.env.local\n", encoding="utf-8")
        (self.root / ".env.local").write_text("TOKEN=x\n", encoding="utf-8")
        git(self.root, "add", "-f", ".env.local")
        code, stderr = run_hook("git commit -m nope", self.root)
        self.assertEqual(code, BLOCKED)
        self.assertIn(".env.local", stderr)

    def test_env_in_a_thai_named_folder_is_blocked(self):
        folder = self.root / "\u0e40\u0e2d\u0e01\u0e2a\u0e32\u0e23 a"
        folder.mkdir()
        (folder / ".env").write_text("TOKEN=x\n", encoding="utf-8")
        self.assertEqual(run_hook("git add -f .", self.root)[0], BLOCKED)
        git(self.root, "add", "-f", str(folder / ".env"))
        self.assertEqual(run_hook("git commit -m x", self.root)[0], BLOCKED)

    def test_env_inside_a_wholly_ignored_folder_is_blocked(self):
        """git status shows only `runs/`, so the secret inside must be listed another way."""
        (self.root / ".gitignore").write_text(".env\nruns/\n", encoding="utf-8")
        folder = self.root / "runs" / "deep"
        folder.mkdir(parents=True)
        (folder / "note.txt").write_text("x\n", encoding="utf-8")
        self.assertEqual(run_hook("git add -f runs", self.root)[0], ALLOWED)
        (folder / ".env").write_text("TOKEN=x\n", encoding="utf-8")
        for command in ("git add -f runs", "git add -f . && git commit -qm x", "git add --force runs/",
                        "git add -Af", "git add -f . && git commit -qm x && git push"):
            with self.subTest(command):
                code, stderr = run_hook(command, self.root)
                self.assertEqual(code, BLOCKED)
                self.assertIn("runs/deep/.env", stderr)
        self.assertEqual(run_hook("git add app.py", self.root)[0], ALLOWED)

    def test_other_spellings_of_a_force_add_are_blocked(self):
        self.add_secret()
        for command in ("git add -Af", "git add -fA .", "git stage -f .", "git -C . add -f .", "git add --forc .",
                        "git -c a=b add . --force", "timeout 60 git add -f .", "git add \"-f\" ."):
            with self.subTest(command):
                self.assertEqual(run_hook(command, self.root)[0], BLOCKED)
        for command in ("git add -A", "git add -u .", "git add app.py && ls -f", "git -C . status"):
            with self.subTest(command):
                self.assertEqual(run_hook(command, self.root)[0], ALLOWED)

    def test_commit_with_global_options_is_checked(self):
        self.add_secret()
        git(self.root, "add", "-f", ".env")
        for command in ("git -C . commit -m x", "git -c a=b commit -m x", "git --no-pager push"):
            with self.subTest(command):
                self.assertEqual(run_hook(command, self.root)[0], BLOCKED)

    def test_a_force_flag_at_the_end_of_a_group_is_blocked(self):
        self.add_secret()
        for command in ("(git add -Af)", "(cd . && git add -fA)", "x=$(git add . -Af)", "`git add -Af`", "(git add . --forc)",
                        "git add . -Af>log", "(git add -Af .env)", "setsid git add -Af", "case a in a) git add -Af;; esac"):
            with self.subTest(command):
                self.assertEqual(run_hook(command, self.root)[0], BLOCKED)
        for command in ("(git add -A)", "(git add -u .)", "(git add app.py) && ls -f", "`git add app.py`"):
            with self.subTest(command):
                self.assertEqual(run_hook(command, self.root)[0], ALLOWED)

    # --- a tracked .env: untracking passes, every other change is blocked -

    def track_secret(self, name=".env"):
        (self.root / name).write_text("TOKEN=dummy\nA=1\nB=2\nC=3\n", encoding="utf-8")
        git(self.root, "add", "-f", name)
        git(self.root, "commit", "-q", "-m", "tracked by mistake")

    def test_untracking_a_tracked_env_is_allowed(self):
        self.track_secret()
        git(self.root, "rm", "-q", "--cached", ".env")
        self.assertTrue((self.root / ".env").exists())
        for command in ("git commit -m untrack", "git commit -qm 'stop tracking .env' && git push", "git commit -F - <<'X'\nbody\nX",
                        "(git commit --message 'a; b' --author 'A B <a@example.com>')", "git commit -m x 2>&1 | tail -1",
                        'git commit -m "first line\nsecond; line"', "git push"):
            with self.subTest(command):
                self.assertEqual(run_hook(command, self.root)[0], ALLOWED)

    def test_deleting_a_tracked_env_from_disk_is_allowed(self):
        self.track_secret()
        git(self.root, "rm", "-q", ".env")
        for command in ("git commit -m gone", "git commit -m gone ."):
            with self.subTest(command):
                self.assertEqual(run_hook(command, self.root)[0], ALLOWED)

    def test_a_commit_that_would_put_an_untracked_env_back_is_blocked(self):
        """`git commit .` reads the files from disk, not from the index."""
        self.track_secret()
        git(self.root, "rm", "-q", "--cached", ".env")
        for command in ("git commit -m x .", "git commit -m x .env", "git commit . -m x", "git commit -m x -- .env", "git commit -am x .",
                        "git commit -mfirst .", "git commit -qmt .env", "git commit -uno -m x .", "git commit -m 'a; b' .","git commit -m x >log .", "git commit --pathspec-from-file=list -m x",
                        "git -C . commit -qm x .", "git status; git commit -m x .", "git commit -m 'never closed"):
            with self.subTest(command):
                code, stderr = run_hook(command, self.root)
                self.assertEqual(code, BLOCKED)
                self.assertIn("put them back", stderr)

    def test_modifying_a_tracked_env_is_blocked(self):
        self.track_secret()
        (self.root / ".env").write_text("TOKEN=dummy-2\n", encoding="utf-8")
        git(self.root, "add", ".env")
        self.assertEqual(run_hook("git commit -m x", self.root)[0], BLOCKED)

    def test_renaming_or_copying_to_an_env_is_blocked(self):
        (self.root / "settings.txt").write_text("TOKEN=dummy\nA=1\nB=2\nC=3\n", encoding="utf-8")
        git(self.root, "add", "settings.txt")
        git(self.root, "commit", "-q", "-m", "settings")
        for renames in ("true", "false", "copies"):
            git(self.root, "config", "diff.renames", renames)
            for name in (".env", ".env.local"):
                with self.subTest(f"rename to {name}, diff.renames={renames}"):
                    git(self.root, "mv", "settings.txt", name)
                    self.assertEqual(run_hook("git commit -m x", self.root)[0], BLOCKED)
                    git(self.root, "reset", "-q", "--hard")
            with self.subTest(f"copy, diff.renames={renames}"):
                (self.root / ".env").write_bytes((self.root / "settings.txt").read_bytes())
                git(self.root, "add", "-f", ".env")
                self.assertEqual(run_hook("git commit -m x", self.root)[0], BLOCKED)
                git(self.root, "reset", "-q", "--hard")

    def test_untracking_one_env_while_adding_another_is_blocked(self):
        self.track_secret()
        git(self.root, "mv", ".env", ".env.local")
        code, stderr = run_hook("git commit -m x", self.root)
        self.assertEqual(code, BLOCKED)
        self.assertIn(".env.local", stderr)

    def test_a_project_in_a_subfolder_of_the_repo_is_checked_as_a_whole(self):
        sub = self.root / "sub"
        sub.mkdir()
        self.add_secret()
        self.assertEqual(run_hook("git add -f ..", sub)[0], BLOCKED)
        self.track_secret()
        git(self.root, "rm", "-q", "--cached", ".env")
        self.assertEqual(run_hook("git commit -m x", sub)[0], ALLOWED)
        self.assertEqual(run_hook("git commit -m x ..", sub)[0], BLOCKED)

    def test_a_named_env_is_blocked_in_groups_and_odd_folders(self):
        for command in ('git add -f "old (1)/.env"', "(git add -f .env)", "! git add -f .env",
                        "if git add --force>log .env; then b; fi"):
            with self.subTest(command):
                self.assertEqual(run_hook(command, self.root)[0], BLOCKED)

    # --- fail-closed behaviour -------------------------------------------

    def test_unusable_repo_fails_closed_on_commit(self):
        """If git cannot answer, block rather than assume nothing is staged."""
        with tempfile.TemporaryDirectory() as not_a_repo:
            code, stderr = run_hook("git commit -m x", Path(not_a_repo))
            self.assertEqual(code, BLOCKED)
            self.assertIn("failing closed", stderr)

    def test_unusable_repo_fails_closed_in_every_checked_form(self):
        with tempfile.TemporaryDirectory() as not_a_repo:
            for command in ("git push", "git add -f .", "(git add -Af)", "setsid git -C . commit -m x"):
                with self.subTest(command):
                    code, stderr = run_hook(command, Path(not_a_repo))
                    self.assertEqual(code, BLOCKED)
                    self.assertIn("failing closed", stderr)

    def test_without_a_project_variable_the_hook_uses_its_own_project(self):
        """A copy of the hooks in another repo must check that repo, not a fixed path."""
        hooks = self.root / ".claude" / "hooks"
        hooks.mkdir(parents=True)
        (hooks / "env_guard.py").write_bytes(HOOK.read_bytes())
        environment = {k: v for k, v in os.environ.items() if k not in ("ENV_GUARD_ROOT", "CLAUDE_PROJECT_DIR")}

        def code():
            return subprocess.run([sys.executable, str(hooks / "env_guard.py")], capture_output=True, text=True, timeout=30,
                                  input=json.dumps({"tool_input": {"command": "git commit -m x"}}), env=environment).returncode

        self.assertEqual(code(), ALLOWED)
        self.add_secret()
        git(self.root, "add", "-f", ".env")
        self.assertEqual(code(), BLOCKED)

    def test_the_plugin_copy_has_the_same_rules(self):
        """Only the fallback folder differs; the plugin ships without the other hooks."""
        copy = registry.project_root() / "plugins" / "data-analysis-and-quality-plugin" / "hooks" / "env_guard.py"
        ours, theirs = (path.read_text(encoding="utf-8").split("# Commands are cut into segments", 1)[1] for path in (HOOK, copy))
        self.assertEqual(ours, theirs)

    # --- the gap this change closes --------------------------------------

    def test_powershell_style_invocation_is_still_caught(self):
        """The guard now runs for the PowerShell tool, whose commands differ."""
        self.add_secret()
        git(self.root, "add", "-f", ".env")
        code, _ = run_hook("cd D:\\proj; git commit -q -m x", self.root)
        self.assertEqual(code, BLOCKED)

    def test_unrelated_force_later_in_a_chain_does_not_false_positive(self):
        self.add_secret()
        code, _ = run_hook("git add app.py; rm --force junk.txt", self.root)
        self.assertEqual(code, ALLOWED)


if __name__ == "__main__":
    unittest.main()
