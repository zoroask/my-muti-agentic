"""Chain definitions — which agent runs when, declared as plain data.

Nothing here calls a model. These objects only describe order and stop
conditions; `state.py` walks them and Claude Code performs each step.

The chains mirror the existing slash commands so both surfaces behave the
same way: `audit` mirrors `.claude/commands/audit-chain.md`, `pipeline`
mirrors the Web App Lead orchestration used by `/focus-project`, and `design`
drives the Design Lead phases for `/project-design`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    """One stage of a chain.

    agents:      invoked in parallel when more than one is listed.
    instruction: what this stage asks of the agent.
    gate:        if set, the run pauses for user approval after this stage,
                 and the string says what is being approved.
    verdict:     if set, this stage decides PASS/FAIL and can restart the
                 chain. Either "audit" or "json" — see state.classify.
    repeat_until: if set, the step repeats (a question round) until the
                 output contains one of these markers; only then does the
                 run move on. Empty means one report settles the step.
    """

    agents: tuple[str, ...]
    instruction: str
    gate: str | None = None
    verdict: str | None = None
    repeat_until: tuple[str, ...] = ()


@dataclass(frozen=True)
class Chain:
    """A fixed sequence of steps, plus the limits on re-running it."""

    name: str
    description: str
    steps: tuple[Step, ...]
    max_passes: int = 3
    final_gate: str | None = None
    # Cap on repeat rounds across the whole run; 0 means no cap.
    max_rounds: int = 0


AUDIT = Chain(
    name="audit",
    description="Design -> propose -> apply -> verify, looping on audit failure.",
    max_passes=3,
    steps=(
        Step(
            agents=("Architect Advisor",),
            instruction=(
                "Design the change. Name the exact files to touch and the approach "
                "you recommend, and say what you deliberately are NOT doing."
            ),
        ),
        Step(
            agents=("Bug Fixer",),
            instruction=(
                "Read the files named in the plan above and propose a concrete "
                "before/after diff. Do NOT apply anything yet."
            ),
            gate="Apply the proposed diff to the working tree",
        ),
        Step(
            agents=("Bug Fixer",),
            instruction="Apply the diff the user approved, exactly as approved.",
        ),
        Step(
            agents=("PA Right-Hand Audit & Testing",),
            instruction=(
                "Audit the changed area. Report findings as [x] (failed) and "
                "[ ] (passed) bullets, or exactly 'AUDIT CLEAN — no issues found'."
            ),
            verdict="audit",
        ),
    ),
)


PIPELINE = Chain(
    name="pipeline",
    description="Plan -> code in parallel -> review, looping on review failure.",
    max_passes=3,
    final_gate="Write the generated files to disk",
    steps=(
        Step(
            agents=("Web App Lead",),
            instruction=(
                "Produce the project plan as valid JSON only, per your schema, with "
                "design_choices copied from the approved recap. A UI or logic task "
                "with no recap: return the QUESTIONS JSON instead of a plan."
            ),
        ),
        Step(
            agents=("Web App Frontend Coder", "Web App Backend Coder"),
            instruction=(
                "Generate your half of the project from the plan above, as "
                "=== FILE === blocks. You have no write tools: output only."
            ),
        ),
        Step(
            agents=("Web App Reviewer",),
            instruction=(
                "Review both file sets against the plan. Return JSON with a "
                '"status" of "PASS" or "FAIL", plus frontend_feedback and '
                "backend_feedback when failing."
            ),
            verdict="json",
        ),
    ),
)


_DESIGN_WRITE = (
    " Write your sections into the DESIGN.md path you were given (first line"
    " `Status: Draft`); reply with a short summary and the STATE block only."
)

DESIGN = Chain(
    name="design",
    description="Design Lead phases A -> B -> C1 -> C2, one phase per reply.",
    max_passes=1,
    max_rounds=12,
    final_gate="Approve DESIGN.md (Status: Draft -> Approved) and write the demo",
    steps=(
        Step(
            agents=("Design Lead",),
            instruction="Run Phase A (steps 1-4), ending with PHASE DONE." + _DESIGN_WRITE,
            repeat_until=("PHASE DONE",),
        ),
        Step(
            agents=("Design Lead",),
            instruction="Continue to Phase B (steps 5-6), ending with PHASE DONE." + _DESIGN_WRITE,
            repeat_until=("PHASE DONE",),
        ),
        Step(
            agents=("Design Lead",),
            instruction="Continue to Phase C1 (step 7), ending with PHASE DONE." + _DESIGN_WRITE,
            repeat_until=("PHASE DONE",),
        ),
        Step(
            agents=("Design Lead",),
            instruction="Continue to Phase C2 (steps 8-9), ending with PACKAGE." + _DESIGN_WRITE,
            repeat_until=("PACKAGE",),
        ),
    ),
)


CHAINS: dict[str, Chain] = {chain.name: chain for chain in (AUDIT, PIPELINE, DESIGN)}


def get(name: str) -> Chain:
    """Look up a chain by name, with a readable error listing the valid ones."""
    try:
        return CHAINS[name]
    except KeyError:
        known = ", ".join(sorted(CHAINS))
        raise KeyError(f"unknown chain {name!r} (known: {known})") from None


def agent_names(chain: Chain) -> list[str]:
    """Every agent a chain can invoke, in first-use order, without duplicates."""
    ordered: list[str] = []
    for step in chain.steps:
        for agent in step.agents:
            if agent not in ordered:
                ordered.append(agent)
    return ordered
