"""
Session and agent events for the Agent Office Monitor (`my-project/agent-office-monitor/`).

Writes one small JSON file per event to `runs/office/live/` (gitignored, this computer only).
Kept: session id and title, agent name and id, the short task name of an agent call, state, time.
Never kept: prompts, replies, tool input or output. E-mail addresses and phone numbers in names
are masked. A task name is removed when its agent ends; every event is removed after a day.
Never blocks: an error is one line on stderr and exit code 0. No model call, no network.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
LIVE = ROOT / "runs" / "office" / "live"
DAY = 24 * 3600
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<![\w-])(?:\+66[ .-]?|0)\d(?:[ .-]?\d){7,8}(?!\w)")


def short(value, limit):
    """One masked line of text."""
    text = " ".join(str(value or "").split())
    return PHONE.sub("[phone]", EMAIL.sub("[email]", text))[:limit]


def ident(value):
    """An id that is safe in a file name."""
    return re.sub(r"[^A-Za-z0-9_-]", "", str(value or ""))[:80]


def event(data):
    """(file name without the session, document) for one hook call, or None."""
    name = data.get("hook_event_name")
    turn, agent_id, call = ident(data.get("prompt_id")), ident(data.get("agent_id")), ident(data.get("tool_use_id"))
    state = {"UserPromptSubmit": "working", "Notification": "waiting", "Stop": "done", "StopFailure": "failed",
             "Interrupt": "done"}.get(name)
    if state:
        doc = {"kind": "session", "state": state, "turn": turn or "turn"}
        if name == "UserPromptSubmit" and data.get("session_title"):
            doc["title"] = short(data["session_title"], 120)
        # without a turn id, the newest event of the session replaces the older one
        return (f"{turn}-{name}" if turn else "turn"), doc
    if name in ("SubagentStart", "SubagentStop") and agent_id:
        running = name == "SubagentStart"
        return f"{agent_id}-{'start' if running else 'stop'}", {
            "kind": "agent", "agent": short(data.get("agent_type"), 60), "agentId": agent_id,
            "state": "running" if running else "done"}
    if data.get("tool_name") in ("Agent", "Task") and call:
        if name == "PreToolUse":
            tool = data.get("tool_input") or {}
            return f"{call}-task", {"kind": "task", "agent": short(tool.get("subagent_type") or "general-purpose", 60),
                                    "task": short(tool.get("description"), 120), "call": call, "state": "running"}
        response = data.get("tool_response")
        started = ident(response.get("agentId")) if isinstance(response, dict) else ""
        if name == "PostToolUse" and started:
            return f"{call}-link", {"kind": "task", "agentId": started, "call": call, "state": "linked"}
    return None


def write(name, doc):
    LIVE.mkdir(parents=True, exist_ok=True)
    temp = LIVE / f"{name}.{os.getpid()}.tmp"
    temp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    temp.replace(LIVE / f"{name}.json")


def tidy(session, ended_agent=""):
    """Remove old events, and the task name of an agent that has ended."""
    now = time.time()
    for path in LIVE.glob("*"):
        try:
            if now - path.stat().st_mtime > DAY:
                path.unlink()
        except OSError:
            continue
    stopped = {ended_agent} | {p.name[len(session) + 1:-len("-stop.json")] for p in LIVE.glob(f"{session}-*-stop.json")}
    for link in LIVE.glob(f"{session}-*-link.json"):
        try:
            if json.loads(link.read_text(encoding="utf-8")).get("agentId") in stopped:
                link.with_name(link.name[: -len("link.json")] + "task.json").unlink(missing_ok=True)
        except (OSError, ValueError):
            continue


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        data = json.load(sys.stdin)
        session = ident(data.get("session_id"))
        found = event(data) if session else None
        if not found:
            return
        name, doc = found
        write(f"{session}-{name}", {"session": session, "at": int(time.time() * 1000), **doc})
        if doc["state"] in ("done", "linked") or doc["kind"] == "session":
            tidy(session, doc.get("agentId", "") if doc["kind"] == "agent" else "")
    except Exception as error:
        print(f"[office-event] not recorded: {type(error).__name__}", file=sys.stderr)


if __name__ == "__main__":
    main()
