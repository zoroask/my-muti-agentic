import threading

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import assistant, seed, turn
from main import app, mount_frontend
from routes import refresh

GETS = ["summary", "by-agent", "by-skill", "by-command", "by-mcp", "by-model"]


@pytest.fixture
def client():
    with TestClient(app, base_url="http://127.0.0.1:8000") as test_client:
        yield test_client


def total_input(client, **params):
    response = client.get("/api/summary", params=params)
    assert response.status_code == 200, response.text
    return response.json()["total"]["input"]


@pytest.mark.parametrize("start, end, expected", [
    ("2026-11-01T17:00:00.000Z", "2026-11-02T17:00:00.000Z", 10),
    ("2026-10-31T17:00:00.000Z", "2026-11-01T17:00:00.000Z", 0),
    ("2026-11-02T00:00:00+07:00", "2026-11-03T00:00:00+07:00", 10),
    ("2026-11-01T00:00:00+07:00", "2026-11-02T00:00:00+07:00", 0),
])
def test_bangkok_day_bounds(client, start, end, expected):
    seed([turn("2026-11-01T18:00:00.000Z")])

    assert total_input(client, start=start, end=end) == expected


@pytest.mark.parametrize("fraction", ["", ".000"])
def test_instant_start_is_inclusive_and_end_exclusive(client, fraction):
    seed([
        turn("2026-11-01T09:59:59.999Z", input=1),
        turn("2026-11-01T10:00:00.000Z", input=2),
        turn("2026-11-01T10:59:59.999Z", input=4),
        turn("2026-11-01T11:00:00.000Z", input=8),
    ])

    assert total_input(
        client, start=f"2026-11-01T10:00:00{fraction}Z", end=f"2026-11-01T11:00:00{fraction}Z"
    ) == 6


def test_plain_dates_are_inclusive(client):
    seed([
        turn("2026-10-31T23:59:59.999Z", input=1),
        turn("2026-11-01T00:00:00.000Z", input=2),
        turn("2026-11-01T23:59:59.999Z", input=4),
        turn("2026-11-02T00:00:00.000Z", input=8),
    ])

    assert total_input(client, start="2026-11-01", end="2026-11-01") == 6
    assert total_input(client, start="", end="") == 15
    assert total_input(client, end="9999-12-31") == 15
    assert total_input(client, start="9999-12-31") == 0


def test_date_range_echoes_what_was_received(client):
    body = client.get("/api/summary", params={"start": "2026-11-01", "end": ""}).json()

    assert body["date_range"] == {"start": "2026-11-01", "end": None}


@pytest.mark.parametrize("value", [
    "abc", "2026-13-01", "20261101", "2026-11-01T10:00:00", "2026-11-01T25:00:00Z",
    "9999-12-31T23:00:00-05:00",
])
@pytest.mark.parametrize("field", ["start", "end"])
def test_bad_bounds_are_422(client, value, field):
    for name in GETS:
        assert client.get(f"/api/{name}", params={field: value}).status_code == 422


def test_by_mcp_and_by_model(client):
    ts = "2026-11-01T10:00:00.000Z"
    seed([
        turn(ts, input=1, model="model-a", mcp_server="local-llm"),
        turn(ts, input=2, model="model-a"),
        turn(ts, input=4, mcp_server="local-llm", kind="agent", name="X"),
    ])

    mcp = client.get("/api/by-mcp").json()
    assert [(r["category"], r["name"], r["input"]) for r in mcp["rows"]] == [("mcp", "local-llm", 5)]
    models = client.get("/api/by-model").json()
    assert {r["name"]: r["input"] for r in models["rows"]} == {"model-a": 3, "unknown": 4}
    assert total_input(client) == 7
    assert client.get("/api/by-agent").json()["total"]["input"] == 4


def test_cost_only_on_summary(client):
    assert client.get("/api/summary").json()["cost_usd"] is None
    seed([turn("2026-11-01T10:00:00.000Z")], session="s1", cost=1.25)
    seed([turn("2026-11-01T10:00:00.000Z")], session="s2", cost=2.0)

    assert client.get("/api/summary").json()["cost_usd"] == pytest.approx(3.25)
    for name in GETS[1:]:
        assert client.get(f"/api/{name}").json()["cost_usd"] is None


def test_refresh_ok_and_partial(client, write, tmp_path, monkeypatch):
    write("s1.jsonl", [assistant("m1")])
    assert client.post("/api/refresh").json() == {"status": "ok", "sessions_scanned": 1, "errors": []}

    monkeypatch.setenv("CLAUDE_TRANSCRIPT_DIR", str(tmp_path / "nope"))
    body = client.post("/api/refresh").json()
    assert body["status"] == "partial" and len(body["errors"]) == 1


def test_concurrent_refresh_is_busy(client, monkeypatch):
    entered, release = threading.Event(), threading.Event()

    def slow_scan():
        entered.set()
        release.wait(10)
        return {"status": "ok", "sessions_scanned": 0, "errors": []}

    monkeypatch.setattr(refresh._scanner, "scan_all", slow_scan)
    results = []
    first = threading.Thread(target=lambda: results.append(client.post("/api/refresh").json()))
    first.start()
    try:
        assert entered.wait(10)
        second = client.post("/api/refresh")
        assert second.status_code == 200
        assert second.json()["status"] == "busy"
    finally:
        release.set()
        first.join(10)

    assert results[0]["status"] == "ok"
    assert client.post("/api/refresh").json()["status"] == "ok"


@pytest.mark.parametrize("host, status", [
    ("127.0.0.1:8000", 200), ("localhost:8000", 200), ("evil.example", 400), ("evil.example:8000", 400),
])
def test_only_local_host_names_are_served(client, host, status):
    assert client.get("/api/summary", headers={"Host": host}).status_code == status
    assert client.post("/api/refresh", headers={"Host": host}).status_code == status


def test_spa_fallback_does_not_answer_api_paths(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>spa</html>", encoding="utf-8")
    site = FastAPI()
    mount_frontend(site, dist)
    web = TestClient(site)

    assert web.get("/by-agent").text == "<html>spa</html>"
    assert web.get("/api/unknown").status_code == 404
    assert web.get("/api").status_code == 404
