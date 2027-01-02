"""Tests for scripts/presreview_extract.py and scripts/presreview_evidence.py."""

import importlib.util
import io
import json
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from agent_runtime import registry

ROOT = registry.project_root()


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ex = load("presreview_extract")
ev = load("presreview_evidence")

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"


def shape(lines, kind="", size="", fill="", color=""):
    ph = f'<p:ph type="{kind}"/>' if kind else ""
    attr = f' sz="{size}"' if size else ""
    rpr = f"<a:rPr{attr}>" + (
        f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>' if color else "") + "</a:rPr>"
    sppr = f'<p:spPr><a:solidFill><a:srgbClr val="{fill}"/></a:solidFill></p:spPr>' if fill else "<p:spPr/>"
    body = "".join(f"<a:p><a:r>{rpr}<a:t>{t}</a:t></a:r></a:p>" for t in lines)
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="1" name="x"/><p:cNvSpPr/><p:nvPr>{ph}</p:nvPr></p:nvSpPr>{sppr}'
            f"<p:txBody><a:bodyPr/>{body}</p:txBody></p:sp>")


def rels(items):
    rows = "".join(f'<Relationship Id="{i}" Type="{TYPE}{kind}" Target="{target}"/>' for i, kind, target in items)
    return f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rows}</Relationships>'


def make_pptx(folder, slides):
    """slides: [(shapes xml, notes lines, hidden)]; file numbers run against the show order on purpose."""
    path = Path(folder) / "deck.pptx"
    count = len(slides)
    with zipfile.ZipFile(path, "w") as z:
        ids = "".join(f'<p:sldId id="{256 + n}" r:id="rId{n}"/>' for n in range(1, count + 1))
        z.writestr("ppt/presentation.xml", f"<p:presentation {NS}><p:sldIdLst>{ids}</p:sldIdLst></p:presentation>")
        z.writestr("ppt/_rels/presentation.xml.rels",
                   rels([(f"rId{n}", "slide", f"slides/slide{count + 1 - n}.xml") for n in range(1, count + 1)]))
        for n, (shapes, notes, hidden) in enumerate(slides, 1):
            part = count + 1 - n
            show = ' show="0"' if hidden else ""
            z.writestr(f"ppt/slides/slide{part}.xml",
                       f"<p:sld {NS}{show}><p:cSld><p:spTree>{shapes}</p:spTree></p:cSld></p:sld>")
            if notes:
                z.writestr(f"ppt/slides/_rels/slide{part}.xml.rels", rels([("rId1", "notesSlide", f"../notesSlides/n{part}.xml")]))
                z.writestr(f"ppt/notesSlides/n{part}.xml", f"<p:notes {NS}><p:cSld><p:spTree>{shape(notes, 'body')}"
                                                           f"{shape(['9'], 'sldNum')}</p:spTree></p:cSld></p:notes>")
    return path


def run_cli(module, argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = module.main([str(a) for a in argv])
    return code, out.getvalue()


class ExtractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.deck = make_pptx(self.dir, [
            (shape(["เวลาลดเหลือ 3 นาที"], "title") + shape(["ติดต่อ a@example.com"], size="1200")
             + shape(["จาง"], fill="FFFFFF", color="CCCCCC"), ["ตอนนี้เหลือ 5 นาที"], False),
            (shape(["สำรอง"], "title"), [], True),
            (shape(["ไม่มีหัวข้อ"], size="2400"), [], False),
        ])

    def extract(self, *args, deck=True):
        out = self.dir / "run"
        code, text = run_cli(ex, ([self.deck] if deck else []) + ["--no-images", "--out", out, *args])
        if code:
            return code, text, None
        return code, json.loads((out / "deck.json").read_text("utf-8")), json.loads((out / "paragraphs.json").read_text("utf-8"))

    def kinds(self, deck):
        return {(e["kind"], e.get("slide")) for e in deck["evidence"]}

    def test_slides_follow_show_order_and_notes_pair(self):
        _, deck, paragraphs = self.extract()
        self.assertEqual([(p["slide"], p["part"], p["text"]) for p in paragraphs], [
            (1, "title", "เวลาลดเหลือ 3 นาที"), (1, "body", "ติดต่อ [อีเมล]"), (1, "body", "จาง"),
            (1, "script", "ตอนนี้เหลือ 5 นาที"), (2, "title", "สำรอง"), (3, "body", "ไม่มีหัวข้อ")])
        self.assertEqual(deck["reviewed"], {"slides": True, "script": True})

    def test_measured_items(self):
        _, deck, _ = self.extract()
        kinds = self.kinds(deck)
        for item in (("small_text", 1), ("low_contrast", 1), ("pii_masked", 1), ("no_title", 3)):
            self.assertIn(item, kinds)
        self.assertNotIn(("small_text", 3), kinds)
        by_kind = {e["kind"]: e for e in deck["evidence"]}
        self.assertEqual(by_kind["number_only_in_script"]["values"], ["5"])
        self.assertEqual(by_kind["no_script"]["slides"], [3])  # the hidden slide needs no script

    def test_no_raw_pii_in_any_output(self):
        self.extract()
        for path in (self.dir / "run").rglob("*.*"):
            self.assertNotIn("a@example.com", path.read_text("utf-8"), path.name)

    def test_script_file_replaces_notes_and_keeps_thai_digits(self):
        script = self.dir / "s.md"
        script.write_text("# สไลด์ที่ ๑: เปิดเรื่อง ๒๕๖๙\nสวัสดีครับ\n\nหน้า 3\nจบครับ\n", encoding="utf-8")
        _, deck, paragraphs = self.extract("--script", script)
        self.assertEqual([(p["slide"], p["text"]) for p in paragraphs if p["part"] == "script"],
                         [(1, "เปิดเรื่อง ๒๕๖๙"), (1, "สวัสดีครับ"), (3, "จบครับ")])
        self.assertIn(("notes_replaced", None), self.kinds(deck))

    def test_marker_needs_its_own_line(self):
        for line in ("หน้า 3 แสดงผลลัพธ์", "สไลด์นี้สำคัญ", "ผมอยู่หน้า 3"):
            self.assertIsNone(ex.MARKER.match(line), line)
        for line in ("หน้า 3", "[สไลด์ 3]", "**Slide 3**", "Slide 3 - Intro"):
            self.assertEqual(ex.MARKER.match(line).group(1), "3", line)

    def test_unpaired_script_stops(self):
        script = self.dir / "s.txt"
        for text in ("ไม่มีเลขหน้า", "สไลด์ 9\nเกินจำนวน", "เกริ่นก่อน\nสไลด์ 1\nครับ"):
            script.write_text(text, encoding="utf-8")
            self.assertEqual(self.extract("--script", script)[0], 5, text)

    def test_script_only(self):
        script = self.dir / "s.txt"
        script.write_text("สวัสดีครับ 5 คน", encoding="utf-8")
        _, deck, paragraphs = self.extract("--script", script, deck=False)
        self.assertEqual(deck["reviewed"], {"slides": False, "script": True})
        self.assertEqual(deck["evidence"], [])
        self.assertEqual(len(paragraphs), 1)

    def test_bad_input(self):
        bad = self.dir / "bad.pptx"
        bad.write_bytes(b"not a zip")
        self.assertEqual(run_cli(ex, [bad, "--out", self.dir / "x"])[0], 2)
        self.assertEqual(run_cli(ex, [self.dir / "none.pptx"])[0], 2)
        self.assertEqual(run_cli(ex, [])[0], 2)
        empty = make_pptx(self.dir, [("", [], False)])
        self.assertEqual(run_cli(ex, [empty, "--no-images", "--out", self.dir / "x"])[0], 4)

    def test_missing_renderer_is_a_limit_not_a_failure(self):
        with mock.patch.object(ex.shutil, "which", return_value=None):
            code, _ = run_cli(ex, [self.deck, "--out", self.dir / "run"])
        deck = json.loads((self.dir / "run" / "deck.json").read_text("utf-8"))
        self.assertEqual((code, deck["shots"]), (0, []))
        self.assertIn(("capture_limit", None), self.kinds(deck))

    def test_contrast(self):
        self.assertEqual(ex.contrast("000000", "FFFFFF"), 21.0)
        self.assertEqual(ex.contrast("777777", "777777"), 1.0)


DECK = {"reviewed": {"slides": True, "script": True},
        "evidence": [{"id": "E1", "kind": "small_text", "slide": 2}, {"id": "E2", "kind": "capture_limit"}],
        "shots": [{"id": "S-1", "slide": 1, "file": "shots/slide-1.png"}]}
PARAGRAPHS = [{"id": "P1", "slide": 1, "part": "title", "text": "ผลลัพธ์ปี ๒๕๖๙"},
              {"id": "P2", "slide": 2, "part": "script", "text": "สวัสดีครับ"}]


def finding(fid, rule="R1", slide=1, evidence=("S-1",), **extra):
    return {"id": fid, "reviewer": fid[0], "rule": rule, "priority": "P1", "slide": slide, "title": "t",
            "detail": "d", "evidence": list(evidence), "fix": "f", **extra}


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run_dir = Path(temp.name)
        self.write("deck.json", DECK)
        self.write("paragraphs.json", PARAGRAPHS)

    def write(self, name, data):
        path = self.run_dir / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def reason(self, item, reviewed=None):
        paragraphs = {p["id"]: p for p in PARAGRAPHS}
        return ev.check_finding(item, ev.evidence_slides(DECK, paragraphs), paragraphs, reviewed or DECK["reviewed"])

    def test_valid_findings_pass(self):
        self.assertEqual(self.reason(finding("L1")), "")
        self.assertEqual(self.reason(finding("L1", evidence=["P1"], quote="ปี 2569")), "")
        self.assertEqual(self.reason(finding("K1", "R8", 2, ["P2"], quote="สวัสดี")), "")
        self.assertEqual(self.reason(finding("L1", slide=2, evidence=["E2"])), "")  # about the whole deck

    def test_invalid_findings_dropped(self):
        cases = {
            "missing fix": finding("L1", fix=""),
            "does not belong": finding("L1", "R9"),
            "unknown evidence": finding("L1", evidence=["E99"]),
            "needs a quote": finding("L1", evidence=["P1"]),
            "quote not found": finding("L1", evidence=["P1"], quote="ไม่มีจริง"),
            "not about slide 1": finding("L1", evidence=["E1"]),
            "priority": finding("L1", priority="P9"),
        }
        for expected, item in cases.items():
            self.assertIn(expected, self.reason(item))
        self.assertIn("no input", self.reason(finding("K1", "R8"), {"slides": True, "script": False}))

    def test_full_flow(self):
        items = [finding("L1"), finding("L2"), finding("L2"), finding("K1", "R8"), finding("K2", "R9")]
        source = self.write("findings.json", items)
        code, text = run_cli(ev, ["check", self.run_dir, source])
        self.assertEqual(code, 0)
        self.assertIn("DROPPED=L2|L|duplicate id", text)
        checked = self.run_dir / "checked.json"
        _, text = run_cli(ev, ["assign", self.run_dir, checked])
        self.assertIn("ASSIGNED_L=2", text)
        given = json.loads((self.run_dir / "xcheck-for-K.json").read_text("utf-8"))
        self.assertEqual([f["id"] for f in given], ["L1", "L2"])
        self.assertNotIn("reviewer", given[0])

        votes = self.write("crosscheck.json", {"K": [{"id": "L1", "verdict": "agree"}, {"id": "L2", "verdict": "disagree"}],
                                               "L": [{"id": "K1", "verdict": "agree"}]})
        _, text = run_cli(ev, ["verdict", checked, votes])
        for line in ("CONFIRMED=2", "LEAD=1", "UNVERIFIED=1", "LEAD_IDS=L2"):
            self.assertIn(line, text)
        decisions = self.write("decisions.json", {"L2": "rejected", "K2": "confirmed"})
        _, text = run_cli(ev, ["verdict", checked, votes, "--decisions", decisions])
        self.assertIn("REJECTED=1", text)
        self.assertIn("UNVERIFIED=1", text)  # a decision never replaces a missing cross-check
        _, text = run_cli(ev, ["score", self.run_dir, self.run_dir / "final.json"])
        self.assertEqual(text, "SCORE_slides=90\nSCORE_script=90\n")

    def test_lens_without_input_has_no_score(self):
        self.assertEqual(ev.scores([], {"slides": True, "script": False}), {"slides": 100, "script": "not reviewed"})

    def test_bad_input_exit_2(self):
        bad = self.write("bad.json", {"X": []})
        self.assertEqual(run_cli(ev, ["verdict", self.write("c.json", []), bad])[0], 2)
        self.assertEqual(run_cli(ev, ["check", self.run_dir / "none", bad])[0], 2)


class RuleTableTests(unittest.TestCase):
    def test_reference_lists_every_rule_with_a_known_source(self):
        text = (ROOT / ".claude/skills/presentation-review/reference.md").read_text("utf-8")
        rows = [[c.strip() for c in line.strip("|").split("|")] for line in text.splitlines() if line.startswith("| R")]
        rules = {row[0]: row for row in rows if row[0][1:].isdigit()}
        self.assertEqual(set(rules), ev.RULES["L"] | ev.RULES["K"])
        for rule, row in rules.items():
            self.assertEqual(row[1], "Slides" if rule in ev.RULES["L"] else "Script")
            for source in row[3].split(", "):
                self.assertTrue(source == "none" or f"| {source} |" in text, f"{rule}: {source}")


if __name__ == "__main__":
    unittest.main()
