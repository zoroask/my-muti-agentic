---
description: Switch chat reply language for this session — thai or english
---
Switch the chat reply language for the current session.

Usage: `/language-mode thai` or `/language-mode english`

Steps:
1. Read the argument. If it is not `thai` or `english`, show the usage line and stop.
2. `thai`: write all later chat replies in Thai for this session. `english`: write them in English again.
3. Only chat replies change. Code, comments, commit messages, docs and memory stay English (CLAUDE.md Rule 1).
4. The mode is not saved anywhere. A new session starts in English.
5. CLAUDE.md Rule 3 still applies. Section headings stay in English; their content follows the mode.
6. Confirm the active mode in one line.
