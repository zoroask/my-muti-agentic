# Agent Office Monitor

A pixel-art office that shows what Claude Code does in this project: one room per agent cluster, one robot per agent, and the Main room for the sessions. Thai and English, light and dark.

## Start

Double-click `start.bat`, or run from the project root:

```
python my-project/agent-office-monitor/office.py
```

Then open http://127.0.0.1:8010/office.html. The same page is the **Agent Office** tab of the site at http://127.0.0.1:8010/. Python 3.10 or newer is enough; there is nothing to install.

## How it works

1. `.claude/hooks/office_event.py` writes one small file per event to `runs/office/live/`.
2. `office.py` builds `site/` from `page.html` and the real agents in `.claude/agents/`, and serves it on this computer only.
3. The page asks for the state every 2 seconds. `/auto-process` runs are read from `runs/auto-process/`.

It uses no tokens and no outside network.

## What is stored

Session id and title, agent name, the short task name of an agent call, state and time. Never prompts, replies or tool output. E-mail addresses and phone numbers in names are masked. A task name is removed when its agent ends, and every event is removed after a day.

## Limits

- It shows only sessions of this project that run **on the same computer** as the server. Cloud sessions do not appear.
- A session that was open before the hook was added appears after a restart of that session.
- The page cannot see that a session was closed. Press **Remove** on its row, or wait a day.
- After a new agent cluster is added, give it a room in `ROOMS` in `office.py`; a test fails until then. A cluster with more than 9 agents on its floor can get a second room in `SECOND_ROOM`.

## Tests

`python -m unittest tests.test_office` from the project root.
