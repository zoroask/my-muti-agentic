# data-analysis-and-quality-plugin

A Claude Code plugin built from the `.claude/` folder of
[zoroask/my-muti-agentic](https://github.com/zoroask/my-muti-agentic).

## Install

From GitHub:

```
/plugin marketplace add zoroask/my-muti-agentic
/plugin install data-analysis-and-quality-plugin@zoroask-my-muti-agentic
```

From a local clone: `/plugin marketplace add <path-to-clone>`, then the same install line.

Plugin names are namespaced, e.g. `/data-analysis-and-quality-plugin:focus-project`.

## Contents

- `agents/` — 35 subagent personas (architecture, audit, automation, web app, game, design, security learning, DQA data quality), plus `base-agent.md`, the shared conventions and roster
- `skills/` — 30 skills (plus their reference files and an index `README.md`), including `plugin-rules` (language, approval gate, secrets) that the other files cite
- `commands/` — 13 slash commands: agent-report, audit-chain, focus-project, giveme-design, improve-agent, language-mode, list-agents, list-skills, project-design, project-review, remove-agent, review-agents, upsert-agent
- `hooks/` — `env_guard.py` (blocks committing or pushing `.env` files) and `syntax_check.py` (Python syntax check after Write/Edit)

`<project-root>/` in any file means the project you opened Claude Code in.

## Requirements

- Claude Code
- Python 3 on PATH, for the two hooks
- Optional: a `local-llm` MCP server for RE Tutor. Without it, that agent loses its local-LLM tools.

## Not included

- The source repo's `CLAUDE.md`, memory, agent lessons, `agent_runtime/`, `scripts/` and personal settings
- Every hook except the two above, such as `path_guard.py` (machine-specific), `commit_gate.py`, `auto_mode.py`, the agent-index and lessons hooks, and the Windows notification hooks
- 11 repo-only commands: `auto-process`, `commit-push-github`, `full-audit-and-testing`, `list-my-command`, `review-lessons`, `review-presentation`, `review-thai-doc`, `review-website`, `run-agents`, `tcg` and `update-detail-project`
- 4 skills that need `scripts/`: `code-map`, `presentation-review`, `thai-doc-review` and `web-review`
- 13 agents that need `scripts/`: the Learning Manager, and the Thai-Doc (4), Web-Review (5) and Presentation-Review (3) agents
