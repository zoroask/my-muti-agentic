"""
SubagentStop hook: put the `Lesson candidates:` of a sub-agent's report in the queue.

The report is in `last_assistant_message`. Writes `.claude/lessons/pending.md`
through `scripts/lessons_queue.py`, which refuses e-mail addresses, phone numbers and
secrets; a refusal is noted by reason only in `runs/lessons-queue/refused.log`. Never blocks: an error is one line on stderr, without the report's text.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
        data = json.load(sys.stdin)
        report, agent = str(data.get("last_assistant_message") or ""), str(data.get("agent_type") or "")
        if "lesson candidate" not in report.lower():
            return
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
        os.environ["CLAUDE_CODE_SESSION_ID"] = str(data.get("session_id") or "")  # for the /auto-process check
        import auto_status
        import lessons_queue

        store = lessons_queue.Store(ROOT)
        with auto_status.locked(store.runs):
            results = lessons_queue.capture(store, agent, report)
        refused = [line for line in results if line.startswith("REFUSED")]
        if refused:  # kept for the end of the task: `status` cannot show what is not in the queue
            with open(store.runs / "refused.log", "a", encoding="utf-8") as log:
                log.writelines(f"{lessons_queue.today()} {store.stem(agent)} {line}\n" for line in refused)
    except Exception as error:
        print(f"[lessons-capture] not queued: {type(error).__name__}", file=sys.stderr)


if __name__ == "__main__":
    main()
