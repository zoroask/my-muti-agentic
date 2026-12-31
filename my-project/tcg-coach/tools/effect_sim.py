"""Effect-aware match simulator: your deck vs meta decklists, two greedy AIs (deterministic, no LLM).

Usage:
  python tools/effect_sim.py decks/my-deck.txt [--vs "Blue-White | GD05-002" --vs "Red-White | GD05-033"]
         [--top 2] [--since 2026-10-16] [--games 500] [--seed 7] [--json]

Plays full games: setup (6 shields, EX Base, redraw), draw, resource, main phase (Bases, Units, Pilots,
Commands), battles (Blocker, First Strike, High-Maneuver, Breach, Repair), Burst, winning by battle damage
with no shields and no Base, and deck-out. Opponents are sampled from tournament decklists of each
archetype (archetypes.signature grouping) since --since; with no --vs, the --top archetypes by share.
Results: win rate going first and second per archetype, with a 95% Wilson interval, plus a
meta-weighted win rate (shares renormalised over the archetypes played).

Card effects are code in EFFECTS below, written from the official text (read live with fetch_card.py;
no text is stored). Cards whose text is not coded play with stats and keywords only; "effect coverage"
prints the share of card copies that are fully modelled, for your deck and for each opponent pool.
Rule sources and remaining assumptions: knowledge/gundam-gcg/deck-math.md section "Effect simulator".
A greedy AI is not a strong player: use the numbers to compare decks under the same model, not as
real win rates.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archetypes  # noqa: E402
import common  # noqa: E402
import deck_math  # noqa: E402
from card_usage import load_decklists  # noqa: E402

MAX_TURNS = 30
HAND_LIMIT = 10
FIELD_MAX = 6

# Rules used (Comprehensive Rules 1.10.0 via knowledge/gundam-gcg/rules/*.md) and the assumptions left.
RULES = [
    "Pilot AP/HP modifiers from the official card page (cards.json ap/hp on PILOT cards)",
    "Link Units can attack the turn they are deployed (3-2-6-3); other Units cannot",
    "Breach hits the first shield-area card only, Base first; extra damage does not carry over (5-5-6, 13-1-2)",
    "Lose on battle damage with no shields and no Base (8-5-2-2), or on drawing from an empty deck (7-3-1-1)",
    "Player two starts with 1 EX Resource, removed when used to pay a cost (6-2-4)",
]
ASSUMPTIONS = [
    "Damage on Units stays until the Unit leaves play (inferred from Repair / recover-hp; CR 5-5 not read)",
    "Breach and effect damage to the shield area count as effect damage (matters for Argama)",
    "Player one also draws on turn 1 (deck_math default; unverified)",
    "Greedy AI for both seats: plays the most expensive card it can, attacks every turn",
]


# ---------------------------------------------------------------- model objects
class Unit:
    def __init__(self, no: str, card: dict, turn: int, token: bool = False):
        self.no, self.c, self.turn, self.token = no, card, turn, token
        self.pilot: str | None = None
        self.dmg = 0
        self.rested = False
        self.ap_mod: dict[int, int] = {}   # turn -> AP change during that turn
        self.first_strike_turn = -1
        self.hm_turn = -1
        self.draw_turn = -1
        self.attacked_once: int = -1        # turn of a once-per-turn attack trigger

    def name_has(self, text: str) -> bool:
        return text in self.c.get("name", "")


class Player:
    def __init__(self):
        self.deck: list[str] = []
        self.hand: list[str] = []
        self.shields: list[str] = []
        self.base: dict | None = {"no": "EX", "hp": 3}
        self.res = 0
        self.res_left = 10
        self.ex = 0
        self.avail = 0
        self.units: list[Unit] = []
        self.trash: list[str] = []
        self.special_turn = -1  # turn a Special Move Command's Main/Action was used

    @property
    def level(self) -> int:
        return self.res + self.ex


class Game:
    def __init__(self, cards: dict, rnd: random.Random):
        self.cards, self.rnd = cards, rnd
        self.p = [Player(), Player()]
        self.turn = 0
        self.active = 0
        self.winner: int | None = None

    # -------------------------------------------------------------- setup
    def setup(self, deck_a: list[str], deck_b: list[str], a_first: bool, keep_lv: int = 3) -> None:
        for i, deck in enumerate((deck_a, deck_b)):
            P = self.p[i]
            P.deck = list(deck)
            self.rnd.shuffle(P.deck)
            P.hand = [P.deck.pop() for _ in range(5)]
            if not any(self.card(c).get("type") == "UNIT" and (self.card(c).get("lv") or 99) <= keep_lv for c in P.hand):
                P.deck += P.hand
                self.rnd.shuffle(P.deck)
                P.hand = [P.deck.pop() for _ in range(5)]
            P.shields = [P.deck.pop() for _ in range(6)]
        second = 1 if a_first else 0
        self.p[second].ex = 1
        self.active = 0 if a_first else 1

    def card(self, no: str) -> dict:
        return self.cards.get(no) or {"no": no, "type": "BLANK", "name": "(blank)"}

    # -------------------------------------------------------------- unit stats
    def ap(self, u: Unit) -> int:
        base = u.c.get("ap") or 0
        pil = (self.card(u.pilot).get("ap") or 0) if u.pilot else 0
        return max(0, base + pil + u.ap_mod.get(self.turn, 0))

    def hp(self, u: Unit) -> int:
        base = u.c.get("hp") or 0
        pil = (self.card(u.pilot).get("hp") or 0) if u.pilot else 0
        return base + pil - u.dmg

    def linked(self, u: Unit) -> bool:
        return bool(u.pilot) and links(u.c, u.pilot, self.card(u.pilot))

    def keyword(self, u: Unit, name: str) -> int:
        """Value of a keyword on the Unit (1 for flags), 0 if absent. Includes During Pair/Link grants."""
        total = 0
        for kw in u.c.get("keywords") or []:
            parts = kw.split()
            if parts and parts[0] == name:
                total += int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
        return total

    # -------------------------------------------------------------- basic actions
    def draw(self, i: int, n: int = 1) -> None:
        P = self.p[i]
        for _ in range(n):
            if not P.deck:
                self.winner = 1 - i
                return
            P.hand.append(P.deck.pop())

    def discard_worst(self, i: int, n: int = 1, prefer=None) -> list[str]:
        P, out = self.p[i], []
        for _ in range(n):
            if not P.hand:
                break
            pick = None
            if prefer:
                pick = next((c for c in P.hand if prefer(c)), None)
            if pick is None:
                pick = min(P.hand, key=lambda c: (self.card(c).get("type") != "BASE", self.card(c).get("cost") or 0))
            P.hand.remove(pick)
            P.trash.append(pick)
            out.append(pick)
        return out

    def can_play(self, P: Player, no: str, extra: int = 0) -> bool:
        c = self.card(no)
        return c.get("type") != "BLANK" and (c.get("lv") or 0) <= P.level and (c.get("cost") or 0) + extra <= P.avail

    def pay(self, P: Player, cost: int) -> None:
        P.avail -= cost

    def leave(self, owner: int, u: Unit, where: str = "trash") -> None:
        """Unit (and its Pilot) leave play: to trash, hand or deck bottom."""
        P = self.p[owner]
        if u not in P.units:
            return
        P.units.remove(u)
        items = ([] if u.token else [u.no]) + ([u.pilot] if u.pilot else [])
        if where == "trash":
            P.trash += items
            effect(self, owner, u.no, "destroyed", unit=u)
        elif where == "hand":
            P.hand += items
        else:
            P.deck[:0] = items

    def protected(self, owner: int, u: Unit, n: int) -> bool:
        T = self.p[owner]
        if T.base and T.base["no"] == "GD05-123" and self.active != owner and "Orb" in u.c.get("traits", []) and n <= 2:
            return True
        return False

    def effect_damage(self, src: int, n: int, pred=lambda u: True) -> Unit | None:
        """src deals n effect damage to its best target among enemy Units matching pred."""
        t = 1 - src
        T = self.p[t]
        cands = [u for u in T.units if pred(u) and not self.protected(t, u, n)]
        if not cands:
            return None
        def taken(u):
            return max(0, n - 3) if u.no == "GD04-068" else n
        kills = [u for u in cands if self.hp(u) <= taken(u)]
        u = max(kills or cands, key=lambda x: (x.c.get("cost") or 0, self.ap(x)))
        u.dmg += taken(u)
        if self.hp(u) <= 0:
            self.leave(t, u)
        return u

    def best_enemy(self, src: int, pred) -> Unit | None:
        cands = [u for u in self.p[1 - src].units if pred(u)]
        return max(cands, key=lambda x: (x.c.get("cost") or 0, self.ap(x))) if cands else None

    def hit_shield_area(self, att: int, dmg: int, effect_dmg: bool) -> bool:
        """Damage the first card of the defender's shield area. True if a card was destroyed."""
        d = 1 - att
        D = self.p[d]
        if D.base:
            if effect_dmg and D.base["no"] == "GD02-129":
                return False
            D.base["hp"] -= dmg
            if D.base["hp"] <= 0:
                no = D.base["no"]
                D.base = None
                if no != "EX":
                    D.trash.append(no)
                    effect(self, d, no, "destroyed")
                return True
            return False
        if D.shields:
            self.burst(d, D.shields.pop())
            return True
        return False

    def burst(self, owner: int, no: str) -> None:
        P, c = self.p[owner], self.card(no)
        if "Burst" in (c.get("triggers") or []):
            if effect(self, owner, no, "burst"):
                return
            if c.get("type") == "PILOT":
                P.hand.append(no)
                return
            if c.get("type") == "BASE":
                self.deploy_base(owner, no)
                return
        P.trash.append(no)

    def deploy_base(self, i: int, no: str) -> None:
        P = self.p[i]
        if P.base and P.base["no"] != "EX":
            P.trash.append(P.base["no"])  # replaced, not destroyed (11-5-2)
        P.base = {"no": no, "hp": self.card(no).get("hp") or 0}
        effect(self, i, no, "deploy")

    def deploy_unit(self, i: int, no: str, token: dict | None = None) -> Unit | None:
        P = self.p[i]
        if len(P.units) >= FIELD_MAX:
            return None
        u = Unit(no, token or self.card(no), self.turn, token=bool(token))
        P.units.append(u)
        if not token:
            effect(self, i, no, "deploy", unit=u)
            if "Orb" in u.c.get("traits", []):
                for m in P.units:
                    if m.no == "GD05-016":
                        m.hm_turn = self.turn
        return u

    def pair(self, i: int, u: Unit, pilot: str) -> None:
        u.pilot = pilot
        effect(self, i, pilot, "paired", unit=u)        # Pilot's own When Paired text
        effect(self, i, u.no, "paired", unit=u)         # Unit's When Paired text
        if self.linked(u):
            effect(self, i, pilot, "linked", unit=u)
            effect(self, i, u.no, "linked", unit=u)

    # -------------------------------------------------------------- main phase AI
    def play_cards(self, i: int) -> None:
        P = self.p[i]
        acted = True
        while acted and self.winner is None:
            acted = False
            for no in list(P.hand):  # Base first: it refills a shield into hand
                c = self.card(no)
                if c.get("type") == "BASE" and (P.base is None or P.base["no"] == "EX") and self.can_play(P, no):
                    P.hand.remove(no); self.pay(P, c.get("cost") or 0); self.deploy_base(i, no); acted = True
                    break
            if acted:
                continue
            if len(P.units) < FIELD_MAX:
                best = None
                for no in set(P.hand):
                    c = self.card(no)
                    if c.get("type") != "UNIT" or not self.can_play(P, no):
                        continue
                    pil = next((p for p in P.hand if self.card(p).get("type") == "PILOT"
                                and links(c, p, self.card(p)) and self.can_play(P, p, extra=c.get("cost") or 0)), None)
                    score = (c.get("cost") or 0) * 10 + (5 if pil else 0) + (c.get("ap") or 0)
                    if best is None or score > best[0]:
                        best = (score, no, pil)
                if best:
                    _, no, pil = best
                    P.hand.remove(no); self.pay(P, self.card(no).get("cost") or 0)
                    u = self.deploy_unit(i, no)
                    if u and pil and pil in P.hand and self.can_play(P, pil):
                        P.hand.remove(pil); self.pay(P, self.card(pil).get("cost") or 0); self.pair(i, u, pil)
                    acted = True
                    continue
            for p in [x for x in P.hand if self.card(x).get("type") == "PILOT"]:
                free = [u for u in P.units if not u.pilot and not u.token]
                if not free or not self.can_play(P, p):
                    continue
                pc = self.card(p)
                u = max(free, key=lambda x: (links(x.c, p, pc), x.c.get("cost") or 0))
                P.hand.remove(p); self.pay(P, pc.get("cost") or 0); self.pair(i, u, p); acted = True
                break
            if acted:
                continue
            for no in list(P.hand):
                c = self.card(no)
                if c.get("type") == "COMMAND" and self.can_play(P, no) and effect(self, i, no, "main", check=True):
                    P.hand.remove(no); self.pay(P, c.get("cost") or 0)
                    effect(self, i, no, "main")
                    if "Special Move" in (c.get("traits") or []):
                        P.special_turn = self.turn
                    P.trash.append(no)
                    effect(self, i, no, "after_main")
                    acted = True
                    break

    def attacks(self, i: int) -> None:
        P, O = self.p[i], self.p[1 - i]
        for u in sorted(list(P.units), key=lambda x: -self.ap(x)):
            if self.winner is not None:
                return
            if u not in P.units or u.rested or (u.turn == self.turn and not self.linked(u)):
                continue
            if u.token and u.c.get("no_attack"):
                continue
            kill = [x for x in O.units if x.rested and self.hp(x) <= self.ap(u)
                    and (self.ap(x) < self.hp(u) or u.first_strike_turn == self.turn)]
            target = max(kill, key=lambda x: x.c.get("cost") or 0) if kill else None
            u.rested = True
            effect(self, i, u.no, "attack", unit=u, target=target)
            if u.pilot:
                effect(self, i, u.pilot, "attack", unit=u, target=target)
            if u not in P.units or self.winner is not None:
                continue
            if target is not None and target not in O.units:
                target = None
            lethal = target is None and O.base is None and not O.shields
            if u.hm_turn != self.turn and not self.keyword(u, "High-Maneuver"):
                blockers = [b for b in O.units if self.keyword(b, "Blocker") and not b.rested and b is not target]
                good = [b for b in blockers if self.hp(b) > self.ap(u) or lethal]
                if good:
                    target = max(good, key=lambda b: self.hp(b))
                    target.rested = True
                    lethal = False
            if target is not None:
                self.battle(i, u, target)
            else:
                if O.base is None and not O.shields:
                    self.winner = i
                    return
                if self.hit_shield_area(i, self.ap(u), effect_dmg=False) and u.draw_turn == self.turn:
                    self.draw(i)

    def battle(self, i: int, u: Unit, t: Unit) -> None:
        d = 1 - i
        a_ap, t_ap = self.ap(u), self.ap(t)
        if u.pilot == "ST04-010":  # Kira: chosen enemy Unit AP-2 during this battle
            t_ap = max(0, t_ap - 2)
        if u.first_strike_turn == self.turn or self.keyword(u, "First Strike"):
            t.dmg += a_ap
            if self.hp(t) > 0:
                u.dmg += t_ap
        else:
            t.dmg += a_ap
            u.dmg += t_ap
        if self.hp(t) <= 0:
            self.leave(d, t)
            effect(self, i, u.no, "kill", unit=u)
            if self.keyword(u, "Breach"):
                self.hit_shield_area(i, self.keyword(u, "Breach"), effect_dmg=True)
            if u.draw_turn == self.turn:
                self.draw(i)
        if self.hp(u) <= 0:
            self.leave(i, u)

    # -------------------------------------------------------------- turn loop
    def take_turn(self) -> None:
        i = self.active
        P = self.p[i]
        self.turn += 1
        for u in P.units:
            u.rested = False
        self.draw(i)
        if self.winner is not None:
            return
        if P.res_left:
            P.res += 1
            P.res_left -= 1
        P.avail = P.res + P.ex
        for _ in range(2):  # play, attack, then use what the attacks freed or drew
            self.play_cards(i)
            if self.winner is None:
                self.attacks(i)
        if P.ex and P.avail < P.ex:  # spent more than the normal Resources: the EX Resource paid and leaves
            P.ex = 0
        for u in P.units:
            rep = self.keyword(u, "Repair")
            if rep:
                u.dmg = max(0, u.dmg - rep)
        while len(P.hand) > HAND_LIMIT:
            self.discard_worst(i)
        self.active = 1 - i

    def play(self, max_turns: int = MAX_TURNS) -> int | None:
        while self.winner is None and self.turn < max_turns:
            self.take_turn()
        return self.winner


def links(unit_card: dict, pilot_no: str, pilot_card: dict) -> bool:
    names = [pilot_card.get("name", "")] + (["Mu La Flaga"] if pilot_no == "GD06-092" else [])
    traits = pilot_card.get("traits") or []
    for cond in unit_card.get("link") or []:
        cond = cond.strip()
        if cond.startswith("(") and cond.strip("()") in traits:
            return True
        if any(cond and cond in n for n in names):
            return True
    return False


# ---------------------------------------------------------------- card effects
# Each entry: card no -> {event: fn(game, owner, unit=..., target=..., check=...)}.
# "main" handlers with check=True return whether the AI should play the Command now.
EFFECTS: dict[str, dict] = {}
# Cards whose text is only keywords already handled by the engine (Blocker, Breach, Repair, ...).
KEYWORD_ONLY = {"GD01-086", "GD02-079", "GD04-077", "GD05-005", "GD01-030",
                "GD05-016"}  # Murasame: High-Maneuver on Orb deploy, handled in Game.deploy_unit


def on(no, event):
    def deco(fn):
        EFFECTS.setdefault(no, {})[event] = fn
        return fn
    return deco


def effect(g: Game, owner: int, no: str | None, event: str, **kw):
    fn = EFFECTS.get(no or "", {}).get(event)
    if fn is None:
        return False if kw.get("check") else None
    return fn(g, owner, **kw)


def coverage(deck: list[str], cards: dict) -> float:
    """Share of card copies whose text is fully modelled (no text, keyword-only, or coded)."""
    if not deck:
        return 1.0
    ok = sum(1 for no in deck if not cards.get(no, {}).get("has_effect") or no in EFFECTS or no in KEYWORD_ONLY)
    return ok / len(deck)


def _draw_cmd(n_draw, n_discard=0, max_hand=5):
    def fn(g, owner, check=False, **kw):
        if check:
            return len(g.p[owner].hand) <= max_hand
        g.draw(owner, n_draw)
        if n_discard:
            g.discard_worst(owner, n_discard)
    return fn


def _shield_to_hand(g, owner, **kw):
    P = g.p[owner]
    if P.shields:
        P.hand.append(P.shields.pop())


def _burst_main(no):
    def fn(g, owner, **kw):
        if effect(g, owner, no, "main", check=True):
            effect(g, owner, no, "main")
        g.p[owner].trash.append(no)
        return True
    return fn


def _burst_to_hand(no):
    def fn(g, owner, **kw):
        g.p[owner].hand.append(no)
        return True
    return fn


# --- Bases: deploy -> 1 Shield to hand; Burst -> deploy (default path)
for _b in ("GD01-128", "GD05-123", "GD02-129", "ST11-016", "GD02-126"):
    on(_b, "deploy")(_shield_to_hand)


@on("ST11-016", "deploy")
def _mad_angler(g, owner, **kw):
    _shield_to_hand(g, owner)
    if len(g.p[1 - owner].units) >= 4:
        g.effect_damage(owner, 2, lambda u: u.rested)


@on("GD02-126", "destroyed")
def _shuji(g, owner, **kw):
    g.effect_damage(owner, 1, lambda u: (u.c.get("lv") or 0) <= 4)


# --- Commands
on("GD05-111", "main")(_draw_cmd(2, 0, max_hand=4))
EFFECTS["GD05-111"]["main"] = lambda g, o, check=False, **kw: (
    (2 <= len(g.p[o].hand) <= 4) if check else (g.discard_worst(o, 1), g.draw(o, 2)))
on("GD01-118", "main")(_draw_cmd(2, 1, max_hand=6))
on("GD01-100", "main")(_draw_cmd(2, 0, max_hand=5))


@on("GD05-110", "main")
def _darkness_finger(g, owner, check=False, **kw):
    if check:
        return bool(g.p[1 - owner].units)
    g.effect_damage(owner, 2)  # no-op when there is no target
    if any(u.name_has("Master Gundam") for u in g.p[owner].units):
        g.draw(owner)


on("GD05-110", "burst")(_burst_main("GD05-110"))


@on("ST01-014", "main")
def _unforeseen(g, owner, check=False, **kw):
    # Used to let an attacker kill a rested enemy Unit and survive (AP-3 this turn).
    P, O = g.p[owner], g.p[1 - owner]
    ready = [u for u in P.units if not u.rested and (u.turn < g.turn or g.linked(u))]
    for t in sorted(O.units, key=lambda x: -(x.c.get("cost") or 0)):
        if t.rested and any(g.hp(t) <= g.ap(u) and g.ap(t) - 3 < g.hp(u) <= g.ap(t) for u in ready):
            if check:
                return True
            t.ap_mod[g.turn] = t.ap_mod.get(g.turn, 0) - 3
            return True
    return False


on("ST01-014", "burst")(lambda g, o, **kw: (g.p[o].trash.append("ST01-014"), True)[1])


@on("GD05-120", "main")
def _shining_finger(g, owner, check=False, **kw):
    P = g.p[owner]
    ready = [u for u in P.units if not u.rested and (u.turn < g.turn or g.linked(u))]
    t = g.best_enemy(owner, lambda x: not x.rested and g.hp(x) <= 4
                     and any(g.hp(x) <= g.ap(u) for u in ready))
    if check:
        return t is not None
    if t:
        t.rested = True
    for u in P.units:
        if u.name_has("Shining Gundam"):
            u.first_strike_turn = g.turn
            break


on("GD05-120", "burst")(_burst_to_hand("GD05-120"))


@on("GD05-121", "main")
def _cyclone_punch(g, owner, check=False, **kw):
    t = g.best_enemy(owner, lambda x: True)
    if check:
        return t is not None
    if t:
        t.ap_mod[g.turn] = t.ap_mod.get(g.turn, 0) - 2


@on("GD05-121", "after_main")
def _cyclone_pair(g, owner, **kw):
    P = g.p[owner]
    host = next((u for u in P.units if not u.pilot and "MF" in (u.c.get("traits") or [])), None)
    if host and "GD05-121" in P.trash:
        P.trash.remove("GD05-121")
        host.pilot = "GD05-121"


# --- our list: BR Strike Freedom / Akatsuki
@on("GD05-015", "deploy")
def _m1_shrike(g, owner, **kw):
    g.effect_damage(owner, 1, lambda u: u.rested)


@on("GD06-041", "deploy")
def _neo_windam(g, owner, **kw):
    g.effect_damage(owner, 1, lambda u: g.ap(u) <= 5)


@on("GD05-003", "destroyed")
def _waldfeld(g, owner, **kw):
    if any(u.pilot and "Orb" in (g.card(u.pilot).get("traits") or []) for u in g.p[owner].units):
        g.draw(owner)


@on("GD05-002", "deploy")
def _sf_deploy(g, owner, unit=None, **kw):
    for u in sorted(g.p[owner].units, key=lambda x: -g.ap(x))[:2]:
        u.draw_turn = g.turn


@on("GD05-002", "attack")
def _sf_attack(g, owner, unit=None, **kw):
    P, O = g.p[owner], g.p[1 - owner]
    if unit.pilot and len(P.hand) >= 4 and O.units:
        g.discard_worst(owner, 2)
        t = min(O.units, key=lambda x: x.c.get("lv") or 0)
        g.leave(1 - owner, t, where="deck")


@on("GD06-005", "attack")
def _akatsuki(g, owner, **kw):
    t = g.best_enemy(owner, lambda x: x.dmg > 0 and (x.c.get("lv") or 0) <= 5)
    if t:
        g.leave(1 - owner, t, where="hand")


@on("GD06-092", "paired")
def _neo_pilot(g, owner, unit=None, **kw):
    if {"Phantom Pain", "Orb"} & set(unit.c.get("traits") or []):
        g.effect_damage(owner, 1, lambda x: g.ap(x) <= g.ap(unit))


@on("GD06-082", "paired")
def _athrun(g, owner, **kw):
    g.effect_damage(owner, 1, lambda x: x.rested)


@on("GD05-081", "linked")
def _kira_seed(g, owner, unit=None, **kw):
    if {"Orb", "Triple Ship Alliance"} & set(unit.c.get("traits") or []):
        g.draw(owner)


# --- Blue-White Strike Freedom
@on("ST04-001", "paired")
def _aile_strike(g, owner, unit=None, **kw):
    if (g.card(unit.pilot).get("lv") or 0) >= 4:
        t = g.best_enemy(owner, lambda x: g.hp(x) <= 4)
        if t:
            g.leave(1 - owner, t, where="hand")


@on("GD01-073", "attack")
def _sword_strike(g, owner, unit=None, **kw):
    if g.linked(unit):
        t = g.best_enemy(owner, lambda x: g.hp(x) <= 2)
        if t:
            g.leave(1 - owner, t, where="hand")


@on("GD01-066", "deploy")
def _justice(g, owner, **kw):
    g.deploy_unit(owner, "TOKEN-FATUM", token={"no": "TOKEN-FATUM", "name": "Fatum-00", "type": "UNIT", "ap": 2,
                                                 "hp": 2, "keywords": ["Blocker"],
                                                 "traits": ["Triple Ship Alliance"]})


EFFECTS["ST04-010"] = {}  # Kira (SEED): AP-2 on the battled Unit, handled in Game.battle
EFFECTS["GD04-068"] = {}  # Silver Bullet: effect damage -3, handled in Game.effect_damage
EFFECTS["GD02-129"] = {"deploy": _shield_to_hand}  # Argama: no enemy effect damage, in hit_shield_area

# --- Red-White Master Gundam
@on("GD05-033", "attack")
def _master_gundam(g, owner, **kw):
    P = g.p[owner]
    sm = [c for c in P.trash if "Special Move" in (g.card(c).get("traits") or [])]
    if len(sm) >= 2:
        for c in sm[:2]:
            P.trash.remove(c)
        g.hit_shield_area(owner, 5, effect_dmg=True)


@on("GD05-066", "deploy")
def _shining_deploy(g, owner, **kw):
    P = g.p[owner]
    mf = [c for c in P.trash if g.card(c).get("type") == "UNIT" and "MF" in (g.card(c).get("traits") or [])]
    sm = [c for c in P.trash if g.card(c).get("type") == "COMMAND" and "Special Move" in (g.card(c).get("traits") or [])]
    if len(mf) >= 2 and sm:
        for c in mf[:2]:
            P.trash.remove(c)
        P.trash.remove(sm[0])
        P.hand.append(sm[0])


@on("GD05-066", "attack")
def _shining_attack(g, owner, unit=None, **kw):
    P = g.p[owner]
    if unit.attacked_once != g.turn and P.avail < P.res + P.ex:
        unit.attacked_once = g.turn
        P.avail += 1


@on("GD05-097", "paired")
def _domon(g, owner, **kw):
    P = g.p[owner]
    g.draw(owner)
    out = g.discard_worst(owner, 1, prefer=lambda c: "Special Move" in (g.card(c).get("traits") or [])
                          and effect(g, owner, c, "main", check=True))
    if out and "Special Move" in (g.card(out[0]).get("traits") or []) and effect(g, owner, out[0], "main", check=True):
        effect(g, owner, out[0], "main")
        P.special_turn = g.turn


@on("GD05-069", "kill")
def _maxter(g, owner, **kw):
    P = g.p[owner]
    top = P.deck[-4:]
    pick = next((c for c in reversed(top) if "Special Move" in (g.card(c).get("traits") or [])
                 and g.card(c).get("type") == "COMMAND"), None)
    if pick:
        P.deck.remove(pick)
        P.hand.append(pick)
        rest = [c for c in top if c != pick]
        for c in rest:
            P.deck.remove(c)
        g.rnd.shuffle(rest)
        P.deck[:0] = rest


@on("GD05-072", "linked")
def _rising(g, owner, **kw):
    t = g.best_enemy(owner, lambda x: not x.rested and g.hp(x) <= 4)
    if t:
        t.rested = True


@on("GD05-089", "attack")
def _master_asia(g, owner, unit=None, **kw):
    if g.linked(unit) and g.p[owner].special_turn == g.turn:
        g.effect_damage(owner, 2)


# ---------------------------------------------------------------- running games
def expand(main: dict) -> list[str]:
    return [no for no, n in main.items() for _ in range(n)]


def opponent_pools(cards: dict, prefixes: list[str] | None, since: str, top: int) -> dict[str, dict]:
    """{archetype: {"share": float, "decks": [list of card nos]}} from tournament decklists since `since`."""
    groups: dict[str, list[list[str]]] = {}
    total = 0
    for d in load_decklists(cards, since, "tournament"):  # same lists and duplicate rule as the meta tools
        if any(no not in cards for no in d["main"]):
            continue
        total += 1
        groups.setdefault(archetypes.signature(d, cards), []).append(expand(d["main"]))
    if prefixes:
        wanted = [p.replace("|", "/") for p in prefixes]  # tables print "|" as "/"
        keep = {k: v for k, v in groups.items() if any(k.replace("|", "/").startswith(p) for p in wanted)}
    else:
        keep = dict(sorted(groups.items(), key=lambda kv: -len(kv[1]))[:top])
    return {k: {"share": len(v) / total if total else 0.0, "decks": v} for k, v in keep.items()}


def game_seed(base: int, idx: int) -> int:
    return (base * 1_000_003 + idx * 7919) & 0xFFFFFFFF


def play_one(deck: list[str], pools: dict, cards: dict, seed: int, a_first: bool,
             arche: str | None = None) -> tuple[str, float]:
    """One game vs an opponent drawn from `pools` (by share unless `arche` is given). Returns (arche, score)."""
    rnd = random.Random(seed)
    names = sorted(pools)
    if arche is None:
        arche = rnd.choices(names, weights=[pools[n]["share"] for n in names])[0]
    opp = rnd.choice(pools[arche]["decks"])
    g = Game(cards, rnd)
    g.setup(deck, opp, a_first)
    w = g.play()
    return arche, (1.0 if w == 0 else 0.5 if w is None else 0.0)


def matchups(deck: list[str], pools: dict, cards: dict, games: int, seed: int) -> dict:
    out = {}
    for k, name in enumerate(sorted(pools)):
        row = {}
        for first in (True, False):
            scores = [play_one(deck, pools, cards, game_seed(seed + k * 2 + (0 if first else 1), j), first, name)[1]
                      for j in range(games)]
            wins = sum(1 for s in scores if s == 1.0)
            draws = sum(1 for s in scores if s == 0.5)
            lo, hi = deck_math.wilson_ci(wins, games)
            row["first" if first else "second"] = {"win": round(wins / games, 3), "ci": [round(lo, 3), round(hi, 3)],
                                                   "draws": draws, "games": games}
        out[name] = {"share": round(pools[name]["share"], 3), "coverage": round(
            sum(coverage(d, cards) for d in pools[name]["decks"]) / len(pools[name]["decks"]), 3), **row}
    tot = sum(v["share"] for v in out.values()) or 1.0
    out_w = sum(v["share"] / tot * (v["first"]["win"] + v["second"]["win"]) / 2 for v in out.values())
    return {"matchups": out, "meta_weighted_win": round(out_w, 3)}


def main() -> int:
    common.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck")
    ap.add_argument("--vs", action="append", help="archetype prefix, e.g. 'Blue-White | GD05-002' (repeatable)")
    ap.add_argument("--top", type=int, default=2, help="with no --vs: the N largest archetypes")
    ap.add_argument("--since", help="decklists from this date (default: format.json latest_set release)")
    ap.add_argument("--games", type=int, default=500, help="games per archetype per seat")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    path = Path(args.deck)
    if not path.exists():
        print(f"No such file: {path}", file=sys.stderr)
        return 2
    cards, fmt = common.load_cards(), common.load_format()
    deck = common.read_deck(path, cards)
    size, have = fmt["deck"]["main_size"], sum(deck["main"].values())
    unknown = sorted(no for no in deck["main"] if no not in cards) + deck["unknown"]
    if have != size or unknown:
        print(f"Cannot simulate: {have} main cards (need {size})"
              + (f"; unknown: {', '.join(x.strip() for x in unknown)}" if unknown else "") + ". Run deck_check.py first.", file=sys.stderr)
        return 2
    since = args.since or fmt.get("latest_set", {}).get("release") or fmt.get("stale_before", "")
    pools = opponent_pools(cards, args.vs, since, args.top)
    if not pools:
        print("No opponent decklists match; check --vs / --since", file=sys.stderr)
        return 2
    main_list = expand(deck["main"])
    res = matchups(main_list, pools, cards, args.games, args.seed)
    out = {"deck": str(path), "since": since, "seed": args.seed, "coverage_deck": round(coverage(main_list, cards), 3),
           "rules": RULES, "assumptions": ASSUMPTIONS, **res}
    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    print(f"Deck: {path} | opponents: tournament lists since {since} | {args.games} games per seat | seed {args.seed}")
    print(f"Effect coverage, your deck: {out['coverage_deck']:.0%}")
    rows = []
    for name, v in res["matchups"].items():
        rows.append({"archetype": name, "share": f"{v['share']:.0%}", "coverage": f"{v['coverage']:.0%}",
                     "first": f"{v['first']['win']:.3f} ({v['first']['ci'][0]:.3f}-{v['first']['ci'][1]:.3f})",
                     "second": f"{v['second']['win']:.3f} ({v['second']['ci'][0]:.3f}-{v['second']['ci'][1]:.3f})"})
    print(common.table(rows, ["archetype", "share", "coverage", "first", "second"]))
    print(f"Meta-weighted win (over these archetypes, both seats): {res['meta_weighted_win']:.3f}")
    print("\nAssumptions still open: " + "; ".join(ASSUMPTIONS))
    print("Greedy AI on both sides: compare decks under the same model; these are not real win rates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
