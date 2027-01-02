"""
`/auto-process` rules kept by code, for the main session and its sub-agents.

One script for several events (it reads `hook_event_name`):
- UserPromptExpansion / UserPromptSubmit: follow the mode (gate, on, off).
- PreToolUse: while full-operating mode is on, block what its Guardrails forbid.
  Library files the run listed before the user typed "go" are open for that run.
- SubagentStart / SubagentStop: record each agent and the call count in the run.

State: `runs/hook-state/<session id>.json` (gitignored). Reading shell text is a
speed bump, not a boundary; the `git status` checks stay the backstop.
"""
import datetime
import json
import os
import posixpath
import re
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or HERE.parents[1])
sys.path.insert(0, str(HERE))
from commit_gate import SHELL_C, git_calls, git_subcommands  # noqa: E402

GO = re.compile(r"(?i)(?<![a-z])(?:go|yes)(?![a-z])|ลุย|เริ่มเลย|ดำเนินการ|ทำเลย|ได้เลย|อนุมัติ|ตกลง|ทำจนเสร็จ|ทำให้เสร็จ")
NOT_GO = re.compile(r"(?i)\b(?:don['’]?t|not|no|never|wait|later|hold)\b|ไม่|อย่า|รอ|ไหม|\?")
# A go is a prompt made only of go words and these fillers: "go but change R2" is a message.
FILLER = re.compile(r"(?i)(?<![a-z])(?:ok|okay|ahead|please|pls|let['’]?s|do it|proceed|now|again|and)(?![a-z])"
                    r"|โอเค|ครับผม|ครับ|คับ|ค่ะ|คะ|จ้า|จ้ะ|นะ|เลย|แล้ว|เริ่ม|ทำ|ได้")
# "go, no need to ask" is still a go: FREE_TO_GO phrases are dropped before NOT_GO is checked.
FREE_TO_GO = re.compile(r"(?i)ไม่ต้อง(?:ถาม|หยุด|รอ|ยืนยัน)|\b(?:don['’]?t|no need to) (?:ask|stop|wait)\b")
STOP_WORDS = re.compile(r"(?i)(?<![a-z])(?:stop|cancel|abort)(?![a-z])|หยุด|ยกเลิก|พอแล้ว")
# A negation before the stop word in the same phrase ("no reason to stop", "ไม่จำเป็นต้องหยุด")
# keeps the mode on, and so does "stop is not needed". A negation later on ("Stop. Do not run more") does not.
NOT_STOP = re.compile(r"(?i)\b(?:don['’]?t|not|never|without|needn['’]?t)\b"
                      r"|\bno\b[^.,;:!\n]{0,24}?(?<![a-z])(?:stop|cancel|abort)"
                      r"|(?:อย่า|ไม่|ห้าม)[^\s,.!]{0,16}?(?:หยุด|ยกเลิก)")
STILL_ON = re.compile(r"(?i)\b(?:stop|cancel|abort)(?:\s+button)?\s+(?:never\b|(?:is|does|was)(?:\s+not\b|n['’]?t\b))")
QUESTION = re.compile(r"ไหม|\?")


def is_stop(prompt):
    word = STOP_WORDS.search(prompt)
    return bool(word) and not (NOT_STOP.search(prompt[:word.end()]) or STILL_ON.search(prompt)
                               or QUESTION.search(prompt))


def plain_go(prompt):
    text = FREE_TO_GO.sub(" ", prompt)
    if not GO.search(text) or NOT_GO.search(text):
        return False
    return not re.search("[a-z0-9\u0e00-\u0e7f]", FILLER.sub(" ", GO.sub(" ", text)), re.I)


SHORT = 60  # characters; a longer prompt is a message, not a switch
# Text the harness sends as a prompt; the user did not type it.
HARNESS = ("<task-notification", "<system-reminder", "[SYSTEM NOTIFICATION", "<agent-message", "<cross-session")

PROTECTED = re.compile(
    r"(?i)(?:^|[\s\"'=>/])(?:\.claude/(?:settings[\w.]*\.json|hooks|agents|skills|commands|lessons)\b|agent_runtime/"
    r"|CLAUDE\.md\b|\.env(?!\.example)(?:\.\w+)?(?![\w.])|runs/hook-state\b"
    r"|runs/auto-process/[^/\s]+/status\.json)")
COMMAND = r"(?i)(?:^|[;&|({`\n]|\$\(|\b(?:then|do|else|sudo|xargs|exec)\s|" + SHELL_C + r")\s*(?:\S*/)?"
# Where a shell command writes: a redirect target, the files after a writing verb
# (only the last one for copies), or inline code that writes.
REDIRECT = re.compile(r"(?:^|(?<=[^>=-]))\d?&?>{1,2}[|&]?\s*(?![=&>|\d])([^\s;&|]+)")
NOISE = re.compile(r"<\s*[^\s<;&|]+|\d?>&\d|(?:^|(?<=\s))#[^\n]*")
VERB = re.compile(COMMAND + r"(tee|cp|ln|install|truncate|touch|patch|dd|sed|perl|Set-Content|Add-Content"
                  r"|Clear-Content|Out-File|Copy-Item|New-Item)\s([^;&|\n]*)")
DOWNLOAD = re.compile(COMMAND + r"(?:curl|wget)\s([^;&|\n]*)")
DOWNLOAD_TO = re.compile(r"(?:^|\s)(?:-\w*[oO]|--output(?:-document)?)[ =]?\s*(\S+)")
BUDGET = re.compile(r"\s--(i\w*|d\w*|ca\w*)(?:[ =]+(\d+))?")
COPIES = {"cp", "ln", "install", "copy-item"}
NESTED = r"[^()]*"  # text with balanced brackets, up to six levels deep
for _ in range(6):
    NESTED = r"(?:[^()]|\(" + NESTED + r"\))*"
READERS = {"cat", "head", "tail", "grep", "rg", "ls", "wc"}
INLINE = re.compile(r"write_(?:text|bytes)\(|os\.open\(|shutil\.copy\w*\(|\)\.write(?:lines)?\("
                    r"|open\((?:" + NESTED + r",)?\s*(?:mode\s*=\s*)?[\"'](?:[wax][bt+]*|r[bt]?\+[bt]?)[\"']")
# A protected path that inline code only reads (a literal path read, listed or opened in read mode).
READ_REF = re.compile(r"""Path\(\s*(['"])[^'"\n]*\1\s*\)\.(?:read_text|read_bytes|glob|rglob|iterdir|exists|is_file"""
                      r"""|is_dir)\(|open\(\s*(['"])[^'"\n]*\2\s*(?:\)|,\s*['"]r[bt]?['"]\))(?!\.write)""")
# Shell verbs are checked outside heredoc text; code calls are checked everywhere.
REMOVES = re.compile(COMMAND + r"(?:rm|rmdir|mv|unlink|shred|del|erase|rd|move|ren|Remove-Item|Move-Item|Rename-Item"
                     r"|ri|mi)(?=\s)|find\b[^;|]*\s-delete\b")
REMOVES_CODE = re.compile(r"shutil\.(?:rmtree|move)\b|os\.(?:remove|unlink|rename|replace|rmdir)\b|\.unlink\(")
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(['\"]?)(\w+)\1[^\n]*\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", re.S)
SHELLS = re.compile(r"(?i)\b(?:ba|z|da|k|s)?sh\b|pwsh|powershell|\bcmd\b|xargs|\bsource\b|\beval\b|\bexec\b")
# In the mode a lesson candidate may be queued, never saved, decided or removed.
LESSON_SAVE = re.compile(r"lessons_queue\.py[\"']?(?:\s+--root[ =]\S+)*\s+[\"']?(auto-save|decide|forget)\b")
GIT_BLOCKED = {"commit", "push", "reset", "clean", "rm", "mv", "restore", "checkout", "switch", "stash", "rebase",
               "merge", "pull", "revert", "cherry-pick", "am", "apply", "update-ref", "filter-branch", "filter-repo",
               "fast-import", "replace", "prune", "gc"}
# These also have harmless forms (`git branch --list`), so only the arguments that delete, move or force are
# blocked. A bundle of short flags is at most 5 letters: `--sort -creatordate` is a key, not a flag.
GIT_BLOCKED_ARGS = {
    "branch": re.compile(r"(?:^|\s)(?:-[a-zA-Z]{0,2}[dDmMCf][a-zA-Z]{0,2}|--(?:d\w*|mov?e?|force?))(?=\s|$)"),
    "tag": re.compile(r"(?:^|\s)(?:-[a-zA-Z]{0,2}[df][a-zA-Z]{0,2}|--(?:d\w*|force?))(?=\s|$)"),
    "reflog": re.compile(r"^\s*(?:expire|delete|drop)\b"),
    "worktree": re.compile(r"^\s*(?:remove|prune|move)\b"),
}


def plain(text):
    """Path spellings made equal: `.claude//hooks`, `.claude/./x` and `.claude/a/../x`."""
    def tidy(match):
        word = match.group()
        if "//" not in word and "/." not in word:
            return word
        return posixpath.normpath(word) + ("/" if word.endswith("/") else "")
    return re.sub(r"[^\s\"'=>;&|]+", tidy, text.replace("\\", "/"))


def strip_heredocs(command):
    """Heredoc text written to a file is data, not commands: drop it, unless a shell reads it."""
    def drop(match):
        line = command[command.rfind("\n", 0, match.start()) + 1:match.start()]
        first, body = match.group().split("\n", 1)
        head = line + first  # the whole line, so `<<X | bash` is seen too
        bare = re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", "", line)
        keep = (SHELLS.search(head)
                or re.search(r"[\"']|(?:^|\s)#", bare)  # the `<<` is quoted or in a comment
                or bare.count("((") > bare.count("))")  # a shift in arithmetic
                or head.rstrip().endswith(("|", "\\", "&&"))  # the command goes on after the text
                or (not match.group(1) and re.search(r"\$\(|`", body)))  # bash runs these
        return match.group() if keep else first + "\nX"  # the rest of the line is still commands
    return HEREDOC.sub(drop, command)


def blocked_git(command):
    """The git subcommands in the command that the mode forbids."""
    found = git_subcommands(re.sub(r"\bstash\s+(?:list|show)\b", "log", command)) & GIT_BLOCKED
    return sorted(found | {name for name, args in git_calls(command)
                           if name in GIT_BLOCKED_ARGS and GIT_BLOCKED_ARGS[name].search(re.sub(r"[\"')]", "", args))})


def budget_flags(command):
    """(flag, number) of each `auto_status.py` option that changes the budget."""
    command = re.sub(r"[\\`]\r?\n", " ", command)

    def unquote(match):  # a quoted word loses its quotes; a comment or a quoted sentence is dropped
        text = match[1] or match[2] or ""
        return "" if match[0].startswith("#") else "Q" if re.search(r"[\s;&|]", text) else text
    command = re.sub(r"(?<!\S)#[^\n]*|\"((?:\\.|[^\"\\])*)\"|'([^']*)'", unquote, command)
    calls = re.findall(r"auto_status\.py([^;&|\n]*)", command)
    return [flag for call in calls for flag in BUDGET.findall(call)]


def state_file(data):
    session = re.sub(r"[^\w-]", "", str(data.get("session_id") or ""))[:80] or "unknown"
    return ROOT / "runs" / "hook-state" / f"{session}.json"


def load(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except FileNotFoundError:
        return {}


def save(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(f".{os.getpid()}.tmp")
    temp.write_text(json.dumps(state), encoding="utf-8")
    temp.replace(path)


def current_run(state):
    """This session's newest run started since /auto-process was typed: its folder and status."""
    best = None
    for path in (ROOT / "runs" / "auto-process").glob("*/status.json"):
        try:
            status = json.loads(path.read_text(encoding="utf-8"))
            if status.get("session") not in (None, "", state.get("session")):
                continue
            if status["started_at"] >= state["since"] and (best is None or status["started_at"] > best[1]["started_at"]):
                best = (path.parent, status)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return best


def stage_done(run, stage_id):
    return bool(run) and any(s.get("id") == stage_id and s.get("state") == "done" for s in run[1].get("stages", []))


def mode_is_on(state):
    """On after the user's "go", or once the run marks its confirm stage done."""
    mode = state.get("auto")
    return mode == "on" or (mode == "gate" and stage_done(current_run(state), "confirm"))


def unlocked_files(state):
    """The library files this run lists, checked again here: the record is only text."""
    run = current_run(state)
    names = run[1].get("unlocked") if run else None
    if not isinstance(names, list) or not names:
        return []
    sys.path.insert(0, str(HERE.parents[1] / "scripts"))
    import auto_status

    return [name for name in names if isinstance(name, str) and auto_status.unlockable(name)]


def open_unlocked(text, state):
    """Text with each unlocked file replaced by a neutral word, so only other protected files match."""
    root = re.escape(ROOT.as_posix().rstrip("/"))
    for name in state.get("unlocked") or []:
        text = re.sub(r"(?<![\w./-])(?:" + root + r"/|[.]/)?" + re.escape(name) + r"(?![\w./*?{\[-])", "UNLOCKED", text, flags=re.I)
    return text


def on_command(data):
    path = state_file(data)
    state = load(path)
    if data.get("command_name") == "auto-process":
        since = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        state.update(auto="gate", unlocked=[], since=since, session=str(data.get("session_id") or ""))
    elif state.get("auto"):
        state.pop("auto")  # the user started another command
    else:
        return
    save(path, state)


def on_prompt(data):
    prompt = str(data.get("prompt") or "").strip()
    if not prompt or prompt.startswith(HARNESS) or prompt.startswith("/"):
        return
    path = state_file(data)
    state = load(path)
    mode = state.get("auto")
    if not mode:
        return
    short = len(prompt) <= SHORT
    if (short and is_stop(prompt)) or stage_done(current_run(state), "report"):
        state.pop("auto")
        save(path, state)
    elif mode == "gate" and short and plain_go(prompt):
        # Fixed at the user's own "go": a later change of the run record opens nothing.
        state.update(auto="on", unlocked=unlocked_files(state))
        save(path, state)
        if state["unlocked"]:
            print("[auto-mode] on; unlocked for this run: " + ", ".join(state["unlocked"]))


def drop_reads(command):
    """The command without its plain reads (`cat CLAUDE.md; ...`), which cannot feed a write.

    Only for one line with no pipe, redirect, expansion or escape; anything else is kept whole.
    """
    if re.search(r"[|<>$`\\\n]", command):
        return command
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&")
    lexer.whitespace_split, lexer.commenters = True, ""
    try:
        words = list(lexer)
    except ValueError:  # an open quote
        return command
    parts = [[]]
    for word in words:
        if set(word) <= set(";&"):
            parts.append([])
        else:
            parts[-1].append(word)
    return " ; ".join(" ".join(part) for part in parts if part and part[0] not in READERS)


def writes_protected(command, state):
    """True when the command writes to a protected file, not when it only names one."""
    code = open_unlocked(plain(drop_reads(command)), state)
    command = open_unlocked(plain(command), state)
    targets = [match.group(1) for match in REDIRECT.finditer(command)]
    for match in VERB.finditer(NOISE.sub(" ", REDIRECT.sub(" ", command))):
        verb, rest = match.group(1).lower(), match.group(2)
        if verb in ("sed", "perl") and not re.search(r"(?:^|\s)(?:-\w*i|--in-place)", rest):
            continue
        words = rest.split()
        if verb in COPIES:  # the last word is the target, unless -t names it
            words = re.findall(r"(?:^|\s)(?:-\w*t\s*|--target-directory[ =])(\S+)", rest) or words[-1:]
        targets += words
    for match in DOWNLOAD.finditer(command):
        targets += DOWNLOAD_TO.findall(match.group(1))
    return (any(PROTECTED.search(target) for target in targets)
            or bool(INLINE.search(code) and PROTECTED.search(READ_REF.sub(" ", code))))


def deny(message):
    print(f"[auto-guard] BLOCKED: {message}\n  Full-operating mode is on; see the Guardrails in "
          ".claude/commands/auto-process.md. Never work around it: mark that item Unresolved (or Deferred)"
          " and continue the other requirements.", file=sys.stderr)
    sys.exit(2)


def on_tool(data):
    state = load(state_file(data))
    if not mode_is_on(state):
        return
    tool_input = data.get("tool_input") or {}
    if data.get("tool_name") in ("Agent", "Task"):
        run = current_run(state)
        if not run:
            deny("no run record, so calls cannot be counted: run scripts/auto_status.py <slug> --init first.")
        if run[1].get("calls_used", 0) * 5 >= run[1].get("calls_declared", 0) * 6:
            deny(f"sub-agent budget used: {run[1]['calls_used']} of {run[1]['calls_declared']} declared (limit 120%).")
        return
    target = plain(str(tool_input.get("file_path") or tool_input.get("notebook_path") or ""))
    if target and PROTECTED.search(open_unlocked(target, state)):
        deny(f"this file is protected in the mode: {target}")
    command = str(tool_input.get("command") or "")
    blocked = blocked_git(command)
    if blocked:
        deny(f"git {blocked[0]} is not allowed in the mode.")
    if REMOVES.search(strip_heredocs(command)) or REMOVES_CODE.search(command):
        deny("deleting or moving files is not allowed in the mode.")
    if LESSON_SAVE.search(command):
        deny("lessons are only queued in the mode; saving and deciding wait until it is off.")
    changes = budget_flags(command)
    run = current_run(state) if changes else None
    if run and any(not flag.startswith("ca") or int(count or 0) < run[1].get("calls_used", 0) for flag, count in changes):
        deny("the call budget is fixed after \"go\"; only the user can raise it, and the count never goes down.")
    if writes_protected(command, state):
        deny("this command writes to a protected file.")


def on_agent(data, running):
    name = str(data.get("agent_type") or "").strip()
    state = load(state_file(data))
    run = current_run(state) if name and state.get("auto") else None
    if not run:
        return
    sys.path.insert(0, str(HERE.parents[1] / "scripts"))
    import auto_status

    folder = run[0]
    with auto_status.locked(folder):
        status = json.loads((folder / "status.json").read_text(encoding="utf-8"))
        known = next((a for a in status.get("agents", []) if a["name"] == name), {})
        stage = (status.get("current") if running else known.get("at")) or status.get("current") or "gate"
        if running:
            status["calls_used"] = status.get("calls_used", 0) + 1
        # Agents of one type share an entry: it is done when the last one stops.
        active = max(known.get("active", 0) + (1 if running else -1), 0)
        if auto_status.set_agent(status, name, stage, "running" if active else "done"):
            next(a for a in status["agents"] if a["name"] == name)["active"] = active
        auto_status.save(folder, status)


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8")
    except Exception:
        pass
    event = ""
    try:
        data = json.load(sys.stdin)
        event = data.get("hook_event_name", "")
        if event == "PreToolUse":
            on_tool(data)
        elif event == "UserPromptExpansion":
            on_command(data)
        elif event == "UserPromptSubmit":
            on_prompt(data)
        elif event in ("SubagentStart", "SubagentStop"):
            on_agent(data, event == "SubagentStart")
    except Exception as error:
        print(f"[auto-mode] {event or 'input'}: {error}", file=sys.stderr)
        # The guard fails closed; the other events never stop the session.
        sys.exit(2 if event == "PreToolUse" else 1)


if __name__ == "__main__":
    main()
