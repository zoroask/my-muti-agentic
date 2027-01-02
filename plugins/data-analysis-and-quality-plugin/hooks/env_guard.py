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

A tracked .env can be untracked: a staged deletion puts no secret in the
commit. Every other staged change to one is blocked.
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
# What closes or redirects a command: `(git add -Af)`, `git add . --force>log`.
GROUPING = re.compile(r"[()]")
REDIRECT_SIGN = re.compile(r"[<>]")
# A `git commit` with its global options, up to where its own words start.
COMMIT = re.compile(
    r"\bgit(?:\.exe)?[\"']?(?:\s+(?:(?:-[Cc]|--git-dir|--work-tree|--namespace|--exec-path)[ =]"
    r"(?:\"[^\"]*\"|'[^']*'|[^\s;&|]+)|-[^\s;&|]+))*\s+[\"']?commit[\"']?(?![\w-])",
    re.IGNORECASE,
)
# The words of a `git commit`, read up to the end of that command.
REDIRECT = re.compile(r"(?:&|\d*)[<>]+[&|]?[ \t]*[^\s;&|)]*")
WORD = re.compile(r"(?:\"(?:\\.|[^\"\\])*\"|'[^']*'|\\.|[^\s\"'\\;&|<>()`])+", re.DOTALL)
# `git commit` options whose value is the next word; short ones may end a bundle (`-qm`),
# but in `-mfirst` the value is already there.
VALUE_OPTION = re.compile(r"-[^\WmFCctuS]*[mFCct]|--(?:message|file|author|date|template|reuse-message|reedit-message"
                          r"|fixup|squash|trailer|cleanup)")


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
    """Yield (subcommand, arguments) for the git call in each command segment.

    The command is read twice: as written, so a quoted name that holds a bracket
    stays whole, and with brackets and redirects cut off, so `(git add --forc)`
    and `git add . --force>log` end where the shell ends them.
    """
    text = normalise(command)
    yield from segment_calls(text)
    cut = REDIRECT_SIGN.sub(" ", GROUPING.sub(";", text))
    if cut != text:
        yield from segment_calls(cut)


def segment_calls(text):
    for segment in SEGMENT_SPLIT.split(text):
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
            encoding="utf-8", errors="surrogateescape",
        )
    except Exception as e:
        block(f"cannot run git ({e}); failing closed.")
    if result.returncode != 0:
        block(
            f"'git {' '.join(args)}' failed; cannot confirm no .env is at risk; "
            "failing closed."
        )
    return result.stdout


def staged_env_files(change="d"):
    """Env files with a staged change, deletions left out (`D`: deletions only).

    A deletion puts no secret in the commit; it is how a tracked .env is
    untracked. `--no-renames` lists a rename or copy to a .env as an added file.
    `-z`: git quotes non-ASCII paths otherwise.
    """
    names = git("diff", "--cached", "--name-only", "--no-renames", f"--diff-filter={change}", "-z")
    return [f for f in names.split("\0") if is_env_file(f)]


def untracked_env_files():
    """Env files not in the index, ignored or not - what a force-add would sweep in.

    `ls-files --others` lists files inside a wholly ignored folder one by one;
    `git status --ignored` collapses that folder to one line and hides them.
    `top`: the project may be a subfolder of the repo.
    """
    paths = git("ls-files", "--others", "-z", "--", ":(top,glob)**/.env*").split("\0")
    return [path for path in paths if is_env_file(path)]


def commit_names_paths(command):
    """True when a `git commit` names paths, or when its words cannot be read."""
    joined = re.sub(r"[\\`]\r?\n", " ", command)  # line continuations
    starts = [match.end() for match in COMMIT.finditer(joined)]
    if not starts:
        return True
    for at in starts:
        is_value = False
        while True:
            at = re.compile(r"[ \t\r]*").match(joined, at).end()
            redirect = REDIRECT.match(joined, at)
            if redirect:
                at = redirect.end()
                continue
            if at == len(joined) or joined[at] in ";&|)\n#":
                break
            word = WORD.match(joined, at)
            if not word:
                return True
            at, text = word.end(), word.group()
            if is_value:
                is_value = False
            elif not text.startswith("-") or text == "--" or text.startswith("--pathspec"):
                return True
            else:
                is_value = bool(VALUE_OPTION.fullmatch(text))
    return False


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
    offenders = untracked_env_files()
    if offenders:
        block(
            "this is a force-add, which defeats .gitignore, and these secret "
            "files would be swept in:\n"
            + "\n".join(f"  {f}" for f in offenders)
            + "\n  Add the specific paths you want instead of forcing."
        )


def check_commit(subcommand, command):
    offenders = staged_env_files()
    if offenders:
        block(
            ".env file(s) are staged and would be committed/pushed:\n"
            + "\n".join(f"  {f}" for f in offenders)
            + "\n  Run 'git reset HEAD <file>' to unstage before committing."
        )
    if subcommand != "commit":
        return
    # `git commit .` takes files from disk, so it would put an untracked .env back.
    offenders = staged_env_files("D")
    if offenders:
        top = git("rev-parse", "--show-toplevel").rstrip("\r\n")
        offenders = [f for f in offenders if os.path.lexists(os.path.join(top, f))]
    if offenders and commit_names_paths(command):
        block(
            "these .env file(s) are being untracked, and a commit that names paths "
            "would put them back:\n"
            + "\n".join(f"  {f}" for f in offenders)
            + "\n  Commit the staged changes without naming paths (long message: git commit -F <file>)."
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
            check_commit(subcommand, command)


if __name__ == "__main__":
    main()
