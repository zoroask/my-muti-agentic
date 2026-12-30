"""Tests for the chain state machine — the loop caps and gates it enforces."""

import tempfile
import unittest
from pathlib import Path

from agent_runtime import chains, state
from agent_runtime.state import (
    ABORTED,
    AWAITING_APPROVAL,
    BLOCKED,
    DONE,
    EXHAUSTED,
    REJECTED,
    RUNNING,
    STALLED,
    Run,
    StateError,
)

AUDITOR = "PA Right-Hand Audit & Testing"
CLEAN = "AUDIT CLEAN - no issues found"


class ClassifyTests(unittest.TestCase):
    def test_audit_clean_report_passes(self):
        passed, findings = state.classify("audit", f"- [ ] hooks fine\n{CLEAN}")
        self.assertTrue(passed)
        self.assertEqual(findings, [])

    def test_audit_marks_failed_findings(self):
        passed, findings = state.classify(
            "audit", "- [ ] docs ok\n- [x] env_guard still force-adds\n"
        )
        self.assertFalse(passed)
        self.assertEqual(findings, ["- [x] env_guard still force-adds"])

    def test_audit_header_that_mentions_the_marker_is_not_a_finding(self):
        report = "Severity tags (apply to every [x] finding):\n  [H] High - blocks\n" + CLEAN
        passed, findings = state.classify("audit", report)
        self.assertTrue(passed)
        self.assertEqual(findings, [])

    def test_audit_without_proof_fails(self):
        for text in ("", "Audit not performed.", "I could not open the files.", "The result is not AUDIT CLEAN.",
                     "- [X] [H] wrong path", "AUDIT CLEAN is not possible: no access",
                     "- [ ] security: not checked, no access", "- [ ] ok\n| H | key leaked |",
                     "- [ ] ok\n[H] 0.0.0.0 bind exposes it", "[H] env_guard is broken", "1. [M] stale doc"):
            with self.subTest(text):
                passed, findings = state.classify("audit", text)
                self.assertFalse(passed)
                self.assertTrue(findings)

    def test_audit_proof_forms_pass(self):
        for text in (CLEAN, "**AUDIT CLEAN \u2014 no issues found**", "Verdict: AUDIT CLEAN", "AUDIT CLEAN\n[H] 0 | [M] 0", "AUDIT CLEAN \u2014 all checks passed",
                     "- [ ] CORS: outsiders have no access \u2014 OK", "- [ ] unable to push .env \u2014 OK", "BLOCKED paths: none found\n- [ ] ok",
                     "SKILLS\n  [ ] OK",
                     "- [ ] [L] naming \u2014 OK"):
            with self.subTest(text):
                self.assertEqual(state.classify("audit", text), (True, []))

    def test_json_pass(self):
        passed, findings = state.classify("json", '{"status": "PASS"}')
        self.assertTrue(passed)
        self.assertEqual(findings, [])

    def test_json_fail_collects_feedback_fields(self):
        payload = '{"status": "FAIL", "backend_feedback": "missing models.py"}'
        passed, findings = state.classify("json", payload)
        self.assertFalse(passed)
        self.assertEqual(findings, ["backend_feedback: missing models.py"])

    def test_json_surrounded_by_prose_still_parses(self):
        passed, _ = state.classify("json", 'Here you go:\n{"status": "PASS"}\nDone.')
        self.assertTrue(passed)

    def test_json_with_trailing_brace_in_prose(self):
        passed, _ = state.classify("json", 'Result: {"status": "PASS"} end of block }')
        self.assertTrue(passed)

    def test_json_with_stray_brace_before(self):
        passed, _ = state.classify("json", 'see {note} then {"status": "PASS"}')
        self.assertTrue(passed)

    def test_non_json_output_is_a_failure_not_a_crash(self):
        passed, findings = state.classify("json", "looks good to me")
        self.assertFalse(passed)
        self.assertIn("did not return a JSON object", findings[0])

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            state.classify("vibes", "whatever")


class AuditChainTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.runs_dir = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.chain = chains.AUDIT
        self.run = state.start(self.chain, "harden env_guard.py", self.runs_dir)

    def drive_to_verdict(self) -> None:
        """Walk the chain up to (not including) the audit step."""
        self.run.record(self.chain, "Architect Advisor", "the plan")
        self.run.record(self.chain, "Bug Fixer", "the diff")
        self.run.approve(self.chain)
        self.run.record(self.chain, "Bug Fixer", "applied")

    def test_starts_on_the_first_step(self):
        self.assertEqual(self.run.status, RUNNING)
        self.assertEqual(self.run.pending_agents(self.chain), ["Architect Advisor"])

    def test_gate_pauses_before_the_diff_is_applied(self):
        self.run.record(self.chain, "Architect Advisor", "the plan")
        self.run.record(self.chain, "Bug Fixer", "the diff")
        self.assertEqual(self.run.status, AWAITING_APPROVAL)
        self.assertEqual(self.run.gate_reason, "Apply the proposed diff to the working tree")
        self.assertFalse(self.run.gate_is_final)

    def test_clean_audit_finishes_the_run(self):
        self.drive_to_verdict()
        self.run.record(self.chain, AUDITOR, CLEAN)
        self.assertEqual(self.run.status, DONE)
        self.assertEqual(self.run.findings, [])

    def test_failed_audit_restarts_the_chain_on_the_next_pass(self):
        self.drive_to_verdict()
        self.run.record(self.chain, AUDITOR, "- [x] still broken")
        self.assertEqual(self.run.status, RUNNING)
        self.assertEqual(self.run.pass_number, 2)
        self.assertEqual(self.run.step_index, 0)
        self.assertEqual(self.run.findings, ["- [x] still broken"])

    def test_blocked_audit_stops_the_run(self):
        self.drive_to_verdict()
        self.run.record(self.chain, AUDITOR, "BLOCKED: no access to the files")
        self.assertEqual(self.run.status, BLOCKED)

    def test_identical_findings_twice_stalls_instead_of_looping(self):
        self.drive_to_verdict()
        self.run.record(self.chain, AUDITOR, "- [x] same problem")
        self.drive_to_verdict()
        self.run.record(self.chain, AUDITOR, "- [x] same problem")
        self.assertEqual(self.run.status, STALLED)
        self.assertEqual(self.run.pass_number, 2)

    def test_pass_cap_stops_a_run_that_keeps_failing_differently(self):
        for attempt in range(1, 4):
            self.drive_to_verdict()
            self.run.record(self.chain, AUDITOR, f"- [x] problem {attempt}")
        self.assertEqual(self.run.status, EXHAUSTED)
        self.assertEqual(self.run.pass_number, self.chain.max_passes)

    def test_rejecting_the_gate_ends_the_run(self):
        self.run.record(self.chain, "Architect Advisor", "the plan")
        self.run.record(self.chain, "Bug Fixer", "the diff")
        self.run.reject()
        self.assertEqual(self.run.status, REJECTED)

    def test_wrong_agent_is_refused(self):
        with self.assertRaises(StateError) as caught:
            self.run.record(self.chain, "Code Mentor", "unsolicited advice")
        self.assertIn("expects Architect Advisor", str(caught.exception))

    def test_same_agent_cannot_report_twice_for_one_step(self):
        self.run.record(self.chain, "Architect Advisor", "the plan")
        self.run.record(self.chain, "Bug Fixer", "the diff")
        self.run.approve(self.chain)
        self.run.record(self.chain, "Bug Fixer", "applied")
        # Step 4 belongs to the auditor, so Bug Fixer is now out of turn.
        with self.assertRaises(StateError):
            self.run.record(self.chain, "Bug Fixer", "again")

    def test_recording_after_a_terminal_status_is_refused(self):
        self.drive_to_verdict()
        self.run.record(self.chain, AUDITOR, CLEAN)
        with self.assertRaises(StateError):
            self.run.record(self.chain, AUDITOR, CLEAN)

    def test_abort_closes_a_running_run(self):
        self.run.abort()
        self.assertEqual(self.run.status, ABORTED)
        self.assertIn(self.run.status, state.TERMINAL)

    def test_abort_closes_a_run_at_the_gate(self):
        self.run.record(self.chain, "Architect Advisor", "the plan")
        self.run.record(self.chain, "Bug Fixer", "the diff")
        self.assertEqual(self.run.status, AWAITING_APPROVAL)
        self.run.abort()
        self.assertEqual(self.run.status, ABORTED)
        self.assertIsNone(self.run.gate_reason)

    def test_abort_is_refused_on_a_finished_run(self):
        self.run.abort()
        with self.assertRaises(StateError):
            self.run.abort()

    def test_blocked_reply_stops_any_step_not_only_repeat_steps(self):
        self.run.record(self.chain, "Architect Advisor", "BLOCKED - cannot read the files")
        self.assertEqual(self.run.status, BLOCKED)
        self.assertEqual(self.run.step_index, 0)

    def test_decorated_blocked_lines_still_stop_the_run(self):
        for reply in ("**BLOCKED**", "**BLOCKED** - need a path", "> BLOCKED."):
            with self.subTest(reply=reply):
                run = state.start(self.chain, "task", self.runs_dir)
                run.record(self.chain, "Architect Advisor", reply)
                self.assertEqual(run.status, BLOCKED)

    def test_blocked_reasons_that_start_with_no_or_none_still_stop(self):
        for reply in (
            "BLOCKED - no access to the file",
            "BLOCKED - none of the files exist",
            "BLOCKED: false positive in the data",
        ):
            with self.subTest(reply=reply):
                run = state.start(self.chain, "task", self.runs_dir)
                run.record(self.chain, "Architect Advisor", reply)
                self.assertEqual(run.status, BLOCKED)

    def test_blocked_status_words_alone_are_not_a_stop(self):
        for reply in ("BLOCKED: none", "BLOCKED: no", "BLOCKED: n/a", "BLOCKED - false"):
            with self.subTest(reply=reply):
                run = state.start(self.chain, "task", self.runs_dir)
                run.record(self.chain, "Architect Advisor", reply)
                self.assertEqual(run.status, RUNNING)

    def test_blocked_none_in_a_state_block_is_not_a_stop(self):
        self.run.record(self.chain, "Architect Advisor", "STATE\nBLOCKED: none\nNext: apply")
        self.assertEqual(self.run.status, RUNNING)

    def test_blocked_line_after_a_summary_still_stops_the_run(self):
        self.run.record(self.chain, "Architect Advisor", "Summary of what I read.\nBLOCKED - need a path")
        self.assertEqual(self.run.status, BLOCKED)

    def test_prose_that_mentions_blocked_does_not_stop_the_run(self):
        self.run.record(self.chain, "Architect Advisor", "Nothing is blocked; BLOCKED users are handled.")
        self.assertEqual(self.run.status, RUNNING)
        self.assertEqual(self.run.step_index, 1)

    def test_blocked_run_can_resume_at_the_same_step(self):
        self.run.record(self.chain, "Architect Advisor", "BLOCKED - need a path")
        self.run.resume()
        self.assertEqual(self.run.status, RUNNING)
        self.assertEqual(self.run.step_index, 0)
        self.assertEqual(self.run.pending_agents(self.chain), ["Architect Advisor"])

    def test_blocked_run_can_be_aborted(self):
        self.run.record(self.chain, "Architect Advisor", "BLOCKED - need a path")
        self.run.abort()
        self.assertEqual(self.run.status, ABORTED)

    def test_resume_is_refused_when_the_run_is_not_blocked(self):
        with self.assertRaises(StateError):
            self.run.resume()

    def test_old_state_file_with_unknown_field_still_loads(self):
        import json
        path = self.run.state_path(self.runs_dir)
        self.run.save(self.runs_dir)
        data = json.loads(path.read_text(encoding="utf-8"))
        data["field_from_a_future_version"] = 1
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(Run.load(self.runs_dir).run_id, self.run.run_id)

    def test_approving_when_no_gate_is_open_is_refused(self):
        with self.assertRaises(StateError):
            self.run.approve(self.chain)

    def test_state_survives_a_save_and_load(self):
        self.run.record(self.chain, "Architect Advisor", "the plan")
        self.run.save(self.runs_dir)
        reloaded = Run.load(self.runs_dir)
        self.assertEqual(reloaded.run_id, self.run.run_id)
        self.assertEqual(reloaded.step_index, 1)
        self.assertEqual(reloaded.task, "harden env_guard.py")


class PipelineChainTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.runs_dir = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.chain = chains.PIPELINE
        self.run = state.start(self.chain, "todo app", self.runs_dir)

    def test_parallel_step_waits_for_both_coders(self):
        self.run.record(self.chain, "Web App Lead", '{"project_name": "todo"}')
        self.assertEqual(self.run.step_index, 1)

        self.run.record(self.chain, "Web App Frontend Coder", "=== FILE === app.jsx")
        self.assertEqual(self.run.step_index, 1, "should still be on the coder step")
        self.assertEqual(self.run.pending_agents(self.chain), ["Web App Backend Coder"])

        self.run.record(self.chain, "Web App Backend Coder", "=== FILE === main.py")
        self.assertEqual(self.run.step_index, 2)
        self.assertEqual(self.run.pending_agents(self.chain), ["Web App Reviewer"])

    def test_passing_review_opens_the_write_gate_rather_than_finishing(self):
        self.run.record(self.chain, "Web App Lead", '{"project_name": "todo"}')
        self.run.record(self.chain, "Web App Frontend Coder", "files")
        self.run.record(self.chain, "Web App Backend Coder", "files")
        self.run.record(self.chain, "Web App Reviewer", '{"status": "PASS"}')

        self.assertEqual(self.run.status, AWAITING_APPROVAL)
        self.assertTrue(self.run.gate_is_final)
        self.assertEqual(self.run.gate_reason, "Write the generated files to disk")

        self.run.approve(self.chain)
        self.assertEqual(self.run.status, DONE)


if __name__ == "__main__":
    unittest.main()


class DesignChainTests(unittest.TestCase):
    """The next phase is decided in code, not by the main session's memory."""

    LEAD = "Design Lead"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.runs_dir = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.chain = chains.DESIGN
        self.run = state.start(self.chain, "expense tracker", self.runs_dir)

    def test_marker_in_prose_of_a_question_reply_does_not_advance(self):
        self.run.record(self.chain, self.LEAD, "QUESTIONS\nAfter this I will report PHASE DONE.")
        self.assertEqual(self.run.step_index, 0)
        self.assertEqual(self.run.status, RUNNING)

    def test_question_round_stays_on_the_same_phase(self):
        self.run.record(self.chain, self.LEAD, "QUESTIONS\n1. Which OS?")
        self.assertEqual(self.run.status, RUNNING)
        self.assertEqual(self.run.step_index, 0)
        self.assertEqual(self.run.pending_agents(self.chain), [self.LEAD])

    def test_phase_done_moves_to_the_next_phase(self):
        self.run.record(self.chain, self.LEAD, "PHASE DONE\nSTATE ...")
        self.assertEqual(self.run.step_index, 1)
        self.assertIn("Phase B", self.chain.steps[self.run.step_index].instruction)

    def test_package_opens_the_final_gate(self):
        for _ in range(3):
            self.run.record(self.chain, self.LEAD, "PHASE DONE")
        self.run.record(self.chain, self.LEAD, "PACKAGE\nDESIGN.md written")
        self.assertEqual(self.run.status, AWAITING_APPROVAL)
        self.assertTrue(self.run.gate_is_final)
        self.run.approve(self.chain)
        self.assertEqual(self.run.status, DONE)

    def test_blocked_reply_stops_the_run(self):
        self.run.record(self.chain, self.LEAD, "BLOCKED - audit verdict is Blocked")
        self.assertEqual(self.run.status, BLOCKED)
        with self.assertRaises(StateError):
            self.run.record(self.chain, self.LEAD, "PHASE DONE")

    def test_blocked_rounds_count_toward_the_cap(self):
        self.run.record(self.chain, self.LEAD, "BLOCKED - need an answer")
        self.assertEqual(self.run.rounds, 1)
        self.run.resume()
        self.run.record(self.chain, self.LEAD, "BLOCKED - still need it")
        self.assertEqual(self.run.rounds, 2)

    def test_blocked_reply_at_the_round_cap_is_exhausted_not_blocked(self):
        for _ in range(self.chain.max_rounds - 1):
            self.run.record(self.chain, self.LEAD, "QUESTIONS")
        self.run.record(self.chain, self.LEAD, "BLOCKED - need an answer")
        self.assertEqual(self.run.status, EXHAUSTED)

    def test_round_cap_stops_endless_question_rounds(self):
        for _ in range(self.chain.max_rounds):
            self.run.record(self.chain, self.LEAD, "QUESTIONS")
        self.assertEqual(self.run.status, EXHAUSTED)

    def test_rounds_survive_a_save_and_load(self):
        self.run.record(self.chain, self.LEAD, "QUESTIONS")
        self.run.save(self.runs_dir)
        reloaded = Run.load(self.runs_dir)
        self.assertEqual(reloaded.rounds, 1)


class MarkerTests(unittest.TestCase):
    MARKERS = ("PHASE DONE",)

    def test_marker_on_its_own_line_counts(self):
        self.assertTrue(state.has_marker("summary\nPHASE DONE\nSTATE ...", self.MARKERS))

    def test_markdown_decoration_is_tolerated(self):
        self.assertTrue(state.has_marker("**PHASE DONE**", self.MARKERS))
        self.assertTrue(state.has_marker("> PHASE DONE.", self.MARKERS))

    def test_marker_mentioned_in_prose_does_not_count(self):
        self.assertFalse(state.has_marker("Questions first; I will say PHASE DONE later.", self.MARKERS))

    def test_marker_inside_a_state_line_does_not_count(self):
        self.assertFalse(state.has_marker("Next phase: PHASE DONE pending", self.MARKERS))
