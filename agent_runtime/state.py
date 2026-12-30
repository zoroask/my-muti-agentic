"""The chain state machine.

This module is the reason the project has Python at all. The pass cap, the
stagnation stop and the approval gate live here as control flow, so a subagent
cannot talk its way past them the way it could past a prompt instruction.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path

from . import transcript
from .chains import Chain, Step

RUNNING = "RUNNING"
AWAITING_APPROVAL = "AWAITING_APPROVAL"
DONE = "DONE"
STALLED = "STALLED"
EXHAUSTED = "EXHAUSTED"
REJECTED = "REJECTED"
BLOCKED = "BLOCKED"
ABORTED = "ABORTED"

# BLOCKED is not terminal: the user can answer and `resume`, or `abort`.
TERMINAL = frozenset({DONE, STALLED, EXHAUSTED, REJECTED, ABORTED})


class StateError(Exception):
    """Raised when a caller tries to do something the current state forbids."""


@dataclass
class Run:
    """One in-flight (or finished) walk through a chain."""

    run_id: str
    chain: str
    task: str
    status: str = RUNNING
    pass_number: int = 1
    step_index: int = 0
    gate_reason: str | None = None
    gate_is_final: bool = False
    # Agents that have reported in for the current step; only a parallel step
    # ever holds more than one name here.
    reported: list[str] = field(default_factory=list)
    # Findings from the latest failed verdict, and from the one before it. The
    # comparison between the two is what detects a stalled run.
    findings: list[str] = field(default_factory=list)
    previous_findings: list[str] = field(default_factory=list)
    # Reports recorded on repeat steps (question rounds), for max_rounds.
    rounds: int = 0

    # --- persistence -----------------------------------------------------

    @staticmethod
    def new_id(chain_name: str) -> str:
        return f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{chain_name}"

    def directory(self, runs_dir: Path) -> Path:
        return runs_dir / self.run_id

    def state_path(self, runs_dir: Path) -> Path:
        return self.directory(runs_dir) / "state.json"

    def ledger_path(self, runs_dir: Path) -> Path:
        return self.directory(runs_dir) / "transcript.jsonl"

    def save(self, runs_dir: Path) -> None:
        path = self.state_path(runs_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        (runs_dir / "CURRENT").write_text(self.run_id, encoding="utf-8")

    @classmethod
    def load(cls, runs_dir: Path, run_id: str | None = None) -> Run:
        run_id = run_id or current_run_id(runs_dir)
        path = runs_dir / run_id / "state.json"
        if not path.exists():
            raise StateError(f"no run state at {path}")
        raw = json.loads(path.read_text(encoding="utf-8"))
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})

    # --- reading the current position ------------------------------------

    def current_step(self, chain: Chain) -> Step | None:
        """The step waiting to be run, or None if the chain is past its end."""
        if self.step_index >= len(chain.steps):
            return None
        return chain.steps[self.step_index]

    def pending_agents(self, chain: Chain) -> list[str]:
        """Agents this step still needs before it can be settled."""
        step = self.current_step(chain)
        if step is None or self.status != RUNNING:
            return []
        return [agent for agent in step.agents if agent not in self.reported]

    # --- advancing -------------------------------------------------------

    def record(self, chain: Chain, agent: str, output: str) -> None:
        """Log one agent's output and move the run forward.

        Refuses any agent the current step did not ask for — that refusal is
        the whole point of keeping the sequence in code.
        """
        if self.status != RUNNING:
            raise StateError(f"cannot record while status is {self.status}")
        step = self.current_step(chain)
        if step is None:
            raise StateError("chain is already past its last step")
        if agent not in step.agents:
            expected = " or ".join(step.agents)
            raise StateError(f"step {self.step_index + 1} expects {expected}, got {agent!r}")
        if agent in self.reported:
            raise StateError(f"{agent!r} already reported for this step")

        self.reported.append(agent)
        if has_blocked(output):
            # Any step can block, not only a repeat step. Moving on after a
            # blocked agent would apply work the agent said it could not do.
            self.reported = []
            if step.repeat_until:
                self.rounds += 1  # a blocked round still counts toward max_rounds
            if chain.max_rounds and self.rounds >= chain.max_rounds:
                self.status = EXHAUSTED  # the cap beats another resume
            else:
                self.status = BLOCKED
            return
        if self.pending_agents(chain):
            return  # a parallel step still has an agent outstanding

        self.reported = []
        if step.repeat_until and not self._settle_repeat(chain, step, output):
            return  # still on this step: a question round, a block, or the cap
        if step.verdict:
            self._settle_verdict(chain, step, output)
        elif step.gate:
            self.status = AWAITING_APPROVAL
            self.gate_reason = step.gate
            self.gate_is_final = False
        else:
            self._advance(chain)

    def approve(self, chain: Chain) -> None:
        if self.status != AWAITING_APPROVAL:
            raise StateError(f"nothing to approve while status is {self.status}")
        self.gate_reason = None
        if self.gate_is_final:
            self.gate_is_final = False
            self.status = DONE
        else:
            self.status = RUNNING
            self._advance(chain)

    def reject(self) -> None:
        if self.status != AWAITING_APPROVAL:
            raise StateError(f"nothing to reject while status is {self.status}")
        self.gate_reason = None
        self.status = REJECTED

    def abort(self) -> None:
        """Close a run that is still open (RUNNING, blocked or awaiting approval)."""
        if self.status in TERMINAL:
            raise StateError(f"run already finished: {self.status}")
        self.gate_reason = None
        self.gate_is_final = False
        self.status = ABORTED

    def resume(self) -> None:
        """Continue a BLOCKED run at the same step, after the user answered."""
        if self.status != BLOCKED:
            raise StateError(f"nothing to resume while status is {self.status}")
        self.status = RUNNING

    def _settle_repeat(self, chain: Chain, step: Step, output: str) -> bool:
        """True when a repeat step's output carries its done marker.

        Otherwise the run stays on the step, so the next phase can never start
        before this one reports done, and never re-runs a finished phase.
        """
        self.rounds += 1
        if has_marker(output, step.repeat_until):
            return True
        if chain.max_rounds and self.rounds >= chain.max_rounds:
            self.status = EXHAUSTED
        return False

    def _advance(self, chain: Chain) -> None:
        self.step_index += 1
        if self.step_index >= len(chain.steps):
            self._finish(chain)

    def _finish(self, chain: Chain) -> None:
        """Reached the end of the chain — either done, or pending a last gate."""
        if chain.final_gate:
            self.status = AWAITING_APPROVAL
            self.gate_reason = chain.final_gate
            self.gate_is_final = True
        else:
            self.status = DONE

    def _settle_verdict(self, chain: Chain, step: Step, output: str) -> None:
        """Apply a verifier's PASS/FAIL, looping the chain only when allowed."""
        passed, findings = classify(step.verdict or "", output)
        if passed:
            self.findings = []
            self._finish(chain)
            return

        # Identical findings two passes running means the loop is not making
        # progress. Stop rather than burn another pass on the same failure.
        if findings and findings == self.previous_findings:
            self.findings = findings
            self.status = STALLED
            return

        if self.pass_number >= chain.max_passes:
            self.findings = findings
            self.status = EXHAUSTED
            return

        self.previous_findings = findings
        self.findings = findings
        self.pass_number += 1
        self.step_index = 0


def has_marker(output: str, markers: tuple[str, ...]) -> bool:
    """True when a whole line of `output` is one of `markers`.

    A line may carry markdown decoration (`**PHASE DONE**`, `> PACKAGE`), but a
    question reply that only *mentions* a marker in prose or in its STATE block
    must not advance the phase.
    """
    for line in output.splitlines():
        if line.strip().strip("#*>-_ \t.:") in markers:
            return True
    return False


# A line that is only a status field (`BLOCKED: none`, `BLOCKED: no`) is not a
# stop. The lookahead ends at the end of the line, so a real reason that merely
# starts with "no" ("BLOCKED - no access to the file") still stops the run.
BLOCKED_LINE = re.compile(
    r"^BLOCKED(?:\s*[-—–:](?!\s*(?:none|no|n/a|false)\s*$)\s*.*)?$", re.IGNORECASE
)
EMPHASIS = re.compile(r"\*+|__+")  # markdown bold or italic markers


def has_blocked(output: str) -> bool:
    """True when a line of `output` is `BLOCKED` or `BLOCKED - reason`.

    Markdown decoration is ignored. A line that only mentions "blocked" inside a
    sentence does not stop the run.
    """
    for line in output.splitlines():
        if BLOCKED_LINE.match(EMPHASIS.sub("", line).strip().strip("#>-_ \t.:")):
            return True
    return False


AUDIT_FINDING = re.compile(r"^[\s>*\d.)-]*\[x\]\s+\S", re.IGNORECASE)
# A line that starts with a severity tag, or a table row. A count of zero and a
# legend line ("[H] High - blocks the run") are not findings.
SEVERITY = re.compile(
    r"^(?:[\s>*#\d.)-]*\[[HML]\]|\s*\|\s*\[?[HML]\]?\s*\|)"
    r"(?!\W*(?:0|none)\s*(?:$|[|,;)])|\s+(?:High|Medium|Low)\s*[-\u2014\u2013:])"
)
CHECKED = re.compile(r"^[\s>*-]*\[ \]\s*\S")
NOT_DONE = re.compile(r"\bnot (?:checked|audited|verified|tested|reviewed)\b|[:\u2014-]\s*(?:no access|unable to)\b", re.IGNORECASE)
AUDIT_CLEAN = re.compile(r"^[\s>*#`_\"'-]*(?:(?:verdict|result|status)\W*)?AUDIT CLEAN\W*(?:no (?:issues|findings|problems)\b.*|all\b.*\bpass(?:ed)?\b.*)?$",
                         re.IGNORECASE)


def classify(mode: str, output: str) -> tuple[bool, list[str]]:
    """Decide PASS/FAIL from a verifier agent's output.

    "audit" — findings are the lines marked `[x]`, else those that start with a
              severity tag or say that an item was not checked. A pass also
              needs proof that the audit ran: an `AUDIT CLEAN` line or at least
              one `[ ]` line.
    "json"  — the first JSON object must carry "status": "PASS".
    """
    if mode == "audit":
        # Only a line that *starts* with the marker is a finding; prose that
        # merely mentions "[x]" (a report header) must not fail the audit.
        lines = output.splitlines()
        findings = [line.strip() for line in lines if AUDIT_FINDING.match(line)]
        findings = findings or [line.strip() for line in lines if SEVERITY.search(line)
                                or (CHECKED.search(line) and NOT_DONE.search(line))]
        if findings:
            return False, findings
        if any(AUDIT_CLEAN.search(line) or CHECKED.search(line) for line in lines):
            return True, []
        return False, ["the report has no audit result: no AUDIT CLEAN line and no checked item"]
    if mode == "json":
        data = first_json_object(output)
        if data is None:
            return False, ["verifier did not return a JSON object"]
        if str(data.get("status", "")).strip().upper() == "PASS":
            return True, []
        return False, json_findings(data)
    raise ValueError(f"unknown verdict mode: {mode!r}")


def first_json_object(text: str) -> dict | None:
    """Parse the first complete JSON object in `text`, tolerating prose around it."""
    decoder = json.JSONDecoder()
    start = 0
    while True:
        pos = text.find("{", start)
        if pos == -1:
            return None
        try:
            value, _ = decoder.raw_decode(text, pos)
        except json.JSONDecodeError:
            start = pos + 1
            continue
        return value if isinstance(value, dict) else None


def json_findings(data: dict) -> list[str]:
    """Collect a reviewer's feedback fields into a stable, comparable list."""
    findings = [
        f"{key}: {value}"
        for key, value in sorted(data.items())
        if key.endswith("feedback") and value
    ]
    return findings or ["reviewer returned FAIL with no feedback"]


def current_run_id(runs_dir: Path) -> str:
    """The run id recorded by the most recent `start`."""
    pointer = runs_dir / "CURRENT"
    if not pointer.exists():
        raise StateError(f"no current run: {pointer} is missing (run `start` first)")
    return pointer.read_text(encoding="utf-8").strip()


def start(chain: Chain, task: str, runs_dir: Path) -> Run:
    """Begin a run, persist it, and open its ledger."""
    run = Run(run_id=Run.new_id(chain.name), chain=chain.name, task=task)
    run.save(runs_dir)
    transcript.append(run.ledger_path(runs_dir), "start", chain=chain.name, task=task)
    return run
