"""Tests for scripts/lessons_dashboard.py, the lessons_refresh hook and the dashboard page."""

import datetime as dt
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from agent_runtime import registry

ROOT = registry.project_root()
_spec = importlib.util.spec_from_file_location("lessons_dashboard", ROOT / "scripts" / "lessons_dashboard.py")
dash = importlib.util.module_from_spec(_spec)
sys.modules["lessons_dashboard"] = dash
_spec.loader.exec_module(dash)
HOOK = ROOT / ".claude" / "hooks" / "lessons_refresh.py"
PAGE = ROOT / "scripts" / "lessons_dashboard_page.html"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def persona(root: Path, stem: str, retired: bool = False) -> None:
    description = "[RETIRED] old" if retired else "A persona."
    write(
        root / f".claude/agents/{stem}.md",
        f"---\nname: {stem.title()}\ndescription: {description}\nmodel: m\n---\n\nBody.\n\n## Lessons\n- x\n",
    )


LOG = """# Lesson log

| Date | Agent | Verdict | Rule |
|---|---|---|---|
| 2026-11-24 | game-systems-sub-agent | approved | search "total" with "ยอดรวม" |
| 2026-11-17 | game-systems-sub-agent | rejected | secret rejected idea |
| 2026-11-18 | security-lead-main-agent | edited | ask for scope first |
| 2026-11-19 | ghost-agent | approved | from a deleted agent |
| 2026-11-20 | security-lead-main-agent | maybe | not a verdict |
| not-a-date | x | approved | junk |
"""
KB_LESSONS = (
    "- 2026-11-24 · Totals · search total together with ยอดรวม\n"
    "  Why: missed a row · Approved by user\n"
    "- 2026-11-20 · Totals · check the header before the rows\n"
)
KB = "game-systems-sub-agent"


class ParsingTests(unittest.TestCase):
    def test_log_rows_skip_header_and_junk(self):
        entries = dash.parse_log(LOG)
        self.assertEqual([e.verdict for e in entries], ["approved", "rejected", "edited", "approved"])
        self.assertEqual(entries[0].rule, 'search "total" with "ยอดรวม"')

    def test_agent_name_with_md_suffix_is_normalised(self):
        entries = dash.parse_log("| 2026-11-24 | a-agent.md | Approved | r |")
        self.assertEqual((entries[0].agent, entries[0].verdict), ("a-agent", "approved"))

    def test_cluster_from_prefix(self):
        self.assertEqual(dash.cluster_of("game-lead-main-agent"), "Game")
        self.assertEqual(dash.cluster_of("thaidoc-reader-facts-sub-agent"), "Reviewer-anything")
        self.assertEqual(dash.cluster_of("webreview-trust-sub-agent"), "Reviewer-anything")
        self.assertEqual(dash.cluster_of("python-automation-lead-main-agent"), "Automation")
        self.assertEqual(dash.cluster_of("bug-fixer-sub-agent"), "Core")

    def test_split_lesson(self):
        day = dt.date(2026, 11, 24)
        self.assertEqual(dash.split_lesson("- 2026-11-24 · Totals · do x · then y"), (day, "Totals", "do x · then y"))
        self.assertEqual(dash.split_lesson("- 2026-11-24 · only a rule"), (day, dash.NO_TOPIC, "only a rule"))
        self.assertEqual(dash.split_lesson("- plain rule"), (None, dash.NO_TOPIC, "plain rule"))
        self.assertEqual(dash.split_lesson("- 2026-11-24 ·  · rule"), (day, dash.NO_TOPIC, "rule"))


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.out = self.root / "out"
        self.addCleanup(self.temp.cleanup)
        persona(self.root, KB)
        persona(self.root, "security-lead-main-agent")
        persona(self.root, "old-agent", retired=True)
        persona(self.root, "base-agent")
        write(self.root / ".claude/lessons/log.md", LOG)
        write(self.root / f".claude/lessons/{KB}.md", KB_LESSONS)

    def board(self):
        return dash.collect(self.root)

    def exported(self, **kwargs):
        manifest = dash.export(self.board(), self.out, synced_at="2026-11-27T01:00:00+00:00", **kwargs)
        return manifest, [w for batch in manifest["batches"] for w in batch]

    def read(self, collection, ident):
        return json.loads((self.out / collection / f"{ident}.json").read_text(encoding="utf-8"))

    def test_collect_counts(self):
        board = self.board()
        self.assertEqual(sorted(a.stem for a in board.agents), [KB, "security-lead-main-agent"])
        kb = next(a for a in board.agents if a.stem == KB)
        self.assertEqual((kb.lessons, kb.lines, kb.last), (2, 3, dt.date(2026, 11, 24)))
        self.assertEqual((kb.approved, kb.rejected), (1, 1))
        self.assertEqual(board.unknown_agents, ["ghost-agent"])

    def test_alerts_count_budget_reject_and_unknown(self):
        write(self.root / ".claude/lessons/security-lead-main-agent.md", "".join(f"- 2026-11-01 · t · r{n}\n" for n in range(26)))
        rows = "".join(f"| 2026-11-2{n} | security-lead-main-agent | rejected | r{n} |\n" for n in range(3))
        write(self.root / ".claude/lessons/log.md", LOG + rows)
        board = self.board()
        self.assertEqual([a.stem for a in board.near_budget], ["security-lead-main-agent"])
        self.assertEqual([a.stem for a in board.high_reject], ["security-lead-main-agent"])
        self.assertEqual(dash.alert_count(board), 3)  # near budget + high reject + ghost agent

    def test_export_documents(self):
        manifest, writes = self.exported()
        self.assertEqual(manifest["documents"], 4)  # two agents + meta/sync + meta/pending
        self.assertEqual({(w["collection"], w["op"]) for w in writes}, {("agents", "set"), ("meta", "set")})
        self.assertEqual(self.read("meta", "sync"), {"syncedAt": "2026-11-27T01:00:00+00:00", "agents": 2, "lessons": 2, "pending": 0})
        kb = self.read("agents", dash.doc_id(KB))
        self.assertEqual((kb["name"], kb["cluster"], kb["lessons"], kb["approved"], kb["rejected"]),
                         (KB.title(), "Game", 2, 1, 1))
        self.assertEqual(kb["rules"][0], {"d": "2026-11-24", "t": "Totals", "r": "search total together with ยอดรวม"})

    def test_export_is_redacted(self):
        self.exported()
        everything = "".join(p.read_text(encoding="utf-8") for p in self.out.rglob("*.json"))
        self.assertNotIn("secret rejected idea", everything)  # rejected text never leaves
        self.assertNotIn("ghost-agent", everything)
        self.assertNotIn(KB, everything)  # file stems are replaced by a hash
        self.assertNotIn("security-lead-main-agent", everything)
        rejected = [e for e in self.read("agents", dash.doc_id(KB))["log"] if e["v"] == "rejected"]
        self.assertEqual(rejected, [{"d": "2026-11-17", "v": "rejected", "r": ""}])

    def test_auto_counts_as_saved_and_forgotten_text_is_dropped(self):
        write(self.root / ".claude/lessons/log.md", LOG
              + f"| 2026-11-25 | {KB} | auto | count the rows |\n"
              + "| 2026-11-26 | security-lead-main-agent | forgotten | Ask for scope first. |\n")
        docs = dash.build_documents(dash.collect(self.root), "t")
        kb = docs[("agents", dash.doc_id(KB))]
        self.assertEqual((kb["approved"], kb["rejected"], kb["log"][-1]), (2, 1, {"d": "2026-11-25", "v": "auto", "r": "count the rows"}))
        self.assertNotIn("scope first", json.dumps(docs[("agents", dash.doc_id("security-lead-main-agent"))]))

    def test_the_queue_is_exported_in_full(self):
        store = dash.lessons_queue.Store(self.root)
        dash.lessons_queue.add(store, KB, "count " * 60, "it went wrong")
        docs = dash.build_documents(dash.collect(self.root), "t")
        item, = docs[("meta", "pending")]["items"]
        self.assertEqual((item["r"], item["w"], item["g"]), (("count " * 60).strip(), "it went wrong", []))
        self.assertEqual(docs[("meta", "sync")]["pending"], 1)
        self.assertNotIn(KB, json.dumps(list(docs.values())))

    def test_doc_id_is_stable_and_valid_for_artifactdata(self):
        self.assertEqual(dash.doc_id(KB), dash.doc_id(KB))
        self.assertRegex(dash.doc_id(KB), r"^[0-9a-f]{10}$")

    def test_log_is_capped_per_agent(self):
        rows = "".join(f"| 2026-11-{1 + n % 28:02d} | {KB} | approved | r{n} |\n" for n in range(dash.LOG_PER_AGENT + 40))
        write(self.root / ".claude/lessons/log.md", LOG + rows)
        self.exported()
        self.assertEqual(len(self.read("agents", dash.doc_id(KB))["log"]), dash.LOG_PER_AGENT)

    def test_versions_pin_updates_and_delete_missing_agents(self):
        kb_key, gone_key = f"agents/{dash.doc_id(KB)}", "agents/deadbeef00"
        _, writes = self.exported(versions={kb_key: 4, gone_key: 2, "meta/sync": 7, "meta/pending": 3})
        by_id = {(w["collection"], w["doc_id"]): w for w in writes}
        self.assertEqual(by_id[("agents", dash.doc_id(KB))]["if_version"], 4)
        self.assertEqual(by_id[("meta", "sync")]["if_version"], 7)
        self.assertEqual(by_id[("meta", "pending")]["if_version"], 3)
        self.assertEqual(by_id[("agents", "deadbeef00")], {"op": "delete", "collection": "agents", "doc_id": "deadbeef00", "if_version": 2})
        new = by_id[("agents", dash.doc_id("security-lead-main-agent"))]
        self.assertNotIn("if_version", new)  # a document that does not exist yet is created unpinned

    def test_batches_respect_the_50_write_limit(self):
        for n in range(60):
            persona(self.root, f"extra-{n:02d}-agent")
        manifest, writes = self.exported()
        # 2 active personas + 60 extra + meta/sync + meta/pending = 64 documents
        self.assertEqual([len(b) for b in manifest["batches"]], [50, 14])
        self.assertEqual(len(writes), 64)
        self.assertEqual(len({(w["collection"], w["doc_id"]) for w in writes}), 64)  # each document once

    def test_main_prints_a_summary(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "lessons_dashboard.py"), "--root", str(self.root), "--db-json", str(self.out)],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("AGENTS_LEARNING=1/2", result.stdout)
        self.assertIn("DOCUMENTS=4", result.stdout)
        self.assertIn("ALERTS=1", result.stdout)
        self.assertTrue((self.out / "manifest.json").is_file())


class PageTests(unittest.TestCase):
    """Static checks; the behaviour was checked in a real browser with a mocked db."""

    def setUp(self):
        self.page = PAGE.read_text(encoding="utf-8")

    def test_page_is_offline_and_reads_the_db(self):
        self.assertNotRegex(self.page, r"https?://")
        self.assertNotRegex(self.page, r"<script[^>]+src=|<link[^>]+href=")
        self.assertIn("claude.use('db')", self.page)
        self.assertIn("onSnapshot", self.page)
        self.assertIn('id="refresh"', self.page)

    def test_page_knows_every_verdict_and_shows_the_queue(self):
        text = PAGE.read_text(encoding="utf-8")
        saved = re.search(r"OK=new Set\(\[([^\]]*)\]\)", text)[1]
        self.assertEqual(set(re.findall(r"\w+", saved)), dash.APPROVED)
        known = set(re.findall(r"(\w+):\['", re.search(r"VERD=\{(.*?)\};", text)[1]))
        self.assertEqual(known, dash.VERDICTS)
        for name in dash.lessons_queue.GROUP_NAMES:
            self.assertRegex(text, rf"[{{,]'?{name}'?:")
        self.assertIn("doc('meta/pending')", text)

    def test_page_never_writes_to_the_db(self):
        self.assertNotRegex(self.page, r"db\.(?:doc|collection)\([^)]*\)\s*\.(?:set|update|delete|add|acquire)\(")

    def test_page_reads_what_the_exporter_writes(self):
        for key in ("name", "cluster", "lessons", "lines", "last", "approved", "rejected", "rules", "log", "syncedAt"):
            self.assertIn(key, self.page)
        self.assertIn("collection('agents')", self.page)
        self.assertIn("doc('meta/sync')", self.page)

    def test_clusters_match_the_exporter(self):
        page_clusters = set(re.findall(r"'([A-Za-z -]+)':'#[0-9A-Fa-f]{6}'", self.page))
        exporter = {name for _, name in dash.CLUSTERS} | {dash.CORE}
        self.assertEqual(page_clusters, exporter)


class HookTests(unittest.TestCase):
    def run_hook(self, payload):
        result = subprocess.run(
            [sys.executable, str(HOOK)], input=payload, capture_output=True, text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, timeout=60,
        )
        return result.returncode, result.stdout

    def test_other_files_are_ignored(self):
        code, out = self.run_hook(json.dumps({"tool_input": {"file_path": str(ROOT / "README.md")}}))
        self.assertEqual((code, out), (0, ""))

    def test_bad_stdin_never_blocks(self):
        self.assertEqual(self.run_hook("not json"), (0, ""))

    def test_lesson_edit_asks_for_a_sync_and_writes_nothing(self):
        before = {p.name for p in ROOT.iterdir()}
        payload = json.dumps({"tool_input": {"file_path": str(ROOT / ".claude" / "lessons" / "log.md")}})
        code, out = self.run_hook(payload)
        self.assertEqual(code, 0)
        context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("[lessons-sync]", context)
        self.assertIn("alert(s)", context)
        self.assertIn("sync the live dashboard", context)
        self.assertEqual({p.name for p in ROOT.iterdir()}, before)

    def test_path_recognition(self):
        spec = importlib.util.spec_from_file_location("lessons_refresh", HOOK)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        self.assertTrue(hook.is_lesson_file(r"C:\Users\x\project\.claude\lessons\log.md"))
        self.assertFalse(hook.is_lesson_file(r"C:\Users\x\project\.claude\agents\a.md"))
        self.assertTrue(hook.is_lesson_file(".claude/lessons/log.md"))
        self.assertTrue(hook.is_lesson_file("./.claude/lessons/log.md"))
        self.assertFalse(hook.is_lesson_file(""))


if __name__ == "__main__":
    unittest.main()
