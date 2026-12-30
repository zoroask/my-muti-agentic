"""Tests for scripts/webreview_evidence.py and the URL guard in scripts/webreview_scan.mjs."""

import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from agent_runtime import registry

ROOT = registry.project_root()


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ev = load("webreview_evidence")

SCAN = {
    "url": "https://example.org/",
    "evidence": [
        {"id": "E1", "kind": "page", "title": "หน้าแรก", "h1": []},
        {"id": "E2", "kind": "low_contrast", "viewport": "desktop", "ratio": 2.1, "need": 4.5},
        {"id": "E3", "kind": "small_target", "viewport": "mobile", "w": 18, "h": 18},
    ],
    "shots": [{"id": "S-desktop-1", "viewport": "desktop", "file": "shots/desktop-1.png", "y_from": 0, "y_to": 2000}],
}
PARAGRAPHS = [
    {"id": "P1", "text": "ยินดีต้อนรับสู่เว็บไซต์"},
    {"id": "P2", "text": "ขออนุญาติแจ้งเปลี่ยนเวลาทำการ"},
]


def finding(fid, reviewer, priority="P2", evidence=("E2",), **extra):
    return {"id": fid, "reviewer": reviewer, "priority": priority, "title": "t", "detail": "d",
            "evidence": list(evidence), "fix": "f", **extra}


def make_run():
    run = Path(tempfile.mkdtemp())
    (run / "scan.json").write_text(json.dumps(SCAN, ensure_ascii=False), encoding="utf-8")
    (run / "paragraphs.json").write_text(json.dumps(PARAGRAPHS, ensure_ascii=False), encoding="utf-8")
    return run


def run_cli(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = ev.main(argv)
    return code, out.getvalue()


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.run = make_run()
        self.ids, self.paragraphs = ev.known_ids(self.run)

    def reason(self, f):
        return ev.check_finding(f, self.ids, self.paragraphs)

    def test_valid_evidence_passes(self):
        self.assertEqual(self.reason(finding("U1", "U", evidence=("E2", "S-desktop-1"))), "")

    def test_unknown_evidence_dropped(self):
        self.assertIn("unknown evidence E9", self.reason(finding("U1", "U", evidence=("E9",))))

    def test_quote_rules(self):
        self.assertEqual(self.reason(finding("C1", "C", evidence=("P2",), quote="ขออนุญาติ")), "")
        self.assertEqual(self.reason(finding("C1", "C", evidence=("P2",))), "a P-id needs a quote")
        self.assertEqual(self.reason(finding("C1", "C", evidence=("P1",), quote="ขออนุญาติ")),
                         "quote not found in cited paragraph")

    def test_bad_fields(self):
        self.assertIn("priority", self.reason(finding("U1", "U", priority="High")))
        self.assertIn("unknown reviewer", self.reason(finding("X1", "X")))
        self.assertIn("reviewer letter", self.reason(finding("T1", "U")))
        f = finding("U1", "U")
        del f["fix"]
        self.assertIn("missing fix", self.reason(f))

    def test_missing_detail_dropped(self):
        # R1: finding without the detail key returns "missing detail"
        f_no_detail = finding("U1", "U")
        del f_no_detail["detail"]
        self.assertEqual(self.reason(f_no_detail), "missing detail")

        # R2: finding with detail="" also returns "missing detail"
        f_empty_detail = finding("U2", "U", detail="")
        self.assertEqual(self.reason(f_empty_detail), "missing detail")

        # R3: CLI drops it, prints DROPPED=<id>|<reviewer>|missing detail and EVIDENCE_OK=0
        f_cli = finding("U3", "U")
        del f_cli["detail"]
        (self.run / "f_missing_detail.json").write_text(
            json.dumps([f_cli]), encoding="utf-8"
        )
        code, out = run_cli(["check", str(self.run), str(self.run / "f_missing_detail.json")])
        self.assertEqual(code, 0)
        self.assertIn("DROPPED=U3|U|missing detail", out)
        self.assertIn("EVIDENCE_OK=0", out)

    def test_check_command(self):
        (self.run / "f.json").write_text(json.dumps([
            finding("U1", "U"), finding("U1", "U"), finding("T1", "T", evidence=("E99",)),
        ]), encoding="utf-8")
        code, out = run_cli(["check", str(self.run), str(self.run / "f.json")])
        self.assertEqual(code, 0)
        self.assertIn("DROPPED=U1|U|duplicate id", out)
        self.assertIn("DROPPED=T1|T|unknown evidence E99", out)
        self.assertIn("EVIDENCE_OK=1", out)
        checked = json.loads((self.run / "checked.json").read_text(encoding="utf-8"))
        self.assertEqual(checked[0]["lens"], "ux_accessibility")


class CrossCheckTests(unittest.TestCase):
    def test_checkers_rotate(self):
        self.assertEqual(ev.checkers_for("U"), ("C", "T"))
        self.assertEqual(ev.checkers_for("R"), ("U", "C"))

    def test_assign_verdict_score(self):
        run = make_run()
        checked = [finding("U1", "U", "P0"), finding("C1", "C", "P1"), finding("T1", "T", "P2"), finding("R1", "R", "P3")]
        for f in checked:
            f["lens"] = ev.LENSES[f["reviewer"]]
        (run / "checked.json").write_text(json.dumps(checked), encoding="utf-8")
        code, out = run_cli(["assign", str(run), str(run / "checked.json")])
        self.assertEqual(code, 0)
        assigned = json.loads((run / "xcheck-for-U.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(f["id"] for f in assigned), ["R1", "T1"])
        crosscheck = {
            "C": [{"id": "U1", "verdict": "agree"}, {"id": "R1", "verdict": "agree"}],
            "T": [{"id": "U1", "verdict": "agree"}, {"id": "C1", "verdict": "disagree"}],
            "R": [{"id": "C1", "verdict": "agree"}, {"id": "T1", "verdict": "disagree"}],
            "U": [{"id": "T1", "verdict": "disagree"}],
        }
        (run / "crosscheck.json").write_text(json.dumps(crosscheck), encoding="utf-8")
        code, out = run_cli(["verdict", str(run / "checked.json"), str(run / "crosscheck.json")])
        self.assertIn("CONFIRMED=1", out)  # U1
        self.assertIn("REJECTED=1", out)   # T1
        self.assertIn("LEAD_IDS=C1", out)
        self.assertIn("UNVERIFIED=1", out)  # R1: U gave no verdict
        (run / "decisions.json").write_text(json.dumps({"C1": "confirmed"}), encoding="utf-8")
        run_cli(["verdict", str(run / "checked.json"), str(run / "crosscheck.json"), "--decisions", str(run / "decisions.json")])
        code, out = run_cli(["score", str(run / "final.json")])
        self.assertIn("SCORE_ux_accessibility=75", out)
        self.assertIn("SCORE_content=90", out)
        self.assertIn("SCORE_technical_seo=100", out)
        self.assertIn("SCORE_trust_conversion=100", out)

    def test_bad_input_exit_2(self):
        run = make_run()
        (run / "bad.json").write_text("{not json", encoding="utf-8")
        code, out = run_cli(["check", str(run), str(run / "bad.json")])
        self.assertEqual(code, 2)
        self.assertIn("ERROR=", out)


class WidePage(BaseHTTPRequestHandler):
    """A 900 px box, with a viewport meta at /meta and without one elsewhere."""

    def do_GET(self):
        meta = '<meta name="viewport" content="width=device-width">' if self.path == "/meta" else ""
        body = f'<html><head>{meta}</head><body style="margin:0"><div style="width:900px">wide</div></body></html>'.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ScanWidthTests(unittest.TestCase):
    """A page wider than the phone is captured whole, and its overflow is reported."""

    def scan(self, page):
        server = HTTPServer(("127.0.0.1", 0), WidePage)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        out = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, out, True)
        result = subprocess.run(["node", str(ROOT / "scripts" / "webreview_scan.mjs"), f"http://127.0.0.1:{server.server_port}{page}",
                                 "--out", str(out), "--viewports", "mobile"], capture_output=True, text=True, timeout=90)
        if result.returncode == 6 or "Executable doesn't exist" in result.stdout + result.stderr:
            self.skipTest("Playwright or its browser is not installed")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        kinds = {e["kind"]: e for e in json.loads((out / "scan.json").read_text(encoding="utf-8"))["evidence"]}
        shot_width = int.from_bytes((out / "shots" / "mobile-1.png").read_bytes()[16:20], "big")
        return kinds, shot_width

    def test_overflow_on_a_phone_is_reported(self):
        kinds, shot_width = self.scan("/meta")
        self.assertEqual(kinds["horizontal_overflow"]["viewport_width"], 390)
        self.assertEqual(shot_width, 900)

    def test_page_without_a_viewport_meta_is_captured_whole(self):
        kinds, shot_width = self.scan("/")
        self.assertNotIn("horizontal_overflow", kinds)
        self.assertEqual(shot_width, 980)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ScanUrlTests(unittest.TestCase):
    def check(self, url):
        script = (
            "import(process.argv[1]).then(m => { try { const r = m.checkUrl(process.argv[2]);"
            " console.log('OK ' + r.local); } catch (e) { console.log('ERR ' + e.code); } })"
        )
        result = subprocess.run(["node", "-e", script, (ROOT / "scripts" / "webreview_scan.mjs").as_uri(), url],
                                capture_output=True, text=True, timeout=60)
        return result.stdout.strip()

    def test_url_guard(self):
        self.assertEqual(self.check("https://www.example.com/th/home.html"), "OK false")
        self.assertEqual(self.check("http://localhost:3000/"), "OK true")
        self.assertEqual(self.check("http://127.0.0.1:8000/"), "OK true")
        for url in ("file:///etc/passwd", "http://10.0.0.5/", "http://169.254.169.254/",
                    "http://[::]/", "http://[0:0:0:0:0:0:0:0]/", "http://[::ffff:10.0.0.1]/",
                    "https://intranet.internal/", "http://user:pw@example.org/", "not a url"):
            with self.subTest(url=url):
                self.assertEqual(self.check(url), "ERR 2")

    def test_a_name_that_starts_with_127_is_not_loopback(self):
        self.assertEqual(self.check("http://127.example.com/"), "OK false")
        self.assertEqual(self.check("http://127.1/"), "OK true")

    def test_a_public_page_may_not_lead_to_loopback(self):
        script = (
            "import(process.argv[1]).then(async m => { const out = []; const pub = async () => [{ address: '93.184.216.34' }];"
            " for (const [url, local] of [['http://localhost:3000/', false], ['http://127.0.0.1/', false], ['http://[::1]/', false],"
            "  ['http://10.0.0.5/', true], ['http://localhost:3000/', true], ['https://pub.example.org/', false]]) {"
            "  try { await m.checkTarget(url, local, pub); out.push('OK'); } catch (e) { out.push('ERR' + e.code); } }"
            " console.log(out.join(' ')); })"
        )
        result = subprocess.run(["node", "-e", script, (ROOT / "scripts" / "webreview_scan.mjs").as_uri()],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.stdout.strip(), "ERR2 ERR2 ERR2 ERR2 OK OK")

    def test_guard_proxy_connects_only_to_allowed_hosts(self):
        """Plain requests and tunnels (https, WebSocket) to an internal server, from a public and a local start."""
        script = (
            "import(process.argv[1]).then(async m => { const http = await import('node:http'); let hits = 0; const out = [];"
            " const inner = http.createServer((q, r) => { hits += 1; r.end('secret'); }); await new Promise(r => inner.listen(0, '127.0.0.1', r));"
            " const port = inner.address().port;"
            " const rebind = async h => [{ address: h === 'evil.example.org' ? '127.0.0.1' : '93.184.216.34', family: 4 }];"
            " for (const local of [false, true]) { const g = await m.startGuard(local, rebind); const p = new URL(g.server);"
            "  for (const host of ['127.0.0.1', 'localhost', 'evil.example.org', '10.0.0.5']) {"
            "   const plain = await new Promise(r => http.get({ host: p.hostname, port: p.port, path: `http://${host}:${port}/` }, a => { a.resume(); r(a.statusCode); }).on('error', () => r('ERR')));"
            "   const tunnel = await new Promise(r => http.request({ host: p.hostname, port: p.port, method: 'CONNECT', path: `${host}:${port}` })"
            "     .on('connect', (a, s) => { s.destroy(); r(a.statusCode); }).on('error', () => r('ERR')).end());"
            "   out.push(plain + '/' + tunnel); } out.push('refused=' + g.refused.size, 'hits=' + hits); g.close(); }"
            " inner.close(); console.log(out.join(' ')); process.exit(0); })"
        )
        result = subprocess.run(["node", "-e", script, (ROOT / "scripts" / "webreview_scan.mjs").as_uri()],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.stdout.strip(), "403/403 403/403 403/403 403/403 refused=4 hits=0 "
                         "200/200 200/200 403/403 403/403 refused=2 hits=2", result.stderr)

    def test_guard_survives_a_malformed_answer(self):
        script = (
            "import(process.argv[1]).then(async m => { const net = await import('node:net'); const http = await import('node:http');"
            " const bad = net.createServer(s => { s.on('error', () => {}); s.once('data', () => s.end('HTTP/1.1 099 X\\r\\nContent-Length: 0\\r\\n\\r\\n')); });"
            " await new Promise(r => bad.listen(0, '127.0.0.1', r)); const g = await m.startGuard(true); const p = new URL(g.server);"
            " const got = await new Promise(r => http.get({ host: p.hostname, port: p.port, path: `http://127.0.0.1:${bad.address().port}/` }, a => r(a.statusCode)).on('error', () => r('dropped')));"
            " console.log(got); process.exit(0); })"
        )
        result = subprocess.run(["node", "-e", script, (ROOT / "scripts" / "webreview_scan.mjs").as_uri()],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.stdout.strip(), "dropped", result.stderr)

    def test_guard_uses_the_environment_proxy(self):
        script = (
            "import(process.argv[1]).then(m => { const e = { HTTPS_PROXY: 'http://p:8080', NO_PROXY: 'localhost,.example.org' };"
            " console.log([m.upstreamProxy('a.test', true, e)?.host, m.upstreamProxy('a.test', false, e), m.upstreamProxy('b.example.org', true, e)].join(' ')); })"
        )
        result = subprocess.run(["node", "-e", script, (ROOT / "scripts" / "webreview_scan.mjs").as_uri()],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.stdout.strip(), "p:8080", result.stderr)

    def test_resolved_host_guard(self):
        script = (
            "import(process.argv[1]).then(async m => { const out = [];"
            " for (const ip of ['93.184.216.34', '10.1.2.3', '127.0.0.1', '::1', 'fd00::5']) {"
            "  try { await m.checkResolved(new URL('https://pub.example.org/'), async () => [{ address: ip }]);"
            "   out.push('OK'); } catch (e) { out.push('ERR' + e.code); } }"
            " try { await m.checkResolved(new URL('https://x.example.org/'), async () => { throw Object.assign(new Error('x'), { code: 'ENOTFOUND' }); }); }"
            " catch (e) { out.push('ERR' + e.code); }"
            " console.log(out.join(' ')); })"
        )
        result = subprocess.run(["node", "-e", script, (ROOT / "scripts" / "webreview_scan.mjs").as_uri()],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.stdout.strip(), "OK ERR2 ERR2 ERR2 ERR2 ERR5")


if __name__ == "__main__":
    unittest.main()
