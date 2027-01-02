Safely remove an agent definition.

Steps:
1. Ask the user which agent to remove
2. Check `agents/base-agent.md` for any mention of this agent, and check the other `.claude/agents/*.md`, `.claude/commands/*.md` and `.claude/skills/*/SKILL.md` files for references to it by name
3. Warn the user about downstream effects if other commands, skills, or agents reference this one
4. Ask the user to confirm removal after seeing the impact
5. On confirmation, make these changes:
   - Delete `.claude/agents/<name>.md`
   - Update `agents/base-agent.md` if the agent is listed there, and every other file found in step 2
6. Confirm no remaining file references the removed agent by name
