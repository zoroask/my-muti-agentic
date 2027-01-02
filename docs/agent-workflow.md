# Agent Improvement Workflow

## What an Agent Is
An agent in this project is a `.claude/agents/<kebab-name>.md` file: YAML frontmatter (`name`, `description`, `model`, and an optional `tools` list) followed by a system prompt body. The `.md` file is the complete, sole definition — there is no corresponding Python class.

---

## How to Improve an Existing Agent

### 1. Improve the System Prompt
The fastest way to improve an agent's output quality is to refine its system prompt body.

Tips for better prompts:
- Be specific about output format (exact JSON schema, exact block markers, etc.)
- Add examples of good vs bad output in the prompt
- Add negative constraints ("do NOT use Tailwind", "NEVER add placeholder comments")
- For coder-style personas: specify which libraries/conventions to use or avoid

### 2. Keep the Role Focused
Each agent should do one thing well. If a persona is accumulating unrelated responsibilities, split it into a new agent rather than growing the prompt indefinitely.

---

## How to Add a New Agent

Use `/upsert-agent`, or follow these steps manually:

### Step 1 — Create the persona file
```markdown
---
name: My Agent
description: One-line description of role and when to invoke it
model: sonnet
tools: [Read, Glob, Grep]   <omit only when the agent needs every tool>
---

<System prompt: `**Role:**` line, rules, expected input, expected output, constraints>

## Lessons
- Your lessons file is `.claude/lessons/<file name>.md`. Read it before work when you have the Read tool; otherwise use the lessons your caller put in the brief. A missing file means no lessons yet.
<then the other lines of the block, copied unchanged from an existing agent>
```
Save as `.claude/agents/<kebab-name>-main-agent.md` or `<kebab-name>-sub-agent.md`. The audit reports a persona without `## Lessons`.

### Step 2 — Define its contract
State clearly in the system prompt:
- What input it expects (a plan, a file, a user description, feedback from another agent, etc.)
- What output it produces and in what format (plain text, JSON with a specific schema, file blocks, etc.)
- Any hard constraints or things it must never do

### Step 3 — Verify discovery and wiring
Any `.claude/agents/*.md` file is automatically available as a subagent. The rosters, the plugin copy and the monitor page do not follow by themselves: do the Wiring step of `/upsert-agent`.

### Naming convention: main agent vs. sub agent
Every persona (except `base-agent.md`) is filed as `<kebab-name>-main-agent.md` or `<kebab-name>-sub-agent.md`:
- **Main agent** — coordinates a cluster and calls its sub-agents; declares this with a `**Role:** Main Agent — ...` line at the top of its body and a `## Sub-Agents You Can Call` section naming exactly who and when
- **Sub agent** — invoked directly, or by a main agent, to do one focused job; declares this with a `**Role:** Sub Agent — ...` line

The `name:` frontmatter field does not change with this convention — it's still the string every invocation and cross-reference actually routes on. See `base-agent.md`'s Persona Roster for the current main/sub split.

---

## Agent Design Principles

1. **Single responsibility** — each agent does one thing well
2. **Structured output** — if an agent's output feeds another agent or process, specify the exact format (JSON schema, delimiter blocks, etc.) explicitly in the prompt
3. **Fail gracefully** — instruct the agent what to do when it can't produce a confident answer (ask a clarifying question, say so explicitly) rather than guessing silently
4. **Prompt = behavior** — all of an agent's intelligence lives in its system prompt; there is no code layer to fall back on
5. **No side effects beyond scope** — an agent should stay within the role described in its prompt

---

## Hooks Reference

| Hook | Trigger | Action |
|---|---|---|
| `PreToolUse` (Write/Edit/Read/NotebookEdit/Glob/Grep/Bash/PowerShell) | Before any file is read, written, edited, searched, or a shell command runs | Runs `path_guard.py` — blocks access outside the project folder |
| `PreToolUse` (Bash/PowerShell) | Before any Bash or PowerShell command runs | Runs `env_guard.py` — blocks git commands that would force-add, commit, or push a `.env`-style file; untracking a tracked one is allowed |
| `PreToolUse` (Bash/PowerShell) | Before a `git commit` runs | Runs `commit_gate.py` — audit and tests; blocks the commit on failure |
| `UserPromptExpansion`, `UserPromptSubmit`, `PreToolUse`, `SubagentStart`, `SubagentStop` | During `/auto-process` | Runs `auto_mode.py` — enforces its Guardrails and counts sub-agent calls |
| `PostToolUse` (Write/Edit/Bash/PowerShell) | After an agent, command or skill changes | Runs `agent_graph_sync.py` — rebuilds `.claude/agent-graph.md`; never blocks |
| `PostToolUse` (Write/Edit) | After any `.py` file is written or edited | Runs `syntax_check.py` to catch Python syntax errors |
| `PostToolUse` (Write/Edit) | After a file under `.claude/lessons/` changes | Runs `lessons_refresh.py` — reports lesson counts; never blocks |
| `SubagentStop` | When a sub-agent finishes | Runs `lessons_capture.py` — queues its lesson candidates; never blocks |
| `SessionStart` | At chat start | Runs `lessons_remind.py` — reminds of lessons that wait |
| `UserPromptSubmit`, `SubagentStart`, `SubagentStop`, `Notification`, `Stop`, `StopFailure`, `Interrupt`, `PreToolUse`/`PostToolUse` (Agent) | Session and agent events | Runs `office_event.py` — writes states for the Agent Office Monitor (`my-project/agent-office-monitor/`); never blocks |
| `Stop` (in `settings.local.json`) | When a response finishes | Runs `notify_done.ps1` — finish notification; launches `notify_popup.ps1` → `focus_session.ps1` |

Hook scripts: `.claude/hooks/path_guard.py`, `.claude/hooks/env_guard.py`, `.claude/hooks/commit_gate.py`, `.claude/hooks/auto_mode.py`, `.claude/hooks/agent_graph_sync.py`, `.claude/hooks/lessons_capture.py`, `.claude/hooks/lessons_remind.py`, `.claude/hooks/lessons_refresh.py`, `.claude/hooks/office_event.py`, `.claude/hooks/syntax_check.py`
Hook config: `.claude/settings.json`
