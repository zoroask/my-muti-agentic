Add a new agent or update an existing agent definition.

First ask the user: "Do you want to **ADD** a new agent or **UPDATE** an existing one?"

---

## ADD — Add a new agent

1. **Read** an existing `.claude/agents/<name>.md` (e.g. `pipeline-reviewer-sub-agent.md`) as a template for frontmatter and structure
2. **Ask** the user: agent name, role, when it should be invoked, what context/tools it needs
3. **Create** `.claude/agents/<kebab-name>-main-agent.md` (coordinates a cluster) or `<kebab-name>-sub-agent.md` (one focused job):
   ```
   ---
   name: <Display Name>
   description: <when to invoke this agent, in third person>
   model: sonnet
   tools: [Read, Glob, Grep]   <omit only when the agent needs every tool>
   ---

   <system prompt: `**Role:** Main Agent — ...` or `**Role:** Sub Agent — ...`, deep project knowledge, output format, behavioral rules>

   ## Lessons
   - Your lessons file is `.claude/lessons/<file name>.md`. Read it before work when you have the Read tool; otherwise use the lessons your caller put in the brief. A missing file means no lessons yet.
   <then the other lines of the block, copied unchanged from an existing agent>
   ```
   Description field guidance — the description drives agent routing; get it right at creation:
   - Under-triggering (too narrow): "Use when debugging Python syntax errors" — too few triggers; the person won't think to invoke it at the right moment
   - Over-triggering (too broad): "Invoke for any task involving files or code" — picked on unrelated tasks
   - Good pattern: name the role + one concrete trigger condition, e.g. "Invoke when something is broken in the hook scripts or a persona/skill/command file contains an inconsistency"

4. **Test** by invoking the new agent directly with a sample task and reviewing its output
5. **Diagram** — show a diff for `AI Agent Diagram.html` (add the agent's card under its cluster and connect it). Apply only after "yes".
6. **Wiring** — Claude Code finds the file at once, but these must follow it. Show them in the same diff:
   - `.claude/agents/base-agent.md` Persona Roster and the cluster list in `README.md`
   - a new file-name prefix: `PREFIX` in `scripts/office_roster.py` (a new cluster also needs a room in `ROOMS` in `my-project/agent-office-monitor/office.py`), and `CLUSTERS` in `scripts/lessons_dashboard.py` and `tools/build_site.py`
   - run `python scripts/agent_graph.py --write` and `python tools/sync_plugin.py --write`; an agent that needs `scripts/` goes on the excluded list in `tools/sync_plugin.py` instead, because the plugin does not ship them
   - `python -m agent_runtime audit` must show no new finding

---

## UPDATE — Update an existing agent

1. **Ask** the user: which agent to update and what problem needs fixing
2. **Read** `.claude/agents/<name>.md` — understand the current system prompt
3. **Modify only the system prompt body** — keep frontmatter stable unless the agent's role itself changed
4. **Test** by invoking the agent again with a sample task to confirm the change produces better output
5. **Diagram** — if its name, cluster, role or position in a chain changed, show a diff for `AI Agent Diagram.html`. Apply only after "yes". If nothing visible changed, say so.
6. **Wiring** — after any change run `python tools/sync_plugin.py --write` and fix any `MANUAL` line by hand. If the name, description or cluster changed, also do ADD step 6.

---

## Rules
- Keep system prompts focused — one agent, one responsibility
- `.claude/agents/*.md` is the sole registration point — Claude Code discovers agents automatically from that directory. The rosters, the plugin copy and the checks in ADD step 6 still have to follow
