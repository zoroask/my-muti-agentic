"""Check Thai Doc Review claims against the extracted source. Stdlib only.

A claim is a JSON object: {"id", "reader", "type", "text", "para", "quote"}.
`para` is one paragraph id ("P12") or a list of them; `quote` must appear word
for word in one of those paragraphs. Comparison ignores only what does not
change meaning: Unicode form, whitespace, zero-width characters, quote-mark
style, and Thai versus ASCII digits.

Subcommands (RUN is the folder thaidoc_extract.py wrote):
  check RUN CLAIMS.json... [--out FILE]  mark each claim quote_ok true/false with a reason
  coverage RUN CHECKED.json...           paragraphs no passing claim cites (headings first)
  group CHECKED.json...                  passing claims grouped by first paragraph, with readers

`check` is also used for every answer in Q&A mode: no passing quote, no answer.

Usage: python scripts/thaidoc_quotes.py check runs/thaidoc/<doc> claims-A.json claims-B.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"))
QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})
MIN_COVER_CHARS = 20


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(ZERO_WIDTH).translate(QUOTES).translate(THAI_DIGITS)
    return " ".join(text.split())


def load_paragraphs(run: Path) -> dict[str, dict]:
    data = json.loads((run / "paragraphs.json").read_text(encoding="utf-8"))
    return {p["id"]: p for p in data}


def load_claims(paths: list[Path]) -> list[dict]:
    claims: list[dict] = []
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get("claims", []) if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValueError(f"{path}: expected a list of claims")
        claims.extend(items)
    return claims


def check_claim(claim: dict, paragraphs: dict[str, dict]) -> dict:
    result = dict(claim)
    paras = claim.get("para")
    paras = [paras] if isinstance(paras, str) else list(paras or [])
    quote = normalize(str(claim.get("quote") or ""))
    if not paras:
        reason = "no paragraph id"
    elif missing := [p for p in paras if p not in paragraphs]:
        reason = f"unknown paragraph {', '.join(missing)}"
    elif len(quote) < 2:
        reason = "no quote"
    elif any(quote in normalize(paragraphs[p]["text"]) for p in paras):
        reason = ""
    else:
        reason = "quote not found in cited paragraph"
    result["quote_ok"] = not reason
    if reason:
        result["reason"] = reason
    return result


def first_para(claim: dict) -> str:
    paras = claim.get("para")
    return paras if isinstance(paras, str) else (list(paras or ["?"])[0])


def para_number(pid: str) -> int:
    match = re.fullmatch(r"P(\d+)", pid)
    return int(match.group(1)) if match else 10**9


def cmd_check(args: argparse.Namespace) -> int:
    paragraphs = load_paragraphs(args.run)
    checked = [check_claim(claim, paragraphs) for claim in load_claims(args.claims)]
    passed = sum(1 for c in checked if c["quote_ok"])
    text = json.dumps(checked, ensure_ascii=False, indent=1) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    for claim in checked:
        if not claim["quote_ok"]:
            print(f"DROPPED={claim.get('id', '?')}|{claim.get('reader', '?')}|{claim['reason']}")
    print(f"CLAIMS={len(checked)}")
    print(f"QUOTE_OK={passed}")
    print(f"QUOTE_FAIL={len(checked) - passed}")
    return 0


def cmd_coverage(args: argparse.Namespace) -> int:
    paragraphs = load_paragraphs(args.run)
    cited: set[str] = set()
    for claim in load_claims(args.checked):
        if claim.get("quote_ok"):
            paras = claim.get("para")
            cited.update([paras] if isinstance(paras, str) else paras or [])
    gaps = [p for p in paragraphs.values()
            if p["id"] not in cited and (p["heading"] or len(p["text"]) >= MIN_COVER_CHARS)]
    gaps.sort(key=lambda p: (not p["heading"], para_number(p["id"])))
    for p in gaps:
        print(f"UNCITED={p['id']}|{'heading' if p['heading'] else 'text'}|{p['text'][:80]}")
    print(f"PARAGRAPHS={len(paragraphs)}")
    print(f"CITED={len(cited & paragraphs.keys())}")
    print(f"UNCITED_COUNT={len(gaps)}")
    return 0


def cmd_group(args: argparse.Namespace) -> int:
    groups: dict[str, list[dict]] = {}
    for claim in load_claims(args.checked):
        if claim.get("quote_ok"):
            groups.setdefault(first_para(claim), []).append(claim)
    ordered = [
        {"para": pid, "readers": sorted({c.get("reader", "?") for c in items}),
         "claims": [{"id": c.get("id"), "reader": c.get("reader"), "type": c.get("type"), "text": c.get("text")} for c in items]}
        for pid, items in sorted(groups.items(), key=lambda kv: para_number(kv[0]))
    ]
    print(json.dumps(ordered, ensure_ascii=False, indent=1))
    print(f"GROUPS={len(ordered)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    check.add_argument("run", type=Path)
    check.add_argument("claims", type=Path, nargs="+")
    check.add_argument("--out", type=Path)
    check.set_defaults(func=cmd_check)
    coverage = sub.add_parser("coverage")
    coverage.add_argument("run", type=Path)
    coverage.add_argument("checked", type=Path, nargs="+")
    coverage.set_defaults(func=cmd_coverage)
    group = sub.add_parser("group")
    group.add_argument("checked", type=Path, nargs="+")
    group.set_defaults(func=cmd_group)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError, KeyError) as error:
        print(f"ERROR={error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
