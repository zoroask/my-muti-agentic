Safely remove an agent definition.

Steps:
1. Ask the user which agent to remove
2. Check `docs/agent-workflow.md` and `CLAUDE.md` for any mention of this agent, and check the other `.claude/agents/*.md`, `.claude/commands/*.md` and `.claude/skills/*/SKILL.md` files and `agent_runtime/chains.py` for references to it by name (`python scripts/agent_graph.py --impact "<agent>"` lists them). An agent used by a chain in `chains.py` cannot be removed until that chain is changed
3. Warn the user about downstream effects if other commands, skills, or agents reference this one
4. Ask the user to confirm removal after seeing the impact
5. On confirmation, make these changes:
   - Delete `.claude/agents/<name>.md`
   - Update `CLAUDE.md` and every file found in step 2
   - Remove it from the Persona Roster in `.claude/agents/base-agent.md`, `README.md` and `AI Agent Diagram.html`
   - Delete its plugin copy in `plugins/data-analysis-and-quality-plugin/agents/`, and its `.claude/lessons/<name>.md` if there is one (show the lessons first)
   - Run `python scripts/agent_graph.py --write` and `python tools/sync_plugin.py` (an `ORPHAN` line is a plugin copy left behind)
6. Confirm no remaining file references the removed agent by name, and that `python -m agent_runtime audit` shows no new finding
