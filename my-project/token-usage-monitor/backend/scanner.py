"""
TranscriptScanner + AttributionEngine

Field names checked against real transcripts on 2026-10-30: timestamp,
message.id, message.usage.*, attributionAgent, attributionSkill and
<command-name> tags on user lines.
The cost field (totalCostUSD) and the parent link (the
<session>/subagents/ folder layout) are UNVERIFIED on real data.
The schema is not officially documented, so every field has a safe fallback.
Lines repeating a message.id carry the same usage and are counted once.

Only reads from the transcript folder and never writes to it.
Stores token counts, names, ids, timestamps and cost. Never prompt text.
Skips files whose size and mtime are unchanged since the last scan.

Run without the server: python scanner.py
"""

import json
import logging
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from db import (
    canonical_ts,
    get_session_cache,
    init_db,
    replace_session,
    resolve_parent_commands,
)

# Claude Code names a project's folder after its path, with every character that
# is not a letter or digit replaced by "-". The project is three folders up.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_TRANSCRIPT_DIR = (
    Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(PROJECT_ROOT))
)
_NO_TIMESTAMP = "1970-01-01T00:00:00.000Z"

logger = logging.getLogger(__name__)


def transcript_dir() -> Path:
    """The folder to scan: CLAUDE_TRANSCRIPT_DIR if set, else this project's folder."""
    override = os.environ.get("CLAUDE_TRANSCRIPT_DIR")
    if override:
        return Path(override).expanduser().absolute()
    return DEFAULT_TRANSCRIPT_DIR


class AttributionEngine:
    """
    Determines (attribution_type, attribution_name) for a single .jsonl line.

    Uses the fields Claude Code writes on assistant lines:
      - attributionAgent -> subagent type, e.g. "Design Lead"
      - attributionSkill -> skill or slash-command name, e.g. "tcg"
    A skill name the user typed as /name in the same file counts as a command.
    When neither field is set, returns ("main_session", "main_session").
    """

    _CMD_TAG = re.compile(r"<command-name>/?([\w:.-]+)</command-name>")

    def commands_in(self, line: dict) -> list[str]:
        """Names the user typed as /commands on a user line."""
        if line.get("type") != "user":
            return []
        message = line.get("message") if isinstance(line.get("message"), dict) else {}
        content = message.get("content")
        if isinstance(content, str):
            texts = [content]
        elif isinstance(content, list):
            texts = [
                b.get("text") for b in content
                if isinstance(b, dict) and b.get("type") == "text"
            ]
        else:
            texts = []
        return [m for t in texts if isinstance(t, str) for m in self._CMD_TAG.findall(t)]

    def detect(self, line: dict, typed_commands: set[str]) -> tuple[str, str]:
        """Return (attribution_type, attribution_name)."""
        agent = line.get("attributionAgent")
        if agent:
            return ("agent", str(agent))
        skill = line.get("attributionSkill")
        if skill:
            skill = str(skill)
            kind = "command" if skill in typed_commands else "skill"
            return (kind, skill)
        return ("main_session", "main_session")


def _safe_int(value: object) -> int:
    try:
        return int(value) if value is not None else 0
    except (TypeError, ValueError, OverflowError):
        return 0


def _model_of(message: dict) -> str:
    model = message.get("model")
    if isinstance(model, str) and model and model != "<synthetic>":
        return model
    return "unknown"


def _mcp_of(line: dict) -> Optional[str]:
    server = line.get("attributionMcpServer")
    return server if isinstance(server, str) and server else None


def _cost_of(line: dict) -> Optional[float]:
    """The valid totalCostUSD on a line, at top level or under cost-state or message."""
    found: Optional[float] = None
    for holder in (line, line.get("cost-state"), line.get("message")):
        if not isinstance(holder, dict):
            continue
        value = holder.get("totalCostUSD")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        try:
            number = float(value)
        except OverflowError:
            continue
        if math.isfinite(number) and number >= 0:
            found = number
    return found


def _subagent_parent(root: Path, fpath: Path) -> tuple[bool, Optional[str]]:
    """
    (is_subagent, parent file path) from the <session>/subagents/ layout.

    UNVERIFIED on real data.
    """
    parts = fpath.relative_to(root).parts
    if "subagents" not in parts[:-1]:
        return False, None
    index = parts.index("subagents")
    if index == 0:
        return True, None
    parent = root.joinpath(*parts[: index - 1], parts[index - 1] + ".jsonl")
    return True, str(parent)


class TranscriptScanner:
    """
    Scans the transcript folder for .jsonl files and writes token usage to the DB.
    Never modifies files in that folder.
    """

    def __init__(self) -> None:
        self._attribution = AttributionEngine()

    def scan_all(self) -> dict:
        root = transcript_dir()
        errors: list[dict] = []
        sessions_scanned = 0

        if not root.is_dir():
            logger.warning("Transcript directory not found: %s", root)
            errors.append({"file": str(root), "error": "Directory not found"})
            return {"status": "partial", "sessions_scanned": 0, "errors": errors}

        files = self._find_files(root, errors)
        logger.info("Found %d .jsonl files in %s", len(files), root)

        for fpath in files:
            try:
                if self._scan_file(root, fpath):
                    sessions_scanned += 1
            except Exception as exc:
                logger.error("Cannot scan %s: %s", fpath, exc)
                errors.append({"file": str(fpath), "error": str(exc)})

        try:
            resolve_parent_commands()
        except Exception as exc:
            logger.error("Cannot link agents to commands: %s", exc)
            errors.append({"file": str(root), "error": str(exc)})

        status = "ok" if not errors else "partial"
        return {"status": status, "sessions_scanned": sessions_scanned, "errors": errors}

    def _find_files(self, root: Path, errors: list[dict]) -> list[Path]:
        def on_error(exc: OSError) -> None:
            errors.append({"file": str(exc.filename or root), "error": str(exc)})

        found: list[Path] = []
        for folder, subfolders, names in os.walk(root, onerror=on_error):
            subfolders.sort()
            found.extend(Path(folder) / n for n in sorted(names) if n.endswith(".jsonl"))
        return found

    def _scan_file(self, root: Path, fpath: Path) -> bool:
        """Read one file into the DB. False means nothing was stored. Errors are raised."""
        stat = fpath.stat()
        file_size = stat.st_size
        file_mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()

        cached = get_session_cache(str(fpath))
        if cached and cached["file_size"] == file_size and cached["file_mtime"] == file_mtime:
            logger.debug("Skipping unchanged file: %s", fpath)
            return False

        parsed = self._parse_file(fpath)
        is_subagent, parent_path = _subagent_parent(root, fpath)

        session_id = replace_session(
            file_path=str(fpath),
            scanned_at=datetime.now(tz=timezone.utc).isoformat(),
            file_size=file_size,
            file_mtime=file_mtime,
            turns=parsed["turns"],
            commands=parsed["commands"],
            cost_usd=None if is_subagent else parsed["cost_usd"],
            parent_path=parent_path,
            first_ts=parsed["first_ts"],
        )
        if session_id is None:
            return False
        logger.info("Scanned %s: %d turns", fpath.name, len(parsed["turns"]))
        return True

    def _parse_file(self, fpath: Path) -> dict:
        turns: list[dict] = []
        by_message_id: dict[str, dict] = {}
        typed_commands: set[str] = set()
        commands: list[tuple[str, str]] = []
        cost_usd: Optional[float] = None
        first_ts: Optional[str] = None

        with fpath.open("r", encoding="utf-8", errors="replace") as fh:
            for lineno, raw in enumerate(fh, start=1):
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    line = json.loads(raw)
                except (ValueError, RecursionError) as exc:
                    logger.warning("%s line %d: JSON decode error: %s", fpath.name, lineno, type(exc).__name__)
                    continue
                if not isinstance(line, dict):
                    logger.warning("%s line %d: not a JSON object", fpath.name, lineno)
                    continue

                timestamp = canonical_ts(line.get("timestamp"))
                if timestamp and (first_ts is None or timestamp < first_ts):
                    first_ts = timestamp

                for name in self._attribution.commands_in(line):
                    typed_commands.add(name)
                    if timestamp:
                        commands.append((timestamp, name))

                cost = _cost_of(line)
                if cost is not None:
                    cost_usd = cost

                message = line.get("message")
                if not isinstance(message, dict):
                    message = {}
                message_id = message.get("id")
                if not isinstance(message_id, str) or not message_id:
                    message_id = None

                earlier = by_message_id.get(message_id) if message_id else None
                if earlier is not None:
                    if earlier["model"] == "unknown":
                        earlier["model"] = _model_of(message)
                    if earlier["mcp_server"] is None:
                        earlier["mcp_server"] = _mcp_of(line)
                    continue

                turn = self._extract_turn(line, message, timestamp, typed_commands)
                if turn is not None:
                    turns.append(turn)
                    if message_id:
                        by_message_id[message_id] = turn

        return {"turns": turns, "commands": commands, "cost_usd": cost_usd, "first_ts": first_ts}

    def _extract_turn(
        self,
        line: dict,
        message: dict,
        timestamp: Optional[str],
        typed_commands: set[str],
    ) -> Optional[dict]:
        """The token turn of one line, or None when it has no token usage."""
        usage = message.get("usage")
        if not isinstance(usage, dict):
            return None

        input_tokens = _safe_int(usage.get("input_tokens"))
        output_tokens = _safe_int(usage.get("output_tokens"))
        cache_read_tokens = _safe_int(usage.get("cache_read_input_tokens"))
        cache_write_tokens = _safe_int(usage.get("cache_creation_input_tokens"))

        if input_tokens == output_tokens == cache_read_tokens == cache_write_tokens == 0:
            return None

        attribution_type, attribution_name = self._attribution.detect(line, typed_commands)

        return {
            "timestamp":          timestamp or _NO_TIMESTAMP,
            "attribution_type":   attribution_type,
            "attribution_name":   attribution_name,
            "input_tokens":       input_tokens,
            "output_tokens":      output_tokens,
            "cache_read_tokens":  cache_read_tokens,
            "cache_write_tokens": cache_write_tokens,
            "model":              _model_of(message),
            "mcp_server":         _mcp_of(line),
        }


def main() -> int:
    """Scan once from the command line. Returns 0 on success, 1 on any error."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    try:
        init_db()
        result = TranscriptScanner().scan_all()
    except Exception as exc:
        print(f"Scan failed: {exc}", file=sys.stderr)
        return 1

    errors = result["errors"]
    print(f"sessions_scanned={result['sessions_scanned']} errors={len(errors)}")
    for error in errors:
        print(f"{error['file']}: {error['error']}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
