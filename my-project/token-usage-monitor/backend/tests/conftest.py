"""Shared fixtures. Every test uses temporary folders and synthetic data only."""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import db  # noqa: E402

OLD_SCHEMA = """
CREATE TABLE session (
    id TEXT PRIMARY KEY, file_path TEXT NOT NULL, scanned_at TEXT NOT NULL,
    file_size INTEGER NOT NULL DEFAULT 0, file_mtime TEXT NOT NULL DEFAULT ''
);
CREATE TABLE turn (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES session(id),
    timestamp TEXT NOT NULL, attribution_type TEXT NOT NULL, attribution_name TEXT NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0, cache_write_tokens INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX idx_turn_session ON turn(session_id);
"""


def assistant(mid, ts="2026-11-01T10:00:00.000Z", input=10, output=5, cache_read=0,
              cache_write=0, model=None, agent=None, skill=None, mcp=None, **extra):
    message = {
        "id": mid,
        "usage": {
            "input_tokens": input,
            "output_tokens": output,
            "cache_read_input_tokens": cache_read,
            "cache_creation_input_tokens": cache_write,
        },
    }
    if model:
        message["model"] = model
    line = {"type": "assistant", "timestamp": ts, "message": message}
    if agent:
        line["attributionAgent"] = agent
    if skill:
        line["attributionSkill"] = skill
    if mcp:
        line["attributionMcpServer"] = mcp
    line.update(extra)
    return line


def command(name, ts="2026-11-01T09:00:00.000Z"):
    return {
        "type": "user",
        "timestamp": ts,
        "message": {"content": f"<command-name>/{name}</command-name>"},
    }


def turn(ts, input=10, output=5, kind="main_session", name="main_session", **extra):
    return {
        "timestamp": ts, "attribution_type": kind, "attribution_name": name,
        "input_tokens": input, "output_tokens": output,
        "cache_read_tokens": 0, "cache_write_tokens": 0, **extra,
    }


def seed(turns, session="s1", cost=None):
    return db.replace_session(
        file_path=f"/synthetic/{session}.jsonl", scanned_at="2026-11-01T00:00:00+00:00",
        file_size=1, file_mtime="m", turns=turns, commands=[], cost_usd=cost,
    )


def make_old_db(sessions, turns):
    """sessions: (id, file_path) pairs. turns: (session_id, timestamp, input, output)."""
    db.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db.DB_PATH))
    try:
        conn.executescript(OLD_SCHEMA)
        conn.executemany(
            "INSERT INTO session VALUES (?, ?, '2026-10-30T00:00:00+00:00', 1, 'old')", sessions
        )
        conn.executemany(
            "INSERT INTO turn (session_id, timestamp, attribution_type, attribution_name,"
            " input_tokens, output_tokens) VALUES (?, ?, 'main_session', 'main_session', ?, ?)",
            turns,
        )
        conn.commit()
    finally:
        conn.close()


def sql(query, *params):
    with db.connect() as conn:
        return [tuple(row) for row in conn.execute(query, params)]


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Point the database and the transcript folder at temporary folders."""
    transcripts = tmp_path / "transcripts"
    transcripts.mkdir()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "data" / "tokens.db")
    monkeypatch.setenv("CLAUDE_TRANSCRIPT_DIR", str(transcripts))
    return transcripts


@pytest.fixture
def transcripts(isolated):
    return isolated


@pytest.fixture
def write(transcripts):
    """write("a/s1.jsonl", lines): dicts are dumped as JSON, strings are written raw."""
    def _write(relative, lines):
        path = transcripts / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        text = "".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in lines)
        path.write_text(text, encoding="utf-8")
        return path
    return _write
