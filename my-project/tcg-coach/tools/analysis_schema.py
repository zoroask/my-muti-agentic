"""Validate and store per-card analysis summaries (deterministic).

Usage:
  python tools/analysis_schema.py --add record.json      # validate, then append to card_analysis.jsonl
  python tools/analysis_schema.py --check                # validate every stored record
  python tools/analysis_schema.py --template GD06-002    # print a blank record with facts pre-filled
A record is the agent's OWN analysis (role, strengths, conditions...). It must not copy the card's
effect text: every text field is checked for effect markup and typical effect wording. The check is
a filter, not proof, so the writer still has to use their own words.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

REQUIRED = {
    "card_no": str, "role": str, "strengths": list, "conditions": list, "weaknesses": list,
    "synergy_tags": list, "fits": list, "copies": int, "rating": int, "sources": list,
    "text_hash": str, "analyzed_at": str, "status": str,
}
OPTIONAL = {"notes": str, "banlist_dated": str, "archetype_context": str}
STATUSES = {"fresh", "stale"}
MAX_ITEM_CHARS = 200
TEXT_FIELDS = ["role", "strengths", "conditions", "weaknesses", "synergy_tags", "fits", "notes", "archetype_context"]
MUST_HAVE = ["role", "strengths", "weaknesses"]  # an analysis with none of these says nothing
READ_DATE = "YYYY-MM-DD"  # placeholder in the template; the writer fills in the day of the live read
# Wording of printed effects, e.g. "choose 1 enemy ..." or "... during this turn".
EFFECT_WORDING = re.compile(
    r"\bchoose \d+ (to \d+ )?(enemy|friendly|of your|active|rested)\b"
    r"|\bdeals? \d+ damage to (it|all|that|an? enemy)\b|\bgets? [+-]\d+ ?(ap|hp) (during|until)\b"
    r"|\blook at the top \d+ cards?\b|\breturn (it|them) to (its|their) owner'?s hand\b", re.I)


def _items(value) -> list:
    return value if isinstance(value, list) else [value]


def validate(rec: dict, cards: dict | None = None) -> list[str]:
    """Problems found in a record. With `cards` (the catalog), also checks that the card exists."""
    errs = []
    for k, t in REQUIRED.items():
        if k not in rec:
            errs.append(f"missing field: {k}")
        elif not isinstance(rec[k], t) or (t is int and isinstance(rec[k], bool)):
            errs.append(f"{k} must be {t.__name__}")
        elif t is list and not all(isinstance(x, str) for x in rec[k]):
            errs.append(f"{k} must be a list of texts")
    for k, t in OPTIONAL.items():
        if k in rec and not isinstance(rec[k], t):
            errs.append(f"{k} must be {t.__name__}")
    for k in rec:
        if k not in REQUIRED and k not in OPTIONAL:
            errs.append(f"unknown field: {k}")
    if errs:
        return errs
    if rec["status"] not in STATUSES:
        errs.append(f"status must be one of {sorted(STATUSES)}")
    if not 1 <= rec["rating"] <= 5:
        errs.append("rating must be 1-5")
    if not 0 <= rec["copies"] <= 4:
        errs.append("copies must be 0-4")
    card = (cards or {}).get(rec["card_no"])
    if cards and not card:
        errs.append(f"card_no: {rec['card_no']} is not in cards.json")
    no_effect = bool(card) and not card.get("has_effect")
    if not re.fullmatch(r"[0-9a-f]{64}", rec["text_hash"]) and not (no_effect and rec["text_hash"] == ""):
        errs.append("text_hash must be the 64-char sha256 printed by fetch_card.py (empty only for a card with no effect)")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", rec["analyzed_at"]) or not common.parse_date(rec["analyzed_at"]):
        errs.append("analyzed_at must be a real date, YYYY-MM-DD")
    for k in MUST_HAVE:
        if not any(it.strip() for it in _items(rec[k])):
            errs.append(f"{k} is empty")
    for k in TEXT_FIELDS:
        for it in _items(rec.get(k, "")):
            own = re.sub(r" ?\[stale: .*\]$", "", it, flags=re.S)  # mark_stale.py appends its reason to the notes
            if len(own) > MAX_ITEM_CHARS:
                errs.append(f"{k}: keep each item under {MAX_ITEM_CHARS} chars (analysis, not a copy of the card text)")
            if "【" in it or EFFECT_WORDING.search(it):
                errs.append(f"{k}: looks like copied effect text - describe it in your own words")
    if not any(s.strip() for s in rec["sources"]):
        errs.append("sources: cite the official page (and FAQ numbers) with dates")
    if any(READ_DATE in s for s in rec["sources"]):
        errs.append(f"sources: replace {READ_DATE} with the day you read the live page")
    return errs


def template(no: str) -> dict:
    cards = common.load_cards()
    c = cards.get(no)
    if not c:
        raise SystemExit(f"{no} is not in cards.json (typo, or run refresh_cards.py after a new set)")
    fmt = common.load_format()
    return {"card_no": no, "role": "", "strengths": [], "conditions": [], "weaknesses": [],
            "synergy_tags": [f"trait:{t}" for t in c.get("traits", [])] + [f"link:{l}" for l in c.get("link", [])],
            "fits": [c.get("color") or ""], "copies": 0, "rating": 3,
            "sources": [f"{c.get('url', '')} (read {READ_DATE})"] + [f"FAQ {f['q']} ({f['date']})" for f in c.get("faq", [])],
            "text_hash": "", "analyzed_at": str(date.today()), "status": "fresh",
            "banlist_dated": fmt.get("banlist", {}).get("dated", "")}


def append(rec: dict) -> None:
    common.ANALYSIS_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with common.ANALYSIS_JSONL.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main() -> int:
    common.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--add", metavar="FILE")
    g.add_argument("--check", action="store_true")
    g.add_argument("--template", metavar="CARD_NO")
    args = ap.parse_args()
    if args.template:
        print(json.dumps(template(args.template.upper()), indent=2, ensure_ascii=False))
        return 0
    catalog = common.load_cards() if common.CARDS_JSON.exists() else None
    if args.check:
        bad = 0
        for no, rec in common.load_analysis().items():
            errs = validate(rec, catalog)
            if errs:
                bad += 1
                print(f"[x] {no}: " + "; ".join(errs))
        print(f"{bad} invalid record(s)")
        return 1 if bad else 0
    rec = json.loads(Path(args.add).read_text(encoding="utf-8"))
    errs = validate(rec, catalog)
    if errs:
        print("NOT SAVED:\n  - " + "\n  - ".join(errs))
        return 1
    append(rec)
    print(f"Saved analysis for {rec['card_no']} to {common.ANALYSIS_JSONL}. Run build_db.py to refresh search.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
