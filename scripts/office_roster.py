"""The real agents and their clusters, read from `.claude/agents/*.md`.

`agent_graph.py` builds its index from this list. A new cluster needs a row in
CLUSTERS and its file-name prefix in PREFIX; an agent without one is an error.

Stdlib only. No model, no network.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / ".claude" / "agents"
# Cluster id and display name, in the order of the index.
CLUSTERS = [
    ("library", "Library core"),
    ("audit", "Audit core"),
    ("projects", "Projects"),
    ("dqa", "DQA"),
    ("webapp", "Web App"),
    ("automation", "Python Automation"),
    ("game", "Game"),
    ("reviewer", "Reviewer-anything"),
    ("rea", "REA"),
    ("security", "Security Learning"),
]
# File-name prefix → cluster id; the first match wins.
PREFIX = [
    ("dqa-", "dqa"), ("game-", "game"), ("thaidoc-", "reviewer"), ("webreview-", "reviewer"), ("presreview-", "reviewer"),
    ("pipeline-", "webapp"), ("automation-", "automation"), ("python-automation-", "automation"),
    ("security-", "security"), ("rea-", "rea"), ("pa-right-hand-", "audit"),
    ("project-manager-", "projects"), ("design-lead-", "projects"),
    ("learning-manager-", "library"), ("architect-", "library"), ("bug-fixer-", "library"), ("code-mentor-", "library"), ("workflow-monitor-", "library"),
]
SKIP = {"base-agent"}  # shared contract, not a persona
NAME = re.compile(r"^name:\s*(.+?)\s*$", re.M)
ABOUT = re.compile(r"^description:\s*(.+?)\s*$", re.M)
ABOUT_MAX = 170


def about(head: str) -> str:
    """First sentence of the description, without a leading [TAG]: what the agent is for."""
    match = ABOUT.search(head)
    text = re.sub(r"^\[[^\]]*\]\s*", "", match[1].strip("\"' ")) if match else ""
    text = re.split(r"(?<=[a-z)])\. ", text)[0].rstrip(".")
    return text if len(text) <= ABOUT_MAX else text[: ABOUT_MAX - 1].rstrip() + "…"


def roster(agents_dir: Path = AGENTS) -> dict:
    agents = []
    for path in sorted(agents_dir.glob("*.md")):
        stem = path.stem
        if stem in SKIP:
            continue
        head = path.read_text(encoding="utf-8").split("---", 2)
        match = NAME.search(head[1] if len(head) > 2 else "")
        if not match:
            raise SystemExit(f"no name in {path.name}")
        cluster = next((c for p, c in PREFIX if stem.startswith(p)), None)
        if cluster is None:
            raise SystemExit(f"no cluster for {path.name}: add its prefix to PREFIX")
        agents.append({"name": match[1], "cluster": cluster,
                       "main": stem.endswith("-main-agent"), "about": about(head[1])})
    order = {c[0]: i for i, c in enumerate(CLUSTERS)}
    agents.sort(key=lambda a: (order[a["cluster"]], not a["main"], a["name"]))
    return {"clusters": [{"id": c, "name": n} for c, n in CLUSTERS],
            "agents": agents}

