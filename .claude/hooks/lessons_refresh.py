"""
PostToolUse hook: report the lesson counts and remind of the optional dashboard after a lesson file changes.

Runs on Write/Edit. Acts only when the edited file is under `.claude/lessons/`.
It writes no file and never blocks: any error becomes one warning line and exit
code 0, so a lesson save always succeeds.

The hook cannot write the artifact's database itself (only Claude's ArtifactData
tool can), so it returns `additionalContext`: the lesson and alert counts, and
the instruction to sync. The session then tells the user the alert count.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def is_lesson_file(file_path: str) -> bool:
    """True for a file under `.claude/lessons/`, with `/` or `\\` separators."""
    normalised = "/" + file_path.replace("\\", "/").removeprefix("./")
    return "/.claude/lessons/" in normalised


def respond(message: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message}
    }, ensure_ascii=False))


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    file_path = (data.get("tool_input") or {}).get("file_path", "")
    if not is_lesson_file(file_path):
        return 0
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        sys.path.insert(0, str(ROOT))
        import lessons_dashboard

        board = lessons_dashboard.collect(ROOT)
        respond(
            f"[lessons-sync] A lesson file changed: {board.total_lessons} lessons, "
            f"{lessons_dashboard.alert_count(board)} alert(s). Tell the user the alert count. "
            "If .claude/lessons/README.md § Dashboard names a page, sync the live dashboard as it says."
        )
    except Exception as error:  # never block a lesson save
        respond(f"[lessons-sync] WARNING: could not read the lessons ({type(error).__name__}: {error}). "
                "Check the files by hand.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
