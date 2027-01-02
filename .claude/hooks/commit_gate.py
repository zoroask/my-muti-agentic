"""
PreToolUse hook: a quality gate for `git commit`.

Runs the audit, which includes the test suite. Any failure blocks the commit.
It does not replace the user's approval to commit.

Any error blocks. Reading a shell command is a speed bump, not a boundary: an
alias, git held in a variable (`G=git; $G commit`) or a script that runs git
gets past it, because only the shell knows what those hold.
"""
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.normpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
TIMEOUT = 150  # seconds; the hook's own limit in settings.json is higher

# git at the start of a command, then its global options, then the subcommand.
SHELL_C = r"(?:\b(?:bash|sh|zsh|dash|su|pwsh|powershell|cmd)(?:\.exe)?\s+(?:[^\s;&|]+\s+){0,4}?[-/]\w*c(?:ommand)?|\beval)\s+[\"']"
# The pattern of a `case` arm, up to its ")": after `case x in`, or after the `;;` of the arm before.
CASE_ARM = r"(?:\bcase\s[^\n]{0,300}?\sin\s|;;&?|;&)\s*\(?[^()\n;&]{0,200}\)"
# A `NAME=value` before the command; the value may hold quoted text or `$(...)` with spaces.
ASSIGN = r"\w+\+?=(?:\"(?:\\.|[^\"\\])*\"|'[^']*'|\$\((?:[^()]|\([^()]*\))*\)|\\.|[^\s\"'\\])*\s+"
# Where a command starts, then any `!`, keyword, assignment or `nohup` and its kind.
START = (r"(?:^|[;&|({`\n]|\$\(|" + CASE_ARM + r"|\b(?:then|do|else|if|elif|while|until|sudo|env|xargs"
         r"|(?:time|exec|command|nohup)(?:\s+-[^\s;&|]+)*)\s|" + SHELL_C + r")\s*(?:&\s*)?"
         r"(?:(?:then|do|else|if|elif|while|until|!)\s+|" + ASSIGN
         + r"|(?:time|exec|command|nohup|setsid)\s+(?:-[^\s;&|]+\s+){0,9}){0,20}")  # bounded, so a long command stays fast
# Commands that run another command and may take option values first (`watch -n 5 git ...`).
WRAPPER = (r"(?:(?:timeout|nice|ionice|stdbuf|xargs|sudo|env|setsid|watch)\s+(?:[^\s;&|]+\s+){0,4}?"
           r"(?:!\s+)*(?:" + ASSIGN + r")*)?")
GIT = START + WRAPPER + r"(?:&\s*)?" + (r"(?:\"[^\"\n]*[\\/]git(?:\.exe)?\"|'[^'\n]*[\\/]git(?:\.exe)?'"
               r"|[\"']?(?:[^\s;&|\"']*[\\/])?git(?:\.exe)?[\"']?)")
VALUE = r"(?:\"[^\"]*\"|'[^']*'|[^\s;&|]+)"
OPTIONS = r"(?:\s+(?:-[Cc]|--git-dir|--work-tree|--namespace)[ =]" + VALUE + r"|\s+-[^\s;&|]+)*"
SUBCOMMAND = re.compile(GIT + OPTIONS + r"\s+([a-z][a-z-]*)", re.IGNORECASE)

# A Thai Windows console is cp874; the checks print UTF-8.
UTF8 = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
CHECKS = (
    ("audit and tests (names of failing tests: python -m unittest discover -s tests -t .)",
     ("-m", "agent_runtime", "audit", "--strict")),
)


def git_calls(command):
    """(subcommand in lower case, the text of its arguments) for each git call."""
    joined = re.sub(r"[\\`]\r?\n", " ", command)  # line continuations
    return [(match.group(1).lower(), re.split(r"[;&|\n]", joined[match.end():], maxsplit=1)[0])
            for match in SUBCOMMAND.finditer(joined)]


def git_subcommands(command):
    """The git subcommands a shell command runs, in lower case."""
    return {name for name, _ in git_calls(command)}


def block(message):
    print(f"[commit-gate] BLOCKED: {message}", file=sys.stderr)
    sys.exit(2)


def run_check(check):
    """None when the check passes, else its name and last output lines."""
    name, args = check
    try:
        result = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", env=UTF8, timeout=TIMEOUT)
    except Exception as error:
        return f"{name}: did not run ({error})"
    if result.returncode == 0:
        return None
    lines = [line for line in (result.stdout + result.stderr).splitlines()
             if line.strip() and "|pass|" not in line]
    return f"{name}: failed\n" + "\n".join("    " + line for line in lines[-12:])


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        command = (json.load(sys.stdin).get("tool_input") or {}).get("command", "")
        found = git_subcommands(command)
    except Exception as error:
        block(f"cannot read the command ({error}); failing closed.")
    if "commit" not in found:
        return
    with ThreadPoolExecutor() as pool:
        failures = [f for f in pool.map(run_check, CHECKS) if f]
    if failures:
        block("fix these first, then commit again:\n  " + "\n  ".join(failures))


if __name__ == "__main__":
    main()
