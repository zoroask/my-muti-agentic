"""
PostToolUse hook: rebuild `.claude/agent-graph.md` when an agent, command or skill changes.

Never blocks: a failure is reported to Claude, and the tests fail on a stale index.
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.normpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
# A Thai Windows console is cp874; the script prints UTF-8.
UTF8 = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
SOURCES = re.compile(r"\.claude/(?:agents|commands|skills)\b|scripts/(?:office_roster|agent_graph)\.py|agent-graph\.md")

READS = re.compile(r"(?:cat|ls|head|tail|wc|grep|rg|diff|echo|cd|cut|sed\s+-n(?!.*\s-\w*i)|git\s+(?:diff|status|log|show|ls-files)(?!.*--output)"
                   r"|python3?\s+scripts/agent_graph\.py(?!.*--write))(?=\s|$)")


def only_reads(command):
    """True when every part of a shell command is a plain read, so no source changed."""
    command = re.sub(r"\d?>&\d|&?\d?>\s*/dev/null", " ", command)
    if ">" in command:
        return False
    parts = [part.strip() for part in re.split(r"[;&|\n]+", command) if part.strip()]
    return all(READS.match(part) for part in parts)


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        tool_input = json.load(sys.stdin).get("tool_input") or {}
        source = str(tool_input.get("file_path") or tool_input.get("command") or "").replace("\\", "/")
        if not SOURCES.search(source) or ("command" in tool_input and only_reads(source)):
            return
        result = subprocess.run([sys.executable, "scripts/agent_graph.py", "--write"], cwd=ROOT, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", env=UTF8, timeout=30)
        output = (result.stdout + result.stderr).strip()
        if result.returncode == 0 and "IN_SYNC" in output:
            return
        note = output[-300:] if result.returncode == 0 else "index NOT rebuilt: " + output[-300:]
    except Exception as error:
        note = f"index sync did not run: {error}"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "[agent-graph] " + note}}))


if __name__ == "__main__":
    main()
