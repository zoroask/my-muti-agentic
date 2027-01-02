"""
PreToolUse hook: blocks git commands that would commit or push .env-style
secret files. Receives tool input JSON on stdin. Exits with code 2 to block.

Wired to both the Bash and PowerShell tools. Covering only Bash left git run
through PowerShell completely unguarded, which is how every commit in one
session slipped past this hook without anyone noticing.

Every git call here fails closed: if we cannot prove no secret is at risk, we
block rather than assume the best.

The command is read as tokens, not matched with one regex per verb: git may be
spelled `Git`, `git.exe` or `C:\\Program Files\\Git\\cmd\\git.exe`, and global
options (`git -C . add -f .env`) or a bundled flag (`-fA`) sit between the
words a regex would look for.

Known limits: git aliases you define yourself, a variable that holds git
(`$g add -f`), `g=git; $g commit` and `git update-index --add` are not seen.
This guard is a speed bump, not containment. It also over-blocks in the safe
direction: any quoted text that holds a space and the word git is read as a
command (a commit message that spells a force-add of a .env file, or
`git log --grep "git commit"` while a .env is staged), and every backtick is
treated as a subshell separator, including a PowerShell escape backtick.
"""
import sys
import json
import re
import os
import shlex
import subprocess

# ENV_GUARD_ROOT lets the tests point the guard at a scratch repo.
# As a plugin hook, the guarded repo is the project Claude Code was opened in,
# never the plugin's own folder, so the last resort is the working directory.
PROJECT_ROOT = os.path.normpath(
    os.environ.get("ENV_GUARD_ROOT")
    or os.environ.get("CLAUDE_PROJECT_DIR")
    or os.getcwd()
)

# Commands are cut into segments at these separators, so a `--force` that
# belongs to another command in a chain does not count.
SEGMENT_SPLIT = re.compile(r"&&|\|\||[;&|\n]")
GIT_NAMES = {"git", "git.exe"}
# Global git options that consume the next token as their value.
OPTIONS_WITH_VALUE = {"-c", "-C", "--git-dir", "--work-tree", "--namespace", "--exec-path"}


def block(message):
    print(f"[env-guard] BLOCKED: {message}", file=sys.stderr)
    sys.exit(2)


def is_env_file(path):
    name = os.path.basename(path.strip())
    if name == ".env":
        return True
    if name.startswith(".env.") and name != ".env.example":
        return True
    return False


def names_env_file(argument):
    """True when a command argument names a .env-style file, glob included."""
    name = os.path.basename(argument.strip().replace("\\", "/"))
    return name.startswith(".env") and name != ".env.example"


def split_tokens(segment):
    try:
        raw = shlex.split(segment, posix=False)
    except ValueError:
        raw = segment.split()
    return [token.strip("\"'") for token in raw if token.strip("\"'")]


def normalise(command):
    """Join line continuations and turn subshells into their own segments."""
    command = re.sub(r"`\r?\n|\\\r?\n", " ", command)
    return command.replace("$(", ";").replace("`", ";")


def git_calls(command):
    """Yield (subcommand, arguments) for the git call in each command segment."""
    for segment in SEGMENT_SPLIT.split(normalise(command)):
        tokens = split_tokens(segment)
        for token in tokens:
            # A quoted nested shell string (`cmd /c "git add -f .env"`) is one
            # token; read what is inside it as a command of its own.
            if " " in token and "git" in token.lower():
                yield from git_calls(token)
        for index, token in enumerate(tokens):
            if os.path.basename(token.replace("\\", "/")).lower() not in GIT_NAMES:
                continue
            cursor = index + 1
            while cursor < len(tokens) and tokens[cursor].startswith("-"):
                cursor += 2 if tokens[cursor] in OPTIONS_WITH_VALUE else 1
            if cursor < len(tokens):
                yield tokens[cursor].lower(), tokens[cursor + 1:]
            break


def is_force_flag(token):
    """--force, or a short flag bundle holding f (-f, -fA, -Af)."""
    if token.startswith("--f") and "--force".startswith(token):
        return True  # git accepts any unambiguous abbreviation: --f, --fo, --forc
    return token.startswith("-") and not token.startswith("--") and "f" in token[1:]


def git(*args):
    """Run git in the project, failing closed on any problem."""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=10,
        )
    except Exception as e:
        block(f"cannot run git ({e}); failing closed.")
    if result.returncode != 0:
        block(
            f"'git {' '.join(args)}' failed; cannot confirm no .env is at risk; "
            "failing closed."
        )
    return result.stdout


def staged_env_files():
    """Env files already in the index."""
    return [f for f in git("diff", "--cached", "--name-only").splitlines() if is_env_file(f)]


def ignored_env_files():
    """Env files git is currently ignoring - what a force-add would sweep in."""
    found = []
    for line in git("status", "--porcelain", "--ignored=matching").splitlines():
        if not line.startswith("!!"):
            continue
        path = line[2:].strip()
        if path.endswith("/"):
            continue  # a collapsed directory, not a file
        if is_env_file(path):
            found.append(path)
    return found


def check_add(arguments, command):
    flags = []
    paths = []
    options_ended = False
    for argument in arguments:
        if not options_ended and argument == "--":
            options_ended = True
        elif not options_ended and argument.startswith("-"):
            flags.append(argument)
        else:
            paths.append(argument)
    if not any(is_force_flag(flag) for flag in flags):
        return

    if any(names_env_file(path) for path in paths):
        block(
            "this force-adds a .env file, which is gitignored on purpose.\n"
            f"  Command: {command}"
        )
    # A force-add of a directory or glob names no .env but sweeps one in anyway:
    # `git add -f .` defeats .gitignore.
    offenders = ignored_env_files()
    if offenders:
        block(
            "this is a force-add, which defeats .gitignore, and these secret "
            "files would be swept in:\n"
            + "\n".join(f"  {f}" for f in offenders)
            + "\n  Add the specific paths you want instead of forcing."
        )


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8")
    except Exception:
        pass
    try:
        data = json.load(sys.stdin)
    except (UnicodeDecodeError, json.JSONDecodeError):
        block("cannot parse stdin; failing closed.")

    if not isinstance(data, dict):
        block("stdin is not a JSON object; failing closed.")

    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        block("tool_input is not a JSON object; failing closed.")
    command = tool_input.get("command", "")
    if command and not isinstance(command, str):
        block("command is not a string; failing closed.")
    if not command or "git" not in command.lower():
        return

    for subcommand, arguments in git_calls(command):
        if subcommand in ("add", "stage"):  # `git stage` is a built-in alias of `git add`
            check_add(arguments, command)
        elif subcommand in ("commit", "push"):
            offenders = staged_env_files()
            if offenders:
                block(
                    ".env file(s) are staged and would be committed/pushed:\n"
                    + "\n".join(f"  {f}" for f in offenders)
                    + "\n  Run 'git reset HEAD <file>' to unstage before committing."
                )


if __name__ == "__main__":
    main()
