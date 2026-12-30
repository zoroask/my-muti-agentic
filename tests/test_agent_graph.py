"""scripts/agent_graph.py and its hook: index in sync, links, search and impact."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts import agent_graph

ROOT = Path(__file__).resolve().parents[1]
# (task, agents that may own it): one of them must be in the answer.
TASKS = (
    ("check a data file for quality problems", {"Data Quality", "Data-QA-Agent"}),
    ("draw pixel art sprites", {"Pixel Art & Animation Coder"}),
    ("scan the repo for leaked API keys", {"Secrets Scanner"}),
    ("run a script every morning", {"Scheduled Jobs Coder"}),
    ("extract prices from a website", {"Scraping Automation Coder"}),
    ("write fastapi endpoints", {"Web App Backend Coder"}),
    ("fix a broken hook script", {"Bug Fixer"}),
    ("ตรวจคุณภาพข้อมูล", {"Data Quality", "Data-QA-Agent"}),
    ("สรุปเอกสารภาษาไทย", {"Thai-Doc Lead"}),
)


class AgentGraphTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = agent_graph.build()
        cls.by_name = {a.name: a for a in cls.agents}

    def run_graph(self, *args, root=ROOT):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = agent_graph.main(list(args), root)
        return code, out.getvalue()

    def test_index_is_in_sync(self):
        self.assertEqual(self.run_graph("--check")[0], 0, "run python scripts/agent_graph.py --write")

    def test_every_agent_is_listed_once(self):
        files = {p.name for p in (ROOT / ".claude" / "agents").glob("*.md")} - {"base-agent.md", "monitor-agent.md"}
        self.assertEqual({a.file for a in self.agents}, files)
        self.assertEqual(len(self.agents), len(files))
        self.assertTrue(all(a.task for a in self.agents))

    def test_links(self):
        reviewer = self.by_name["Automation Reviewer"]
        self.assertEqual(reviewer.lead, "Python Automation Lead")
        self.assertIn("python-automation-standards", reviewer.skills)
        self.assertEqual(self.by_name["Game Reviewer"].lead, "Game Lead")
        self.assertEqual(self.by_name["Thai-Doc Reader (Facts)"].lead, "Thai-Doc Lead")
        self.assertEqual(self.by_name["Web Reviewer (Content)"].lead, "Web-Review Lead")
        self.assertIn("/audit-chain", self.by_name["Bug Fixer"].commands)
        self.assertEqual(self.by_name["Game Lead"].lead, "")

    def test_search_finds_the_owner(self):
        for task, owners in TASKS:
            with self.subTest(task):
                self.assertTrue(owners & {a.name for _, a in agent_graph.search(self.agents, task)})
        self.assertIn("NO_MATCH", self.run_graph("zzzz")[1])

    def test_ordinary_phrase_is_not_an_agent(self):
        name = agent_graph.pattern("Data Quality")
        self.assertFalse(name.search("Data Quality work on a file"))
        self.assertTrue(name.search("the Data Quality sub-agent") and name.search("| Data Quality |"))

    def test_impact_lists_files_that_name_the_agent(self):
        code, text = self.run_graph("--impact", "bug fixer")
        self.assertEqual(code, 0)
        self.assertIn("  .claude/commands/audit-chain.md:", text)
        for place in ("agent_runtime/README.md", "plugins/", ".claude/lessons/"):
            self.assertIn("  " + place, text + self.run_graph("--impact", "Architect Advisor")[1])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.run_graph("--impact", "Nobody")

    def test_hook_rebuilds_a_stale_index(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(ROOT / ".claude", root / ".claude", ignore=shutil.ignore_patterns("settings*", "worktrees"))
            (root / "scripts").mkdir()
            for name in ("agent_graph.py", "office_roster.py"):
                shutil.copy(ROOT / "scripts" / name, root / "scripts")

            def hook(**tool_input):
                result = subprocess.run([sys.executable, str(ROOT / ".claude" / "hooks" / "agent_graph_sync.py")],
                                        input=json.dumps({"tool_input": tool_input}), capture_output=True, text=True,
                                        encoding="utf-8", timeout=30, env={**os.environ, "CLAUDE_PROJECT_DIR": temp})
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout

            index = root / agent_graph.INDEX
            index.write_text("old", encoding="utf-8")
            self.assertEqual(hook(command="ls docs"), "")
            self.assertEqual(index.read_text(encoding="utf-8"), "old")
            self.assertIn("WROTE", hook(file_path=".claude\\agents\\bug-fixer-sub-agent.md"))
            self.assertEqual(index.read_text(encoding="utf-8"), (ROOT / agent_graph.INDEX).read_text(encoding="utf-8"))
            self.assertEqual(hook(command="cat .claude/skills/README.md"), "")
            index.write_text("old", encoding="utf-8")
            for command in ("cat .claude/skills/README.md", "grep -rn x .claude/agents 2>/dev/null | head", "git diff .claude/agents"):
                self.assertEqual(hook(command=command), "")
            self.assertEqual(index.read_text(encoding="utf-8"), "old", "a read must not write the index")
            for command in ("echo x 1> .claude/agents/a.md", "sort -o .claude/agents/a.md x", "sed -n -i s/a/a/ .claude/agents/a.md",
                            "cd .claude/agents & rm a.md"):
                index.write_text("old", encoding="utf-8")
                self.assertIn("WROTE", hook(command=command), command)
            index.write_text("old", encoding="utf-8")
            self.assertIn("WROTE", hook(command="sed -i s/a/a/ .claude/agents/bug-fixer-sub-agent.md"))
            (root / ".claude" / "agents" / "zz-new.md").write_text("---\nname: New\n---\n", encoding="utf-8")
            self.assertIn("NOT rebuilt", hook(file_path=".claude/agents/zz-new.md"))


if __name__ == "__main__":
    unittest.main()
