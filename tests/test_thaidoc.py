"""Tests for scripts/thaidoc_extract.py and scripts/thaidoc_quotes.py (Thai Doc Review cluster)."""

import importlib.util
import io
import json
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

from agent_runtime import registry

ROOT = registry.project_root()


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ext = load("thaidoc_extract")
quotes = load("thaidoc_quotes")

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S_NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def docx(path, paragraphs, table=None):
    body = ""
    for style, text in paragraphs:
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        body += f"<w:p>{ppr}<w:r><w:t>{text}</w:t></w:r></w:p>"
    if table:
        rows = "".join("<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in row) + "</w:tr>"
                       for row in table)
        body += f"<w:tbl>{rows}</w:tbl>"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", f"<w:document {W_NS}><w:body>{body}</w:body></w:document>")


def xlsx(path, rows):
    strings = sorted({cell for row in rows for cell in row})
    shared = "".join(f"<si><t>{s}</t></si>" for s in strings)
    sheet = "".join(
        f'<row r="{r}">' + "".join(f'<c t="s"><v>{strings.index(c)}</v></c>' for c in row) + "</row>"
        for r, row in enumerate(rows, 1))
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", f"<sst {S_NS}>{shared}</sst>")
        archive.writestr("xl/worksheets/sheet1.xml", f"<worksheet {S_NS}><sheetData>{sheet}</sheetData></worksheet>")


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def paragraphs(self):
        return json.loads((self.out / "paragraphs.json").read_text(encoding="utf-8"))

    def test_docx_paragraphs_headings_and_tables(self):
        path = self.dir / "memo.docx"
        docx(path, [("Heading1", "เรื่อง ขอความอนุเคราะห์ข้อมูล"), ("", "ขอให้ส่งข้อมูลภายในวันที่ ๑๕ มกราคม ๒๕๖๘")],
             table=[["รายการ", "จำนวน"], ["แบบฟอร์ม", "๓"]])
        summary = ext.extract(path, self.out)
        paras = self.paragraphs()
        self.assertEqual(summary["PARAGRAPHS"], 4)
        self.assertEqual([p["id"] for p in paras], ["P1", "P2", "P3", "P4"])
        self.assertTrue(paras[0]["heading"])
        self.assertEqual(paras[3]["text"], "แบบฟอร์ม | ๓")
        self.assertIn("[P2 · ~p.1] ขอให้ส่ง", (self.out / "source.md").read_text(encoding="utf-8"))

    def test_source_keeps_thai_digits_and_years(self):
        path = self.dir / "a.md"
        path.write_text("ประกาศ ณ วันที่ ๑ ตุลาคม ๒๕๖๗ จำนวน ๑,๒๕๐ บาท\n", encoding="utf-8")
        ext.extract(path, self.out)
        self.assertEqual(self.paragraphs()[0]["text"], "ประกาศ ณ วันที่ ๑ ตุลาคม ๒๕๖๗ จำนวน ๑,๒๕๐ บาท")

    def test_masks_id_phone_and_email_but_keeps_names(self):
        path = self.dir / "a.md"
        path.write_text("นายสมชาย ใจดี เลขบัตร ๑-๒๓๔๕-๖๗๘๙๐-๑๒-๓ โทร 081-234-5678 อีเมล a.b@example.go.th\n",
                        encoding="utf-8")
        summary = ext.extract(path, self.out)
        text = self.paragraphs()[0]["text"]
        self.assertEqual(summary["MASKED"], 3)
        self.assertIn("นายสมชาย ใจดี", text)
        for label in ("[เลขบัตร]", "[เบอร์โทร]", "[อีเมล]"):
            self.assertIn(label, text)
        self.assertNotIn("5678", text)

    def test_xlsx_rows(self):
        path = self.dir / "t.xlsx"
        xlsx(path, [["หน่วยงาน", "งบประมาณ"], ["ฝ่ายข้อมูล", "1,500,000"]])
        ext.extract(path, self.out)
        texts = [p["text"] for p in self.paragraphs()]
        self.assertEqual(texts, ["Sheet1", "R1: หน่วยงาน | งบประมาณ", "R2: ฝ่ายข้อมูล | 1,500,000"])

    def test_pdf_asks_for_text_first(self):
        path = self.dir / "scan.pdf"
        path.write_bytes(b"%PDF-1.4")
        with self.assertRaises(ext.ExtractError) as caught:
            ext.extract(path, self.out)
        self.assertEqual(caught.exception.code, 3)

    def test_garbled_thai_stops(self):
        path = self.dir / "bad.txt"
        path.write_text(" ".join(["ินท่ี"] * 50) + "\n", encoding="utf-8")
        with self.assertRaises(ext.ExtractError) as caught:
            ext.extract(path, self.out)
        self.assertEqual(caught.exception.code, 4)

    def test_pages_from_form_feeds_and_chunks_at_headings(self):
        pages = [f"ข้อ {n} หัวข้อที่ {n}\n\nเนื้อหาของหน้าที่ {n} ซึ่งยาวพอสมควร" for n in range(1, 8)]
        path = self.dir / "long.txt"
        path.write_text("\f".join(pages), encoding="utf-8")
        summary = ext.extract(path, self.out, chunk_pages=3)
        chunks = json.loads((self.out / "chunks.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["CHUNKS"], 3)
        self.assertEqual([c["pages"] for c in chunks], [[1, 3], [4, 6], [7, 7]])
        self.assertTrue(all(p["page_exact"] for p in self.paragraphs()))

    def test_facts_cover_the_whole_document_across_chunks(self):
        pages = ["ข้อ 1 งบประมาณรวม ๑,๕๐๐,๐๐๐ บาท", "ข้อ 2 รายละเอียด", "ข้อ 3 สรุปงบประมาณ 1,250,000 บาท ภายใน 31/12/2567"]
        path = self.dir / "f.txt"
        path.write_text("\f".join(pages), encoding="utf-8")
        ext.extract(path, self.out, chunk_pages=1)
        facts = json.loads((self.out / "facts.json").read_text(encoding="utf-8"))
        money = [f for f in facts if f["type"] == "number" and len(f["value"]) > 4]
        self.assertEqual({(f["value"], f["chunk"]) for f in money}, {("1500000", 1), ("1250000", 3)})
        self.assertEqual(money[0]["as_written"], "๑,๕๐๐,๐๐๐")
        date = next(f for f in facts if f["type"] == "date")
        self.assertEqual((date["value"], date["year_be"]), ("31/12/2567", 2567))

    def test_digits_inside_names_are_not_facts(self):
        path = self.dir / "n.md"
        path.write_text("ไฟล์ CSV เข้ารหัส UTF-8 ตามมาตรฐาน ISO-9001 ขนาด A4 จำนวน ๒ ชุด\n", encoding="utf-8")
        ext.extract(path, self.out)
        facts = json.loads((self.out / "facts.json").read_text(encoding="utf-8"))
        self.assertEqual([f["value"] for f in facts if f["type"] == "number"], ["2"])

    def test_cli_exit_codes(self):
        with redirect_stdout(io.StringIO()) as out:
            code = ext.main([str(self.dir / "missing.docx"), "--out", str(self.out)])
        self.assertEqual(code, 2)
        self.assertIn("ERROR=", out.getvalue())


class QuoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name) / "run"
        source = Path(self.tmp.name) / "doc.md"
        source.write_text(
            "# เรื่อง การส่งข้อมูล\n\n"
            "ให้หน่วยงานส่งข้อมูลภายในวันที่ ๑๕ มกราคม ๒๕๖๘\n\n"
            "ข้อมูลที่ส่งต้องผ่านการตรวจสอบความถูกต้องก่อนทุกครั้ง\n",
            encoding="utf-8")
        ext.extract(source, self.run)
        self.paragraphs = quotes.load_paragraphs(self.run)

    def tearDown(self):
        self.tmp.cleanup()

    def claim(self, quote, para="P2"):
        return quotes.check_claim({"id": "A1", "reader": "A", "para": para, "quote": quote}, self.paragraphs)

    def test_exact_quote_passes(self):
        self.assertTrue(self.claim("ส่งข้อมูลภายในวันที่ ๑๕ มกราคม ๒๕๖๘")["quote_ok"])

    def test_digits_and_spacing_are_normalized(self):
        self.assertTrue(self.claim("ส่งข้อมูลภายในวันที่  15 มกราคม 2568")["quote_ok"])

    def test_invented_quote_fails(self):
        result = self.claim("ส่งข้อมูลภายในวันที่ ๓๐ มกราคม ๒๕๖๘")
        self.assertFalse(result["quote_ok"])
        self.assertEqual(result["reason"], "quote not found in cited paragraph")

    def test_wrong_or_missing_paragraph_fails(self):
        self.assertEqual(self.claim("ส่งข้อมูล", para="P3")["reason"], "quote not found in cited paragraph")
        self.assertEqual(self.claim("ส่งข้อมูล", para="P99")["reason"], "unknown paragraph P99")
        self.assertEqual(self.claim("ส่งข้อมูล", para=None)["reason"], "no paragraph id")

    def test_list_of_paragraphs(self):
        self.assertTrue(self.claim("ผ่านการตรวจสอบความถูกต้อง", para=["P2", "P3"])["quote_ok"])

    def test_check_coverage_and_group_commands(self):
        claims = Path(self.tmp.name) / "claims.json"
        claims.write_text(json.dumps([
            {"id": "A1", "reader": "A", "para": "P2", "quote": "ภายในวันที่ ๑๕ มกราคม ๒๕๖๘"},
            {"id": "C1", "reader": "C", "para": "P2", "quote": "๑๕ มกราคม"},
            {"id": "B1", "reader": "B", "para": "P3", "quote": "คำที่ไม่มีอยู่จริง"},
        ], ensure_ascii=False), encoding="utf-8")
        checked = Path(self.tmp.name) / "checked.json"
        with redirect_stdout(io.StringIO()) as out:
            quotes.main(["check", str(self.run), str(claims), "--out", str(checked)])
        self.assertIn("QUOTE_OK=2", out.getvalue())
        self.assertIn("DROPPED=B1|B|quote not found", out.getvalue())

        with redirect_stdout(io.StringIO()) as out:
            quotes.main(["coverage", str(self.run), str(checked)])
        lines = out.getvalue().splitlines()
        self.assertTrue(lines[0].startswith("UNCITED=P1|heading|"))
        self.assertIn("UNCITED_COUNT=2", lines)

        with redirect_stdout(io.StringIO()) as out:
            quotes.main(["group", str(checked)])
        groups = json.loads(out.getvalue().rsplit("GROUPS=", 1)[0])
        self.assertEqual(groups[0]["para"], "P2")
        self.assertEqual(groups[0]["readers"], ["A", "C"])

    def test_bad_input_returns_error_code(self):
        with redirect_stdout(io.StringIO()) as out:
            code = quotes.main(["check", str(self.run), str(Path(self.tmp.name) / "none.json")])
        self.assertEqual(code, 2)
        self.assertIn("ERROR=", out.getvalue())


if __name__ == "__main__":
    unittest.main()


fetch = load("thaidoc_fetch")

PAGE = """<html><head><title>หน้าทดสอบ</title><style>.x{color:red}</style></head>
<body><nav><a>เมนูหลัก</a></nav><h1>ประกาศ</h1>
<p>ขอความร่วมมือส่งข้อมูล<b>ภายใน</b>วันที่ ๑๕ มกราคม ๒๕๖๘</p>
<script>var t = "ไม่ควรเห็น";</script>
<ul><li>ชุดข้อมูลทดสอบ</li><li>ชุดข้อมูลเงินฝาก</li></ul>
<footer>สงวนลิขสิทธิ์</footer></body></html>"""


class HtmlTests(unittest.TestCase):
    def run_extract(self, url=None):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "page.html").write_text(PAGE, encoding="utf-8")
        if url:
            (tmp / "source-url.txt").write_text(url + "\nfinal: x\n", encoding="utf-8")
        ext.extract(tmp / "page.html", tmp / "out")
        paragraphs = json.loads((tmp / "out" / "paragraphs.json").read_text(encoding="utf-8"))
        return paragraphs, (tmp / "out" / "source.md").read_text(encoding="utf-8")

    def test_blocks_headings_and_skipped_tags(self):
        paragraphs, _ = self.run_extract()
        texts = [p["text"] for p in paragraphs]
        self.assertIn("ขอความร่วมมือส่งข้อมูลภายในวันที่ ๑๕ มกราคม ๒๕๖๘", texts)
        self.assertIn("ชุดข้อมูลทดสอบ", texts)
        self.assertTrue(next(p for p in paragraphs if p["text"] == "ประกาศ")["heading"])
        joined = " ".join(texts)
        for hidden in ("เมนูหลัก", "ไม่ควรเห็น", "สงวนลิขสิทธิ์", "color"):
            self.assertNotIn(hidden, joined)

    def test_source_label_uses_url(self):
        _, source = self.run_extract("https://www.example.com/th/x.html")
        self.assertTrue(source.startswith("# Source: https://www.example.com/th/x.html"))
        _, source = self.run_extract()
        self.assertTrue(source.startswith("# Source: page.html"))


class FetchTests(unittest.TestCase):
    def test_refuses_unsafe_urls(self):
        for url in ("file:///etc/passwd", "ftp://x.org/a", "http://localhost/", "http://127.0.0.1/",
                    "http://10.0.0.5/", "http://169.254.169.254/", "https://intranet.internal/", "http:///x"):
            with self.subTest(url=url), self.assertRaises(fetch.FetchError) as caught:
                fetch.check_url(url)
            self.assertEqual(caught.exception.code, 2)

    def test_refuses_other_spellings_of_an_internal_address(self):
        for host in ("127.1", "2130706433", "0x7f000001", "0177.0.0.1", "[::1]", "[::ffff:10.0.0.1]", "224.0.0.1", "10.1"):
            with self.subTest(host), self.assertRaises(fetch.FetchError) as caught:
                fetch.check_url(f"http://{host}/")
            self.assertEqual(caught.exception.code, 2)

    def test_refuses_a_name_that_resolves_to_an_internal_address(self):
        parts = fetch.check_url("https://127.0.0.1.nip.io/")

        def answer(*ips):
            return lambda host, port: [(0, 0, 0, "", (ip, port)) for ip in ips]

        fetch.check_resolved(parts, answer("93.184.216.34"))
        for ips in (("127.0.0.1",), ("93.184.216.34", "10.0.0.5"), ("fe80::1%eth0",)):
            with self.subTest(ips), self.assertRaises(fetch.FetchError) as caught:
                fetch.check_resolved(parts, answer(*ips))
            self.assertEqual(caught.exception.code, 2)

        def fails(host, port):
            raise OSError("no such host")
        with self.assertRaises(fetch.FetchError) as caught:
            fetch.check_resolved(parts, fails)
        self.assertEqual(caught.exception.code, 5)

    def test_a_redirect_is_resolved_too(self):
        handler, original = fetch._NoCookies(), fetch.check_resolved
        seen = []
        fetch.check_resolved = lambda parts: seen.append(parts.hostname)
        try:
            handler.redirect_request(fetch.urllib.request.Request("https://a.example/"), None, 302, "", {}, "https://b.example/")
        finally:
            fetch.check_resolved = original
        self.assertEqual(seen, ["b.example"])

    def test_accepts_public_url(self):
        self.assertEqual(fetch.check_url("https://www.example.com/th/home.html").hostname, "www.example.com")

    def test_fetch_saves_page_and_url(self):
        tmp = Path(tempfile.mkdtemp())
        body = PAGE.encode("tis-620", errors="replace")
        original = fetch.download
        fetch.download = lambda url: (body, "text/html; charset=TIS-620", url)
        try:
            summary = fetch.fetch("https://www.example.com/a.html", tmp)
        finally:
            fetch.download = original
        self.assertIn("ประกาศ", (tmp / "page.html").read_text(encoding="utf-8"))
        self.assertTrue((tmp / "source-url.txt").read_text(encoding="utf-8").startswith("https://www.example.com/a.html\n"))
        self.assertIn("thaidoc_extract.py", summary["NEXT"])

    def test_non_html_and_network_errors(self):
        original = fetch.download
        try:
            fetch.download = lambda url: (b"%PDF", "application/pdf", url)
            with self.assertRaises(fetch.FetchError) as caught:
                fetch.fetch("https://www.example.com/a.pdf", Path(tempfile.mkdtemp()))
            self.assertEqual(caught.exception.code, 2)

            def blocked(url):
                raise fetch.FetchError(5, "cannot fetch")
            fetch.download = blocked
            out = io.StringIO()
            with redirect_stdout(out):
                code = fetch.main(["https://blocked.example.org/"])
            self.assertEqual(code, 5)
            self.assertIn("ERROR=", out.getvalue())
        finally:
            fetch.download = original
