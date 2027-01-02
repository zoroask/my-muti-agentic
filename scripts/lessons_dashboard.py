"""Agent learning data for the live claude.ai dashboard.

    python scripts/lessons_dashboard.py                        # writes runs/lessons-db/
    python scripts/lessons_dashboard.py --versions v.json      # pin existing documents
    python scripts/lessons_dashboard.py --root some/project    # another project root

The dashboard page (`scripts/lessons_dashboard_page.html`) reads the artifact's
own `db`. This script turns the lesson files into the documents the page reads,
and a manifest of `ArtifactData` batch writes. Claude runs the batches during
core-process Stage 10 step 8 (see `.claude/lessons/README.md`).

Reads three things, all inside the project and all without a model or network:
  - `.claude/agents/*.md`    which personas are active, and their cluster
  - `.claude/lessons/*.md`   the approved lessons each agent has now
  - `.claude/lessons/log.md` every lesson candidate and the user's verdict

What reaches the database is already redacted: agent file names are replaced by
a short hash, and the text of a rejected candidate is never exported.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT, ROOT / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import lessons_queue  # noqa: E402
from agent_runtime import audit, registry  # noqa: E402

BUDGET = audit.LESSONS_MAX_LINES
BUDGET_WARN = lessons_queue.MERGE_AT
REJECT_MIN_PROPOSALS = 4
REJECT_ALERT_RATE = 0.5
LOG_PER_AGENT = 500  # newest log rows kept per agent, so a document stays far below 256 KiB
BATCH_SIZE = 50  # ArtifactData batch limit

LOG_NAME = audit.LESSONS_LOG
NOT_LESSON_FILES = {"README.md", LOG_NAME, audit.LESSONS_QUEUE}
APPROVED = {"approved", "edited", "auto"}
VERDICTS = APPROVED | {"rejected", "forgotten"}
NO_TOPIC = "ไม่ระบุหัวข้อ"

# File-name prefix → cluster. Anything else is a core library agent.
CLUSTERS: tuple[tuple[str, str], ...] = (
    ("game-", "Game"),
    ("thaidoc-", "Reviewer-anything"),
    ("webreview-", "Reviewer-anything"),
    ("presreview-", "Reviewer-anything"),
    ("automation-", "Automation"),
    ("python-automation-", "Automation"),
    ("security-", "Security"),
    ("dqa-", "Data Quality"),
    ("pipeline-", "Web App"),
)
CORE = "Core"

DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
LOG_ROW = re.compile(r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(.*?)\s*\|?\s*$")


def cluster_of(stem: str) -> str:
    for prefix, name in CLUSTERS:
        if stem.startswith(prefix):
            return name
    return CORE


def doc_id(stem: str) -> str:
    """Stable, non-reversible document id: the database never sees a file name."""
    return hashlib.sha1(stem.encode("utf-8")).hexdigest()[:10]


@dataclass
class LogEntry:
    date: dt.date
    agent: str
    verdict: str
    rule: str


@dataclass
class AgentStats:
    stem: str
    name: str
    cluster: str
    lessons: int = 0
    lines: int = 0
    last: dt.date | None = None
    approved: int = 0
    rejected: int = 0
    rows: list[tuple[dt.date | None, str, str]] = field(default_factory=list)  # (date, topic, rule)

    @property
    def proposed(self) -> int:
        return self.approved + self.rejected

    @property
    def reject_rate(self) -> float | None:
        return self.rejected / self.proposed if self.proposed else None


@dataclass
class Dashboard:
    agents: list[AgentStats]
    log: list[LogEntry]
    findings: list[audit.Finding]
    unknown_agents: list[str] = field(default_factory=list)
    pending: list[lessons_queue.Item] = field(default_factory=list)

    @property
    def total_lessons(self) -> int:
        return sum(agent.lessons for agent in self.agents)

    @property
    def near_budget(self) -> list[AgentStats]:
        return [agent for agent in self.agents if agent.lines >= BUDGET_WARN]

    @property
    def high_reject(self) -> list[AgentStats]:
        return [
            agent for agent in self.agents
            if agent.proposed >= REJECT_MIN_PROPOSALS and (agent.reject_rate or 0) > REJECT_ALERT_RATE
        ]


# --- reading -------------------------------------------------------------


def parse_log(text: str) -> list[LogEntry]:
    """Read `| date | agent | verdict | rule |` rows; header and junk are skipped."""
    entries: list[LogEntry] = []
    for line in text.lstrip("﻿").splitlines():
        match = LOG_ROW.match(line.strip())
        if not match:
            continue
        date_text, agent, verdict, rule = match.groups()
        verdict = verdict.strip().lower()
        if verdict not in VERDICTS:
            continue
        try:
            date = dt.date.fromisoformat(date_text)
        except ValueError:
            continue
        entries.append(LogEntry(date, agent.strip().removesuffix(".md"), verdict, rule.strip()))
    return entries


def split_lesson(line: str) -> tuple[dt.date | None, str, str]:
    """`- <date> · <topic> · <rule>` → (date, topic, rule); a missing topic is NO_TOPIC."""
    parts = [part.strip() for part in line[2:].split("·")]
    day = None
    if len(parts) >= 2:
        try:
            day = dt.date.fromisoformat(parts[0])
        except ValueError:
            day = None
    rest = parts[1:] if day else parts
    if len(rest) >= 2:
        return day, rest[0] or NO_TOPIC, " · ".join(rest[1:])
    return day, NO_TOPIC, rest[-1] if rest else ""


def _lesson_file_stats(path: Path) -> tuple[int, int, dt.date | None, list[tuple[dt.date | None, str, str]]]:
    """Lessons (top-level `- ` items), non-empty lines, newest date, and parsed rows."""
    text = path.read_text(encoding="utf-8-sig")
    lines = [line for line in text.splitlines() if line.strip()]
    items = [line for line in lines if line.startswith("- ")]
    dates = []
    for found in DATE.findall(text):
        try:
            dates.append(dt.date.fromisoformat(found))
        except ValueError:
            pass
    return len(items), len(lines), max(dates) if dates else None, [split_lesson(line) for line in items]


def collect(root: Path | None = None) -> Dashboard:
    root = root or registry.project_root()
    agents_dir = root / ".claude" / "agents"
    lessons_dir = root / ".claude" / "lessons"

    agents: dict[str, AgentStats] = {}
    for path in sorted(agents_dir.glob("*.md")):
        if path.stem in audit.LESSONS_EXEMPT:
            continue
        fields, _ = registry.parse_frontmatter(path.read_text(encoding="utf-8-sig"))
        if fields.get("description", "").startswith("[RETIRED]"):
            continue
        agents[path.stem] = AgentStats(path.stem, fields.get("name") or path.stem, cluster_of(path.stem))

    if lessons_dir.is_dir():
        for path in sorted(lessons_dir.glob("*.md")):
            if path.name in NOT_LESSON_FILES or path.stem not in agents:
                continue
            stats = agents[path.stem]
            stats.lessons, stats.lines, stats.last, stats.rows = _lesson_file_stats(path)

    log_path = lessons_dir / LOG_NAME
    log = parse_log(log_path.read_text(encoding="utf-8-sig")) if log_path.is_file() else []
    unknown: set[str] = set()
    for entry in log:
        stats = agents.get(entry.agent)
        if stats is None:
            unknown.add(entry.agent)
        elif entry.verdict in APPROVED:
            stats.approved += 1
        elif entry.verdict == "rejected":
            stats.rejected += 1

    return Dashboard(
        agents=list(agents.values()),
        log=log,
        findings=audit.check_lessons(root).findings,
        unknown_agents=sorted(unknown),
        pending=lessons_queue.Store(root).items(),
    )


def alert_count(board: Dashboard) -> int:
    return len(board.findings) + len(board.near_budget) + len(board.high_reject) + len(board.unknown_agents)


# --- export --------------------------------------------------------------


def agent_document(board: Dashboard, agent: AgentStats) -> dict:
    """One agent as the page reads it. No file name; the text of a rule the user rejected or forgot is dropped."""
    newest = {lessons_queue.same(e.rule): e.verdict for e in board.log}
    kept = {rule for rule, verdict in newest.items() if verdict in APPROVED}
    mine = sorted((e for e in board.log if e.agent == agent.stem), key=lambda e: e.date)[-LOG_PER_AGENT:]
    return {
        "name": agent.name,
        "cluster": agent.cluster,
        "lessons": agent.lessons,
        "lines": agent.lines,
        "last": agent.last.isoformat() if agent.last else "",
        "approved": agent.approved,
        "rejected": agent.rejected,
        "rules": [{"d": day.isoformat() if day else "", "t": topic, "r": rule} for day, topic, rule in agent.rows],
        "log": [
            {"d": e.date.isoformat(), "v": e.verdict, "r": e.rule if e.verdict in APPROVED and lessons_queue.same(e.rule) in kept else ""}
            for e in mine
        ],
    }


def pending_document(board: Dashboard) -> dict:
    """The queue in full, so the user can read every item before deciding."""
    agents = {agent.stem: agent for agent in board.agents}
    return {"items": [
        {
            "id": item.id, "d": item.date, "t": item.topic, "r": item.rule, "w": item.why, "k": item.kind,
            "g": item.groups(), "a": item.advice, "s": item.suggested,
            "name": agents[item.agent].name if item.agent in agents else "ไม่ระบุเอเจนต์",
            "cluster": agents[item.agent].cluster if item.agent in agents else CORE,
        }
        for item in board.pending
    ]}


def build_documents(board: Dashboard, synced_at: str) -> dict[tuple[str, str], dict]:
    docs: dict[tuple[str, str], dict] = {}
    for agent in board.agents:
        docs[("agents", doc_id(agent.stem))] = agent_document(board, agent)
    docs[("meta", "pending")] = pending_document(board)
    docs[("meta", "sync")] = {
        "syncedAt": synced_at,
        "agents": len(board.agents),
        "lessons": board.total_lessons,
        "pending": len(board.pending),
    }
    return docs


def export(board: Dashboard, out_dir: Path, versions: dict[str, int] | None = None, synced_at: str | None = None) -> dict:
    """Write one JSON file per document and a manifest of ArtifactData batches.

    `versions` maps "collection/id" to the version Claude just read: an existing
    document is then written with `if_version`, and an agent document that is no
    longer exported is deleted.
    """
    versions = versions or {}
    synced_at = synced_at or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    docs = build_documents(board, synced_at)
    out_dir = out_dir.resolve()

    writes: list[dict] = []
    for (collection, ident), body in docs.items():
        path = out_dir / collection / f"{ident}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
        entry = {"op": "set", "collection": collection, "doc_id": ident, "file_path": str(path)}
        key = f"{collection}/{ident}"
        if key in versions:
            entry["if_version"] = versions[key]
        writes.append(entry)
    for key, version in sorted(versions.items()):
        collection, ident = key.split("/", 1)
        if collection == "agents" and (collection, ident) not in docs:
            writes.append({"op": "delete", "collection": collection, "doc_id": ident, "if_version": version})

    batches = [writes[i:i + BATCH_SIZE] for i in range(0, len(writes), BATCH_SIZE)]
    manifest = {"syncedAt": synced_at, "documents": len(docs), "batches": batches}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export agent lessons for the live dashboard.")
    parser.add_argument("--db-json", default=str(ROOT / "runs" / "lessons-db"), help="output folder")
    parser.add_argument("--versions", help="JSON file {\"agents/<id>\": version, ...} read from the database")
    parser.add_argument("--root", help="project root (default: this project)")
    args = parser.parse_args(argv)

    board = collect(Path(args.root).resolve() if args.root else None)
    versions = json.loads(Path(args.versions).read_text(encoding="utf-8")) if args.versions else None
    out_dir = Path(args.db_json)
    manifest = export(board, out_dir, versions)

    learning = sum(1 for agent in board.agents if agent.lessons)
    print(f"AGENTS_LEARNING={learning}/{len(board.agents)}")
    print(f"LESSONS={board.total_lessons}")
    print(f"PENDING={len(board.pending)}")
    print(f"LOG_ENTRIES={len(board.log)}")
    print(f"DOCUMENTS={manifest['documents']}")
    print(f"BATCHES={len(manifest['batches'])}")
    print(f"ALERTS={alert_count(board)}")
    print(f"MANIFEST={out_dir.resolve() / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
