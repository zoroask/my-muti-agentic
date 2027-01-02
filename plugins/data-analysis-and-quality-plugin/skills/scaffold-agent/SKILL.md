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
```

3. Test it with a sample task and review its output.
