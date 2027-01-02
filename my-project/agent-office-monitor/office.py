"""
Agent Office Monitor: a pixel-art office that shows this project's Claude Code sessions and agents.

    python my-project/agent-office-monitor/office.py             # build the site and serve it
    python my-project/agent-office-monitor/office.py --build     # only write site/office.html

Serves `site/` on http://127.0.0.1:8010 (this computer only). `/office.html` is the office,
`/` is the Multi-Agent Library Overview with the office as a tab. The page asks `/api/state`
every 2 seconds for the events that `.claude/hooks/office_event.py` wrote to `runs/office/live/`
and for the `/auto-process` runs. Stdlib only: no model, no outside network.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import office_roster  # noqa: E402

PAGE = HERE / "page.html"
SITE = ROOT / "site"
PORT = 8010
DAY_MS = 24 * 3600 * 1000
MAX_BODY = 64 * 1024

# cluster id -> (room style, floor). Floor 1 is the top; the page adds the Main room to it.
# At most 9 desks a floor, so that every name can be read.
ROOMS = {
    "audit": ("audit", 1), "rea": ("other", 1),
    "library": ("design", 2), "projects": ("content", 2), "dqa": ("data", 2),
    "webapp": ("web", 3), "presentation": ("review", 3),
    "automation": ("automation", 4),
    "game": ("game", 5),
    "reviewer": ("review", 6),
    "security": ("security", 7),
}
# A cluster with too many agents for one floor: agents whose name starts with the word move to a room of their own.
# cluster id -> (start of the agent name, room id, room name)
SECOND_ROOM = {"reviewer": ("Presentation", "presentation", "Presentation Review")}


def roster() -> dict:
    data = office_roster.roster()
    for cluster, (start, room, label) in SECOND_ROOM.items():
        moved = [a for a in data["agents"] if a["cluster"] == cluster and a["name"].startswith(start)]
        for agent in moved:
            agent["cluster"] = room
        if moved:
            data["clusters"].append({"id": room, "name": label})
    missing = [c["id"] for c in data["clusters"] if c["id"] not in ROOMS]
    if missing:
        raise SystemExit(f"no room for cluster {', '.join(missing)}: add it to ROOMS in {Path(__file__).name}")
    for cluster in data["clusters"]:
        cluster["kind"], cluster["floor"] = ROOMS[cluster["id"]]
    return data


def build_page() -> str:
    """The page with the current agents. '<' is escaped, so no agent text can end the script."""
    text = json.dumps(roster(), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return PAGE.read_text(encoding="utf-8").replace("__ROSTER__", text)


def write_page(site: Path = SITE) -> Path:
    site.mkdir(parents=True, exist_ok=True)
    out = site / "office.html"
    out.write_text(build_page(), encoding="utf-8", newline="\n")
    return out


def read_json(path: Path) -> dict | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):  # half-written or just removed: the next poll reads it
        return None


def state(root: Path = ROOT) -> dict:
    now = time.time() * 1000
    live, runs = {}, {}
    for path in sorted((root / "runs/office/live").glob("*.json")):
        doc = read_json(path)
        if doc and isinstance(doc.get("at"), (int, float)) and now - doc["at"] < DAY_MS:
            live[path.stem] = doc
    for path in sorted((root / "runs/auto-process").glob("*/status.json")):
        doc = read_json(path)
        if doc:
            runs[path.parent.name] = doc
    return {"live": live, "runs": runs, "hidden": (read_json(root / "runs/office/hidden.json") or {})}


def save_hidden(ids: object, root: Path = ROOT) -> bool:
    if not isinstance(ids, dict) or len(ids) > 500 or not all(
            isinstance(k, str) and len(k) <= 120 and isinstance(v, (int, float)) and not isinstance(v, bool)
            for k, v in ids.items()):
        return False
    path = root / "runs/office/hidden.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(ids), encoding="utf-8")
    temp.replace(path)
    return True


class Handler(BaseHTTPRequestHandler):
    root, site = ROOT, SITE
    server_version, sys_version = "AgentOffice", ""

    def answer(self, status: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self) -> bool:
        """Only this computer's own names: a web page that points its name at 127.0.0.1 is refused."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        origin = self.headers.get("Origin")
        return host in ("127.0.0.1", "localhost") and origin in (None, f"http://{self.headers.get('Host')}")

    def do_GET(self) -> None:
        if not self.allowed():
            return self.answer(403, b"forbidden")
        path = self.path.split("?", 1)[0]
        if path == "/api/state":
            body = json.dumps(state(self.root), ensure_ascii=False).encode("utf-8")
            return self.answer(200, body, "application/json; charset=utf-8")
        page = {"/": "index.html", "/index.html": "index.html", "/office.html": "office.html"}.get(path)
        try:
            return self.answer(200, (self.site / page).read_bytes(), "text/html; charset=utf-8") if page \
                else self.answer(404, b"not found")
        except OSError:
            return self.answer(404, b"not built: run office.py --build")

    def do_POST(self) -> None:
        kind = (self.headers.get("Content-Type") or "").split(";")[0].strip()
        length = self.headers.get("Content-Length") or ""
        if not self.allowed() or kind != "application/json":
            return self.answer(403, b"forbidden")
        if self.path != "/api/hidden":
            return self.answer(404, b"not found")
        if not length.isdigit() or int(length) > MAX_BODY:
            return self.answer(413, b"too large")
        try:
            data = json.loads(self.rfile.read(int(length)))
        except ValueError:
            return self.answer(400, b"not JSON")
        ok = isinstance(data, dict) and save_hidden(data.get("ids"), self.root)
        return self.answer(200 if ok else 400, b"ok" if ok else b"bad ids")

    def log_message(self, *args) -> None:
        """Quiet: the page polls every 2 seconds."""


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"  # on Windows this would let two servers share the port


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--build", action="store_true", help="only write site/office.html")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args(argv)
    if args.build:
        print(f"Wrote {write_page().relative_to(ROOT).as_posix()}")
        return 0
    sys.path.insert(0, str(ROOT / "tools"))
    import build_site

    build_site.main()
    try:
        server = Server(("127.0.0.1", args.port), Handler)
    except OSError as error:
        print(f"Port {args.port} is busy or cannot be used ({error}). The office may already be open.", file=sys.stderr)
        return 1
    print(f"Agent office: http://127.0.0.1:{args.port}/office.html   Overview: http://127.0.0.1:{args.port}/   (Ctrl+C stops it)",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
