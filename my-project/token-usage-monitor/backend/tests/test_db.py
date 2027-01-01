import sqlite3

import pytest

import db
from conftest import make_old_db, seed, sql, turn

TOTALS = "SELECT COUNT(*), SUM(input_tokens), SUM(output_tokens) FROM turn"


def test_old_database_upgrades_in_place():
    make_old_db(
        [("s1", "/synthetic/s1.jsonl")],
        [
            ("s1", "2026-11-01T10:00:00Z", 10, 5),
            ("s1", "2026-11-01T11:00:00.123Z", 20, 6),
            ("s1", "2026-11-02T01:00:00+07:00", 30, 7),
        ],
    )
    before = sql(TOTALS)
    db.init_db()

    assert sql(TOTALS) == before == [(3, 60, 18)]
    assert sql("PRAGMA user_version") == [(1,)]
    assert [r[0] for r in sql("SELECT timestamp FROM turn ORDER BY id")] == [
        "2026-11-01T10:00:00.000Z",
        "2026-11-01T11:00:00.123Z",
        "2026-11-01T18:00:00.000Z",
    ]
    assert sql("SELECT DISTINCT model, mcp_server, parent_command FROM turn") == [("unknown", None, None)]
    assert sql("SELECT file_mtime, cost_usd FROM session") == [("", None)]


def test_second_init_changes_nothing():
    db.init_db()
    seed([turn("2026-11-01T10:00:00.000Z")])
    schema = sql("SELECT name, sql FROM sqlite_master ORDER BY name")
    db.init_db()

    assert sql("SELECT name, sql FROM sqlite_master ORDER BY name") == schema
    assert sql("SELECT file_mtime FROM session") == [("m",)]


def test_failed_insert_rolls_back():
    db.init_db()
    seed([turn("2026-11-01T10:00:00.000Z")], cost=1.0)
    broken = [turn("2026-11-02T10:00:00.000Z"), turn("2026-11-02T11:00:00.000Z", name=None)]

    with pytest.raises(sqlite3.IntegrityError):
        seed(broken, cost=9.0)

    assert sql("SELECT timestamp FROM turn") == [("2026-11-01T10:00:00.000Z",)]
    assert sql("SELECT cost_usd FROM session") == [(1.0,)]


def test_connection_is_closed():
    with db.connect() as conn:
        conn.execute("SELECT 1")

    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


@pytest.mark.parametrize("value, expected", [
    ("2026-11-01T10:00:00Z", "2026-11-01T10:00:00.000Z"),
    ("2026-11-01T10:00:00.123456+00:00", "2026-11-01T10:00:00.123Z"),
    ("2026-11-02T01:00:00+07:00", "2026-11-01T18:00:00.000Z"),
    ("not a time", None),
    (None, None),
])
def test_canonical_ts(value, expected):
    assert db.canonical_ts(value) == expected
