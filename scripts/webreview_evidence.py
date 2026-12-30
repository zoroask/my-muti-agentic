"""Check, cross-assign, decide and score Web Review findings (Reviewer-anything cluster).

Stdlib only. Works on a run folder made by scripts/webreview_scan.mjs (scan.json)
and, for page text, scripts/thaidoc_extract.py (paragraphs.json with P-ids).

A finding is a JSON object:
  {"id": "U3", "reviewer": "U", "priority": "P1", "title": "...", "detail": "...",
   "evidence": ["E12", "S-mobile-1", "P4"], "quote": "<words in P4>", "fix": "..."}
Reviewers: U = UX & Accessibility, C = Content, T = Technical & SEO, R = Trust & Conversion.

Subcommands:
  check   RUN FINDINGS... [--out FILE]   drop findings whose evidence does not exist
                                          (E-/S-ids in scan.json, P-ids in paragraphs.json,
                                          and a quote found in a cited paragraph)
  assign  RUN CHECKED [--out-dir DIR]    write xcheck-for-<R>.json: each finding goes to
                                          the next two reviewers in the order U, C, T, R
  verdict CHECKED CROSSCHECK [--decisions FILE] [--out FILE]
                                          CROSSCHECK is {"U": [{id, verdict, reason}], ...};
                                          2 agree = confirmed, 2 disagree = rejected,
                                          a split = lead (or the Lead's decision), a missing
                                          verdict = unverified
  score   FINAL                          score per lens from confirmed findings:
                                          100 - 25*P0 - 10*P1 - 4*P2 - 1*P3, floor 0

Exit codes: 0 ok, 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thaidoc_quotes import normalize  # noqa: E402

REVIEWERS = ("U", "C", "T", "R")
LENSES = {"U": "ux_accessibility", "C": "content", "T": "technical_seo", "R": "trust_conversion"}
PRIORITIES = {"P0": 25, "P1": 10, "P2": 4, "P3": 1}
REQUIRED = ("id", "reviewer", "priority", "title", "detail", "evidence", "fix")


class InputError(Exception):
    pass


def _load(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as error:
        raise InputError(f"cannot read {path}: {error}") from error


def _list(path: Path) -> list[dict]:
    data = _load(path)
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise InputError(f"{path} must hold a JSON list of objects")
    return data


def known_ids(run: Path) -> tuple[set[str], dict[str, str]]:
    scan = _load(run / "scan.json")
    if not isinstance(scan, dict):
        raise InputError("scan.json must be an object")
    ids = {item["id"] for item in scan.get("evidence", []) if "id" in item}
    ids |= {shot["id"] for shot in scan.get("shots", []) if "id" in shot}
    paragraphs: dict[str, str] = {}
    if (run / "paragraphs.json").is_file():
        paragraphs = {p["id"]: p["text"] for p in _list(run / "paragraphs.json")}
    return ids, paragraphs


def check_finding(finding: dict, ids: set[str], paragraphs: dict[str, str]) -> str:
    """Return the reason a finding is dropped, or "" when it passes."""
    missing = [key for key in REQUIRED if not finding.get(key)]
    if missing:
        return f"missing {', '.join(missing)}"
    if finding["reviewer"] not in REVIEWERS:
        return f"unknown reviewer {finding['reviewer']!r}"
    if not str(finding["id"]).startswith(finding["reviewer"]):
        return "id does not start with the reviewer letter"
    if finding["priority"] not in PRIORITIES:
        return f"priority must be one of {', '.join(PRIORITIES)}"
    evidence = finding["evidence"]
    if isinstance(evidence, str):
        evidence = [evidence]
    p_ids = [e for e in evidence if str(e).startswith("P")]
    unknown = [e for e in evidence if e not in ids and e not in paragraphs]
    if unknown:
        return f"unknown evidence {', '.join(map(str, unknown))}"
    if p_ids:
        quote = normalize(str(finding.get("quote") or ""))
        if len(quote) < 2:
            return "a P-id needs a quote"
        if not any(quote in normalize(paragraphs[p]) for p in p_ids):
            return "quote not found in cited paragraph"
    return ""


def cmd_check(args) -> int:
    run = Path(args.run)
    ids, paragraphs = known_ids(run)
    checked, seen = [], set()
    for path in args.findings:
        for finding in _list(Path(path)):
            reason = check_finding(finding, ids, paragraphs)
            if not reason and finding["id"] in seen:
                reason = "duplicate id"
            if reason:
                print(f"DROPPED={finding.get('id', '?')}|{finding.get('reviewer', '?')}|{reason}")
                continue
            seen.add(finding["id"])
            checked.append({**finding, "lens": LENSES[finding["reviewer"]]})
    out = Path(args.out) if args.out else run / "checked.json"
    out.write_text(json.dumps(checked, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    total = sum(len(_list(Path(p))) for p in args.findings)
    print(f"FINDINGS={total}")
    print(f"EVIDENCE_OK={len(checked)}")
    print(f"EVIDENCE_FAIL={total - len(checked)}")
    print(f"OUT={out}")
    return 0


def checkers_for(reviewer: str) -> tuple[str, str]:
    index = REVIEWERS.index(reviewer)
    return REVIEWERS[(index + 1) % 4], REVIEWERS[(index + 2) % 4]


def cmd_assign(args) -> int:
    findings = _list(Path(args.checked))
    out_dir = Path(args.out_dir) if args.out_dir else Path(args.run)
    out_dir.mkdir(parents=True, exist_ok=True)
    keep = ("id", "priority", "title", "detail", "evidence", "quote", "fix")
    for reviewer in REVIEWERS:
        mine = [{k: f[k] for k in keep if k in f} for f in findings if reviewer in checkers_for(f["reviewer"])]
        (out_dir / f"xcheck-for-{reviewer}.json").write_text(
            json.dumps(mine, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"ASSIGNED_{reviewer}={len(mine)}")
    return 0


def decide(finding: dict, verdicts: dict[str, dict[str, str]], decisions: dict[str, str]) -> tuple[str, list[str]]:
    votes = []
    for checker in checkers_for(finding["reviewer"]):
        votes.append(verdicts.get(checker, {}).get(finding["id"], ""))
    if "" in votes:
        return "unverified", votes
    if votes == ["agree", "agree"]:
        return "confirmed", votes
    if votes == ["disagree", "disagree"]:
        return "rejected", votes
    decision = decisions.get(finding["id"])
    return (decision if decision in ("confirmed", "rejected") else "lead"), votes


def cmd_verdict(args) -> int:
    findings = _list(Path(args.checked))
    raw = _load(Path(args.crosscheck))
    if not isinstance(raw, dict):
        raise InputError("crosscheck file must be an object keyed by reviewer letter")
    verdicts: dict[str, dict[str, str]] = {}
    for checker, items in raw.items():
        if checker not in REVIEWERS or not isinstance(items, list):
            raise InputError(f"bad crosscheck entry {checker!r}")
        verdicts[checker] = {str(v.get("id")): str(v.get("verdict", "")).lower() for v in items if isinstance(v, dict)}
    decisions = _load(Path(args.decisions)) if args.decisions else {}
    if not isinstance(decisions, dict):
        raise InputError("decisions file must be an object {id: confirmed|rejected}")
    final, counts = [], {"confirmed": 0, "rejected": 0, "lead": 0, "unverified": 0}
    for finding in findings:
        status, votes = decide(finding, verdicts, decisions)
        counts[status] += 1
        final.append({**finding, "status": status, "votes": votes})
    out = Path(args.out) if args.out else Path(args.checked).with_name("final.json")
    out.write_text(json.dumps(final, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for key, value in counts.items():
        print(f"{key.upper()}={value}")
    lead = [f["id"] for f in final if f["status"] == "lead"]
    print(f"LEAD_IDS={','.join(lead)}")
    print(f"OUT={out}")
    return 0


def scores(findings: list[dict]) -> dict[str, int]:
    result = {lens: 100 for lens in LENSES.values()}
    for finding in findings:
        if finding.get("status") == "confirmed":
            lens = LENSES[finding["reviewer"]]
            result[lens] = max(0, result[lens] - PRIORITIES[finding["priority"]])
    return result


def cmd_score(args) -> int:
    for lens, value in scores(_list(Path(args.final))).items():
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
