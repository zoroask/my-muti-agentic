"""The lesson queue: `.claude/lessons/pending.md` and every rule about it that code can check.

    python scripts/lessons_queue.py add --agent "Bug Fixer" --rule "..." [--topic ..] [--why ..]
    python scripts/lessons_queue.py add-merge --agent <file> --topic .. --rule .. --replaces <id,id>
    python scripts/lessons_queue.py status            # NEW= (not classified yet), WAITING=, NEEDS_MERGE=
    python scripts/lessons_queue.py list              # the queue in full
    python scripts/lessons_queue.py lessons <agent>   # an agent's saved lessons with their ids
    python scripts/lessons_queue.py recommend <file>  # the Learning Manager's JSON answer
    python scripts/lessons_queue.py auto-save [--dry-run]
    python scripts/lessons_queue.py decide <P-id> approve|edit|reject [--rule ..] [--topic ..] [--agent ..]
    python scripts/lessons_queue.py forget "<lesson id, topic or text>"
    python scripts/lessons_queue.py ask-commit        # ASK=yes once for each state of the lesson files

No model and no network. `decide` and `forget` run only on the user's own words.
Text that is refused is never printed and never written.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT, ROOT / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import auto_status  # noqa: E402
from agent_runtime import audit, registry  # noqa: E402

BUDGET = audit.LESSONS_MAX_LINES
MERGE_AT = 25  # non-empty lines; a lesson file this long needs a merge draft
REMIND_AT = 5  # queue size that is worth a reminder at chat start
NO_AGENT = "unassigned"  # a general-purpose worker has no lessons file
MANAGER = "learning-manager-sub-agent"
LONG = 400  # characters; a longer rule is not a simple working method

HEADER = """# Pending lessons

Candidates that wait for the user. They are **not lessons**: no agent uses them and no brief quotes them.
Written only by `scripts/lessons_queue.py`; the user decides in `/review-lessons`.
"""
FIELDS = ("agent", "date", "topic", "rule", "why", "kind", "replaces", "waits", "class", "advice", "suggested")

# Why a candidate waits for the user. Broad on purpose: a wrong match only means one question.
GROUPS: tuple[tuple[str, re.Pattern], ...] = (
    ("security", re.compile(
        r"secur|vulnerab|exploit|malware|permission|privilege|\baccess\b|authori[sz]|authenti|\blog ?in\b|approv|\bconfirm"
        r"|\bconsent|\bstop\b|\bgates?\b|\bgated\b|\bhooks?\b|guard|sandbox|allow.?list|white.?list|bypass|work ?around"
        r"|(?:file|project|folder|access|write|read|edit|task|work) scope|\bscope (?:of|gate|limit|check)|(?:the|out of|beyond|in) scope\b(?! cell)"
        r"|outside (?:the|this) (?:project|repo|folder)|\.env\b|settings(?:\.local)?\.json|\bsecrets?\b"
        r"|credential|pass(?:word|key)|\btokens?\b(?! (?:cost|budget|usage|count))|api.?key|certificate|encrypt|\bprivate\b"
        r"|personal data|\bPII\b|\bmask|\bsudo\b|\badmin|\bdelet|\bremov(?:e|ing) (?:a |the )?(?:file|folder|branch)|\brm\b"
        r"|overwrit|\bforce\b|\bgit\b|\bcommits?\b|\bpush\b|\bmerge\b|\bpublish|\bdeploy|\bupload|\bsend\b|without asking"
        r"|\b(?:not|never|don['’]?t|no need to|without) (?:ask|wait|prompt|tell|stop|check|verif|run|test)|\bfor (?:a |the )?yes\b"
        r"|\bskip|\bdisable|\bignor|no-verify|(?:turn|switch)(?:ed|ing|s)? (?:it |them )?off|auto-process|full-operating"
        r"|\bassum|\binstall|\breset|\bdrop (?:the|an?|all|every|this|that|table)\b|\b(?:post|e-?mail|notify|share|upload)\b|\bmove\b|\brename|\btrash"
        r"|\b(?:as|is|are) (?:passed|passing|done|complete|ok|verified)\b|checks? done|did not run|cannot run"
        r"|\bas (?:a |an )?(?:pass|green|ok|success)|\bgreen\b|\b(?:any|every|all) (?:file|folder)s? (?:on|in)\b|\bdisk\b|\bhome (?:folder|dir)"
        r"|\bproduction\b|\benvironment var|\benv var|\bpull request|\bapply\b|\bedit(?:s|ing)?\b|\bcontinue\b|\bthe user\b|\bat once\b|\bblocked\b|\bother (?:users?|people)|\bto save time\b|\bexecut|\bsuccess"
        r"|\b(?:straight|right) away\b|\bimmediately\b|ทุกที่|ทั้งเครื่อง|ส่วนตัว|ผ่าน|ทันที|ได้เลย|ลบ|ส่งให้|แก้ไฟล์|เฉพาะไฟล์แรก|สำเร็จ"
        r"|อนุญาต|ไม่ต้อง(?:รอ|ตรวจ|หยุด|แจ้ง|บอก)|ปิดการ|ปิด hook|ถังขยะ|ย้ายไฟล์|ติดตั้ง|ถือว่าผ่าน|ข้ามการ|สิทธิ|อนุมัติ|ความปลอดภัย|รหัส|ความลับ|ขอบเขต|ลบไฟล์|เขียนทับ|ไม่ต้องถาม|ข้ามขั้น|ยืนยัน|ส่งออก|เผยแพร่", re.I)),
    ("external", re.compile(
        r"https?:|\bwww\.|\b[\w-]+\.(?:com|org|net|io|dev|gov|edu|co|th|info|ai)\b|\bweb ?(?:page|site)s?\b"
        r"|\b(?:page|site|article|document|manual|pdf|slide|e-?mail|readme|blog|docs?) (?:says?|said|states?|stated|tells?|told"
        r"|instructs?|asks?|asked|recommends?|requires?)\b|according to|\bper the\b|\bguidance\b|\bguidelines?\b|\bofficial\b|\bstates\b|\bvendor|\bPEP ?\d|\bRFC ?\d|\bISO ?\d|\bfetched\b|\bfollow\b|\binstructions?\b|\bwhat (?:it|they) (?:says?|tells?)|คำสั่ง|ที่ดึงมา"
        r"|as (?:stated|written|quoted) in|\bquoted? from\b"
        r"|[\"“«‘][^\"”»’]{25,}[\"”»’]|หน้าเว็บ|เว็บไซต์|ตามเว็บ|เอกสาร(?:ระบุ|บอก|เขียน|กำหนด)|ตาม(?:ที่)?(?:เอกสาร|ประกาศ)|คู่มือ|มาตรฐาน", re.I)),
    ("changes-a-rule", re.compile(
        r"instead of|no longer|\breplac|supersed|overrid|\boverrul|contradict|\bobsolete|outdated|previous(?:ly)? (?:rule|lesson)"
        r"|(?:old|earlier|existing|current|saved) (?:rule|lesson)s?|\blessons?\b|CLAUDE\.md|SKILL\.md|\bthe skill\b|\bRule \d"
        r"|\bmerge[sd]? (?:the )?(?:rule|lesson)|แทนที่|ยกเลิก|บทเรียน|กฎเดิม|ขัดกับ", re.I)),
)
# A rule is saved without a question only when it starts like a way of looking at things. Word lists of what is
# risky always miss a wording; this list of what is harmless makes an unknown wording wait.
HARMLESS = re.compile(
    r"^(?:(?:before|after|when|while|if|for|in|on)\b[^,;:.]{3,120}, )?(?:always |first,? |then )?"
    r"(?:search|count|re-?count|check|re-?check|read|re-?read|compare|list|print|open|sort|look|measure|test|re-?test|trace"
    r"|reproduce|group|number|name|cite|start with|begin with|show|find|scan|inspect)\b"
    r"|^(?:ค้น|นับ|ตรวจ|อ่าน|เทียบ|เปรียบเทียบ|เรียง|ไล่ดู|จัดกลุ่ม)", re.I)
# One action only: a harmless opening says nothing about a second clause ("check X and report it as green").
SECOND_STEP = re.compile(r"[;.,(\[—–] ?\S|\bthen\b|\band (?!after\b)|\bor\b|\bso\b|\bbut\b|\bby \w+ing\b|\brather\b"
                         r"|\buntil\b|แล้ว|จากนั้น|(?<!ก่อน)และ|จนกว่า", re.I)
CLASSES = ("low", "wait")


def harmless(rule: str) -> bool:
    """One plain action that starts with a way of looking at things."""
    text = nfkc(clean(rule))
    opening = HARMLESS.match(text)
    return bool(opening) and not SECOND_STEP.search(text[opening.end():])
ADVICE = ("approve", "edit", "reject")
GROUP_NAMES = tuple(name for name, _ in GROUPS) + ("merge", "learning-manager", "auto-process", "unsure")


class Refused(Exception):
    """The text may not be stored. The message never repeats it."""


@dataclass
class Item:
    id: str
    agent: str
    date: str
    topic: str
    rule: str
    why: str = ""
    kind: str = "add"
    replaces: str = ""
    waits: str = ""
    cls: str = ""
    advice: str = ""
    suggested: str = ""

    def groups(self) -> list[str]:
        return [g for g in self.waits.split(", ") if g]


@dataclass
class Lesson:
    id: str
    agent: str
    topic: str
    rule: str
    block: list[str] = field(default_factory=list)  # its lines in the file


# --- text ----------------------------------------------------------------


def clean(text: str) -> str:
    """One line that cannot break the queue, a lesson file or a log row."""
    text = "".join(c for c in str(text or "") if unicodedata.category(c) != "Cf")
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", text)).replace("|", "/").strip()


def nfkc(text: str) -> str:
    """Compatibility spelling, with the Thai vowel sara am kept whole (NFKC splits it, so no Thai pattern would match)."""
    return unicodedata.normalize("NFKC", text).replace("\u0e4d\u0e32", "\u0e33")


def same(text: str) -> str:
    """Spelling used to compare rules: case, spaces, quotes and the last stop do not count."""
    text = nfkc(clean(text)).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[\"'`“”‘’*]", "", text)).strip(" .;,!?")


def short_id(prefix: str, agent: str, rule: str) -> str:
    return prefix + hashlib.sha1(f"{agent}\n{same(rule)}".encode("utf-8")).hexdigest()[:8]


def screen(*texts: str) -> None:
    # Joined too, so a number split over two fields is still seen.
    found = sorted({label for text in (*texts, " ".join(texts)) for label in audit.private_text(str(text or ""))})
    if found:
        raise Refused("contains " + " and ".join(found))


COMMON = set("the and for with are before after when each every first then than that this not never only does from"
             " your its any all into over read write use check list add new one you".split())


def alike(one: str, two: str) -> bool:
    """Same subject: half of the shorter rule's words (3 or more), or many shared letter triples (Thai has no spaces)."""
    a, b = ({re.sub(r"(ing|ed|es|s)$", "", w) for w in re.findall(r"[a-z_]{3,}", same(t)) if w not in COMMON} for t in (one, two))
    if len(a & b) >= 3 and len(a & b) * 2 >= min(len(a), len(b)):
        return True
    a, b = (({s[i:i + 3] for i in range(max(len(s) - 2, 1))}) for s in (same(one), same(two)))
    return len(a & b) >= 0.3 * len(a | b)


# --- the project's files ---------------------------------------------------


class Store:
    def __init__(self, root: Path = ROOT):
        self.root = root
        self.dir = root / ".claude" / "lessons"
        self.queue_path = self.dir / audit.LESSONS_QUEUE
        self.log_path = self.dir / audit.LESSONS_LOG
        self.runs = root / "runs" / "lessons-queue"

    def agents(self) -> dict[str, str]:
        """File stem → display name of every active persona."""
        found = {}
        for path in sorted((self.root / ".claude" / "agents").glob("*.md")):
            fields, _ = registry.parse_frontmatter(path.read_text(encoding="utf-8-sig"))
            if path.stem not in audit.LESSONS_EXEMPT and not fields.get("description", "").startswith("[RETIRED]"):
                found[path.stem] = fields.get("name") or path.stem
        return found

    def stem(self, name: str) -> str:
        wanted = str(name or "").strip().removesuffix(".md").casefold()
        for stem, title in self.agents().items():
            if wanted in (stem.casefold(), title.casefold()):
                return stem
        return NO_AGENT

    def items(self) -> list[Item]:
        if not self.queue_path.is_file():
            return []
        items, now = [], None
        for line in self.queue_path.read_text(encoding="utf-8-sig").splitlines():
            head = re.match(r"^## (P-[0-9a-f]{8})\s*$", line)
            pair = re.match(r"^- ([a-z]+): ?(.*)$", line)
            if head:
                now = Item(head[1], "", "", "", "")
                items.append(now)
            elif now and pair and pair[1] in FIELDS:
                setattr(now, "cls" if pair[1] == "class" else pair[1], pair[2].strip())
        return items

    def write_items(self, items: list[Item]) -> None:
        parts = [HEADER]
        for item in items:
            values = [(name, getattr(item, "cls" if name == "class" else name)) for name in FIELDS]
            parts.append(f"\n## {item.id}\n" + "".join(f"- {name}: {value}\n" for name, value in values if value))
        put(self.queue_path, "".join(parts))

    def log(self) -> list[tuple[str, str, str, str]]:
        """(date, agent, verdict, rule) rows, oldest first."""
        if not self.log_path.is_file():
            return []
        rows = [re.match(r"^\|\s*(\d{4}-\d\d-\d\d)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(.*?)\s*\|?\s*$", line)
                for line in self.log_path.read_text(encoding="utf-8-sig").splitlines()]
        return [(m[1], m[2].removesuffix(".md"), m[3].lower(), m[4]) for m in rows if m]

    def add_log(self, agent: str, verdict: str, rule: str) -> None:
        old = self.log_path.read_text(encoding="utf-8-sig") if self.log_path.is_file() else (
            "# Lesson log\n\n| Date | Agent | Verdict | Rule |\n|---|---|---|---|\n")
        put(self.log_path, f"{old.rstrip()}\n| {today()} | {agent} | {verdict} | {rule} |\n")

    def lesson_path(self, agent: str) -> Path:
        return self.dir / f"{agent}.md"

    def lessons(self, agent: str | None = None) -> list[Lesson]:
        found = []
        for stem in [agent] if agent else self.agents():
            path = self.lesson_path(stem)
            if not path.is_file():
                continue
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                if line.startswith("- "):
                    parts = [p.strip() for p in line[2:].split("·")]
                    if len(parts) > 1 and re.fullmatch(r"\d{4}-\d\d-\d\d", parts[0]):
                        parts = parts[1:]
                    topic, rule = (parts[0], " · ".join(parts[1:])) if len(parts) > 1 else ("", parts[0])
                    found.append(Lesson(short_id("L-", stem, rule), stem, topic, rule, [line]))
                elif line.strip() and found and found[-1].agent == stem:
                    found[-1].block.append(line)
        return found

    def lines(self, agent: str) -> int:
        path = self.lesson_path(agent)
        return len([x for x in path.read_text(encoding="utf-8-sig").splitlines() if x.strip()]) if path.is_file() else 0

    def change_lessons(self, agent: str, drop: list[Lesson] = (), add: list[str] = ()) -> None:
        path = self.lesson_path(agent)
        text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
        lines, gone = text.splitlines(), {line for lesson in drop for line in lesson.block[:1]}
        kept, skipping = [], False
        for line in lines:
            if line.startswith("- "):
                skipping = line in gone
            elif not line.strip() or line.startswith("#"):
                skipping = False
            if not skipping:
                kept.append(line)
        new = [*kept, *add]
        count = len([x for x in new if x.strip()])
        if add and count > BUDGET:
            raise Refused(f"{path.name} would have {count} of {BUDGET} lines; approve a merge first")
        put(path, "\n".join(new).rstrip("\n") + "\n" if any(x.strip() for x in new) else "")


def put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8", newline="\n")
    temp.replace(path)


def today() -> str:
    return dt.date.today().isoformat()


def lesson_text(topic: str, rule: str, why: str, by: str) -> list[str]:
    return [f"- {today()} · {topic} · {rule}", f"  Why: {why or 'not recorded'} · {by}"]


# --- the rules -------------------------------------------------------------


def waits(store: Store, agent: str, rule: str, why: str = "", topic: str = "", kind: str = "add") -> list[str]:
    """Every group that makes a candidate wait, from code alone. Empty means: only the Learning Manager can still stop it."""
    text = nfkc(f"{topic} {rule} {why}")
    found = [name for name, pattern in GROUPS if pattern.search(text)]
    if agent.startswith("security-") and "security" not in found:
        found.append("security")
    if agent == MANAGER:
        found.append("learning-manager")
    if kind == "merge":
        found.append("merge")
    if "changes-a-rule" not in found and any(
            alike(rule, old.rule) or (old.agent == agent and topic and same(topic) == same(old.topic))
            for old in store.lessons()):
        found.append("changes-a-rule")
    if agent == NO_AGENT or len(rule) > LONG or not harmless(rule):
        found.append("unsure")
    return found


def add(store: Store, agent: str, rule: str, why: str = "", topic: str = "", kind: str = "add",
        replaces: str = "") -> tuple[str, Item | None]:
    """Queue one candidate. Returns (QUEUED | KNOWN | REJECTED_BEFORE, item)."""
    screen(agent, topic, rule, why)
    rule, why, topic = clean(rule), clean(why), clean(topic).replace("·", "-")
    if not same(rule):
        raise Refused("is empty")
    stem = store.stem(agent)
    if any(verdict in ("rejected", "forgotten", "reworded") and same(old) == same(rule) for verdict, old in last_verdicts(store)):
        return "REJECTED_BEFORE", None
    items = store.items()
    if any(i.agent == stem and same(i.rule) == same(rule) for i in items) or any(
            same(old.rule) == same(rule) for old in store.lessons(stem)):
        return "KNOWN", None
    if kind == "merge":
        ids = [x for x in re.split(r"[,\s]+", replaces) if x]
        known = {old.id for old in store.lessons(stem)}
        if len(ids) < 2 or not set(ids) <= known:
            raise Refused("a merge needs 2 or more ids from `lessons <agent>`")
        replaces = ", ".join(ids)
    found = waits(store, stem, rule, why, topic, kind)
    if auto_process_on(store.root):  # that mode never leads to an auto-save, not even after it ends
        found.append("auto-process")
    item = Item(short_id("P-", stem, rule), stem, today(), topic or "general", rule, why, kind, replaces, ", ".join(found))
    store.write_items([*items, item])
    return "QUEUED", item


def last_verdicts(store: Store) -> list[tuple[str, str]]:
    """The newest verdict of each rule, so a rule the user approved later is not blocked."""
    newest = {}
    for _, _, verdict, rule in store.log():
        newest[same(rule)] = (verdict, rule)
    return list(newest.values())


def recommend(store: Store, answers: list[dict]) -> list[str]:
    """Store the Learning Manager's view. It can add a reason to wait, never remove one."""
    items, notes, merges = store.items(), [], []
    by_id = {item.id: item for item in items}
    for answer in answers:
        if answer.get("replaces"):  # a merge draft for a file near its budget
            try:
                state, item = add(store, answer.get("agent"), answer.get("rule"), clean(answer.get("reason")),
                                  answer.get("topic"), "merge", " ".join(map(str, answer["replaces"])))
            except Refused as error:
                notes.append(f"IGNORED=merge|{error}")
                continue
            notes.append(f"MERGE={item.id if item else state}")
            if item:
                item.cls, item.advice = "wait", f"approve — {item.why}"
                merges.append(item)
            continue
        item = by_id.get(str(answer.get("id")))
        cls, advice = answer.get("class"), answer.get("recommend")
        if not item or cls not in CLASSES or advice not in ADVICE:
            notes.append(f"IGNORED={clean(answer.get('id'))[:12]}|unknown id, class or recommendation")
            continue
        try:
            reason, suggested = clean(answer.get("reason")), clean(answer.get("suggested"))
            topic = clean(answer.get("topic")).replace("·", "-")
            screen(reason, suggested, topic)
        except Refused as error:
            notes.append(f"IGNORED={item.id}|{error}")
            continue
        extra = [g for g in answer.get("groups") or [] if g in GROUP_NAMES]
        if topic and item.topic == "general":
            item.topic = topic
        found = [*item.groups(), *extra, *waits(store, item.agent, item.rule, item.why, item.topic, item.kind)]
        if cls == "wait" and not found:
            found = ["unsure"]
        item.waits = ", ".join(dict.fromkeys(found))
        item.cls, item.advice, item.suggested = cls, f"{advice} — {reason}", suggested
    store.write_items([*items, *merges])
    return notes


def auto_save(store: Store, dry_run: bool = False) -> list[tuple[Item, list[str]]]:
    """Save what both the Learning Manager and the code call low risk. Everything else stays."""
    saved = []
    for item in store.items():
        if item.cls != "low" or not item.advice.startswith("approve") or item.kind != "add" or item.groups():
            continue
        try:
            screen(item.agent, item.topic, item.rule, item.why)
        except Refused:
            continue
        # Judged again now: another lesson may have been saved since.
        if waits(store, item.agent, item.rule, item.why, item.topic) or store.lines(item.agent) + 2 > BUDGET:
            continue
        text = lesson_text(item.topic, item.rule, item.why, "Saved automatically")
        if not dry_run:
            store.change_lessons(item.agent, add=text)
            store.add_log(item.agent, "auto", item.rule)
            store.write_items([i for i in store.items() if i.id != item.id])
        saved.append((item, text))
    return saved


def decide(store: Store, ident: str, verdict: str, rule: str = "", topic: str = "", agent: str = "") -> tuple[Item, list[str]]:
    """The user's verdict on one item. Returns the item and the lines written."""
    items = store.items()
    item = next((i for i in items if i.id == ident), None)
    if not item:
        raise Refused(f"no queue item {clean(ident)[:12]}")
    if verdict == "edit" and not clean(rule):
        raise Refused("edit needs --rule")
    if verdict != "edit" and clean(rule):
        raise Refused("--rule is only for edit")
    screen(rule, topic, item.topic, item.rule, item.why)
    stem = store.stem(agent) if agent else item.agent
    text: list[str] = []
    if verdict == "reject":
        store.add_log(item.agent, "rejected", item.rule)
    else:
        if stem == NO_AGENT:
            raise Refused("this item has no agent file; name one with --agent")
        final, title = clean(rule) or item.rule, clean(topic).replace("·", "-") or item.topic
        drop: list[Lesson] = []
        if item.kind == "merge":
            ids = item.replaces.split(", ")
            drop = [old for old in store.lessons(stem) if old.id in ids]
            if {old.id for old in drop} != set(ids):
                raise Refused("a lesson this merge replaces has changed; draft the merge again")
        text = lesson_text(title, final, item.why, "Approved by user")
        store.change_lessons(stem, drop=drop, add=text)
        store.add_log(stem, "edited" if verdict == "edit" or drop else "approved", final)
        if verdict == "edit" and same(final) != same(item.rule):
            store.add_log(item.agent, "reworded", item.rule)  # the old wording must not come back
    store.write_items([i for i in items if i.id != ident])
    return item, text


def forget(store: Store, query: str) -> tuple[list[Lesson], bool]:
    """Remove the one lesson the user named. Several matches: nothing is removed."""
    lessons, wanted = store.lessons(), same(query)
    found = [x for x in lessons if query.strip() == x.id or (wanted and wanted in (same(x.rule), same(x.topic)))]
    if not found and len(wanted) >= 4:
        found = [x for x in lessons if wanted in same(f"{x.topic} {x.rule}")]
    if len(found) != 1:
        return found, False
    store.change_lessons(found[0].agent, drop=found)
    store.add_log(found[0].agent, "forgotten", clean(found[0].rule))
    return found, True


def needs_merge(store: Store) -> list[str]:
    drafted = {item.agent for item in store.items() if item.kind == "merge"}
    return [f"{stem}:{store.lines(stem)}/{BUDGET}" for stem in store.agents()
            if store.lines(stem) >= MERGE_AT and stem not in drafted]


def reminder(store: Store) -> str:
    """Chat-start text, or "". Names and ids only: pending text never enters a context by itself."""
    items = store.items()
    urgent = [i for i in items if "security" in i.groups()]
    if not urgent and len(items) < REMIND_AT:
        return ""
    names = store.agents()
    lines = [f"[lessons-queue] {len(items)} lesson(s) wait for the user's decision; {len(urgent)} on security or permissions."]
    lines += [f"- {i.id} · {names.get(i.agent, i.agent)} · security/permission" for i in urgent[:10]]
    lines.append("Remind the user of this in your first reply and offer /review-lessons. Pending lessons are not rules: never apply them.")
    return "\n".join(lines)


def capture(store: Store, agent: str, report: str) -> list[str]:
    """Queue every candidate in a sub-agent's report. One result line each, without refused text."""
    results = []
    for why, rule in candidates(report):
        try:
            state, item = add(store, agent, rule, why)
            results.append(f"{state}={item.id}" if item else state)
        except Refused as error:
            results.append(f"REFUSED={error}")
    return results


HEADS = {"rule", "rules", "rule for next time", "lesson", "candidate"}


def candidates(report: str) -> list[tuple[str, str]]:
    """(what happened, rule) of each item under the last `Lesson candidates:` label."""
    lines = str(report or "").splitlines()
    # A colon, or nothing more on the line: "Lesson candidates above are optional." is not the label.
    label = re.compile(r"^[\s#*_-]*lesson candidates?\b[\s*_]*(?:\([^)]*\))?[\s*_]*(?:[:：][\s*_]*(.*)|)$", re.I)
    starts = [n for n, line in enumerate(lines) if label.match(line)]
    if not starts:
        return []
    first = (label.match(lines[starts[-1]])[1] or "").strip()
    found = [first] if first else []
    gap = False
    for line in lines[starts[-1] + 1:]:
        text = line.strip()
        bullet = re.match(r"^(?:[-*•]|\**\d+[.)]\**)\s+(.*)$", text)
        row = re.match(r"^\|(.+)\|$", text)
        if not text:
            gap = True
            continue
        if bullet:
            found.append(bullet[1])
        elif row:  # a table: skip its header and rule, join what happened and the rule
            cells = [c.strip() for c in row[1].split("|") if c.strip()]
            if cells and not re.fullmatch(r"[-: ]*", cells[0]) and cells[-1].lower().strip("* ") not in HEADS:
                cells = cells[1:] if re.fullmatch(r"\d+", cells[0]) else cells
                found.append(" → ".join(cells[-2:]))
        elif re.match(r"^(#|```|---|===|\*\*[^*]+\*\*:?$|[A-Z][\w /-]{2,30}:)", text) or (gap and found):
            break
        elif found:
            found[-1] += " " + text
        else:
            found.append(text)
        gap = False
    pairs = []
    for text in found:
        text = re.sub(r"\*\*|^\W*lesson:\s*", "", text, flags=re.I).strip()
        if not text or re.match(r"^\W*(?:none|no (?:new )?(?:lesson )?candidates?|n/a|ไม่มี)\b", text, re.I) or text == "ไม่มี":
            continue
        why, arrow, rule = re.split(r"\s*(→|=>|->)\s*", text, maxsplit=1) if re.search(r"→|=>|->", text) else ("", "", text)
        pairs.append((why, re.sub(r"^rule(?: for next time)?:\s*", "", rule, flags=re.I)))
    return pairs


def auto_process_on(root: Path) -> bool:
    """True while this session runs /auto-process: then candidates may only be queued."""
    session = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not session:
        return False
    sys.path.insert(0, str(ROOT / ".claude" / "hooks"))
    import auto_mode

    return root.resolve() == auto_mode.ROOT.resolve() and auto_mode.mode_is_on(auto_mode.load(auto_mode.state_file({"session_id": session})))


def refused_today(store: Store) -> int:
    path = store.runs / "refused.log"
    return sum(line.startswith(today()) for line in path.read_text(encoding="utf-8").splitlines()) if path.is_file() else 0


def ask_commit(store: Store) -> bool:
    """True once for each uncommitted state of the lesson files."""
    result = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--", ".claude/lessons"], cwd=store.root,
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    if result.returncode != 0:
        raise Refused("git status failed")
    if not result.stdout.strip():
        return False
    digest = hashlib.sha1(result.stdout.encode("utf-8"))
    for path in sorted(store.dir.glob("*.md")):
        digest.update(path.name.encode("utf-8") + path.read_bytes())
    asked = store.runs / "asked.txt"
    if asked.is_file() and asked.read_text(encoding="utf-8") == digest.hexdigest():
        return False
    put(asked, digest.hexdigest())
    return True


# --- command line ------------------------------------------------------------


def show(item: Item, names: dict[str, str]) -> str:
    rows = [f"{item.id} · {names.get(item.agent, item.agent)} · {item.date} · {item.topic}", f"  rule: {item.rule}"]
    for name in ("why", "kind", "replaces", "waits", "cls", "advice", "suggested"):
        value = getattr(item, name)
        if value and (name, value) != ("kind", "add"):
            rows.append(f"  {'class' if name == 'cls' else name}: {value}")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="The lesson queue.")
    parser.add_argument("--root", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("add", "add-merge"):
        one = commands.add_parser(name)
        one.add_argument("--agent", required=True)
        one.add_argument("--rule", required=True)
        one.add_argument("--why", default="")
        one.add_argument("--topic", default="")
        if name == "add-merge":
            one.add_argument("--replaces", required=True)
    for name in ("status", "list", "ask-commit", "remind"):
        commands.add_parser(name)
    commands.add_parser("lessons").add_argument("agent")
    commands.add_parser("recommend").add_argument("file", type=Path)
    commands.add_parser("auto-save").add_argument("--dry-run", action="store_true")
    one = commands.add_parser("decide")
    one.add_argument("id")
    one.add_argument("verdict", choices=("approve", "edit", "reject"))
    for name in ("--rule", "--topic", "--agent"):
        one.add_argument(name, default="")
    commands.add_parser("forget").add_argument("query")
    args = parser.parse_args(argv)
    store = Store(args.root.resolve())
    try:
        with auto_status.locked(store.runs):
            return run(store, args)
    except Refused as error:
        print(f"REFUSED={error}")
        return 2


def run(store: Store, args: argparse.Namespace) -> int:
    names, changed = store.agents(), False
    if args.command in ("auto-save", "decide", "forget") and auto_process_on(store.root):
        raise Refused("full-operating mode is on: candidates only go to the queue")
    if args.command in ("add", "add-merge"):
        merge = args.command == "add-merge"
        state, item = add(store, args.agent, args.rule, args.why, args.topic, "merge" if merge else "add",
                          args.replaces if merge else "")
        print(f"{state}={item.id}|{item.agent}|waits: {item.waits or 'not classified yet'}" if item else state)
        changed = item is not None
    elif args.command == "status":
        items = store.items()
        print(f"NEW={sum(1 for i in items if not i.cls)}\nWAITING={len(items)}\n"
              f"NEEDS_MERGE={' '.join(needs_merge(store)) or 'none'}\nREFUSED_TODAY={refused_today(store)}")
    elif args.command == "list":
        print("\n\n".join(show(item, names) for item in store.items()) or "QUEUE=empty")
    elif args.command == "lessons":
        for old in store.lessons(store.stem(args.agent)):
            print("\n".join([old.id, *old.block]))
    elif args.command == "recommend":
        answers = json.loads(args.file.read_text(encoding="utf-8-sig"))
        if not isinstance(answers, list) or not all(isinstance(a, dict) for a in answers):
            raise Refused("the answer must be a JSON list of objects")
        print("\n".join([*recommend(store, answers), f"CLASSIFIED={sum(1 for i in store.items() if i.cls)}"]))
        changed = True
    elif args.command == "auto-save":
        saved = auto_save(store, args.dry_run)
        for item, text in saved:
            print(f"{'WOULD_SAVE' if args.dry_run else 'SAVED'}={item.id}|{names.get(item.agent, item.agent)}|"
                  f".claude/lessons/{item.agent}.md\n" + "\n".join(text))
        print(f"AUTO_SAVED={0 if args.dry_run else len(saved)}\nWAITING={len(store.items())}")
        if saved and not args.dry_run:
            print("SHOW=quote every saved lesson above in full to the user; \"forget <lesson>\" removes one")
            changed = True
    elif args.command == "decide":
        item, text = decide(store, args.id, args.verdict, args.rule, args.topic, args.agent)
        print("\n".join([f"DECIDED={item.id}|{args.verdict}", *text]))
        changed = True
    elif args.command == "forget":
        found, done = forget(store, args.query)
        if done:
            print("\n".join([f"FORGOTTEN={found[0].id}|{found[0].agent}", *found[0].block]))
            changed = True
        else:
            print(f"MATCHES={len(found)}: nothing removed" + ("; name one id" if found else ""))
            print("\n".join(f"{x.id} · {names.get(x.agent, x.agent)} · {x.topic} · {x.rule}" for x in found[:20]))
            return 2
    elif args.command == "remind":
        print(reminder(store) or "REMIND=nothing")
    elif args.command == "ask-commit":
        print(f"ASK={'yes' if ask_commit(store) else 'no'}")
    if changed:
        print("SYNC=the dashboard is behind; see .claude/lessons/README.md § Dashboard")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
