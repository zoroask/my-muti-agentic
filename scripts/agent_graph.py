"""Index of the real agents: who does what, who works with whom, what uses them.

    python scripts/agent_graph.py "check a data file"   # best agents for a task
    python scripts/agent_graph.py --impact "Bug Fixer"  # every file that names an agent
    python scripts/agent_graph.py --write               # rebuild .claude/agent-graph.md
    python scripts/agent_graph.py --check               # exit 1 if that file is stale

Everything comes from `.claude/agents/`, `.claude/commands/`, `.claude/skills/`
and the clusters in office_roster.py, so nothing is kept by hand. Agents without
a shell search `.claude/agent-graph.md` with Grep: one line per agent.

The search matches words, not meaning: English works best, and Thai works for the
trigger words in `.claude/skills/README.md`. A link means "names this agent", not
"may call it". No model, no network.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import office_roster  # noqa: E402

INDEX = Path(".claude/agent-graph.md")
TASK_MAX = 150  # characters of the description kept in the index
TOP = 3
# This name is also an ordinary phrase, so it counts only where it is marked as a name.
PHRASES = {"Data Quality": r"(?:[`\"*|→>]\s*Data Quality(?=\s*[`\"*|→(<])|Data Quality(?= (?:sub-)?agent\b))"}
STOP = set("a an and any are as at be by can do does for from get give has have how i in into is it its me my need of on "
           "or our please so some that the their them then this to up us use used want was we what when where which who "
           "why will with you your invoke agent cluster main sub never only not".split())
ALIKE = {"website": "web", "site": "web", "webpage": "web", "spreadsheet": "excel", "xlsx": "excel"}
THAI = re.compile(r"[\u0e00-\u0e7f]+")


@dataclass
class Agent:
    name: str
    file: str
    cluster: str  # cluster id
    label: str  # cluster display name
    main: bool
    task: str
    text: str
    lead: str = ""
    links: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    triggers: str = ""


def pattern(name: str) -> re.Pattern:
    return re.compile(PHRASES.get(name) or rf"(?<![\w-]){re.escape(name)}(?![\w-])")


def description(text: str) -> str:
    match = re.search(r"^description:\s*(.+?)\s*$", text, re.M)
    return match[1].strip("\"'") if match else ""


def short_task(text: str) -> str:
    """The sentences that fit, from "Invoke when ..." on: the opening often names only the cluster."""
    sentences = re.split(r"(?<=[.!?])\s+", re.sub(r"^\[[^\]]*\]\s*", "", text))
    start = next((i for i, s in enumerate(sentences) if re.match(r"Invoke (?!first|with|after|by|before)", s)), 0)
    kept = ""
    for sentence in sentences[start:]:
        if kept and len(kept) + len(sentence) >= TASK_MAX:
            break
        kept = f"{kept} {sentence}".strip()
    return kept if len(kept) <= TASK_MAX else kept[:TASK_MAX].rsplit(" ", 1)[0] + "…"


def build(root: Path = ROOT) -> list[Agent]:
    folder = root / ".claude"
    data = office_roster.roster(folder / "agents")
    labels = {c["id"]: c["name"] for c in data["clusters"]}
    known = {a["name"]: a for a in data["agents"]}
    agents: dict[str, Agent] = {}
    for path in sorted((folder / "agents").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        match = office_roster.NAME.search(text)
        entry = known.get(match[1]) if match else None
        if entry:
            agents[match[1]] = Agent(match[1], path.name, entry["cluster"], labels[entry["cluster"]], entry["main"],
                                     short_task(description(text)), text)
    leads: dict[str, list[str]] = {}
    for agent in agents.values():
        if agent.main:
            leads.setdefault(agent.cluster, []).append(agent.name)
    names = {name: pattern(name) for name in agents}
    commands = {f"/{p.stem}": p.read_text(encoding="utf-8") for p in sorted((folder / "commands").glob("*.md"))}
    skills = {p.parent.name: p.read_text(encoding="utf-8") for p in sorted((folder / "skills").glob("*/SKILL.md"))}
    readme = folder / "skills" / "README.md"
    rows = {}
    if readme.is_file():
        rows = {m[1]: m[0] for m in re.finditer(r"^\| `([\w-]+)\.md` \|.*$", readme.read_text(encoding="utf-8"), re.M)}
    for agent in agents.values():
        own = [n for n in leads.get(agent.cluster, []) if n != agent.name]
        # Two leads may share a cluster: take the one with the same file prefix.
        prefix = agent.file.split("-")[0]
        same = [n for n in own if agents[n].file.split("-")[0] == prefix]
        agent.lead = "" if agent.main else next(iter(same or own), "")
        agent.links = [n for n, p in names.items() if n != agent.name and p.search(agent.text)]
        mine = names[agent.name]
        agent.commands = [c for c, t in commands.items() if mine.search(t)]
        # The routing table in core-process names everyone, so it says nothing about one agent.
        agent.skills = [s for s, t in skills.items() if s != "core-process" and (
            mine.search(t) or mine.search(rows.get(s, "")) or re.search(rf"(?<![\w-]){re.escape(s)}(?![\w-])", agent.text))]
        agent.triggers = " ".join(rows[s].split("|")[3] for s in agent.skills
                                  if s in rows and mine.search(rows[s] + skills[s]))
    order = {a["name"]: i for i, a in enumerate(data["agents"])}
    return sorted(agents.values(), key=lambda a: order[a.name])


def words(text: str) -> set[str]:
    """English words, cut to a rough stem so `check`, `checks` and `checking` meet."""
    found = set()
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in STOP or len(word) < 2:
            continue
        word = ALIKE.get(word, word)
        for ending in ("ing", "ers", "er", "ies", "es", "ed", "s", "y", "e"):
            if word.endswith(ending) and len(word) - len(ending) >= 3:
                word = word[: -len(ending)]
                break
        found.add(word[:7])
    return found


def thai_pieces(text: str) -> set[str]:
    """Four-letter windows: Thai has no spaces between words."""
    return {run[i:i + 4] for run in THAI.findall(text) for i in range(max(len(run) - 3, 1))}


def search(agents: list[Agent], query: str, top: int = TOP) -> list[tuple[float, Agent]]:
    fields = []
    for agent in agents:
        # "Not for X" names the work of another agent.
        about = " ".join(s for s in re.split(r"(?<=[.!?])\s+", description(agent.text)) if not s.startswith("Not "))
        weighted = ((5, agent.name), (3, about), (2, agent.label), (2, agent.triggers), (1, " ".join(agent.commands + agent.skills)))
        fields.append([(weight, words(text)) for weight, text in weighted])
    asked, thai = words(query), thai_pieces(query)
    spread = {w: sum(any(w in bag for _, bag in entry) for entry in fields) for w in asked}
    results = []
    for agent, entry in zip(agents, fields):
        score = sum(max((weight for weight, bag in entry if w in bag), default=0) * math.log(1 + len(agents) / spread[w])
                    for w in asked if spread[w])
        if thai:
            score += 12 * len(thai & thai_pieces(agent.triggers)) / len(thai)
        if score:
            results.append((score + (0.5 if agent.main else 0), agent))
    results.sort(key=lambda r: -r[0])
    return [r for r in results[:top] if r[0] >= results[0][0] * 0.4]


def line(agent: Agent) -> str:
    parts = [f"**{agent.name}**", agent.file, f"{agent.label}, {'main' if agent.main else 'sub'}", agent.task]
    for title, value in (("lead", agent.lead), ("commands", " ".join(agent.commands)), ("skills", ", ".join(agent.skills)),
                         ("names", ", ".join(agent.links))):
        if value:
            parts.append(f"{title}: {value}")
    return "- " + " | ".join(parts)


def render(agents: list[Agent]) -> str:
    return "\n".join([
        "# Agent graph (generated by scripts/agent_graph.py; do not edit)", "",
        f"{len(agents)} agents, one line each: name, file in `.claude/agents/`, cluster and level, task, lead, commands,",
        "skills, other agents its file names. Search this file with Grep; do not read it whole.", "",
        *(line(a) for a in agents), ""])


def impact(root: Path, agent: Agent) -> list[str]:
    """`path:lines` of every file that names the agent or its file."""
    from code_map import TEXT, TEXT_MAX, project_files

    by_name, stem = pattern(agent.name), Path(agent.file).stem
    found = []
    for name in project_files(root):
        path = root / name
        if name in (f".claude/agents/{agent.file}", INDEX.as_posix()):
            continue
        if path.suffix.lower() not in TEXT | {".py"} or path.stat().st_size > TEXT_MAX:
            continue
        numbers = [str(i) for i, text in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
                   if by_name.search(text) or stem in text]
        if stem in name and not numbers:
            numbers = ["named after it"]
        if numbers:
            found.append(f"  {name}:{','.join(numbers)}")
    return found


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("query", nargs="*", help="what the task is about")
    parser.add_argument("--impact", metavar="NAME", help="files to check before changing an agent")
    parser.add_argument("--write", action="store_true", help=f"rebuild {INDEX.as_posix()}")
    parser.add_argument("--check", action="store_true", help="exit 1 if the index is stale")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    agents = build(root)
    path = root / INDEX
    if args.write or args.check:
        text = render(agents)
        if path.is_file() and path.read_text(encoding="utf-8") == text:
            print(f"AGENT_GRAPH=IN_SYNC agents={len(agents)}")
            return 0
        if args.check:
            print("AGENT_GRAPH=OUT_OF_DATE (run python scripts/agent_graph.py --write)")
            return 1
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"AGENT_GRAPH=WROTE agents={len(agents)}")
        return 0
    if args.impact:
        agent = next((a for a in agents if a.name.lower() == args.impact.lower()), None)
        if agent is None:
            parser.error(f"no agent named {args.impact!r}")
        found = impact(root, agent)
        print("\n".join([line(agent), f"NAMED_IN={len(found)}", *found]))
        return 0
    if not args.query:
        parser.error("give a task to search for, or --impact, --write or --check")
    results = search(agents, " ".join(args.query))
    print("\n".join(line(a) for _, a in results) or "NO_MATCH (try English words, or Grep .claude/agent-graph.md)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
