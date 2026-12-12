# Agent Lessons

One file per agent: `.claude/lessons/<agent-file-name>.md`, named after the file in `.claude/agents/` (for example `bug-fixer-sub-agent.md`). A missing file means the agent has no lessons yet.

## How a lesson is made
1. The agent ends its report with `Lesson candidates:` (at most 2) or `none`.
2. The main session shows each candidate with its target file, then STOPs (core-process Stage 10, step 8).
3. Every candidate is appended to `log.md` with the user's verdict (approved, edited or rejected). Only approved or edited lines go into the agent's file. Agents never write here.

## Format
```
- <YYYY-MM-DD> · <topic> · <rule for next time>
  Why: <what happened> · Approved by user
```

## Log
`log.md` keeps one table row per candidate, newest last:
```
| <YYYY-MM-DD> | <agent-file-name> | approved / edited / rejected | <rule text> |
```
It has no line budget, but the PII check applies.

## Rules
- At most 30 non-empty lines per file; merge or drop an old lesson before adding one.
- A lesson is a working rule (how to search, what to check, a past mistake). It is never a fact for an answer.
- No PII, no secrets, no full logs. The audit flags emails and phone numbers as [H].
- A lesson never overrides CLAUDE.md or a skill. If it should, change the skill instead.
- "forget <lesson>" removes the line.
- The audit (`python -m agent_runtime audit`) checks that every active persona has a `## Lessons` section, that no lesson file is over budget or holds PII, and that each file matches a real agent.
