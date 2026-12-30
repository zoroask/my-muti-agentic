"""Extract a Thai document into numbered paragraphs for the Thai Doc Review cluster.

Stdlib only. Reads .docx, .xlsx, .md, .txt and .html/.htm (a web page saved by
thaidoc_fetch.py; a source-url.txt next to it names the URL). A PDF is not read here: extract
its text with the `pdf` skill first (OCR for a scanned PDF), save it as .txt
with one form feed (\\f) between pages, and run this script on that file.

The source text is kept exactly as written (Thai digits and Buddhist-era years
stay as they are). Only PII is masked: Thai ID numbers, phone numbers and email
addresses. Normalisation happens later, in thaidoc_quotes.py, when comparing.

Writes to the output folder (default runs/thaidoc/<file stem>/):
  source.md        one line per paragraph: [P12 · p.3] text
  paragraphs.json  [{id, page, heading, chunk, text}]
  chunks.json      [{chunk, first, last, pages}]  (chunks of about --chunk-pages pages)
  facts.json       numbers, dates and titled names across the whole document, with P-ids
  spell-hints.json only if PyThaiNLP is installed: words it does not know

Exit codes: 0 ok, 2 bad input, 3 PDF needs text first, 4 text looks unreadable.

Usage: python scripts/thaidoc_extract.py <file> [--out DIR] [--chunk-pages 30]
"""
from __future__ import annotations

import argparse
import html.parser
import json
import re
import sys
import unicodedata
import zipfile
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
PAGE_CHARS = 1800  # rough characters per page when the file has no page breaks
THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
# Thai marks that never start a word; many of them at a word start mean broken extraction.
COMBINING = re.compile(r"(?:^|\s)[ัิ-ฺ็-๎]")
GARBLED_RATE = 0.02

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

MASKS = (
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[อีเมล]"),
    (re.compile(r"(?<!\d)\d[- ]?\d{4}[- ]?\d{5}[- ]?\d{2}[- ]?\d(?!\d)"), "[เลขบัตร]"),
    (re.compile(r"(?<!\d)0\d{1,2}[- ]?\d{3}[- ]?\d{3,4}(?!\d)"), "[เบอร์โทร]"),
)
THAI_MONTHS = (
    "มกราคม|กุมภาพันธ์|มีนาคม|เมษายน|พฤษภาคม|มิถุนายน|กรกฎาคม|สิงหาคม|กันยายน|ตุลาคม|พฤศจิกายน|ธันวาคม"
    "|ม\\.ค\\.|ก\\.พ\\.|มี\\.ค\\.|เม\\.ย\\.|พ\\.ค\\.|มิ\\.ย\\.|ก\\.ค\\.|ส\\.ค\\.|ก\\.ย\\.|ต\\.ค\\.|พ\\.ย\\.|ธ\\.ค\\."
)
DATE_TH = re.compile(rf"(\d{{1,2}})\s*({THAI_MONTHS})\s*(?:พ\.ศ\.\s*)?(\d{{4}})")
DATE_NUM = re.compile(r"(?<!\d)(\d{1,2})/(\d{1,2})/(\d{4})(?!\d)")
# Digits glued to Latin letters or a hyphen (UTF-8, ISO-9001, A4) are names, not facts.
NUMBER = re.compile(
    r"(?<![\d.A-Za-z-])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d,A-Za-z])"
    r"|(?<![\d.,A-Za-z-])\d+(?:\.\d+)?(?![\d,A-Za-z])"
)
TITLED = re.compile(r"(?:นาย|นางสาว|นาง|ดร\.|ผศ\.|รศ\.|ศ\.)\s?[฀-๿]+(?:\s[฀-๿]+)?")
HEADING_LINE = re.compile(r"^(?:#{1,6}\s|ข้อ\s?\d+|หมวด\s?\d+|ส่วนที่\s?\d+|\d+(?:\.\d+)*\s)")


class ExtractError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def digits(text: str) -> str:
    """Thai digits to ASCII; one character for one, so positions line up."""
    return text.translate(THAI_DIGITS)


def mask(text: str) -> tuple[str, int]:
    """Mask PII; detection runs on ASCII digits, replacement on the original text."""
    count = 0
    for pattern, label in MASKS:
        probe = digits(text)
        spans = [m.span() for m in pattern.finditer(probe)]
        for start, end in reversed(spans):
            text = text[:start] + label + text[end:]
            count += 1
    return text, count


# --- readers: each returns [(page or None, heading, text)] ----------------


def read_docx(path: Path) -> list[tuple[int | None, bool, str]]:
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    body = root.find(f"{W}body")
    blocks: list[tuple[int | None, bool, str]] = []
    for element in list(body) if body is not None else []:
        if element.tag == f"{W}p":
            text = "".join(node.text or "" for node in element.iter(f"{W}t"))
            style = element.find(f"{W}pPr/{W}pStyle")
            name = style.get(f"{W}val", "") if style is not None else ""
            heading = name.lower().startswith(("heading", "title")) or "หัวเรื่อง" in name
            blocks.append((None, heading, text))
        elif element.tag == f"{W}tbl":
            for row in element.iter(f"{W}tr"):
                cells = ["".join(t.text or "" for t in cell.iter(f"{W}t")).strip() for cell in row.iter(f"{W}tc")]
                blocks.append((None, False, " | ".join(cells)))
    return blocks


def read_xlsx(path: Path) -> list[tuple[int | None, bool, str]]:
    with zipfile.ZipFile(path) as archive:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in item.iter(f"{S}t")) for item in strings.iter(f"{S}si")]
        sheets = sorted(n for n in archive.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
        blocks: list[tuple[int | None, bool, str]] = []
        for number, name in enumerate(sheets, 1):
            sheet = ElementTree.fromstring(archive.read(name))
            blocks.append((None, True, f"Sheet{number}"))
            for row in sheet.iter(f"{S}row"):
                values = []
                for cell in row.iter(f"{S}c"):
                    kind, value = cell.get("t"), cell.find(f"{S}v")
                    if kind == "s" and value is not None:
                        values.append(shared[int(value.text)])
                    elif kind == "inlineStr":
                        values.append("".join(t.text or "" for t in cell.iter(f"{S}t")))
                    elif value is not None:
                        values.append(value.text or "")
                blocks.append((None, False, f"R{row.get('r', '?')}: " + " | ".join(values)))
    return blocks


def read_text(path: Path) -> list[tuple[int | None, bool, str]]:
    raw = path.read_text(encoding="utf-8-sig")
    paged = "\f" in raw
    blocks: list[tuple[int | None, bool, str]] = []
    for page_number, page in enumerate(raw.split("\f"), 1):
        for block in re.split(r"\n\s*\n", page):
            for line in block.split("\n") if path.suffix == ".md" else [block]:
                text = " ".join(line.split())
                if text:
                    blocks.append((page_number if paged else None, bool(HEADING_LINE.match(text)), text))
    return blocks


class _HTMLBlocks(html.parser.HTMLParser):
    """Collect block text from HTML: headings, paragraphs, list items, table cells."""

    SKIP = {"script", "style", "noscript", "nav", "header", "footer", "template", "svg", "form"}
    HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
    BLOCKS = HEADINGS | {"p", "li", "td", "th", "div", "section", "article", "blockquote",
                         "pre", "dd", "dt", "caption", "figcaption", "tr", "br", "main", "body"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[int | None, bool, str]] = []
        self._skip = 0
        self._text: list[str] = []
        self._heading = False

    def _flush(self) -> None:
        text = " ".join("".join(self._text).split())
        if text:
            self.blocks.append((None, self._heading, text))
        self._text, self._heading = [], False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.SKIP:
            self._skip += 1
        elif not self._skip and tag in self.BLOCKS:
            self._flush()
            self._heading = tag in self.HEADINGS

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP:
            self._skip = max(0, self._skip - 1)
        elif not self._skip and tag in self.BLOCKS:
            self._flush()

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._text.append(data)


def read_html(path: Path) -> list[tuple[int | None, bool, str]]:
    parser = _HTMLBlocks()
    parser.feed(path.read_text(encoding="utf-8-sig"))
    parser.close()
    parser._flush()
    return parser.blocks


def source_label(path: Path) -> str:
    url_file = path.parent / "source-url.txt"
    if path.suffix.lower() in (".html", ".htm") and url_file.is_file():
        first = url_file.read_text(encoding="utf-8").splitlines()
        if first and first[0].strip():
            return first[0].strip()
    return path.name


READERS = {".docx": read_docx, ".xlsx": read_xlsx, ".md": read_text, ".txt": read_text,
           ".html": read_html, ".htm": read_html}


# --- build -----------------------------------------------------------------


def looks_garbled(texts: list[str]) -> bool:
    joined = " ".join(texts)
    words = len(joined.split()) or 1
    thai = sum(1 for ch in joined if "฀" <= ch <= "๿")
    if len(joined.strip()) < 20:
        return True
    return thai > 0 and len(COMBINING.findall(joined)) / words > GARBLED_RATE


def build(blocks: list[tuple[int | None, bool, str]], chunk_pages: int) -> tuple[list[dict], list[dict], int]:
    paragraphs: list[dict] = []
    masked_total = 0
    chars = 0
    for page, heading, text in blocks:
        text = unicodedata.normalize("NFC", " ".join(text.split()))
        if not text:
            continue
        text, masked = mask(text)
        masked_total += masked
        chars += len(text)
        estimated = page if page is not None else chars // PAGE_CHARS + 1
        paragraphs.append({
            "id": f"P{len(paragraphs) + 1}", "page": estimated, "page_exact": page is not None,
            "heading": heading, "chunk": 1, "text": text,
        })

    chunks: list[dict] = []
    start = 0
    for index, paragraph in enumerate(paragraphs):
        span = paragraph["page"] - paragraphs[start]["page"]
        over = span >= chunk_pages and (paragraph["heading"] or span >= chunk_pages * 1.5)
        if index > start and over:
            chunks.append(_chunk(paragraphs, start, index - 1, len(chunks) + 1))
            start = index
    if paragraphs:
        chunks.append(_chunk(paragraphs, start, len(paragraphs) - 1, len(chunks) + 1))
    for chunk in chunks:
        for paragraph in paragraphs[int(chunk["first"][1:]) - 1:int(chunk["last"][1:])]:
            paragraph["chunk"] = chunk["chunk"]
    return paragraphs, chunks, masked_total


def _chunk(paragraphs: list[dict], first: int, last: int, number: int) -> dict:
    return {
        "chunk": number, "first": paragraphs[first]["id"], "last": paragraphs[last]["id"],
        "pages": [paragraphs[first]["page"], paragraphs[last]["page"]],
    }


def facts(paragraphs: list[dict]) -> list[dict]:
    """Numbers, dates and titled names, with the value as written and a compare value."""
    found: list[dict] = []
    for paragraph in paragraphs:
        text, probe = paragraph["text"], digits(paragraph["text"])
        taken: list[tuple[int, int]] = []
        for match in DATE_TH.finditer(probe):
            year = int(match.group(3))
            found.append(_fact("date", paragraph, text, match.span(),
                               f"{int(match.group(1))} {match.group(2)} {year}", year))
            taken.append(match.span())
        for match in DATE_NUM.finditer(probe):
            year = int(match.group(3))
            found.append(_fact("date", paragraph, text, match.span(),
                               f"{int(match.group(1))}/{int(match.group(2))}/{year}", year))
            taken.append(match.span())
        for match in NUMBER.finditer(probe):
            if any(a <= match.start() < b for a, b in taken) or "[" in probe[max(0, match.start() - 1):match.start()]:
                continue
            found.append(_fact("number", paragraph, text, match.span(), match.group().replace(",", ""), None))
        for match in TITLED.finditer(text):
            found.append(_fact("name", paragraph, text, match.span(), match.group(), None))
    return found


def _fact(kind: str, paragraph: dict, text: str, span: tuple[int, int], value: str, year: int | None) -> dict:
    fact = {"type": kind, "para": paragraph["id"], "chunk": paragraph["chunk"],
            "as_written": text[span[0]:span[1]], "value": value}
    if year is not None:
        fact["year_be"] = year if year > 2400 else year + 543
    return fact


def spell_hints(paragraphs: list[dict]) -> list[dict] | None:
    """Words PyThaiNLP does not know. None when PyThaiNLP is not installed."""
    try:
        from pythainlp.corpus import thai_words
        from pythainlp.tokenize import word_tokenize
    except ImportError:
        return None
    known = set(thai_words())
    hints = []
    for paragraph in paragraphs:
        for word in word_tokenize(paragraph["text"], keep_whitespace=False):
            if re.fullmatch(r"[ก-๎]{2,}", word) and word not in known:
                hints.append({"para": paragraph["id"], "word": word})
    return hints


def extract(path: Path, out: Path, chunk_pages: int = 30) -> dict:
    suffix = path.suffix.lower()
    if not path.is_file():
        raise ExtractError(2, f"file not found: {path}")
    if suffix == ".pdf":
        raise ExtractError(3, f"PDF: extract text with the pdf skill to {path.with_suffix('.txt').name} "
                              "(one \\f between pages, OCR if scanned), then run this script on that file")
    reader = READERS.get(suffix)
    if reader is None:
        raise ExtractError(2, f"unsupported file type {suffix!r}; use .docx, .xlsx, .md, .txt, .html or .pdf")
    try:
        blocks = reader(path)
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, UnicodeDecodeError) as error:
        raise ExtractError(2, f"cannot read {path.name}: {error}") from error

    paragraphs, chunks, masked = build(blocks, chunk_pages)
    if looks_garbled([p["text"] for p in paragraphs]):
        raise ExtractError(4, "text looks empty or garbled (Thai marks out of order); "
                              "re-extract it (OCR for a scanned PDF; render a JS web page with Playwright) before review")

    out.mkdir(parents=True, exist_ok=True)
    lines = [f"# Source: {source_label(path)}", "", "Paragraph ids are stable; cite them as P<n>. Text is as written, PII masked.", ""]
    for p in paragraphs:
        page = f"p.{p['page']}" if p["page_exact"] else f"~p.{p['page']}"
        lines.append(f"[{p['id']} · {page}{' · H' if p['heading'] else ''}] {p['text']}")
    (out / "source.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    _dump(out / "paragraphs.json", paragraphs)
    _dump(out / "chunks.json", chunks)
    fact_list = facts(paragraphs)
    _dump(out / "facts.json", fact_list)
    hints = spell_hints(paragraphs)
    if hints is not None:
        _dump(out / "spell-hints.json", hints)
    return {"PARAGRAPHS": len(paragraphs), "CHUNKS": len(chunks), "FACTS": len(fact_list),
            "MASKED": masked, "SPELL_HINTS": "off" if hints is None else len(hints), "OUT": out}


def _dump(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--chunk-pages", type=int, default=30)
    args = parser.parse_args(argv)
    out = args.out or ROOT / "runs" / "thaidoc" / args.file.stem
    try:
        summary = extract(args.file, out, args.chunk_pages)
    except ExtractError as error:
        print(f"ERROR={error}")
        return error.code
    for key, value in summary.items():
        print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
