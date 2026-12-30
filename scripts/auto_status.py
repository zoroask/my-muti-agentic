"""Progress record of one `/auto-process` run, kept by code.

    python scripts/auto_status.py <slug> --init --title "..." --declared 60
    python scripts/auto_status.py <slug> --stage build --state running [--note "..."] [--calls 4]
    python scripts/auto_status.py <slug> --list deferred "commit the change"

Writes `runs/auto-process/<slug>/status.json` (gitignored). The `auto_mode.py`
hook reads it for the mode, the call count and the budget. No model, no network.

Only short one-line text is stored: newlines are collapsed, emails and phone
numbers are masked and the length is capped. Never pass file contents.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGES = ("gate", "design", "confirm", "history", "skills", "plan", "build",
          "checks", "cross-audit", "fix", "report")
STATES = ("running", "done", "failed", "skipped")
AGENT_STATES = STATES + ("waiting",)
REQ_STATES = ("pending", "running", "done", "failed")
REQ_MAX = 40
LISTS = ("deferred", "unverified", "unresolved")
NOTE_MAX = 200
LIST_MAX = 100
# Library files the user may unlock for one run, named one by one before "go". Never the files
# that enforce the run itself, `.env`, settings or lessons.
UNLOCKABLE = re.compile(r"CLAUDE[.]md|(?:agent_runtime|[.]claude/(?:agents|skills|commands|hooks))"
                        r"(?:/[\w-][\w.-]*)+[.]\w+")
ENFORCERS = {".claude/hooks/auto_mode.py", ".claude/hooks/commit_gate.py"}
AGENT_MAX = 60  # agents in one run
CLUSTERS = ("library", "audit", "projects", "webapp", "automation", "game", "reviewer", "rea", "security", "other")
ROLES = ("lead", "design", "coder", "reviewer", "auditor", "other")
NAME_MAX = 60  # must hold every name in .claude/agents/

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<![\w-])(?:\+66[ .-]?|0)\d(?:[ .-]?\d){7,8}(?!\w)")


def clean(text: str) -> str:
    """One masked line of at most NOTE_MAX characters."""
    text = " ".join(text.split())
    text = PHONE.sub("[phone]", EMAIL.sub("[email]", text))
    return text if len(text) <= NOTE_MAX else text[: NOTE_MAX - 1] + "…"


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def new_status(slug: str, title: str, declared: int) -> dict:
    stamp = now()
    return {
        "slug": slug,
        "session": os.environ.get("CLAUDE_CODE_SESSION_ID", ""),  # auto_mode.py binds the run to its session
        "title": clean(title),
        "started_at": stamp,
        "updated_at": stamp,
        "current": "",
        "note": "",
        "calls_used": 0,
        "calls_declared": declared,
        "stages": [{"id": s, "state": "pending", "start": "", "end": "", "note": ""} for s in STAGES],
        "agents": [],
        "requirements": [],
        **{name: [] for name in LISTS},
    }


def set_stage(status: dict, stage_id: str, state: str, note: str | None = None) -> None:
    """A stage may run again (fix rounds): it keeps its first start time."""
    stage = next(s for s in status["stages"] if s["id"] == stage_id)
    stamp = now()
    stage["state"] = state
    if state == "running":
        stage["start"] = stage["start"] or stamp
        stage["end"] = ""
        status["current"] = stage_id
    else:
        stage["end"] = stamp
        if status["current"] == stage_id:
            status["current"] = ""
    if note is not None:
        stage["note"] = status["note"] = clean(note)


def set_agent(status: dict, name: str, at: str, state: str, note: str | None = None,
              cluster: str | None = None, role: str | None = None) -> bool:
    """One sub-agent's stage and state."""
    name = clean(name)[:NAME_MAX]
    agents = status.setdefault("agents", [])
    agent = next((a for a in agents if a["name"] == name), None)
    if agent is None:
        if not name or len(agents) >= AGENT_MAX:
            return False
        agent = {"name": name, "cluster": "other", "role": "other", "at": at, "state": state, "note": "", "updated": ""}
        agents.append(agent)
    agent.update(at=at, state=state, updated=now())
    if cluster:
        agent["cluster"] = cluster
    if role:
        agent["role"] = role
    if note is not None:
        agent["note"] = clean(note)
    return True


def set_requirement(status: dict, ident: str, text: str, state: str) -> bool:
    """Add a requirement, or update the one with the same id."""
    ident = clean(ident)[:12]
    reqs = status.setdefault("requirements", [])
    req = next((r for r in reqs if r["id"] == ident), None)
    if req is None:
        if not ident or len(reqs) >= REQ_MAX:
            return False
        req = {"id": ident}
        reqs.append(req)
    req.update(text=clean(text), state=state)
    return True


def unlockable(path: str) -> bool:
    """True for one exact library file (no folder, no `..`) that a run may be allowed to change."""
    return bool(UNLOCKABLE.fullmatch(path)) and path.lower() not in ENFORCERS


def add_item(status: dict, name: str, text: str) -> None:
    item = clean(text)
    if item and item not in status[name] and len(status[name]) < LIST_MAX:
        status[name].append(item)


@contextlib.contextmanager
def locked(folder: Path, wait: float = 5.0):
    """One writer at a time: hooks record parallel sub-agents in the same file."""
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / "status.lock"
    end = time.monotonic() + wait
    while True:
        try:
            lock.touch(exist_ok=False)
            break
        except (FileExistsError, PermissionError):
            with contextlib.suppress(OSError):
                if time.time() - lock.stat().st_mtime > 30:  # left by a killed process
                    lock.unlink()
                    continue
            if time.monotonic() > end:
                raise TimeoutError(f"status file is locked: {lock}") from None
            time.sleep(0.02)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def save(folder: Path, status: dict) -> None:
    status["updated_at"] = now()
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(status, ensure_ascii=False, indent=1)
    temp = folder / "status.json.tmp"
    temp.write_text(text, encoding="utf-8")
    temp.replace(folder / "status.json")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Record the progress of one /auto-process run.")
    parser.add_argument("slug", help="task slug: lowercase letters, digits and hyphens")
    parser.add_argument("--init", action="store_true", help="start a new run")
    parser.add_argument("--title", help="task title (with --init)")
    parser.add_argument("--declared", type=int, help="declared sub-agent call budget")
    parser.add_argument("--stage", choices=STAGES)
    parser.add_argument("--state", choices=STATES)
    parser.add_argument("--note", help=f"one line, cut to {NOTE_MAX} characters")
    parser.add_argument("--calls", type=int, help="sub-agent calls used so far (total)")
    parser.add_argument("--list", nargs=2, action="append", default=[], metavar=("NAME", "TEXT"),
                        help="add an item to " + ", ".join(LISTS))
    parser.add_argument("--req", nargs=3, action="append", default=[], metavar=("ID", "TEXT", "STATE"),
                        help="add or update a requirement; STATE is " + ", ".join(REQ_STATES))
    parser.add_argument("--unlock", action="append", default=[], metavar="FILE",
                        help="library file this run may change; only before the user says go")
    parser.add_argument("--agent", help=f"sub-agent name (max {NAME_MAX} characters)")
    parser.add_argument("--at", choices=STAGES, help="stage zone the sub-agent works in (with --agent)")
    parser.add_argument("--agent-state", choices=AGENT_STATES, help="sub-agent state (with --agent)")
    parser.add_argument("--cluster", choices=CLUSTERS, help="cluster of the sub-agent (with --agent); default: other")
    parser.add_argument("--role", choices=ROLES, help="role of the sub-agent (with --agent)")
    parser.add_argument("--agent-note", help="what the sub-agent is doing, one line")
    parser.add_argument("--root", help="project root (default: this project)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not SLUG.fullmatch(args.slug):
        parser.error("slug must be lowercase letters, digits and hyphens (max 64)")
    if bool(args.stage) != bool(args.state):
        parser.error("--stage and --state go together")
    if args.note is not None and not args.stage:
        parser.error("--note needs --stage")
    if bool(args.agent) != bool(args.at and args.agent_state):
        parser.error("--agent needs --at and --agent-state")
    if (args.at or args.agent_state) and not args.agent:
        parser.error("--at and --agent-state need --agent")
    if (args.cluster or args.role) and not args.agent:
        parser.error("--cluster and --role need --agent")
    if args.agent_note is not None and not args.agent:
        parser.error("--agent-note needs --agent")
    if any(value is not None and value < 0 for value in (args.calls, args.declared)):
        parser.error("--calls and --declared cannot be negative")
    for name, _ in args.list:
        if name not in LISTS:
            parser.error(f"--list name must be one of: {', '.join(LISTS)}")

    for _, _, state in args.req:
        if state not in REQ_STATES:
            parser.error(f"--req state must be one of: {', '.join(REQ_STATES)}")

    root = Path(args.root).resolve() if args.root else ROOT
    folder = root / "runs" / "auto-process" / args.slug
    path = folder / "status.json"
    with locked(folder):
        if args.init:
            if not args.title or args.declared is None:
                parser.error("--init needs --title and --declared")
            if path.exists():
                parser.error(f"run already exists: {path}")
            status = new_status(args.slug, args.title, args.declared)
        else:
            if not path.is_file():
                parser.error(f"no run yet, use --init first: {path}")
            status = json.loads(path.read_text(encoding="utf-8"))

        for name in args.unlock:
            if any(s["id"] == "confirm" and s["state"] == "done" for s in status["stages"]):
                parser.error("--unlock: the list is fixed after the user says go")
            if not unlockable(name):
                parser.error(f"--unlock: not a library file that can be unlocked: {name}")
            if name not in status.setdefault("unlocked", []):
                status["unlocked"].append(name)
        if args.declared is not None:
            status["calls_declared"] = args.declared
        if args.calls is not None:
            status["calls_used"] = args.calls
        if args.stage:
            set_stage(status, args.stage, args.state, args.note)
        for name, text in args.list:
            add_item(status, name, text)
        for ident, text, state in args.req:
            if not set_requirement(status, ident, text, state):
                parser.error(f"--req: id is empty or the run already has {REQ_MAX} requirements")
        if args.agent and not set_agent(status, args.agent, args.at, args.agent_state, args.agent_note,
                                         args.cluster, args.role):
            parser.error(f"--agent: name is empty or the run already has {AGENT_MAX} agents")
        save(folder, status)

    print(f"CALLS={status['calls_used']}/{status['calls_declared']}")
    # Above 120% of the declared budget the run must stop.
    print(f"OVER_BUDGET={'yes' if status['calls_used'] * 5 > status['calls_declared'] * 6 else 'no'}")
    print(f"STATUS_JSON={path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
