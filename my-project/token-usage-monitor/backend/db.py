"""
TokenStore: SQLite schema, migration, writes and date-filtered queries.
Uses stdlib sqlite3 only.
DB path: ../data/tokens.db relative to this file.

Stored timestamps and query bounds use one format, YYYY-MM-DDTHH:MM:SS.sssZ,
so they compare correctly as text. Query bounds are start <= t < end.
"""
import hashlib
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

DB_PATH = Path(__file__).parent.parent / "data" / "tokens.db"
SCHEMA_VERSION = 1

_lock = threading.Lock()


def format_ts(moment: datetime) -> str:
    """Canonical UTC text of an aware datetime, truncated to milliseconds."""
    utc = moment.astimezone(timezone.utc)
    return (
        f"{utc.year:04d}-{utc.month:02d}-{utc.day:02d}T"
        f"{utc.hour:02d}:{utc.minute:02d}:{utc.second:02d}.{utc.microsecond // 1000:03d}Z"
    )


def canonical_ts(value: object) -> Optional[str]:
    """Canonical text of a transcript timestamp (no zone means UTC), or None."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text[-1:] in ("Z", "z"):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return format_ts(moment)
    except (ValueError, OverflowError):
        return None


def _use_wal(conn: sqlite3.Connection) -> None:
    """Switch to WAL. On a new database the switch ignores the busy timeout, so retry it."""
    for attempt in range(50):
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            return
        except sqlite3.OperationalError:
            if attempt == 49:
                raise
            time.sleep(0.05)


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """A connection in autocommit mode that is always closed."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=30, isolation_level=None)
    try:
        conn.row_factory = sqlite3.Row
        _use_wal(conn)
        conn.execute("PRAGMA foreign_keys=ON")
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """One BEGIN IMMEDIATE transaction: commit on success, else roll back."""
    with _lock, connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise


def _add_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db() -> None:
    """Create the schema, or upgrade an old database in place (user_version 0 to 1)."""
    with transaction() as conn:
        if conn.execute("PRAGMA user_version").fetchone()[0] >= SCHEMA_VERSION:
            return

        conn.execute("""
            CREATE TABLE IF NOT EXISTS session (
                id         TEXT PRIMARY KEY,
                file_path  TEXT NOT NULL,
                scanned_at TEXT NOT NULL,
                file_size  INTEGER NOT NULL DEFAULT 0,
                file_mtime TEXT NOT NULL DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS turn (
                id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id         TEXT NOT NULL REFERENCES session(id),
                timestamp          TEXT NOT NULL,
                attribution_type   TEXT NOT NULL,
                attribution_name   TEXT NOT NULL,
                input_tokens       INTEGER NOT NULL DEFAULT 0,
                output_tokens      INTEGER NOT NULL DEFAULT 0,
                cache_read_tokens  INTEGER NOT NULL DEFAULT 0,
                cache_write_tokens INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_turn_session ON turn(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_turn_ts ON turn(timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_turn_attr ON turn(attribution_type, attribution_name)")

        _add_column(conn, "turn", "model", "TEXT NOT NULL DEFAULT 'unknown'")
        _add_column(conn, "turn", "mcp_server", "TEXT")
        _add_column(conn, "turn", "parent_command", "TEXT")
        _add_column(conn, "session", "cost_usd", "REAL")
        _add_column(conn, "session", "parent_path", "TEXT")
        _add_column(conn, "session", "first_ts", "TEXT")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS typed_command (
                session_id TEXT NOT NULL,
                timestamp  TEXT NOT NULL,
                name       TEXT NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_cmd ON typed_command(session_id, timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_session_path ON session(file_path)")

        # The scanner's own function, so an old row and a re-scanned one get the same text.
        conn.create_function("canonical_ts", 1, canonical_ts)
        conn.execute("UPDATE turn SET timestamp = COALESCE(canonical_ts(timestamp), timestamp)")
        # An empty mtime makes the next scan read every file again.
        conn.execute("UPDATE session SET file_mtime = ''")
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def get_session_cache(file_path: str) -> Optional[dict]:
    with connect() as conn:
        row = conn.execute(
            "SELECT file_size, file_mtime FROM session WHERE file_path = ?", (file_path,)
        ).fetchone()
        return dict(row) if row else None


_TURN_KEY = ("timestamp", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")


def _resolve_session_id(conn: sqlite3.Connection, file_path: str, turns: list[dict]) -> Optional[str]:
    """
    Keep the id of a known path; else use the stem, or stem~hash when another session has it.

    A file with the same stem that shares a stored turn (same time and token counts) is a moved or
    copied transcript. It keeps the id, so its tokens are not counted twice. None means that the file
    has no turns yet and may still become such a copy: decide at a later scan.
    """
    row = conn.execute("SELECT id FROM session WHERE file_path = ?", (file_path,)).fetchone()
    if row:
        return row["id"]

    stem = Path(file_path).stem
    prefix = f"{stem}~"
    same_stem = [row["id"] for row in conn.execute(
        "SELECT id FROM session WHERE id = ? OR substr(id, 1, ?) = ? ORDER BY id", (stem, len(prefix), prefix)
    )]
    if not turns:
        return None
    if stem not in same_stem:
        return stem

    in_file = {tuple(t[key] for key in _TURN_KEY) for t in turns}
    for session_id in same_stem:
        stored = conn.execute(
            f"SELECT {', '.join(_TURN_KEY)} FROM turn WHERE session_id = ?", (session_id,)
        )
        if any(tuple(row) in in_file for row in stored):
            return session_id

    digest = hashlib.sha1(file_path.encode("utf-8", "surrogatepass")).hexdigest()[:8]
    return f"{prefix}{digest}"


def replace_session(
    file_path: str,
    scanned_at: str,
    file_size: int,
    file_mtime: str,
    turns: list[dict],
    commands: list[tuple[str, str]],
    cost_usd: Optional[float] = None,
    parent_path: Optional[str] = None,
    first_ts: Optional[str] = None,
) -> Optional[str]:
    """
    Write one scanned file in a single transaction. Returns its session id, or None if not stored yet.

    commands holds (timestamp, name) pairs. Stored turns that the file also
    has are replaced; the others stay, so a cut or emptied transcript never removes history.
    """
    with transaction() as conn:
        session_id = _resolve_session_id(conn, file_path, turns)
        if session_id is None:
            return None
        conn.execute(
            """
            INSERT INTO session
                (id, file_path, scanned_at, file_size, file_mtime, cost_usd, parent_path, first_ts)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                file_path   = excluded.file_path,
                scanned_at  = excluded.scanned_at,
                file_size   = excluded.file_size,
                file_mtime  = excluded.file_mtime,
                cost_usd    = MAX(COALESCE(excluded.cost_usd, session.cost_usd),
                                  COALESCE(session.cost_usd, excluded.cost_usd)),
                parent_path = COALESCE(excluded.parent_path, session.parent_path),
                first_ts    = MIN(COALESCE(excluded.first_ts, session.first_ts),
                                  COALESCE(session.first_ts, excluded.first_ts))
            """,
            (session_id, file_path, scanned_at, file_size, file_mtime, cost_usd, parent_path, first_ts),
        )
        if turns:
            in_file = {tuple(t[key] for key in _TURN_KEY) for t in turns}
            stored = conn.execute(
                f"SELECT id, {', '.join(_TURN_KEY)} FROM turn WHERE session_id = ?", (session_id,)
            ).fetchall()
            conn.executemany(
                "DELETE FROM turn WHERE id = ?",
                [(row["id"],) for row in stored if tuple(row)[1:] in in_file],
            )
            conn.executemany(
                """
                INSERT INTO turn
                    (session_id, timestamp, attribution_type, attribution_name,
                     input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
                     model, mcp_server)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        session_id, t["timestamp"], t["attribution_type"], t["attribution_name"],
                        t["input_tokens"], t["output_tokens"],
                        t["cache_read_tokens"], t["cache_write_tokens"],
                        t.get("model") or "unknown", t.get("mcp_server"),
                    )
                    for t in turns
                ],
            )
        if commands:
            conn.executemany(
                "DELETE FROM typed_command WHERE session_id = ? AND timestamp = ? AND name = ?",
                [(session_id, timestamp, name) for timestamp, name in commands],
            )
            conn.executemany(
                "INSERT INTO typed_command (session_id, timestamp, name) VALUES (?, ?, ?)",
                [(session_id, timestamp, name) for timestamp, name in commands],
            )
    return session_id


def resolve_parent_commands() -> None:
    """
    Give each agent turn the last command typed in its parent file before the agent began.

    Run after all files are scanned, so the scan order does not matter.
    """
    with transaction() as conn:
        conn.execute("""
            UPDATE turn SET parent_command = COALESCE((
                SELECT c.name
                FROM session a
                JOIN session p ON p.file_path = a.parent_path
                JOIN typed_command c ON c.session_id = p.id
                WHERE a.id = turn.session_id AND c.timestamp <= a.first_ts
                ORDER BY c.timestamp DESC, c.rowid DESC
                LIMIT 1
            ), parent_command)
            WHERE attribution_type = 'agent'
        """)


def _aggregate(
    category_sql: str,
    name_sql: str,
    conditions: list[str],
    params: list,
    start: Optional[str],
    end: Optional[str],
) -> list[dict]:
    """Token sums grouped by category and name. The SQL arguments are fixed text from this module."""
    conditions = list(conditions)
    params = list(params)
    if start:
        conditions.append("timestamp >= ?")
        params.append(start)
    if end:
        conditions.append("timestamp < ?")
        params.append(end)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    sql = f"""
        SELECT
            {category_sql}          AS category,
            {name_sql}              AS name,
            SUM(input_tokens)       AS input,
            SUM(output_tokens)      AS output,
            SUM(cache_read_tokens)  AS cache_read,
            SUM(cache_write_tokens) AS cache_write
        FROM turn
        {where}
        GROUP BY 1, 2
        ORDER BY (SUM(input_tokens) + SUM(output_tokens)) DESC, 2
    """
    with connect() as conn:
        return [dict(row) for row in conn.execute(sql, params)]


def query_summary(start: Optional[str], end: Optional[str]) -> list[dict]:
    return _aggregate("attribution_type", "attribution_name", [], [], start, end)


def query_by_category(category: str, start: Optional[str], end: Optional[str]) -> list[dict]:
    return _aggregate(
        "attribution_type", "attribution_name", ["attribution_type = ?"], [category], start, end
    )


def query_commands_with_agents(start: Optional[str], end: Optional[str]) -> list[dict]:
    """Command turns plus agent turns started under a command, grouped by command name."""
    return _aggregate(
        "'command'",
        "CASE WHEN attribution_type = 'command' THEN attribution_name ELSE parent_command END",
        ["(attribution_type = 'command' OR (attribution_type = 'agent' AND parent_command IS NOT NULL))"],
        [],
        start,
        end,
    )


def query_by_mcp(start: Optional[str], end: Optional[str]) -> list[dict]:
    return _aggregate("'mcp'", "mcp_server", ["mcp_server IS NOT NULL"], [], start, end)


def query_by_model(start: Optional[str], end: Optional[str]) -> list[dict]:
    return _aggregate("'model'", "model", [], [], start, end)


def query_cost(start: Optional[str], end: Optional[str]) -> Optional[float]:
    """Sum of session costs whose last own turn is in range; None when no session has one."""
    conditions = ["s.cost_usd IS NOT NULL"]
    params: list = []
    if start:
        conditions.append("l.last_ts >= ?")
        params.append(start)
    if end:
        conditions.append("l.last_ts < ?")
        params.append(end)
    sql = f"""
        SELECT SUM(s.cost_usd)
        FROM session s
        JOIN (SELECT session_id, MAX(timestamp) AS last_ts FROM turn GROUP BY session_id) l
          ON l.session_id = s.id
        WHERE {" AND ".join(conditions)}
    """
    with connect() as conn:
        return conn.execute(sql, params).fetchone()[0]
