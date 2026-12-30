"""Tests for the whole-project audit and its HTML report."""

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

from agent_runtime import audit, cli, report

PERSONA = """---
name: {name}
description: "A persona."
model: sonnet
---

You are {name}.
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class ParseFindingsTests(unittest.TestCase):
    def test_reads_severity_location_and_message(self):
        findings = audit.parse_findings("- [H] hooks/env_guard.py:42 — force-add slips through")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "H")
        self.assertEqual(findings[0].location, "hooks/env_guard.py:42")
        self.assertEqual(findings[0].message, "force-add slips through")

    def test_checkbox_with_inner_severity_keeps_that_severity(self):
        findings = audit.parse_findings("[x] [H] hooks/env_guard.py:42 — force-add slips through")
        self.assertEqual(findings[0].severity, "H")
        self.assertEqual(findings[0].location, "hooks/env_guard.py:42")
        self.assertEqual(findings[0].message, "force-add slips through")

    def test_checkbox_findings_become_medium(self):
        findings = audit.parse_findings("- [x] docs drifted from behaviour")
        self.assertEqual(findings[0].severity, "M")

    def test_passed_checkboxes_are_ignored(self):
        self.assertEqual(audit.parse_findings("- [ ] all good here"), [])

    def test_finding_without_a_location_still_parses(self):
        findings = audit.parse_findings("[M] no obvious owner for this file")
        self.assertEqual(findings[0].location, "")
        self.assertEqual(findings[0].message, "no obvious owner for this file")

    def test_plain_prose_is_not_a_finding(self):
        self.assertEqual(audit.parse_findings("I reviewed everything and it looks fine."), [])

    def test_hyphen_separator_is_accepted(self):
        findings = audit.parse_findings("[L] README.md - stale wording")
        self.assertEqual(findings[0].location, "README.md")
        self.assertEqual(findings[0].message, "stale wording")

    def test_byte_order_mark_does_not_swallow_the_first_finding(self):
        """Regression: a BOM once made the first [H] finding vanish silently.

        Files saved on Windows routinely start with one, and a dropped High
        finding is the worst possible thing for this tool to do quietly.
        """
        text = "﻿- [H] hooks/env_guard.py:31 - misses `git add -A`\n- [M] docs.md - stale\n"
        findings = audit.parse_findings(text)
        self.assertEqual(len(findings), 2)
        self.assertEqual(findings[0].severity, "H")

    def test_cli_reads_a_findings_file_that_has_a_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            findings_file = Path(directory) / "findings.md"
            findings_file.write_text(
                "- [H] a.py:1 - broken\n", encoding="utf-8-sig"
            )
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = cli.main([
                    "audit",
                    "--no-tests",
                    "--findings", str(findings_file),
                    "--html", str(Path(directory) / "report.html"),
                ])
            output = buffer.getvalue()
            self.assertEqual(code, 0)
            self.assertIn("SUBAGENT_FINDINGS=1", output)
            self.assertIn("HIGH=1", output)


class CategoriseTests(unittest.TestCase):
    def test_known_categories(self):
        cases = {
            ".claude/agents/bug-fixer.md": "Agent personas",
            ".claude/skills/diagnose/SKILL.md": "Skills",
            ".claude/commands/audit-chain.md": "Commands",
            ".claude/hooks/path_guard.py": "Hooks",
            ".claude/settings.json": "Claude config",
            "agent_runtime/state.py": "Runtime",
            "tests/test_state.py": "Tests",
            "my-project/job-auto-apply/app.py": "Subprojects",
            "docs/agent-workflow.md": "Docs",
            "CLAUDE.md": "Root files",
        }
        for path, expected in cases.items():
            self.assertEqual(audit.categorise(path), expected, path)


class FakeProjectTests(unittest.TestCase):
    """The drift checks, run against a project built for the purpose."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def test_persona_problems_are_reported(self):
        write(self.root / ".claude/agents/good.md", PERSONA.format(name="Good"))
        write(self.root / ".claude/agents/nameless.md", "---\ndescription: no name\n---\n\nBody.")
        write(self.root / ".claude/agents/dupe-a.md", PERSONA.format(name="Twin"))
        write(self.root / ".claude/agents/dupe-b.md", PERSONA.format(name="Twin"))
        write(self.root / ".claude/agents/hollow.md", "---\nname: Hollow\ndescription: x\nmodel: m\n---\n")

        check = audit.check_personas(self.root)
        messages = [finding.message for finding in check.findings]
        self.assertFalse(check.passed)
        self.assertTrue(any("no `name:`" in message for message in messages))
        self.assertTrue(any("duplicate agent name" in message for message in messages))
        self.assertTrue(any("body is empty" in message for message in messages))

    def test_dated_model_id_is_reported(self):
        write(self.root / ".claude/agents/old.md",
              "---\nname: Old\ndescription: x\nmodel: claude-sonnet-4-6\n---\n\nBody.")
        check = audit.check_personas(self.root)
        self.assertEqual([f.severity for f in check.findings], ["L"])
        self.assertIn("dated model id", check.findings[0].message)

    def test_tracked_file_covered_by_gitignore_is_high(self):
        def run(*args):
            subprocess.run(["git", *args], cwd=self.root, capture_output=True, check=True)

        run("init", "-q")
        write(self.root / "notes.txt", "personal\n")
        run("add", "notes.txt")
        write(self.root / ".gitignore", "notes.txt\n")
        check = audit.check_tracked_hygiene(self.root)
        covered = [f for f in check.findings if f.location == "notes.txt"]
        self.assertEqual([f.severity for f in covered], ["H"])
        run("rm", "-q", "--cached", "notes.txt")
        self.assertFalse(
            [f for f in audit.check_tracked_hygiene(self.root).findings if f.location == "notes.txt"]
        )

    def test_clean_personas_pass(self):
        write(self.root / ".claude/agents/good.md", PERSONA.format(name="Good"))
        check = audit.check_personas(self.root)
        self.assertTrue(check.passed, check.findings)
        self.assertIn("1 personas", check.detail)

    def test_skill_index_drift_both_directions(self):
        write(self.root / ".claude/skills/README.md", "| `listed.md` | x | y |\n| `ghost.md` | x | y |")
        write(self.root / ".claude/skills/listed/SKILL.md", "# Listed")
        write(self.root / ".claude/skills/orphan/SKILL.md", "# Orphan")

        check = audit.check_skill_table(self.root)
        messages = [finding.message for finding in check.findings]
        self.assertTrue(any("does not exist" in message for message in messages))
        self.assertTrue(any("not listed in README" in message for message in messages))
        self.assertTrue(all("flat skill file" not in message for message in messages))

    def test_flat_skill_file_is_reported(self):
        write(self.root / ".claude/skills/README.md", "| `listed.md` | x | y |")
        write(self.root / ".claude/skills/listed.md", "# Listed")

        check = audit.check_skill_table(self.root)
        messages = [finding.message for finding in check.findings]
        self.assertTrue(any("flat skill file" in message for message in messages))
        self.assertTrue(any("does not exist" in message for message in messages))

    def test_command_index_drift(self):
        write(self.root / "CLAUDE.md", "| `/documented` | does a thing |")
        write(self.root / ".claude/commands/documented.md", "steps")
        write(self.root / ".claude/commands/undocumented.md", "steps")

        check = audit.check_command_table(self.root)
        messages = [finding.message for finding in check.findings]
        self.assertTrue(any("not in the CLAUDE.md table" in message for message in messages))
        self.assertTrue(all("has no command file" not in message for message in messages))

    def test_missing_command_file_is_high(self):
        write(self.root / "CLAUDE.md", "| `/ghost` | never written |")
        (self.root / ".claude/commands").mkdir(parents=True)
        check = audit.check_command_table(self.root)
        self.assertEqual([finding.severity for finding in check.findings], ["H"])

    def test_orphan_hook_script_is_reported(self):
        write(self.root / ".claude/settings.json", '{"hooks": {}}')
        write(self.root / ".claude/hooks/unused.ps1", "# nothing references me")
        check = audit.check_hook_wiring(self.root)
        self.assertFalse(check.passed)
        self.assertIn("never runs", check.findings[0].message)

    def test_settings_naming_a_missing_script_is_high(self):
        write(
            self.root / ".claude/settings.json",
            '{"hooks": {"Stop": [{"hooks": [{"type": "command",'
            ' "command": "python \\"D:/p/.claude/hooks/ghost.py\\""}]}]}}',
        )
        (self.root / ".claude/hooks").mkdir(parents=True)
        check = audit.check_hook_wiring(self.root)
        self.assertEqual([finding.severity for finding in check.findings], ["H"])
        self.assertIn("ghost.py", check.findings[0].message)

    def test_wired_script_passes(self):
        write(
            self.root / ".claude/settings.json",
            '{"hooks": {"Stop": [{"hooks": [{"type": "command",'
            ' "command": ".claude/hooks/notify.ps1"}]}]}}',
        )
        write(self.root / ".claude/hooks/notify.ps1", "# wired")
        self.assertTrue(audit.check_hook_wiring(self.root).passed)

    def test_settings_local_counts_as_wiring(self):
        """A script wired only from the gitignored local file is NOT an orphan.

        Regression for a real mistake: `git grep` cannot see .gitignored files,
        so a hook wired only in settings.local.json looked unreferenced.
        """
        write(self.root / ".claude/settings.json", '{"hooks": {}}')
        write(
            self.root / ".claude/settings.local.json",
            '{"hooks": {"Stop": [{"hooks": [{"type": "command",'
            ' "command": ".claude/hooks/personal.ps1"}]}]}}',
        )
        write(self.root / ".claude/hooks/personal.ps1", "# wired locally only")
        check = audit.check_hook_wiring(self.root)
        self.assertTrue(check.passed, check.findings)
        self.assertIn("2 settings file(s)", check.detail)

    def test_externally_invoked_script_is_not_an_orphan(self):
        """A script launched by an OS protocol handler declares itself."""
        write(self.root / ".claude/settings.json", '{"hooks": {}}')
        write(
            self.root / ".claude/hooks/focus.ps1",
            "# hook-wiring: external - launched by a protocol handler\nexit 0",
        )
        check = audit.check_hook_wiring(self.root)
        self.assertTrue(check.passed, check.findings)
        self.assertIn("1 externally invoked", check.detail)

    def test_non_script_files_in_hooks_are_ignored(self):
        write(self.root / ".claude/settings.json", '{"hooks": {}}')
        write(self.root / ".claude/hooks/README.md", "docs, not a hook")
        self.assertTrue(audit.check_hook_wiring(self.root).passed)

    def test_syntax_errors_are_found(self):
        write(self.root / "broken.py", "def oops(:\n    pass\n")
        write(self.root / "fine.py", "x = 1\n")
        inventory = audit.take_inventory(self.root)
        check = audit.check_python_syntax(self.root, inventory)
        self.assertEqual(len(check.findings), 1)
        self.assertIn("broken.py", check.findings[0].location)

    def test_dead_doc_links_are_found(self):
        write(self.root / "README.md", "[gone](missing.md) and [here](exists.md) and [web](https://x.dev)")
        write(self.root / "exists.md", "# Exists")
        inventory = audit.take_inventory(self.root)
        check = audit.check_doc_links(self.root, inventory)
        self.assertEqual(len(check.findings), 1)
        self.assertIn("missing.md", check.findings[0].message)

    def test_lessons_check_flags_unwired_persona_pii_and_orphan_files(self):
        wired = PERSONA.format(name="Wired") + "\n## Lessons\n- rules\n"
        write(self.root / ".claude/agents/wired.md", wired)
        write(self.root / ".claude/agents/bare.md", PERSONA.format(name="Bare"))
        write(self.root / ".claude/lessons/README.md", "# readme\n")
        write(self.root / ".claude/lessons/log.md", "| a | b | approved | a rule |\n")
        write(self.root / ".claude/lessons/wired.md", "- rule one\n- contact a@b.co\n")
        write(self.root / ".claude/lessons/ghost.md", "- orphan\n")
        check = audit.check_lessons(self.root)
        messages = " | ".join(f"{f.severity}:{f.location}:{f.message}" for f in check.findings)
        self.assertIn("bare.md", messages)  # no Lessons section
        self.assertIn("wired.md", messages)  # holds an email
        self.assertIn("ghost.md", messages)  # no agent of that name
        self.assertNotIn("log.md", messages)  # the log is exempt from the owner check

    def test_lessons_check_passes_a_clean_setup(self):
        write(self.root / ".claude/agents/wired.md", PERSONA.format(name="Wired") + "\n## Lessons\n- r\n")
        write(self.root / ".claude/lessons/wired.md", "- 2026-12-12 · topic · a rule\n")
        self.assertEqual(audit.check_lessons(self.root).findings, [])

    def test_links_inside_inline_code_and_templates_are_not_checked(self):
        write(self.root / "README.md", "Use `[text](path)` as the form, or [t]({{url}}).")
        inventory = audit.take_inventory(self.root)
        check = audit.check_doc_links(self.root, inventory)
        self.assertEqual(check.findings, [])

    def test_references_are_excluded_unless_asked_for(self):
        write(self.root / "references/vendor/thing.md", "# Vendored")
        write(self.root / "CLAUDE.md", "# Project")

        without = audit.take_inventory(self.root)
        self.assertNotIn("Vendored references", without)

        with_refs = audit.take_inventory(self.root, include_references=True)
        self.assertIn("Vendored references", with_refs)

    def test_always_skipped_directories_stay_out(self):
        write(self.root / "runs/20260101-audit/state.json", "{}")
        write(self.root / "__pycache__/x.pyc", "junk")
        write(self.root / "CLAUDE.md", "# Project")
        inventory = audit.take_inventory(self.root)
        self.assertEqual(audit.files_of(inventory, "Root files"), ["CLAUDE.md"])


class LessonsTests(unittest.TestCase):
    """Lesson files: budget, PII, owner agent, and persona wiring."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def persona(self, stem: str, lessons: bool = True, retired: bool = False) -> None:
        description = "[RETIRED] old" if retired else "A persona."
        body = "\n## Lessons\n- read them\n" if lessons else ""
        write(
            self.root / f".claude/agents/{stem}.md",
            f"---\nname: {stem}\ndescription: {description}\nmodel: m\n---\n\nYou are {stem}.\n{body}",
        )

    def test_wired_personas_with_clean_lessons_pass(self):
        self.persona("good")
        write(self.root / ".claude/lessons/good.md", "- 2026-11-24 · rule\n")
        write(self.root / ".claude/lessons/README.md", "about lessons\n")
        check = audit.check_lessons(self.root)
        self.assertTrue(check.passed, check.findings)
        self.assertIn("1 lesson files, 1 personas wired", check.detail)

    def test_unwired_active_persona_is_reported(self):
        self.persona("plain", lessons=False)
        self.persona("old", lessons=False, retired=True)
        self.persona("base-agent", lessons=False)
        messages = [(f.location, f.message) for f in audit.check_lessons(self.root).findings]
        self.assertEqual(messages, [(".claude/agents/plain.md", "active persona has no `## Lessons` section")])

    def test_orphan_lesson_file_is_reported(self):
        write(self.root / ".claude/lessons/ghost.md", "- rule\n")
        messages = [f.message for f in audit.check_lessons(self.root).findings]
        self.assertTrue(any("no agent file named ghost.md" in m for m in messages))

    def test_log_file_skips_owner_and_budget_but_not_pii(self):
        rows = "".join(f"| 2026-11-24 | good | approved | rule {n} |\n" for n in range(40))
        write(self.root / ".claude/lessons/log.md", rows)
        self.assertEqual(audit.check_lessons(self.root).findings, [])
        write(self.root / ".claude/lessons/log.md", rows + "| 2026-11-24 | good | rejected | mail a@b.co |\n")
        messages = [f.message for f in audit.check_lessons(self.root).findings]
        self.assertEqual(messages, ["lesson file contains an email address"])

    def test_budget_and_pii_are_reported(self):
        self.persona("good")
        lines = "".join(f"- rule {n}\n" for n in range(31))
        write(self.root / ".claude/lessons/good.md", lines + "- ask a@b.co or 081-234-5678\n")
        findings = audit.check_lessons(self.root).findings
        self.assertTrue(any("over the 30-line budget" in f.message for f in findings))
        self.assertEqual({f.message for f in findings if f.severity == "H"},
                         {"lesson file contains an email address", "lesson file contains a phone number"})


class ReportTests(unittest.TestCase):
    def make_result(self, findings=()) -> audit.AuditResult:
        return audit.AuditResult(
            root=Path("D:/example-project"),
            generated_at="2026-09-27T00:00:00+00:00",
            inventory={"Root files": ["CLAUDE.md"]},
            checks=[audit.Check("Demo check", "1 thing", list(findings))],
            tests=audit.TestOutcome(ran=49, ok=True, detail="49 tests passed"),
        )

    def test_report_is_self_contained_html(self):
        html = report.render(self.make_result())
        self.assertTrue(html.startswith("<!doctype html>"))
        self.assertIn("Audit Report", html)
        self.assertIn("49 tests passed", html)
        self.assertNotIn("<script", html)

    def test_clean_audit_says_so(self):
        self.assertIn("No findings", report.render(self.make_result()))

    def test_findings_are_html_escaped(self):
        finding = audit.Finding("H", "demo", "a.py:1", "breaks on <script>alert(1)</script>")
        html = report.render(self.make_result([finding]))
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>alert", html)

    def test_severity_counts_reach_the_summary(self):
        result = self.make_result([audit.Finding("H", "demo", "a.py", "bad")])
        self.assertEqual(result.count("H"), 1)
        self.assertIn("high", report.render(result))

    def test_write_creates_the_file(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "nested" / "audit-report.html"
            written = report.write(self.make_result(), destination)
            self.assertTrue(written.exists())
            self.assertIn("Audit Report", written.read_text(encoding="utf-8"))


GOOD_ENTRY = """---
name: {name}
description: a decision
metadata: {{type: project, updated: 2026-10-24}}
---

Summary: decided a thing.
Why: because.
Ref: commit abc123
"""

GOOD_PROFILE = """---
name: user-profile
metadata: {type: user}
---

## Communication
- Replies in English (confirmed 2026-09-24)
"""


class MemoryBudgetTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.memory = Path(self._tmp.name) / "memory"
        self.addCleanup(self._tmp.cleanup)

    def make_memory(self, entries=("alpha",), index=None, profile=GOOD_PROFILE):
        if index is None:
            index = "Project: test\n\n" + "".join(
                f"[project] {name} — a decision #tag → {name}.md\n" for name in entries
            )
            if profile is not None:
                index += "- [user] user-profile — profile #user → user-profile.md\n"
        write(self.memory / "MEMORY.md", index)
        for name in entries:
            write(self.memory / f"{name}.md", GOOD_ENTRY.format(name=name))
        if profile is not None:
            write(self.memory / "user-profile.md", profile)

    def messages(self):
        return [f.message for f in audit.check_memory_budget(self.memory).findings]

    def test_missing_folder_passes(self):
        check = audit.check_memory_budget(self.memory)
        self.assertTrue(check.passed)
        self.assertEqual(check.detail, "no memory folder")

    def test_clean_memory_passes_with_or_without_leading_dash(self):
        self.make_memory(entries=("alpha", "beta"))
        check = audit.check_memory_budget(self.memory)
        self.assertTrue(check.passed, [f.message for f in check.findings])
        self.assertIn("3 entries, 3 indexed", check.detail)

    def test_index_over_budget(self):
        self.make_memory()
        index = (self.memory / "MEMORY.md").read_text(encoding="utf-8")
        write(self.memory / "MEMORY.md", index + "\n" * 45)
        findings = audit.check_memory_budget(self.memory).findings
        self.assertTrue(any(f.severity == "M" and "40-line budget" in f.message for f in findings))

    def test_index_points_to_missing_file(self):
        self.make_memory()
        (self.memory / "alpha.md").unlink()
        self.assertTrue(any("missing file 'alpha.md'" in m for m in self.messages()))

    def test_entry_not_in_index(self):
        self.make_memory()
        write(self.memory / "stray.md", GOOD_ENTRY.format(name="stray"))
        findings = audit.check_memory_budget(self.memory).findings
        self.assertTrue(any(f.location == "stray.md" and "not listed" in f.message for f in findings))

    def test_entry_over_budget(self):
        self.make_memory()
        long_body = GOOD_ENTRY.format(name="alpha") + "".join(f"- point {i}\n" for i in range(12))
        write(self.memory / "alpha.md", long_body)
        self.assertTrue(any("12-line budget" in m for m in self.messages()))

    def test_entry_missing_required_lines(self):
        self.make_memory()
        write(self.memory / "alpha.md", "---\nname: alpha\n---\n\nSummary: only this.\n")
        self.assertTrue(any("missing required line(s): Why, Ref" in m for m in self.messages()))

    def test_details_file_over_budget(self):
        self.make_memory()
        write(self.memory / "details" / "alpha.md", "line\n" * 61)
        findings = audit.check_memory_budget(self.memory).findings
        self.assertTrue(any(f.location == "details/alpha.md" for f in findings))

    def test_details_folder_is_not_an_unindexed_entry(self):
        self.make_memory()
        write(self.memory / "details" / "alpha.md", "## History\n")
        self.assertTrue(audit.check_memory_budget(self.memory).passed)

    def test_profile_line_without_date_tag(self):
        self.make_memory(profile=GOOD_PROFILE + "- Likes short replies\n")
        self.assertTrue(any("1 profile line(s) without" in m for m in self.messages()))

    def test_profile_over_budget(self):
        lines = "".join(f"- point {i} (confirmed 2026-10-24)\n" for i in range(41))
        self.make_memory(profile=GOOD_PROFILE + lines)
        self.assertTrue(any("40-line budget" in m for m in self.messages()))

    def test_secret_is_reported_by_name_only(self):
        self.make_memory()
        token = "123456789:" + "A" * 35
        write(self.memory / "details" / "alpha.md", f"token was {token}\n")
        findings = [f for f in audit.check_memory_budget(self.memory).findings if f.severity == "H"]
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].location, "details/alpha.md")
        self.assertNotIn(token, findings[0].message)

    def test_memory_slug_matches_claude_code(self):
        # Fixed strings, so the result does not depend on the OS or on links.
        self.assertEqual(audit.memory_slug(r"D:\my-muti-agentic"), "D--my-muti-agentic")
        self.assertEqual(audit.memory_slug("/home/me/my_proj"), "-home-me-my-proj")

    def test_default_memory_dir_is_under_claude_projects(self):
        with tempfile.TemporaryDirectory() as directory:
            path = audit.default_memory_dir(Path(directory))
            self.assertEqual(path.name, "memory")
            self.assertEqual(path.parent.parent, Path.home() / ".claude" / "projects")
            self.assertRegex(path.parent.name, r"^[A-Za-z0-9-]+$")

    def test_cli_accepts_memory_dir(self):
        self.make_memory()
        with tempfile.TemporaryDirectory() as directory:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = cli.main([
                    "audit", "--no-tests",
                    "--memory-dir", str(self.memory),
                    "--html", str(Path(directory) / "report.html"),
                ])
            self.assertEqual(code, 0)
            self.assertIn("CHECK=Memory budget|pass|", buffer.getvalue())


class RealProjectAuditTests(unittest.TestCase):
    """The audit must run over this repo without crashing.

    Tests are skipped here deliberately: running the suite from inside the
    suite would recurse.
    """

    @classmethod
    def setUpClass(cls):
        cls.result = audit.run_audit(with_tests=False)

    def test_inventory_finds_the_expected_categories(self):
        self.assertIn("Agent personas", self.result.inventory)
        self.assertIn("Runtime", self.result.inventory)
        self.assertGreater(self.result.file_count, 20)

    def test_every_check_ran(self):
        self.assertEqual(len(self.result.checks), 10)
        for check in self.result.checks:
            self.assertTrue(check.detail, check.name)

    def test_report_renders_for_the_real_project(self):
        html = report.render(self.result)
        self.assertIn("Files audited", html)


class TrackedHygieneTests(unittest.TestCase):
    def test_files_in_a_thai_named_folder_are_checked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            names = {"\u0e40\u0e2d\u0e01\u0e2a\u0e32\u0e23/.env": "H", "\u0e40\u0e2d\u0e01\u0e2a\u0e32\u0e23/a.pdf": "H",
                     "docs/\u0e04\u0e39\u0e48\u0e21\u0e37\u0e2d/b.pdf": "H"}
            for name in names:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text("x", encoding="utf-8")
            for args in (["init", "-q"], ["add", "-A"]):
                subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
            found = {f.location: f.severity for f in audit.check_tracked_hygiene(root).findings}
        self.assertEqual(found, names)


if __name__ == "__main__":
    unittest.main()
