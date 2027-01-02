"""commit_gate and auto_mode hooks, run as real scripts in a scratch project."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / ".claude" / "hooks"


class HookCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_hook(self, script, raw=None, **data):
        result = subprocess.run([sys.executable, str(HOOKS / script)], input=raw if raw is not None else json.dumps(data),
                                capture_output=True, text=True, encoding="utf-8", timeout=30,
                                env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root), "PYTHONIOENCODING": "utf-8"})
        return result.returncode, result.stdout, result.stderr


class CommitGateTest(HookCase):
    def project(self, audit=0):
        self.write("agent_runtime/__init__.py", "")
        self.write("agent_runtime/__main__.py", f"open('ran','w').close(); print('AUDIT LINE'); raise SystemExit({audit})")

    def gate(self, command):
        code, _, err = self.run_hook("commit_gate.py", tool_input={"command": command})
        ran = (self.root / "ran").exists()
        (self.root / "ran").unlink(missing_ok=True)
        return code, ran, err

    def test_commit_is_found_in_every_common_form(self):
        self.project(audit=1)
        for command in ("git commit -m x", "cd a && git commit", "git add a; git -C . commit -m x", "git -c a=b commit",
                        "git --no-pager commit", "bash -c 'git commit -m x'", "GIT_X=1 git commit", "/usr/bin/git commit",
                        "git status\ngit commit -F -", "(git commit)", "git \\\n commit", "git -C 'a b' commit",
                        "if true; then git commit; fi", "GIT.exe commit", "timeout 60 git commit -m x",
                        "timeout -s KILL 60 git commit", "bash -o pipefail -c 'git commit'",
                        "bash --rcfile x -c 'git commit'", "pwsh -WorkingDirectory work -c 'git commit'", "su bob -c 'git commit'", "'/opt/my tools/git' commit", '"C:/Program Files/Git/bin/git.exe" commit',
                        'X="a b" git commit', "X='a b' Y=1 git commit", 'X="a \\" b" git commit', "X=a\\ b git commit",
                        "X=$(date +%s) git commit", "! git commit", "a && ! git commit", "if ! git commit; then b; fi",
                        "if git commit; then b; fi", "time -p git commit", "command -p git commit", "! X='a b' git commit"):
            with self.subTest(command):
                code, ran, err = self.gate(command)
                self.assertEqual((code, ran), (2, True))
                self.assertIn("AUDIT LINE", err)

    def test_long_commands_are_read_quickly(self):
        self.project()
        start = time.monotonic()
        for text in ("/bin/sh ", "/sh ", "-c ", "timeout a ", "bash -x ", "time -p ", "! ", "; X='a b' ", "; X=$(a) ", "; X=\""):
            self.gate("echo " + text * 6000)
        self.assertLess(time.monotonic() - start, 10)

    def test_other_commands_do_not_run_the_checks(self):
        self.project(audit=1)
        for command in ("git status", "git push", "git log --grep commit", "grep -rn 'git commit' .", "echo git commit", "grep -c 'git commit' f", "grep -r env docs git commit",
                        "git commit-tree x", "git show commit", "X='git commit' ls", "echo X='a b' git commit", ""):
            with self.subTest(command):
                self.assertEqual(self.gate(command)[:2], (0, False))

    def test_commit_is_found_after_wrappers_and_in_case_arms(self):
        self.project(audit=1)
        for command in ("setsid git commit -m x", "setsid -w git commit", "setsid --fork git commit", "nohup setsid git commit",
                        "X=1 setsid git commit", "if true; then setsid git commit; fi", "! setsid git commit",
                        "watch git commit", "watch -n 5 git commit -m x", "watch -n1 'git commit -m x'", "watch -d \"cd a && git commit\"",
                        "setsid bash -c 'git commit'", "case $x in a) git commit -m x;; esac", "case $x in (a) git commit;; esac",
                        "case $x in a) ls;; b|c) git commit;; esac", "case $x in\n  a) ls ;;\n  'b c') git commit ;;\nesac",
                        "case $x in *) X=1 git commit;; esac", "case $x in a) setsid git commit;; esac",
                        "case $x in a) ! git commit;; esac"):
            with self.subTest(command):
                self.assertEqual(self.gate(command)[:2], (2, True))

    def test_harmless_wrappers_and_case_arms_do_not_run_the_checks(self):
        self.project(audit=1)
        for command in ("setsid sleep 5", "setsid git status", "watch ls", "watch -n 5 git status", "watch -n 5 'git log | head'",
                        "case $x in a) git status;; esac", "case $x in commit) git push;; esac", "case $x in a) echo git commit;; esac",
                        "echo 'a) git commit'", "echo (a) git commit", "grep -rn 'setsid git commit' .", "grep -rn 'watch git commit' .",
                        "man watch", "git log --grep 'case) git commit'"):
            with self.subTest(command):
                self.assertEqual(self.gate(command)[:2], (0, False))

    def test_long_wrapper_and_case_commands_are_read_quickly(self):
        self.project()
        start = time.monotonic()
        for text in ("setsid ", "watch -n 5 ", "nohup ", "then ", "case x in ", "case x in a) ", ";;(a) "):
            self.gate("echo " + text * 6000)
            self.gate(text * 6000)
        self.assertLess(time.monotonic() - start, 15)

    def test_passing_checks_allow_the_commit(self):
        self.project()
        self.assertEqual(self.gate("git commit -m x")[:2], (0, True))

    def test_missing_checks_and_bad_input_fail_closed(self):
        self.assertEqual(self.gate("git commit -m x")[0], 2)
        self.assertEqual(self.run_hook("commit_gate.py", raw="not json")[0], 2)


class AutoModeTest(HookCase):
    def event(self, name, session="s1", **data):
        return self.run_hook("auto_mode.py", hook_event_name=name, session_id=session, **data)

    def start(self):
        self.event("UserPromptExpansion", command_name="auto-process", prompt="/auto-process x")

    def say(self, text):
        self.assertEqual(self.event("UserPromptSubmit", prompt=text)[0], 0)

    def status(self, *args, session="s1"):
        subprocess.run([sys.executable, str(ROOT / "scripts" / "auto_status.py"), "demo", "--root", str(self.root), *args],
                       check=True, capture_output=True, timeout=30, env={**os.environ, "CLAUDE_CODE_SESSION_ID": session})

    def saved(self):
        return json.loads((self.root / "runs/auto-process/demo/status.json").read_text(encoding="utf-8"))

    def bash(self, command, **more):
        return self.event("PreToolUse", tool_name="Bash", tool_input={"command": command}, **more)[0]

    def blocked(self):
        return self.bash("git push") == 2

    def test_mode_follows_the_user(self):
        self.assertFalse(self.blocked())
        self.start()
        self.assertFalse(self.blocked())
        for text in ("what is left?", "<task-notification>go</task-notification>"):
            self.say(text)
            self.assertFalse(self.blocked(), text)
        self.say("go ครับ")
        self.assertTrue(self.blocked())
        self.assertEqual(self.bash("git push", session="other"), 0)
        self.say("ถึงไหนแล้ว")
        self.assertTrue(self.blocked())
        for text in ("don't stop", "อย่าหยุดนะ", "ไม่ต้องหยุด", "how does the stop hook work, and what does it do when a run is still going on?"):
            self.say(text)
            self.assertTrue(self.blocked(), text)
        self.say("หยุดก่อน")
        self.assertFalse(self.blocked())

    def test_words_that_start_or_stop_the_mode(self):
        for text, on in (("go", True), ("goครับ", True), ("โอเค ลุย", True), ("ได้เลย", True), ("don't go yet", False),
                         ("ยังไม่ตกลง", False), ("ไม่อนุมัติ", False), ("should I say yes?", False), ("google it", False), ("don’t go", False), ("never go", False), ("hold on, go later", False)):
            with self.subTest(text):
                self.start()
                self.say(text)
                self.assertEqual(self.blocked(), on)
        for text in ("please stop", "no, stop", "ไม่เอา ยกเลิก", "ไม่ หยุด", "ขอหยุดก่อน", "พอแล้ว หยุด", "ยกเลิก"):
            with self.subTest(text):
                self.start()
                self.say("go")
                self.say(text)
                self.assertFalse(self.blocked())

    def test_each_session_has_its_own_run(self):
        self.start()
        self.event("UserPromptExpansion", session="s2", command_name="auto-process")
        self.status("--init", "--title", "t", "--declared", "5", session="s2")
        self.status("--stage", "confirm", "--state", "done")
        self.assertEqual(self.bash("git push"), 0)
        self.assertEqual(self.bash("git push", session="s2"), 2)
        self.event("SubagentStart", agent_type="Bug Fixer", agent_id="x")
        self.assertEqual(self.saved()["calls_used"], 0)

    def test_confirm_stage_turns_it_on_and_report_turns_it_off(self):
        self.start()
        self.status("--init", "--title", "t", "--declared", "5")
        self.assertFalse(self.blocked())
        self.status("--stage", "confirm", "--state", "done")
        self.assertTrue(self.blocked())
        self.status("--stage", "report", "--state", "done")
        self.assertTrue(self.blocked(), "Claude alone cannot lift the mode")
        self.say("ขอบคุณ")
        self.assertFalse(self.blocked())

    def test_another_command_ends_the_mode(self):
        self.start()
        self.say("go")
        self.event("UserPromptExpansion", command_name="commit-push-github")
        self.assertFalse(self.blocked())

    def test_guardrails(self):
        self.start()
        self.say("go")
        for command in ("git commit -m x", "git reset --hard", "rm a.txt", "cd x && mv a b", "find . -name x -delete",
                        "Remove-Item a", "python -c \"import os; os.remove('a')\"", "echo x >> CLAUDE.md",
                        "sed -i s/a/b/ .claude/settings.json", "echo '{}' > runs/hook-state/s1.json", "cp a .env",
                        "tee agent_runtime/x.py < a", "git pull", "git stash", "cp a .claude/skills/x",
                        "python -c \"open('CLAUDE.md', 'w')\"", "Set-Content CLAUDE.md x",
                        "cp x CLAUDE.md 2>/dev/null", "cp x .claude/agents/y.md 2>&1", "cp x CLAUDE.md # note",
                        "echo x >| CLAUDE.md", "ls &> CLAUDE.md", "cp -t .claude/agents x.md", "cp -rt .claude/hooks x.py", "cp -t.claude/hooks x.py",
                        "cp x CLAUDE.md < a", "echo a >& CLAUDE.md", "bash -c 'rm -rf a'", "sh -lc \"mv a b\"",
                        "curl -s https://x.example/a -o CLAUDE.md", "wget -O .claude/hooks/a.py https://x.example/a",
                        "git apply a.patch", "echo x > .claude//hooks/a.py", "echo x > .claude/./settings.json",
                        "cp a .claude/x/../skills/a", "echo {} > runs/auto-process/demo/status.json",
                        "git branch -D x", "git branch --delete x", "git branch -fm a b", "git -C . branch -f main HEAD~1",
                        "git tag -d v1", "git tag -f v1", "bash -c 'git tag -d'", "git update-ref -d refs/heads/x",
                        "git filter-branch -f HEAD", "git reflog expire --all", "git worktree remove x", "git gc --prune=now",
                        "X='a b' git push", "git branch \"-D\" x"):
            with self.subTest(command):
                self.assertEqual(self.bash(command), 2)
        for command in ("git status --short", "git diff", "python -m unittest", "cat CLAUDE.md", "grep -rn rm .claude/skills",
                        "python x.py > runs/out.txt", "cat .claude/hooks/a.py 2>/dev/null", "cat .env.example", "ls",
                        "grep -n install CLAUDE.md", "grep -rn touch .claude/skills", "git diff HEAD -- CLAUDE.md > runs/d.txt",
                        "ls .claude/agents > runs/list.txt", "awk 'length >= 80' CLAUDE.md", "cp CLAUDE.md runs/copy.md",
                        "sed -n 1,5p CLAUDE.md", "git stash list", "cp -t runs CLAUDE.md", "ls 2>&1", "ls > runs/a.txt 2>&1",
                        "curl -s https://x.example/CLAUDE.md -o runs/a.md", "bash -c 'cat CLAUDE.md'", "grep -c 'rm ' notes", "wc -c 'mv x'", "grep -rc 'git push' .",
                        "cp a .claude/../runs/a", "git branch", "git branch -avv", "git branch --merged main", "git branch new-idea",
                        "git branch --format '%(refname)'", "git branch --sort -committerdate", "git tag -l", "git tag --sort -creatordate",
                        "git reflog", "git worktree list", "git log --oneline -- branch -D", "git branch; ls -d runs"):
            with self.subTest(command):
                self.assertEqual(self.bash(command), 0)
        for path, code in (("/p/CLAUDE.md", 2), ("p\\.claude\\hooks\\a.py", 2), (".claude/hooks/a.py", 2), ("/p/.env", 2),
                           ("/p/.claude//hooks/x.py", 2), ("/p/.claude/./settings.json", 2), (".claude/x/../skills/a", 2),
                           ("/p/.env.local", 2), ("/p/.env.example", 0), ("/p/my-project/a.py", 0)):
            with self.subTest(path):
                self.assertEqual(self.event("PreToolUse", tool_name="Write", tool_input={"file_path": path})[0], code)

    def test_go_with_no_need_to_ask_still_starts_the_mode(self):
        for text, on in (("go ไม่ต้องถามแล้ว ทำจนเสร็จ", True), ("yes ทำให้เสร็จไม่ต้องหยุด", True), ("ทำจนเสร็จ", True),
                         ("go, don't ask again", True), ("ไม่ต้องทำ go", False), ("ไม่ต้องทำจนเสร็จ", False),
                         ("go ไม่ต้องถาม รอก่อน", False)):
            with self.subTest(text):
                self.start()
                self.say(text)
                self.assertEqual(self.blocked(), on)

    def test_no_need_to_stop_keeps_the_mode_on(self):
        for text in ("go, no need to stop", "no need to stop, ok go"):
            with self.subTest(text):
                self.start()
                self.say(text)  # as the first "go"
                self.assertTrue(self.blocked())
        for text in ("go, no need to stop", "no need to stop, ok go", "No need to cancel", "no need to abort",
                     "ไม่จำเป็นต้องหยุด ลุย", "go, no reason to stop", "yes, no need for a stop"):
            with self.subTest(text):
                self.say(text)  # while the mode is on
                self.assertTrue(self.blocked())
        self.say("stop")
        self.assertFalse(self.blocked())

    def test_real_stop_words_still_end_the_mode(self):
        for text in ("no, stop", "หยุดก่อน", "ยกเลิก", "stop now"):
            with self.subTest(text):
                self.start()
                self.say("go")
                self.assertTrue(self.blocked())
                self.say(text)
                self.assertFalse(self.blocked())

    def test_heredoc_text_and_protected_reads_are_not_blocked(self):
        self.start()
        self.say("go")
        for command in ("cat > my-project/a/notes.md <<'X'\nmove the button left\nX",
                        "cat > my-project/a/n.md <<X\ndel item from list\nrm is a word here\nX",
                        "python -c \"import pathlib;t=pathlib.Path('.claude/agents/x.md').read_text();"
                        "open('runs/r.txt','w').write(t)\"",
                        "python -c \"t=open('CLAUDE.md').read();open('runs/r.txt','w').write(t)\"",
                        "python -c \"import pathlib;n=len(list(pathlib.Path('.claude/skills').glob('*')));"
                        "pathlib.Path('runs/n.txt').write_text(str(n))\""):
            with self.subTest(command):
                self.assertEqual(self.bash(command), 0)
        for command in ("bash <<'X'\nrm -rf a\nX", "sh -s <<X\nmv a b\nX", "cat <<X | bash\nrm -rf a\nX",
                        "cat <<X | sh\nmv a b\nX", "python - <<'X'\nimport os; os.remove('a')\nX",
                        "cat > a.md <<X\nok\nX\nrm a.md", "python -c \"open('CLAUDE.md','w').write('x')\"",
                        "python -c \"import pathlib;p=pathlib.Path('.claude/agents/x.md');p.write_text('x')\""):
            with self.subTest(command):
                self.assertEqual(self.bash(command), 2)

    def test_only_a_plain_confirmation_starts_the_mode(self):
        for text in ("yes but change R2", "ตกลง แต่แก้ R2 ก่อน", "can you go over R2", "go check the budget first"):
            with self.subTest(text):
                self.start()
                self.say(text)
                self.assertFalse(self.blocked())
        for text in ("go ahead", "ok, go", "อนุมัติครับ", "ตกลง ลุยเลย", "yes please", "เริ่มได้เลย", "ทำได้เลย", "yes proceed"):
            with self.subTest(text):
                self.start()
                self.say(text)
                self.assertTrue(self.blocked())

    def test_a_negation_after_the_stop_word_still_stops(self):
        for text, on in (("Stop. Do not run more agents.", False), ("หยุด ไม่ต้องทำต่อ", False),
                         ("don't stop", True), ("no need to stop, ok", True),
                         ("stop is not needed", True), ("The stop button does not work", True), ("stop?", True), ("หยุดไหม", True)):
            with self.subTest(text):
                self.start()
                self.say("go")
                self.say(text)
                self.assertEqual(self.blocked(), on)

    def test_reading_a_protected_file_beside_an_inline_write_is_allowed(self):
        self.start()
        self.say("go")
        write = "python -c \"open('runs/a.txt','w').write('x')\""
        for command in (f"{write}; cat agent_runtime/state.py", f"cat CLAUDE.md && {write}",
                        "grep -n \"write_text(\" CLAUDE.md"):
            with self.subTest(command):
                self.assertEqual(self.bash(command), 0)
        for command in ("cat x.txt; python -c \"open('CLAUDE.md','w')\"",
                        "python - <<'EOF'\nhead = open('CLAUDE.md', 'w')\nhead.close()\nEOF",
                        "python - <<'EOF'\nhead = 'CLAUDE.md'\nopen(head, 'w').write('x')\nEOF",
                        "python -c \"x=1; head = 'CLAUDE.md'; open(head,'w')\"",
                        "ls CLAUDE.md \\\n  | xargs -I{} python -c \"open('{}','w')\"",
                        "{ true; ls CLAUDE.md; } | xargs -I{} python -c \"open('{}','w')\"",
                        "ls CLAUDE.md && python -c \"open('$_','w')\"",
                        "python -c\"x=1; head = open('CLAUDE.md','w')\"",
                        "python -c'x=1; head = \"CLAUDE.md\"; open(head,\"w\")'",
                        "echo a\"; cat \"; python -c \"f='CLAUDE.md'; open(f,'w')\"",
                        "echo \"see; cat \"; python -c \"f='CLAUDE.md'; open(f,'w')\"",
                        "grep \"a\\\"b\" x; python -c \"f='CLAUDE.md'; open(f,'w')\"",
                        "cat CLAUDE.md | python -c \"open('CLAUDE.md','w')\"",
                        "F=CLAUDE.md; python -c \"import os; open(os.environ['F'],'w')\"",
                        "python -c \"open(str(Path(os.path.join(str('a'), str('.claude/agents/x.md')))),'w')\""):
            with self.subTest(command):
                self.assertEqual(self.bash(command), 2)

    def test_heredocs_that_bash_runs_stay_checked(self):
        self.start()
        self.say("go")
        for command in ("cat <<X > a.md\n$(rm -rf a)\nX", "cat <<X > a.md\n`rm a`\nX",
                        "cat <<EOF |\nrm -rf a\nEOF\nbash", "cat <<<word\nrm a\nword",
                        "echo \"<<A\"\nrm a\nA", "# <<A\nrm a\nA", "echo $((1<<n))\nrm a\nn"):
            with self.subTest(command):
                self.assertEqual(self.bash(command), 2)
        for command in ("cat <<X; rm -rf a\nhi\nX", "cat <<X && mv a b\nhi\nX", "cat <<X > CLAUDE.md\nhi\nX"):
            with self.subTest(command):
                self.assertEqual(self.bash(command), 2)
        self.assertEqual(self.bash("cat > a.md <<'X'\n$(rm) is only text here\nX"), 0)

    def test_inline_writes_to_protected_files_are_blocked(self):
        self.start()
        self.say("go")
        for code in ("open('CLAUDE.md').write('x')", "Path('CLAUDE.md').open('w')", "open('CLAUDE.md', mode='w')",
                     "open('CLAUDE.md', 'r+')", "shutil.copy('a', 'CLAUDE.md')", "os.open('CLAUDE.md', 1)", "open(Path('CLAUDE.md'),'w')",
                     "open(os.path.join('.claude/agents', 'x.md'), 'w')", "shutil.copyfile('a', 'CLAUDE.md')"):
            with self.subTest(code):
                self.assertEqual(self.bash(f'python -c "{code}"'), 2)
        for code in ("open('CLAUDE.md').read()", "open('CLAUDE.md', 'r').read()", "open('CLAUDE.md', 'rb').read()"):
            with self.subTest(code):
                self.assertEqual(self.bash(f'python -c "{code}"'), 0)

    def test_the_budget_cannot_be_changed_after_go(self):
        tool = "python scripts/auto_status.py demo"
        self.start()
        self.say("go")
        self.assertEqual(self.event("PreToolUse", tool_name="Agent", tool_input={"prompt": "x"})[0], 2, "no run record")
        self.assertEqual(self.bash(f"{tool} --init --title t --declared 5"), 0)
        self.status("--init", "--title", "t", "--declared", "5")
        self.status("--calls", "3")
        for args, code in (("--calls 0", 2), ("--ca=2", 2), ("--calls 4", 0), ("--declared 9999", 2), ("--decl 99", 2),
                           ("--calls 50 --declared 999", 2), ("--stage build --state running --note 'a; b' --declared 999", 2),
                           ("--stage build --state running --note 'x & y' --calls 0", 2), ("\\\n --declared 999", 2), ('"--declared" 999', 2),
                           ('--note "say \\"a;b\\"" --declared 999', 2), ("--stage build --state done # don't\n" + tool + " --declared 999 # it's", 2),
                           ("--stage build --state running --note 'the --declared 5 budget'", 0),
                           ("--init --title t2 --declared 99", 2), ("--stage build --state running", 0),
                           ("--agent X --at build --agent-state failed --cluster audit", 0)):
            with self.subTest(args):
                self.assertEqual(self.bash(f"{tool} {args}"), code)

    def unlock_run(self, *names):
        """A new gate whose run record lists these files, written past the script's own check."""
        self.start()
        shutil.rmtree(self.root / "runs/auto-process", ignore_errors=True)
        self.status("--init", "--title", "t", "--declared", "5")
        self.list_unlocked(*names)

    def list_unlocked(self, *names):
        self.write("runs/auto-process/demo/status.json", json.dumps({**self.saved(), "unlocked": list(names)}))

    def edit(self, name):
        return self.event("PreToolUse", tool_name="Edit", tool_input={"file_path": name})[0]

    def test_only_files_unlocked_before_go_are_open(self):
        self.unlock_run("CLAUDE.md", ".claude/hooks/path_guard.py", ".claude/agents/new-one.md")
        self.say("go")
        root = self.root.as_posix()
        for name in ("CLAUDE.md", f"{root}/CLAUDE.md", ".claude/hooks/path_guard.py", f"{root}/.claude/agents/new-one.md"):
            with self.subTest(name):
                self.assertEqual(self.edit(name), 0)
        for command in ("echo x >> CLAUDE.md", "sed -i s/a/b/ ./.claude/hooks/path_guard.py",
                        "python -c \"open('CLAUDE.md','w').write('x')\""):
            with self.subTest(command):
                self.assertEqual(self.bash(command), 0)
        for name in (".claude/hooks/env_guard.py", ".claude/hooks/auto_mode.py", ".claude/settings.json", ".env",
                     "CLAUDE.md/../.claude/hooks/auto_mode.py", ".claude/agents/other.md", "agent_runtime/audit.py",
                     ".claude/hooks/path_guard.py/../auto_mode.py", ".claude/lessons/log.md"):
            with self.subTest(name):
                self.assertEqual(self.edit(name), 2)
        for command in ("echo x > CLAUDE.md; echo x > .claude/hooks/env_guard.py", "cp CLAUDE.md .claude/settings.json",
                        "sed -i s/a/b/ CLAUDE.md .claude/hooks/auto_mode.py", "echo x > .claude/hooks/path_guard.py*",
                        "git commit -m x", "git push", "rm CLAUDE.md"):
            with self.subTest(command):
                self.assertEqual(self.bash(command), 2)

    def test_nothing_is_unlocked_without_the_users_go_or_after_it(self):
        self.unlock_run()
        self.say("go")
        self.list_unlocked("CLAUDE.md")
        self.assertEqual(self.edit("CLAUDE.md"), 2)
        self.unlock_run("CLAUDE.md")
        self.status("--stage", "confirm", "--state", "done")
        self.assertTrue(self.blocked())
        self.assertEqual(self.edit("CLAUDE.md"), 2)

    def test_files_that_enforce_the_run_are_never_unlocked(self):
        bad = (".claude/hooks/auto_mode.py", ".claude/hooks/commit_gate.py", ".claude/settings.json", ".env",
               ".claude/lessons/log.md", ".claude/hooks", "agent_runtime/../.env", ".claude/agents/.env")
        self.unlock_run(*bad)
        self.say("go")
        for name in bad:
            with self.subTest(name):
                self.assertEqual(self.edit(name), 2)

    def test_parallel_agents_are_all_recorded_and_the_budget_blocks(self):
        self.start()
        self.status("--init", "--title", "t", "--declared", "5")
        self.status("--stage", "build", "--state", "running")
        self.say("go")
        names = ["Bug Fixer", "Code Mentor", "Game Lead", "Security Lead", "REA Lead", "Project Manager"]

        def call():
            return self.event("PreToolUse", tool_name="Agent", tool_input={"prompt": "git push"})[0]

        self.assertEqual(call(), 0)
        with ThreadPoolExecutor() as pool:
            codes = list(pool.map(lambda n: self.event("SubagentStart", agent_type=n, agent_id=n)[0], names))
        self.assertEqual(codes, [0] * 6)
        self.assertEqual(self.saved()["calls_used"], 6)
        self.assertEqual({a["name"]: (a["at"], a["state"]) for a in self.saved()["agents"]},
                         {n: ("build", "running") for n in names})
        self.assertEqual(call(), 2)
        self.status("--stage", "checks", "--state", "running")
        self.event("SubagentStop", agent_type="REA Lead", agent_id="x")
        agent = next(a for a in self.saved()["agents"] if a["name"] == "REA Lead")
        self.assertEqual((agent["at"], agent["state"], agent["cluster"]), ("build", "done", "other"))
        self.event("SubagentStart", agent_type="Bug Fixer", agent_id="second")
        states = []
        for ident in ("first", "second"):
            self.event("SubagentStop", agent_type="Bug Fixer", agent_id=ident)
            states.append(next(a["state"] for a in self.saved()["agents"] if a["name"] == "Bug Fixer"))
        self.assertEqual(states, ["running", "done"])
        self.event("SubagentStop", agent_type="", agent_id="y")
        self.assertEqual(self.saved()["calls_used"], 7)
        self.assertFalse(list((self.root / "runs/auto-process/demo").glob("*.lock")))

    def test_agents_outside_the_mode_are_not_recorded(self):
        self.status("--init", "--title", "t", "--declared", "5")
        self.event("SubagentStart", agent_type="Bug Fixer", agent_id="x")
        self.assertEqual(self.saved()["agents"], [])

    def test_bad_input_blocks_only_tools(self):
        self.write("runs/hook-state/s1.json", "{broken")
        self.assertEqual(self.bash("ls"), 2)
        self.assertEqual(self.event("SubagentStart", agent_type="Bug Fixer")[0], 1)


class WiringTest(unittest.TestCase):
    def test_every_hook_command_is_portable(self):
        hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
        for command in (h["command"] for entries in hooks.values() for e in entries for h in e["hooks"]):
            self.assertRegex(command, r'^python "\$CLAUDE_PROJECT_DIR/\.claude/hooks/\w+\.py"$')

    def test_settings_run_each_hook_on_its_events(self):
        hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
        wired = {(event, script, hook.get("onFailure"), tuple(entry.get("matcher", "").split("|")))
                 for event, entries in hooks.items() for entry in entries for hook in entry["hooks"]
                 for script in ("commit_gate", "auto_mode") if script in hook.get("command", "")}
        self.assertEqual(wired, {
            ("PreToolUse", "commit_gate", "block", ("Bash", "PowerShell")),
            ("PreToolUse", "auto_mode", "block", ("Write", "Edit", "NotebookEdit", "Bash", "PowerShell", "Agent", "Task")),
            *((event, "auto_mode", None, ("",)) for event in
              ("UserPromptExpansion", "UserPromptSubmit", "SubagentStart", "SubagentStop"))})


if __name__ == "__main__":
    unittest.main()
