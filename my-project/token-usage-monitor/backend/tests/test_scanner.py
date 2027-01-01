import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import db
import scanner
from conftest import BACKEND, assistant, command, make_old_db, sql


@pytest.fixture(autouse=True)
def schema(isolated):
    """Most tests need the new schema. The upgrade test removes it first."""
    db.init_db()


def scan():
    return scanner.TranscriptScanner().scan_all()


def total_input():
    return sum(row["input"] for row in db.query_summary(None, None))


def test_rescan_fills_model_and_gone_file_stays_unknown(transcripts, write):
    db.DB_PATH.unlink()
    present = write("present.jsonl", [assistant("m1", model="model-a")])
    make_old_db(
        [("present", str(present)), ("gone", str(transcripts / "gone.jsonl"))],
        [("present", "2026-11-01T10:00:00Z", 10, 5), ("gone", "2026-11-01T10:00:00Z", 10, 5)],
    )
    db.init_db()

    assert scan()["status"] == "ok"
    models = {row["name"]: row["input"] for row in db.query_by_model(None, None)}
    assert models == {"model-a": 10, "unknown": 10}


def test_rows_remain_after_source_is_deleted(write):
    path = write("s1.jsonl", [assistant("m1")])
    scan()
    path.unlink()

    assert scan()["status"] == "ok"
    assert total_input() == 10


def test_rescan_with_no_turns_keeps_old_turns(write):
    write("s1.jsonl", [assistant("m1")])
    scan()
    write("s1.jsonl", [{"type": "user", "timestamp": "2026-11-01T10:00:00Z"}])
    scan()

    assert total_input() == 10


def test_same_stem_in_two_folders(write):
    write("a/s1.jsonl", [assistant("m1", input=1)])
    write("b/s1.jsonl", [assistant("m2", input=2)])

    assert scan()["sessions_scanned"] == 2
    ids = sorted(row[0] for row in sql("SELECT id FROM session"))
    assert ids[0] == "s1" and ids[1].startswith("s1~")
    assert total_input() == 3
    assert scan()["sessions_scanned"] == 0
    assert total_input() == 3


def test_moved_file_keeps_its_id(transcripts, write):
    old = write("a/s1.jsonl", [assistant("m1")])
    scan()
    new = transcripts / "b" / "s1.jsonl"
    new.parent.mkdir()
    shutil.move(str(old), str(new))
    scan()

    assert sql("SELECT id, file_path FROM session") == [("s1", str(new))]
    assert total_input() == 10


def test_new_session_does_not_replace_a_deleted_one(write):
    old =write("a/s1.jsonl", [assistant("m1")])
    scan()
    old.unlink()
    write("b/s1.jsonl", [assistant("m2", ts="2026-11-05T10:00:00Z")])
    scan()

    assert total_input() == 20
    assert len(sql("SELECT id FROM session")) == 2


def test_copied_folder_is_not_counted_twice(write):
    lines = [assistant("m1", input=1), assistant("m2", ts="2026-11-01T11:00:00Z", input=2)]
    write("old-name/s1.jsonl", lines)
    write("new-name/s1.jsonl", lines + [assistant("m3", ts="2026-11-01T12:00:00Z", input=4)])
    for _ in range(3):
        scan()

    assert total_input() == 7


def test_empty_copy_found_before_the_original(write):
    lines = [assistant("m1", input=10), assistant("m2", ts="2026-11-01T11:00:00Z", input=20)]
    write("a/s1.jsonl", [{"type": "summary"}])
    write("b/s1.jsonl", lines)
    assert scan()["sessions_scanned"] == 1
    write("a/s1.jsonl", lines)
    scan()

    assert total_input() == 30


def test_copy_that_is_empty_at_first_is_not_counted_twice(write):
    lines = [assistant("m1", input=10), assistant("m2", ts="2026-11-01T11:00:00Z", input=20)]
    write("old/s1.jsonl", lines)
    scan()
    write("new/s1.jsonl", [])
    assert scan() == {"status": "ok", "sessions_scanned": 0, "errors": []}
    for part in (lines[:1], lines):
        write("new/s1.jsonl", part)
        scan()
        assert total_input() == 30


def test_copy_of_the_second_file_with_a_stem(write):
    write("a/s1.jsonl", [assistant("m1", input=10)])
    second = [assistant("m2", ts="2026-11-02T10:00:00Z", input=20)]
    write("b/s1.jsonl", second)
    scan()
    write("c/s1.jsonl", second)
    scan()

    assert total_input() == 30


def test_copied_agent_file_keeps_its_parent(write):
    write("s1.jsonl", PARENT)
    write("s1/subagents/agent-a.jsonl", AGENT)
    scan()
    write("zcopy/agent-a.jsonl", AGENT)
    scan()

    assert {r["name"]: r["input"] for r in db.query_commands_with_agents(None, None)} == {"tcg": 110}


def test_scans_started_together_on_a_new_database(tmp_path, write, transcripts):
    app = tmp_path / "app" / "backend"
    app.mkdir(parents=True)
    for name in ("db.py", "scanner.py"):
        shutil.copy(BACKEND / name, app / name)
    write("s1.jsonl", [assistant("m1")])
    env = {**os.environ, "CLAUDE_TRANSCRIPT_DIR": str(transcripts)}
    runs = [subprocess.Popen([sys.executable, str(app / "scanner.py")], env=env, cwd=str(tmp_path),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(8)]
    results = [(p.communicate(timeout=60)[1], p.returncode) for p in runs]

    assert results == [("", 0)] * 8


DAYS = [assistant(f"m{d}", ts=f"2026-11-0{d}T10:00:00Z", input=d) for d in range(1, 6)]


@pytest.mark.parametrize("left", [DAYS[:2], DAYS[3:], DAYS[1:2]], ids=["end cut", "start cut", "middle left"])
def test_shortened_file_keeps_history_and_can_grow_again(write, left):
    write("s1.jsonl", [command("one", ts="2026-11-01T09:00:00Z"), *DAYS])
    scan()
    write("s1.jsonl", left)
    scan()
    assert total_input() == 15
    assert sql("SELECT name FROM typed_command") == [("one",)]

    write("s1.jsonl", [*left, assistant("m9", ts="2026-11-09T10:00:00Z", input=9)])
    scan()
    assert total_input() == 24


def test_attribution(write):
    write("s1.jsonl", [
        command("tcg"),
        assistant("a", input=1, agent="Design Lead"),
        assistant("s", input=2, skill="diagnose"),
        assistant("c", input=3, skill="tcg"),
        assistant("d", input=4),
        assistant("d", input=4, model="model-a", mcp="local-llm"),
        "{not json",
        "[1, 2]",
    ])

    assert scan()["status"] == "ok"
    rows = {(r["category"], r["name"]): r["input"] for r in db.query_summary(None, None)}
    assert rows == {
        ("agent", "Design Lead"): 1,
        ("skill", "diagnose"): 2,
        ("command", "tcg"): 3,
        ("main_session", "main_session"): 4,
    }
    assert sql("SELECT model, mcp_server FROM turn WHERE input_tokens = 4") == [("model-a", "local-llm")]


def test_repeated_id_counts_the_first_line_with_usage(write):
    write("s1.jsonl", [
        assistant("m1", input=0, output=0),
        {"type": "assistant", "timestamp": "2026-11-01T10:00:00Z", "message": {"id": "m1"}},
        assistant("m1", input=7, output=3),
        assistant("m1", input=7, output=3),
    ])
    scan()

    assert sql("SELECT input_tokens, output_tokens FROM turn") == [(7, 3)]


def test_no_prompt_text_is_stored(write):
    write("s1.jsonl", [
        {"type": "user", "timestamp": "2026-11-01T09:00:00Z",
         "message": {"content": "synthetic-secret-prompt <command-name>/tcg</command-name>"}},
        assistant("m1"),
    ])
    scan()

    stored = str(sql("SELECT * FROM session") + sql("SELECT * FROM turn") + sql("SELECT * FROM typed_command"))
    assert "tcg" in stored
    assert "synthetic-secret-prompt" not in stored


@pytest.mark.parametrize("wrap", [
    lambda v: {"totalCostUSD": v},
    lambda v: {"cost-state": {"totalCostUSD": v}},
    lambda v: {"message": {"totalCostUSD": v}},
], ids=["top", "cost-state", "message"])
def test_cost_last_valid_value_wins(write, wrap):
    bad = [None, True, -1, float("inf"), "9"]
    write("s1.jsonl", [assistant("m1"), wrap(1.5), wrap(2.5)] + [wrap(v) for v in bad])
    scan()

    assert db.query_cost(None, None) == pytest.approx(2.5)


def test_older_copy_does_not_lower_the_cost(write):
    write("a/s1.jsonl", [assistant("m1"), {"totalCostUSD": 5}])
    write("z-backup/s1.jsonl", [assistant("m1"), {"totalCostUSD": 2}])
    scan()

    assert db.query_cost(None, None) == 5


def test_cost_zero_stays_zero_and_none_is_none(write):
    write("s1.jsonl", [assistant("m1")])
    scan()
    assert db.query_cost(None, None) is None

    write("s2.jsonl", [assistant("m2"), {"totalCostUSD": 0}])
    scan()
    assert db.query_cost(None, None) == 0


def test_cost_counts_on_the_last_turn_and_ignores_subagents(write):
    write("s1.jsonl", [
        assistant("m1", ts="2026-11-01T10:00:00Z"),
        assistant("m2", ts="2026-11-03T10:00:00Z"),
        {"totalCostUSD": 4},
    ])
    write("s1/subagents/agent-a.jsonl", [
        assistant("m3", ts="2026-11-01T11:00:00Z", agent="X"), {"totalCostUSD": 100},
    ])
    scan()

    def day(d):
        return f"2026-11-0{d}T00:00:00.000Z", f"2026-11-0{d + 1}T00:00:00.000Z"

    assert db.query_cost(*day(1)) is None
    assert db.query_cost(*day(3)) == 4
    assert db.query_cost(None, None) == 4


PARENT = [command("earlier", ts="2026-11-01T09:00:00Z"),
          command("tcg", ts="2026-11-01T10:00:00Z"),
          assistant("p1", ts="2026-11-01T10:01:00Z", skill="tcg"),
          command("later", ts="2026-11-01T10:05:00Z")]
AGENT = [assistant("a1", ts="2026-11-01T10:02:00Z", input=100, agent="X")]


@pytest.mark.parametrize("parent_first", [True, False])
def test_include_agents_in_both_scan_orders(write, parent_first):
    files = [("s1.jsonl", PARENT), ("s1/subagents/agent-a.jsonl", AGENT)]
    for name, lines in files if parent_first else reversed(files):
        write(name, lines)
        assert scan()["sessions_scanned"] == 1

    on = {r["name"]: r["input"] for r in db.query_commands_with_agents(None, None)}
    off = {r["name"]: r["input"] for r in db.query_by_category("command", None, None)}
    agents = {r["name"]: r["input"] for r in db.query_by_category("agent", None, None)}
    assert on == {"tcg": 110}
    assert off == {"tcg": 10}
    assert agents == {"X": 100}


def test_env_override(tmp_path, monkeypatch):
    other = tmp_path / "other"
    other.mkdir()
    (other / "s9.jsonl").write_text(json.dumps(assistant("m1")) + "\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_TRANSCRIPT_DIR", str(other))

    assert scanner.transcript_dir() == other
    assert scan()["sessions_scanned"] == 1

    monkeypatch.delenv("CLAUDE_TRANSCRIPT_DIR")
    assert scanner.transcript_dir() == scanner.DEFAULT_TRANSCRIPT_DIR


def test_missing_folder_is_partial(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_TRANSCRIPT_DIR", str(tmp_path / "nope"))
    result = scan()

    assert result["status"] == "partial"
    assert len(result["errors"]) == 1


def test_unreadable_file_is_an_error(write, monkeypatch):
    write("good.jsonl", [assistant("m1")])
    write("bad.jsonl", [assistant("m2")])
    real_open = Path.open

    def fake_open(self, *args, **kwargs):
        if self.name == "bad.jsonl":
            raise PermissionError("denied")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fake_open)
    result = scan()

    assert result["status"] == "partial"
    assert result["sessions_scanned"] == 1
    assert [Path(e["file"]).name for e in result["errors"]] == ["bad.jsonl"]
    assert scanner.main() == 1


def test_cli_exit_codes(tmp_path, write, transcripts):
    """Runs a copy of the scripts, so the database lands in the temporary folder."""
    app = tmp_path / "app" / "backend"
    app.mkdir(parents=True)
    for name in ("db.py", "scanner.py"):
        shutil.copy(BACKEND / name, app / name)
    write("s1.jsonl", [assistant("m1")])

    def run(folder):
        env = {**os.environ, "CLAUDE_TRANSCRIPT_DIR": str(folder)}
        return subprocess.run(
            [sys.executable, str(app / "scanner.py")],
            env=env, cwd=str(tmp_path), capture_output=True, text=True, timeout=60,
        )

    ok = run(transcripts)
    assert ok.returncode == 0
    assert ok.stdout.strip() == "sessions_scanned=1 errors=0"
    assert (tmp_path / "app" / "data" / "tokens.db").exists()

    failed = run(tmp_path / "nope")
    assert failed.returncode == 1
    assert failed.stdout.strip() == "sessions_scanned=0 errors=1"
