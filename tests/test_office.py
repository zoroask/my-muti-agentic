"""Agent Office Monitor: the event hook, the page builder and the local server."""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "my-project" / "agent-office-monitor"))
import office  # noqa: E402

HOOK = ROOT / ".claude" / "hooks" / "office_event.py"


class OfficeCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.live = self.root / "runs/office/live"

    def hook(self, raw=None, **data):
        text = raw if raw is not None else json.dumps({"session_id": "s1", **data}, ensure_ascii=False)
        result = subprocess.run([sys.executable, str(HOOK)], input=text, capture_output=True, text=True, encoding="utf-8",
                                timeout=30, env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)})
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        return result.stderr

    def docs(self):
        return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in self.live.glob("*.json")}


class HookTest(OfficeCase):
    def test_turn_states(self):
        for event, state in (("UserPromptSubmit", "working"), ("Notification", "waiting"), ("Stop", "done"),
                             ("StopFailure", "failed"), ("Interrupt", "done")):
            self.hook(hook_event_name=event, prompt_id="p1", session_title="งานทดสอบ")
            doc = self.docs()[f"s1-p1-{event}"]
            self.assertEqual((doc["kind"], doc["state"], doc["turn"], doc["session"]), ("session", state, "p1", "s1"))
            self.assertLess(abs(doc["at"] - time.time() * 1000), 20000)
        self.assertEqual(self.docs()["s1-p1-UserPromptSubmit"]["title"], "งานทดสอบ")

    def test_no_turn_id_keeps_only_the_newest_state(self):
        self.hook(hook_event_name="UserPromptSubmit")
        self.hook(hook_event_name="Stop")
        self.assertEqual([d["state"] for d in self.docs().values()], ["done"])

    def test_nothing_private_is_kept(self):
        secret = "SECRET-TEXT"
        self.hook(hook_event_name="UserPromptSubmit", prompt_id="p", prompt=secret, transcript_path=secret, cwd=secret,
                  session_title="mail a.b@example.com or 081-234-5678")
        self.hook(hook_event_name="PreToolUse", tool_name="Agent", tool_use_id="t",
                  tool_input={"subagent_type": "Bug Fixer", "description": "Ask x@example.com", "prompt": secret})
        self.hook(hook_event_name="PostToolUse", tool_name="Agent", tool_use_id="t",
                  tool_response={"agentId": "a1", "content": secret})
        self.hook(hook_event_name="SubagentStop", agent_id="a2", agent_type="Bug Fixer", last_assistant_message=secret)
        text = "".join(p.read_text(encoding="utf-8") for p in self.live.iterdir())
        for word in (secret, "example.com", "234-5678"):
            self.assertNotIn(word, text)
        self.assertIn("[email]", text)
        self.assertIn("[phone]", text)

    def test_task_name_goes_when_its_agent_ends(self):
        for first, second in (("PostToolUse", "SubagentStop"), ("SubagentStop", "PostToolUse")):
            with self.subTest(first):
                events = {"PostToolUse": dict(tool_name="Agent", tool_use_id="t", tool_response={"agentId": "a1"}),
                          "SubagentStop": dict(agent_id="a1", agent_type="Bug Fixer")}
                self.hook(hook_event_name="PreToolUse", tool_name="Agent", tool_use_id="t",
                          tool_input={"subagent_type": "Bug Fixer", "description": "Fix it"})
                self.assertEqual(self.docs()["s1-t-task"]["task"], "Fix it")
                self.hook(hook_event_name=first, **events[first])
                self.hook(hook_event_name=second, **events[second])
                self.assertNotIn("s1-t-task", self.docs())
                for path in self.live.iterdir():
                    path.unlink()

    def test_old_events_are_removed(self):
        self.hook(hook_event_name="Stop", prompt_id="old")
        old = self.live / "s1-old-Stop.json"
        os.utime(old, (time.time() - 90000,) * 2)
        self.hook(hook_event_name="Stop", prompt_id="new")
        self.assertEqual(list(self.docs()), ["s1-new-Stop"])

    def test_other_and_broken_input_is_ignored(self):
        self.hook(hook_event_name="PreToolUse", tool_name="Bash", tool_use_id="t", tool_input={"command": "x"})
        self.hook(hook_event_name="PostToolUse", tool_name="Agent", tool_use_id="t", tool_response="text")
        self.hook(raw="[]")
        self.assertIn("not recorded", self.hook(raw="{"))
        self.assertFalse(self.live.exists())

    def test_ids_cannot_leave_the_folder(self):
        self.hook(hook_event_name="Stop", prompt_id="../../x", session_id="../y")
        self.assertEqual([p.parent for p in self.root.rglob("*.json")], [self.live])


class PageTest(unittest.TestCase):
    def test_every_agent_has_a_room(self):
        data = office.roster()
        self.assertEqual({a["cluster"] for a in data["agents"]} - set(office.ROOMS), set())
        desks = {}
        for agent in data["agents"]:
            floor = office.ROOMS[agent["cluster"]][1]
            desks[floor] = desks.get(floor, 0) + 1
        self.assertLessEqual(max(desks.values()), 9)

    def test_page_is_complete_and_stays_local(self):
        page = office.build_page()
        self.assertNotIn("__ROSTER__", page)
        self.assertIn("Game Lead", page)
        for outside in ("googleapis", "<link", "src=\"http", "window.claude"):
            self.assertNotIn(outside, page)

    def test_wiring(self):
        hooks = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]
        for event in ("UserPromptSubmit", "Notification", "Stop", "StopFailure", "Interrupt", "SubagentStart",
                      "SubagentStop", "PreToolUse", "PostToolUse"):
            self.assertIn("office_event.py", json.dumps(hooks.get(event)), event)


class ServerTest(OfficeCase):
    def setUp(self):
        super().setUp()
        site = self.root / "site"
        office.write_page(site)
        handler = type("H", (office.Handler,), {"root": self.root, "site": site})
        self.server = office.Server(("127.0.0.1", 0), handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, body=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            return response.status, response.read().decode("utf-8")
        finally:
            conn.close()

    def test_state_has_events_runs_and_hidden(self):
        self.hook(hook_event_name="UserPromptSubmit", prompt_id="p1")
        self.live.joinpath("half.json").write_text("{", encoding="utf-8")
        run = self.root / "runs/auto-process/demo/status.json"
        run.parent.mkdir(parents=True)
        run.write_text('{"title": "Demo"}', encoding="utf-8")
        self.assertEqual(self.ask("POST", "/api/hidden", '{"ids": {"s9": 5}}', **{"Content-Type": "application/json"})[0], 200)
        status, body = self.ask("GET", "/api/state")
        data = json.loads(body)
        self.assertEqual((status, list(data["live"]), data["runs"]["demo"]["title"], data["hidden"]),
                         (200, ["s1-p1-UserPromptSubmit"], "Demo", {"s9": 5}))

    def test_only_known_paths(self):
        self.assertEqual(self.ask("GET", "/office.html")[0], 200)
        for path in ("/../CLAUDE.md", "/%2e%2e/CLAUDE.md", "/runs/office", "/api/other", "//etc/hostname"):
            self.assertEqual(self.ask("GET", path)[0], 404, path)

    def test_other_sites_are_refused(self):
        json_type = {"Content-Type": "application/json"}
        self.assertEqual(self.ask("GET", "/api/state", Host="evil.example")[0], 403)
        self.assertEqual(self.ask("GET", "/api/state", Origin="https://evil.example")[0], 403)
        self.assertEqual(self.ask("POST", "/api/hidden", '{"ids": {}}', Origin="https://evil.example", **json_type)[0], 403)
        self.assertEqual(self.ask("POST", "/api/hidden", '{"ids": {}}', **{"Content-Type": "text/plain"})[0], 403)

    def test_bad_hidden_lists(self):
        for body in ("{", "[]", '{"ids": []}', '{"ids": {"a": "b"}}', '{"ids": {"a": true}}'):
            self.assertEqual(self.ask("POST", "/api/hidden", body, **{"Content-Type": "application/json"})[0], 400, body)
        self.assertFalse((self.root / "runs/office/hidden.json").exists())


if __name__ == "__main__":
    unittest.main()
