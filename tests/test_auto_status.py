"""Tests for scripts/auto_status.py."""

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
_spec = importlib.util.spec_from_file_location("auto_status", ROOT / "scripts" / "auto_status.py")
auto = importlib.util.module_from_spec(_spec)
sys.modules["auto_status"] = auto
_spec.loader.exec_module(auto)


class AutoStatusTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "runs" / "auto-process" / "demo"

    def run_cli(self, *args: str, slug: str = "demo") -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = auto.main([slug, "--root", str(self.root), *args])
            except SystemExit as error:
                code = error.code
        return code, out.getvalue()

    def init(self) -> None:
        self.assertEqual(self.run_cli("--init", "--title", "Demo task", "--declared", "10")[0], 0)

    def read(self, name: str = "status.json") -> dict:
        return json.loads((self.folder / name).read_text(encoding="utf-8"))

    def stage(self, ident: str) -> dict:
        return next(s for s in self.read()["stages"] if s["id"] == ident)

    def test_init_shape(self):
        self.init()
        data = self.read()
        self.assertEqual(
            set(data),
            {"slug", "session", "title", "started_at", "updated_at", "current", "note", "calls_used",
             "calls_declared", "stages", "agents", "requirements", "deferred", "unverified", "unresolved"},
        )
        self.assertEqual([s["id"] for s in data["stages"]], list(auto.STAGES))
        self.assertEqual({s["state"] for s in data["stages"]}, {"pending"})
        self.assertEqual((data["calls_used"], data["calls_declared"]), (0, 10))

    def test_stage_updates(self):
        self.init()
        self.run_cli("--stage", "checks", "--state", "running", "--note", "first round")
        self.assertEqual(self.read()["current"], "checks")
        start = self.stage("checks")["start"]
        self.assertTrue(start)
        self.run_cli("--stage", "checks", "--state", "done", "--calls", "3")
        self.assertEqual(self.read()["current"], "")
        self.assertTrue(self.stage("checks")["end"])
        self.assertEqual(self.stage("checks")["note"], "first round")
        self.assertEqual(self.read()["calls_used"], 3)
        self.run_cli("--stage", "checks", "--state", "running")
        self.assertEqual((self.stage("checks")["start"], self.stage("checks")["end"]), (start, ""))

    def test_lists(self):
        self.init()
        for name in auto.LISTS:
            self.run_cli("--list", name, f"{name} item")
            self.run_cli("--list", name, f"{name} item")
            self.assertEqual(self.read()[name], [f"{name} item"])
        self.assertEqual(self.run_cli("--list", "other", "x")[0], 2)

    def test_notes_are_truncated_and_masked(self):
        self.init()
        self.run_cli("--stage", "build", "--state", "running", "--note", "a" * 500)
        self.assertEqual(len(self.read()["note"]), auto.NOTE_MAX)
        self.run_cli("--list", "deferred", "mail someone@example.com\nor call 000 000 0000 on 2026-12-25")
        self.assertEqual(self.read()["deferred"], ["mail [email] or call [phone] on 2026-12-25"])

    def test_phone_formats_are_masked(self):
        for raw in ("+66 81 234 5678", "+66-81-234-5678", "081.234.5678", "+66812345678"):
            self.assertEqual(auto.clean("call " + raw), "call [phone]", raw)
        self.assertEqual(auto.clean("on 2026-12-25"), "on 2026-12-25")

    def test_agents_move_between_zones(self):
        self.init()
        self.run_cli("--agent", "Worker 1", "--at", "build", "--agent-state", "running", "--agent-note", "write slides")
        self.run_cli("--agent", "Worker 1", "--at", "cross-audit", "--agent-state", "done")
        agents = self.read()["agents"]
        self.assertEqual(len(agents), 1)
        self.assertEqual((agents[0]["at"], agents[0]["state"], agents[0]["cluster"]), ("cross-audit", "done", "other"))
        self.run_cli("--agent", "Worker 1", "--at", "fix", "--agent-state", "running", "--cluster", "webapp", "--role", "coder")
        self.assertEqual((self.read()["agents"][0]["cluster"], self.read()["agents"][0]["role"]), ("webapp", "coder"))
        self.assertEqual(self.run_cli("--cluster", "webapp")[0], 2)
        self.assertEqual(self.run_cli("--at", "fix")[0], 2)
        self.assertEqual(self.run_cli("--agent-state", "done")[0], 2)

    def test_requirements(self):
        self.init()
        self.run_cli("--req", "R1", "Mail a@b.co", "pending")
        self.assertEqual(self.run_cli("--req", "R1", "Works", "done")[0], 0)
        self.assertEqual(self.read()["requirements"], [{"id": "R1", "text": "Works", "state": "done"}])
        self.assertEqual(self.run_cli("--req", "R2", "x", "maybe")[0], 2)

    def test_agent_cap_and_masking(self):
        self.run_cli("--init", "--title", "t", "--declared", "5")
        self.run_cli("--agent", "Mailer", "--at", "build", "--agent-state", "running",
                     "--agent-note", "mail a@b.co or 081-234-5678")
        note = self.read()["agents"][0]["note"]
        self.assertNotIn("a@b.co", note)
        self.assertNotIn("081-234-5678", note)
        for i in range(1, auto.AGENT_MAX):
            self.run_cli("--agent", f"A{i}", "--at", "build", "--agent-state", "done")
        self.assertEqual(len(self.read()["agents"]), auto.AGENT_MAX)
        self.assertNotEqual(self.run_cli("--agent", "One more", "--at", "build", "--agent-state", "done")[0], 0)
        self.assertEqual(len(self.read()["agents"]), auto.AGENT_MAX)
        self.assertEqual(self.run_cli("--agent", "Worker 2", "--at", "build")[0], 2)
        self.assertEqual(self.run_cli("--agent", "Worker 2", "--at", "lobby", "--agent-state", "running")[0], 2)

    def test_unlock_takes_exact_library_files_before_go_only(self):
        self.init()
        good = ["CLAUDE.md", ".claude/hooks/path_guard.py", ".claude/skills/web-review/SKILL.md", "agent_runtime/audit.py"]
        for name in good + good[:1]:
            self.assertEqual(self.run_cli("--unlock", name)[0], 0, name)
        for name in (".env", ".claude/settings.json", ".claude/hooks/auto_mode.py", ".claude/hooks/commit_gate.py",
                     ".claude/hooks", ".claude/hooks/../settings.json", ".claude/lessons/log.md", "README.md", ".claude/hooks/*.py"):
            self.assertEqual(self.run_cli("--unlock", name)[0], 2, name)
        self.assertEqual(self.read()["unlocked"], good)
        self.run_cli("--stage", "confirm", "--state", "done")
        self.assertEqual(self.run_cli("--unlock", ".claude/agents/base-agent.md")[0], 2)

    def test_budget_flag(self):
        self.init()
        self.assertIn("OVER_BUDGET=no", self.run_cli("--calls", "12")[1])
        self.assertIn("OVER_BUDGET=yes", self.run_cli("--calls", "13")[1])

    def test_invalid_input_is_rejected(self):
        self.assertEqual(self.run_cli("--stage", "build", "--state", "running")[0], 2)  # no --init
        self.init()
        before = self.read()
        self.assertEqual(self.run_cli("--stage", "deploy", "--state", "running")[0], 2)
        self.assertEqual(self.run_cli("--stage", "build", "--state", "paused")[0], 2)
        self.assertEqual(self.run_cli("--stage", "build")[0], 2)
        self.assertEqual(self.run_cli("--init", "--title", "Again", "--declared", "1")[0], 2)
        self.assertEqual(self.run_cli("--calls", "1", slug="../escape")[0], 2)
        self.assertEqual(self.read(), before)


if __name__ == "__main__":
    unittest.main()
