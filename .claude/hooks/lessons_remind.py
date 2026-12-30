"""
SessionStart hook: remind the user of lessons that wait for a decision.

Security and permission lessons: always. The others: only when the queue holds
5 or more. Prints ids and agent names, never the pending text. Never blocks.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


def main():
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
        import lessons_queue

        text = lessons_queue.reminder(lessons_queue.Store(ROOT))
    except Exception as error:
        text = f"[lessons-queue] WARNING: the queue could not be read ({type(error).__name__}). Tell the user."
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))


if __name__ == "__main__":
    main()
