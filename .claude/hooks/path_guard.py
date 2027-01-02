"""
PreToolUse hook: blocks tool calls that reach outside the project directory.
Receives tool input JSON on stdin. Exits with code 2 to block the action.

Covers every tool that names a path in its input. Tools disagree on the field
name - file_path, notebook_path, path - and checking only one of them let the
others straight through, so all are inspected.

Bash and PowerShell are a weaker case on purpose: their paths live inside
free-text shell script. See shell_paths() for exactly how far that goes.
"""
import sys
import json
import ntpath
import os
import re

# The *_ROOT overrides exist so the tests can point the guard at a temp tree.
# Claude Code sets CLAUDE_PROJECT_DIR; the last resort is this file's own project.
PROJECT_ROOT = os.path.normpath(
    os.environ.get("PATH_GUARD_ROOT")
    or os.environ.get("CLAUDE_PROJECT_DIR")
    or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)
HOME = os.path.expanduser("~")
# Claude Code names the memory folder after the project path, with every
# character that is not a letter or digit replaced by "-".
MEMORY_ROOT = os.path.normpath(
    os.environ.get("PATH_GUARD_MEMORY")
    or os.path.join(HOME, ".claude", "projects", re.sub(r"[^A-Za-z0-9]", "-", PROJECT_ROOT), "memory")
)
# Session scratchpads live here; the user allowed it on 2026-11-19.
TEMP_ROOT = os.path.normpath(
    os.environ.get("PATH_GUARD_TEMP") or os.path.join(HOME, "AppData", "Local", "Temp", "claude")
)
ALLOWED_ROOTS = (PROJECT_ROOT, MEMORY_ROOT, TEMP_ROOT)

# Every field name a tool might carry a path in.
PATH_FIELDS = ("file_path", "notebook_path", "path", "glob", "out_dir")
# Glob's `pattern` is a path; Grep's `pattern` is a regex and must not be treated as one.
GLOB_TOOLS = ("Glob",)

# A literal drive-letter or UNC path. The lookbehind keeps it from matching
# inside a longer token: without it, HKCU:\Software matches on "U:\Software".
#
# `(?<!\(\?)` skips an inline regex flag group: its flag letter and colon,
# before an escape such as a word boundary, look like a drive.
#
# A UNC path needs a host of 2+ name characters and a separator, so regex
# escapes in inline scripts (a doubled backslash before "(", "d+", "[") are not
# read as paths. An optional Win32 device prefix (\\?\ or \\.\) is matched here
# and stripped in is_allowed().
LITERAL_ABS = re.compile(
    r"(?<![A-Za-z0-9_])(?<!\(\?)(?:\\\\[?.]\\|[A-Za-z]:[\\/]|\\\\[A-Za-z0-9._$-]{2,}[\\/])"
    r"[^\s\"'<>|;,)]+"
)
# A home shortcut or an environment variable. It expands somewhere this guard
# cannot see, so it is not provably inside the project. A plain name such as
# `~$notes.docx` (an Office lock file) is not one of these. A plain name that
# starts with `$` and a letter, such as `$recycle.bin`, still reads as a
# variable and is blocked: a known over-block.
UNRESOLVED = re.compile(
    r"^\s*(?:~(?:$|[\\/])|\$env:|\$\{|\$[A-Za-z_]|%[A-Za-z_][A-Za-z0-9_]*%)",
    re.IGNORECASE,
)
# A Windows drive or UNC path, recognised on any OS.
WINDOWS_ABS = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\)")
# \\?\C:\x means C:\x, and \\?\UNC\host\share means \\host\share.
DEVICE_PREFIX = re.compile(r"^\\\\[?.]\\(UNC\\)?", re.IGNORECASE)
# A literal POSIX path under a system top-level folder, checked only off
# Windows. Listing the folders keeps slash commands (/list-skills), closing HTML
# tags (</div>) and regex text from being read as paths. It must start a shell
# word (start, space, quote, =, <, >, (, backtick, |, ; or &), so URLs and
# in-word slashes (s/etc/x/) are not matched. A closing tag (</var>) is not a path.
POSIX_SYSTEM = re.compile(
    r"(?<![^\s\"'=<>(`|;&])(?!(?<=<)/\w+>)"
    r"/(?:etc|root|home|usr|var|opt|proc|sys|mnt|srv|boot|run|tmp|dev|Users)"
    r"(?=[/\s\"'<>|;,)`]|$)[^\s\"'<>|;,)`]*"
)
# Standard streams and program folders a command may name without reaching
# project data. Anything else under the folders above is blocked.
POSIX_EXEMPT = ("/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr", "/dev/tty")
POSIX_EXEMPT_DIRS = ("/usr/bin/", "/usr/local/bin/")


def block(path, reason):
    print(
        f"[path-guard] BLOCKED: '{path}' {reason}.\n"
        f"  Allowed: {', '.join(ALLOWED_ROOTS)}\n"
        "  Request explicit user permission before reaching outside this project.",
        file=sys.stderr,
    )
    sys.exit(2)


def is_allowed(path):
    """True when path resolves inside an allowed root.

    A relative path is resolved against the project, so `../secrets` is caught
    rather than quietly accepted. A Win32 device prefix is stripped first.
    """
    if UNRESOLVED.match(path):
        # A home shortcut or an environment variable: it expands to somewhere
        # this guard cannot see, so it is not provably inside the project.
        return False
    stripped = DEVICE_PREFIX.sub(lambda m: "\\\\" if m.group(1) else "", path)
    if stripped != path and not WINDOWS_ABS.match(stripped):
        # A device path that is not a drive or UNC path (GLOBALROOT, pipe,
        # Volume{..}). Stripping its prefix would make it look relative.
        return False
    path = stripped
    if WINDOWS_ABS.match(path) and os.name != "nt":
        # A drive or UNC path is absolute on Windows but looks relative to
        # POSIX, where it would resolve inside the project. Compare it as a
        # Windows path so it only matches a Windows root.
        resolved = ntpath.normcase(ntpath.normpath(path))
        return any(
            resolved == ntpath.normcase(ntpath.normpath(root))
            or resolved.startswith(ntpath.normcase(ntpath.normpath(root)) + "\\")
            for root in ALLOWED_ROOTS
        )
    if os.path.isabs(path):
        resolved = os.path.normpath(path)
    else:
        resolved = os.path.normpath(os.path.join(PROJECT_ROOT, path))
    # Windows paths are case-insensitive: a lowercase and an uppercase drive
    # letter name the same place.
    resolved = os.path.normcase(resolved)
    return any(
        resolved == os.path.normcase(root)
        or resolved.startswith(os.path.normcase(root) + os.sep)
        for root in ALLOWED_ROOTS
    )


def candidate_paths(tool_input, tool_name=None):
    """Every path this tool call names, across the differing field names."""
    found = []
    fields = PATH_FIELDS + (("pattern",) if tool_name in GLOB_TOOLS else ())
    for field in fields:
        value = tool_input.get(field)
        if isinstance(value, str) and value.strip():
            found.append(value)

    # Batch-edit shapes carry a list of edits, each with its own target.
    edits = tool_input.get("edits")
    if isinstance(edits, list):
        for edit in edits:
            if isinstance(edit, dict):
                value = edit.get("file_path")
                if isinstance(value, str) and value.strip():
                    found.append(value)

    # The Artifact tool publishes local files: a list of paths, and a map of
    # published path -> source (a string, or an object with a `from` path).
    file_paths = tool_input.get("file_paths")
    if isinstance(file_paths, list):
        found.extend(v for v in file_paths if isinstance(v, str) and v.strip())
    files = tool_input.get("files")
    if isinstance(files, dict):
        for source in files.values():
            if isinstance(source, dict):
                source = source.get("from")
            if isinstance(source, str) and source.strip():
                found.append(source)
    elif isinstance(files, list):
        for item in files:
            source = item.get("path") if isinstance(item, dict) else item
            if isinstance(source, str) and source.strip():
                found.append(source)
    return found


def shell_paths(command):
    """Literal absolute paths named in a shell command.

    This is a speed bump, not a boundary. An environment variable, a relative
    path, or a `cd` into another directory all defeat it. It exists to catch
    the careless case; do not read it as containment, and do not rely on it
    when deciding whether reaching outside the project is safe.

    Windows drive and UNC paths are found on every OS; POSIX paths under the
    system folders in POSIX_SYSTEM only off Windows.
    """
    if not isinstance(command, str):
        return []
    found = [match.group(0).rstrip(".,;:)") for match in LITERAL_ABS.finditer(command)]
    if os.name != "nt":
        for match in POSIX_SYSTEM.finditer(command):
            path = match.group(0).rstrip(".,;:)")
            # Normalise first, so /usr/bin/../../etc is not read as a program path.
            norm = os.path.normpath(path)
            if norm in POSIX_EXEMPT or (norm + "/").startswith(POSIX_EXEMPT_DIRS):
                continue
            found.append(path)
    return found


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8")
    except Exception:
        pass
    try:
        data = json.load(sys.stdin)
    except (UnicodeDecodeError, json.JSONDecodeError):
        block("<stdin>", "cannot parse stdin - failing closed")

    if not isinstance(data, dict):
        block("<stdin>", "stdin is not a JSON object - failing closed")

    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        block("<stdin>", "tool_input is not a JSON object - failing closed")

    for path in candidate_paths(tool_input, data.get("tool_name")):
        if not is_allowed(path):
            block(path, "is outside the project root")

    for path in shell_paths(tool_input.get("command")):
        if not is_allowed(path):
            block(path, "is named in this command and is outside the project root")


if __name__ == "__main__":
    main()
