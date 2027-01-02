"""Check, cross-assign, decide and score Presentation Review findings (Reviewer-anything cluster).

Stdlib only. Works on a run folder made by scripts/presreview_extract.py
(deck.json, paragraphs.json).

A finding is a JSON object:
  {"id": "L2", "reviewer": "L", "rule": "R1", "priority": "P2", "slide": 3, "title": "...",
   "detail": "...", "evidence": ["P7", "E4", "S-3"], "quote": "<words in P7>", "fix": "...",
   "example": "<optional rewrite>"}
Reviewers: L = Slides (rules R1-R7), K = Script (rules R8-R14).

Subcommands:
  check   RUN FINDINGS... [--out FILE]   drop findings whose evidence, quote or rule is not valid
  assign  RUN CHECKED [--out-dir DIR]    write xcheck-for-<L|K>.json: each finding goes to the
                                          other reviewer
  verdict CHECKED CROSSCHECK [--decisions FILE] [--out FILE]
                                          CROSSCHECK is {"L": [{id, verdict, reason}], "K": [...]};
                                          agree = confirmed, disagree = lead (or the Lead's
                                          decision), no verdict = unverified
  score   RUN FINAL                      score per lens from confirmed findings:
                                          100 - 25*P0 - 10*P1 - 4*P2 - 1*P3, floor 0;
                                          "not reviewed" for a lens without input

Exit codes: 0 ok, 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thaidoc_quotes import normalize  # noqa: E402
from webreview_evidence import PRIORITIES, InputError, _list, _load  # noqa: E402

LENSES = {"L": "slides", "K": "script"}
RULES = {"L": {f"R{n}" for n in range(1, 8)}, "K": {f"R{n}" for n in range(8, 15)}}
REQUIRED = ("id", "reviewer", "rule", "priority", "slide", "title", "detail", "evidence", "fix")
DECISIONS = ("confirmed", "rejected")


def other(reviewer: str) -> str:
    return "K" if reviewer == "L" else "L"


def _dump(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def load_deck(run: Path) -> dict:
    deck = _load(run / "deck.json")
    if not isinstance(deck, dict):
        raise InputError("deck.json must be an object")
    return deck


def evidence_slides(deck: dict, paragraphs: dict[str, dict]) -> dict[str, set[int]]:
    """{evidence id: slides it is about}; an empty set means the whole deck."""
    known = {item["id"]: set(item.get("slides") or ([item["slide"]] if "slide" in item else []))
             for item in deck.get("evidence", []) + deck.get("shots", [])}
    return known | {pid: {p["slide"]} for pid, p in paragraphs.items()}


def check_finding(finding: dict, known: dict[str, set[int]], paragraphs: dict[str, dict], reviewed: dict) -> str:
    """Return the reason a finding is dropped, or "" when it passes."""
    missing = [key for key in REQUIRED if not finding.get(key)]
    if missing:
        return f"missing {', '.join(missing)}"
    reviewer = finding["reviewer"]
    if reviewer not in LENSES:
        return f"unknown reviewer {reviewer!r}"
    if not reviewed.get(LENSES[reviewer]):
        return f"the {LENSES[reviewer]} lens has no input in this run"
    if not str(finding["id"]).startswith(reviewer):
        return "id does not start with the reviewer letter"
    if finding["rule"] not in RULES[reviewer]:
        return f"rule {finding['rule']!r} does not belong to this reviewer"
    if finding["priority"] not in PRIORITIES:
        return f"priority must be one of {', '.join(PRIORITIES)}"
    evidence = finding["evidence"]
    evidence = [evidence] if isinstance(evidence, str) else evidence
    if not isinstance(evidence, list):
        return "evidence must be a list of ids"
    unknown = [e for e in evidence if not isinstance(e, str) or e not in known]
    if unknown:
        return f"unknown evidence {', '.join(map(str, unknown))}"
    slides = [known[e] for e in evidence]
    if all(slides) and finding["slide"] not in set().union(*slides):
        return f"evidence is not about slide {finding['slide']}"
    cited = [e for e in evidence if e in paragraphs]
    if cited:
        quote = normalize(str(finding.get("quote") or ""))
        if len(quote) < 2:
            return "a P-id needs a quote"
        if not any(quote in normalize(paragraphs[p]["text"]) for p in cited):
            return "quote not found in cited paragraph"
    return ""


def cmd_check(args) -> int:
    run = Path(args.run)
    deck = load_deck(run)
    paragraphs = {p["id"]: p for p in _list(run / "paragraphs.json")}
    known = evidence_slides(deck, paragraphs)
    checked, seen, total = [], set(), 0
    for path in args.findings:
        for finding in _list(Path(path)):
            total += 1
            reason = check_finding(finding, known, paragraphs, deck.get("reviewed", {}))
            if not reason and finding["id"] in seen:
                reason = "duplicate id"
            if reason:
                print(f"DROPPED={finding.get('id', '?')}|{finding.get('reviewer', '?')}|{reason}")
                continue
            seen.add(finding["id"])
            checked.append({**finding, "lens": LENSES[finding["reviewer"]]})
    out = Path(args.out) if args.out else run / "checked.json"
    _dump(out, checked)
    print(f"FINDINGS={total}\nEVIDENCE_OK={len(checked)}\nEVIDENCE_FAIL={total - len(checked)}\nOUT={out}")
    return 0


def cmd_assign(args) -> int:
    findings = _list(Path(args.checked))
    out_dir = Path(args.out_dir or args.run)
    out_dir.mkdir(parents=True, exist_ok=True)
    for reviewer in LENSES:
        # The reviewer letter and lens stay out, so the checker judges the evidence only.
        mine = [{k: v for k, v in f.items() if k not in ("reviewer", "lens")}
                for f in findings if other(f["reviewer"]) == reviewer]
        _dump(out_dir / f"xcheck-for-{reviewer}.json", mine)
        print(f"ASSIGNED_{reviewer}={len(mine)}")
    return 0


def cmd_verdict(args) -> int:
    raw = _load(Path(args.crosscheck))
    if not isinstance(raw, dict) or not all(k in LENSES and isinstance(v, list) for k, v in raw.items()):
        raise InputError("crosscheck file must be an object of lists keyed L and K")
    votes = {k: {str(v.get("id")): str(v.get("verdict", "")).lower() for v in items if isinstance(v, dict)}
             for k, items in raw.items()}
    decisions = _load(Path(args.decisions)) if args.decisions else {}
    if not isinstance(decisions, dict):
        raise InputError("decisions file must be an object {id: confirmed|rejected}")
    final, counts = [], {"confirmed": 0, "rejected": 0, "lead": 0, "unverified": 0}
    for finding in _list(Path(args.checked)):
        vote = votes.get(other(finding["reviewer"]), {}).get(finding["id"], "")
        if vote == "agree":
            status = "confirmed"
        elif vote == "disagree":
            decision = decisions.get(finding["id"])
            status = decision if decision in DECISIONS else "lead"
        else:
            status = "unverified"
        counts[status] += 1
        final.append({**finding, "status": status, "vote": vote})
    out = Path(args.out) if args.out else Path(args.checked).with_name("final.json")
    _dump(out, final)
    for key, value in counts.items():
        print(f"{key.upper()}={value}")
    print(f"LEAD_IDS={','.join(f['id'] for f in final if f['status'] == 'lead')}\nOUT={out}")
    return 0


def scores(findings: list[dict], reviewed: dict) -> dict[str, int | str]:
    result: dict[str, int | str] = {}
    for reviewer, lens in LENSES.items():
        lost = sum(PRIORITIES[f["priority"]] for f in findings if f["reviewer"] == reviewer and f.get("status") == "confirmed")
        result[lens] = max(0, 100 - lost) if reviewed.get(lens) else "not reviewed"
    return result


def cmd_score(args) -> int:
    findings = _list(Path(args.final))
    for lens, value in scores(findings, load_deck(Path(args.run)).get("reviewed", {})).items():
        print(f"SCORE_{lens}={value}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check")
    p.add_argument("run")
    p.add_argument("findings", nargs="+")
    p.add_argument("--out")
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("assign")
    p.add_argument("run")
    p.add_argument("checked")
    p.add_argument("--out-dir")
    p.set_defaults(func=cmd_assign)
    p = sub.add_parser("verdict")
    p.add_argument("checked")
    p.add_argument("crosscheck")
    p.add_argument("--decisions")
    p.add_argument("--out")
    p.set_defaults(func=cmd_verdict)
    p = sub.add_parser("score")
    p.add_argument("run")
    p.add_argument("final")
    p.set_defaults(func=cmd_score)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (InputError, KeyError) as error:
        print(f"ERROR={error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
