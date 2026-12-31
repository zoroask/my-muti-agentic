"""Practice-log statistics (deterministic, no LLM).

Usage:  python tools/log_stats.py [--log logs/match-log.csv] [--deck "My Deck"] [--since 2026-10-01] [--json]
CSV columns: date,event,my_deck,opp_deck,game,went_first,result,notes  (one row per game)
  result: W / L / D    went_first: Y / N    game: 1, 2 or 3
Outputs win rates per matchup, going first vs second, game 1 vs post-side (games 2-3),
and misplay categories from the notes (whole-word groups; a hint, not a verdict). Notes that
match no group are listed as "unclassified" for the coach to read.
Rows that cannot be counted are left out and reported on stderr. Exit code 2 = input error.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

MIN_GAMES = 10  # under this, a win rate is "too few to conclude" (tcg-prep-standards)

COLUMNS = ["date", "event", "my_deck", "opp_deck", "game", "went_first", "result", "notes"]
RESULTS = {"W": "W", "WIN": "W", "L": "L", "LOSS": "L", "LOSE": "L", "D": "D", "DRAW": "D"}

# Matched as whole words, so "aftermath" is not "math" and "sometimes" is not "time".
MISPLAY_GROUPS = {
    "mulligan": [r"mulligan(s|ed)?", r"redr[ae]w", r"(kept|keep|ship(ped)?) (a |an |the |my )?((bad|weak|slow|risky|opening) )*(hand|7|5)"],
    "sequencing": [r"sequenc(e|ed|ing)", r"(wrong|bad) order", r"should have played", r"too (early|late)"],
    "resource/curve": [r"resources?", r"curve", r"mana", r"(lv|level) too (high|low)", r"couldn'?t play", r"stuck"],
    "combat/blocking": [r"block(s|ed|er|ers|ing)?", r"combat", r"trad(e|es|ed|ing)", r"first strike", r"math"],
    "shields/burst": [r"bursts?", r"shields?"],
    "rules/misread": [r"misread", r"rules?", r"forgot", r"missed (a |the |my )?trigger", r"didn'?t know"],
    "clock/time": [r"(ran out of|out of|low on|no) time", r"clock", r"slow play", r"rushed"],
    "deck/draw": [r"flood(ed)?", r"brick(s|ed)?", r"no draws?", r"screw(ed)?", r"dead cards?"],
}
MISPLAY_RES = {g: re.compile(r"\b(?:" + "|".join(words) + r")\b", re.I) for g, words in MISPLAY_GROUPS.items()}


def load_rows(path: Path) -> tuple[list[dict], list[str]]:
    """Read the log. Returns (usable rows, one warning per row left out or incomplete)."""
    if not path.exists():
        raise SystemExit(f"No such file: {path}")
    try:  # utf-8-sig: Excel's "CSV UTF-8" starts with a BOM
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise SystemExit(f"{path} is not UTF-8. In Excel, save it as 'CSV UTF-8 (Comma delimited)'.") from None
    reader = csv.DictReader(io.StringIO(text, newline=""))  # a quoted note may span lines
    missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise SystemExit(f"{path}: missing column(s): {', '.join(missing)}. Expected: {','.join(COLUMNS)}")
    rows, warnings = [], []
    for raw in reader:
        if raw.get(None):  # commas in an unquoted note
            raw["notes"] = ",".join([raw.get("notes") or "", *raw[None]]).rstrip(", ")
        row = {c: re.sub(r"\s+", " ", raw.get(c) or "").strip() for c in COLUMNS}
        if not any(row.values()):
            continue
        where = f"line {reader.line_num}"
        when, result = common.parse_date(row["date"]), RESULTS.get(row["result"].upper())
        if not when:
            warnings.append(f"{where}: left out, date must be YYYY-MM-DD (got '{row['date']}')")
            continue
        if not result:
            warnings.append(f"{where}: left out, result must be W, L or D (got '{row['result']}')")
            continue
        first = {"YES": "Y", "NO": "N"}.get(row["went_first"].upper(), row["went_first"].upper())
        if first not in ("Y", "N"):
            warnings.append(f"{where}: not in first/second, went_first must be Y or N (got '{row['went_first']}')")
        if row["game"] not in ("1", "2", "3"):
            warnings.append(f"{where}: not in game 1/post-side, game must be 1, 2 or 3 (got '{row['game']}')")
        rows.append({**row, "date": when.isoformat(), "result": result, "went_first": first})
    return rows, warnings


def rate(w: int, n: int) -> str:
    if n == 0:
        return "-"
    pct = f"{100 * w / n:.0f}%"
    return f"{pct} ({w}/{n})" + ("" if n >= MIN_GAMES else " - too few to conclude")


def classify(note: str) -> list[str]:
    return [g for g, rx in MISPLAY_RES.items() if rx.search(note)]


def analyse(rows: list[dict]) -> dict:
    out = {"games": len(rows)}
    out["record"] = "-".join(str(sum(r["result"].upper() == x for r in rows)) for x in "WLD")
    agg, spelling = defaultdict(lambda: [0, 0]), {}
    def bump(key, row):
        agg[key][1] += 1
        agg[key][0] += 1 if row["result"].upper() == "W" else 0
    for r in rows:
        bump(("all",), r)
        name = r["opp_deck"].strip()
        bump(("opp", spelling.setdefault(name.casefold(), name)), r)
        bump(("first", r["went_first"].upper()), r)
        game = str(r["game"]).strip()
        if game in ("1", "2", "3"):
            bump(("game", "G1" if game == "1" else "G2-3"), r)
    out["overall"] = rate(*agg[("all",)])
    out["by_matchup"] = sorted(
        [{"opp_deck": k[1], "games": v[1], "win_rate": rate(*v)} for k, v in agg.items() if k[0] == "opp"],
        key=lambda x: -x["games"])
    out["going_first"] = rate(*agg[("first", "Y")])
    out["going_second"] = rate(*agg[("first", "N")])
    out["game1"] = rate(*agg[("game", "G1")])
    out["post_side"] = rate(*agg[("game", "G2-3")])
    cats, unclassified = defaultdict(int), []
    for r in rows:
        note = (r.get("notes") or "").strip()
        if not note:
            continue
        groups = classify(note)
        for g in groups:
            cats[g] += 1
        if not groups:
            unclassified.append(f"{r['date']} vs {r['opp_deck']}: {note}")
    out["misplay_groups"] = dict(sorted(cats.items(), key=lambda x: -x[1]))
    out["unclassified_notes"] = unclassified
    return out


def main() -> int:
    common.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", default=str(common.LOG_CSV))
    ap.add_argument("--deck", help="only rows where my_deck equals this (letter case ignored)")
    ap.add_argument("--since", help="YYYY-MM-DD")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    since = common.parse_date(args.since)
    if args.since and not since:
        ap.error("--since must be YYYY-MM-DD")
    try:
        rows, warnings = load_rows(Path(args.log))
    except SystemExit as err:
        print(err, file=sys.stderr)
        return 2
    for w in warnings:
        print(f"[!] {w}", file=sys.stderr)
    if args.deck:
        known = sorted({r["my_deck"] for r in rows})
        rows = [r for r in rows if r["my_deck"].casefold() == args.deck.strip().casefold()]
        if not rows:
            print(f"[!] No games for deck '{args.deck}'. Decks in the log: {', '.join(known) or '-'}", file=sys.stderr)
    if since:
        rows = [r for r in rows if r["date"] >= since.isoformat()]
    res = analyse(rows)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    print(f"Games: {res['games']} | overall {res['overall']} | W-L-D {res['record']} (a draw is not a win)")
    print(f"Going first {res['going_first']} | going second {res['going_second']}")
    print(f"Game 1 {res['game1']} | post-side (G2-3) {res['post_side']}")
    print("\nBy matchup:")
    print(common.table(res["by_matchup"], ["opp_deck", "games", "win_rate"]))
    if res["misplay_groups"]:
        print("\nMisplay groups (keyword hint; read the notes before quoting): " + ", ".join(f"{k} {v}" for k, v in res["misplay_groups"].items()))
    if res["unclassified_notes"]:
        print("\nUnclassified notes (for the coach to read):")
        for n in res["unclassified_notes"]:
            print("  - " + n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
