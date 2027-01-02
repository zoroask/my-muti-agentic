---
name: scaffold-agent
description: "Scaffold a new agent definition from scratch. Use when the user says 'create a new agent', 'scaffold a persona', or similar."
---

# Skill: Scaffold Agent

Create a new agent definition from scratch.

## Steps
1. Gather requirements from the user:
   - Agent name (e.g., "Database Designer")
   - Role: what does it do?
   - When should it be invoked?
   - What context or tools does it need?

2. Generate `.claude/agents/<kebab-name>-main-agent.md` (coordinates a cluster) or `<kebab-name>-sub-agent.md` (one focused job) with frontmatter + system prompt body:
```
---
name: <Display Name>
description: <when to invoke this agent, in third person>
model: sonnet
tools: [Read, Glob, Grep]   <omit only when the agent needs every tool>
---

<`**Role:** Main Agent — ...` or `**Role:** Sub Agent — ...`, deep project knowledge, output format, behavioral rules>

## Lessons
- Your lessons file is `.claude/lessons/<file name>.md`. Read it before work when you have the Read tool; otherwise use the lessons your caller put in the brief. A missing file means no lessons yet.
<then the other lines of the block, copied unchanged from an existing agent>
```

3. Do steps 4–6 of ADD in `.claude/commands/upsert-agent.md` (test, diagram, wiring).
