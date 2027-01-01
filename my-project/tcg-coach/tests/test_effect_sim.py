"""Tests for tools/effect_sim.py and deck_optimize --model effects (synthetic cards, no knowledge base)."""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import deck_math  # noqa: E402
import deck_optimize  # noqa: E402
import effect_sim  # noqa: E402
from effect_sim import Game, Unit  # noqa: E402


def unit(no, lv=2, cost=1, ap=2, hp=2, link=(), keywords=(), traits=(), effect=False):
    return {"no": no, "name": no, "type": "UNIT", "lv": lv, "cost": cost, "ap": ap, "hp": hp, "link": list(link),
            "keywords": list(keywords), "traits": list(traits), "has_effect": effect, "triggers": []}


def pilot(no, name, ap=2, hp=1, lv=1, cost=1):
    return {"no": no, "name": name, "type": "PILOT", "lv": lv, "cost": cost, "ap": ap, "hp": hp, "link": [],
            "keywords": [], "traits": [], "has_effect": True, "triggers": ["Burst"]}


CARDS = {
    "U1": unit("U1"),
    "BIG": unit("BIG", lv=4, cost=3, ap=5, hp=5, link=["Hero"]),
    "BR": unit("BR", ap=4, hp=4, keywords=["Breach 3"]),
    "BLK": unit("BLK", ap=1, hp=5, keywords=["Blocker"]),
    "P1": pilot("P1", "Hero Pilot", ap=2, hp=2),
    "FX": unit("FX", effect=True),
    "GD02-129": {"no": "GD02-129", "name": "Argama", "type": "BASE", "lv": 1, "cost": 1, "hp": 5,
                 "traits": [], "has_effect": True, "triggers": ["Burst", "Deploy"]},
}


def bare_game():
    g = Game(CARDS, random.Random(1))
    for P in g.p:
        P.base = None
        P.shields = ["U1"] * 6
        P.deck = ["U1"] * 20
    g.turn = 3
    g.active = 0
    return g


class TestUnitStats(unittest.TestCase):
    def test_pilot_modifiers_add_to_unit(self):
        g = bare_game()
        u = Unit("BIG", CARDS["BIG"], 1)
        u.pilot = "P1"
        self.assertEqual((g.ap(u), g.hp(u)), (7, 7))

    def test_link_by_name_part(self):
        self.assertTrue(effect_sim.links(CARDS["BIG"], "P1", CARDS["P1"]))
        self.assertFalse(effect_sim.links(CARDS["U1"], "P1", CARDS["P1"]))

    def test_neo_lorrnoke_counts_as_mu(self):
        akatsuki = unit("AK", link=["Mu La Flaga"])
        self.assertTrue(effect_sim.links(akatsuki, "GD06-092", pilot("GD06-092", "Neo Lorrnoke")))


class TestAttacks(unittest.TestCase):
    def test_unlinked_unit_cannot_attack_on_deploy_turn(self):
        g = bare_game()
        g.p[0].units = [Unit("U1", CARDS["U1"], g.turn)]
        g.attacks(0)
        self.assertEqual(len(g.p[1].shields), 6)

    def test_linked_unit_attacks_on_deploy_turn(self):
        g = bare_game()
        u = Unit("BIG", CARDS["BIG"], g.turn)
        u.pilot = "P1"
        g.p[0].units = [u]
        g.attacks(0)
        self.assertEqual(len(g.p[1].shields), 5)

    def test_base_takes_hits_first_and_damage_does_not_carry(self):
        g = bare_game()
        g.p[1].base = {"no": "EX", "hp": 3}
        g.p[0].units = [Unit("BIG", CARDS["BIG"], 1)]
        g.attacks(0)
        self.assertIsNone(g.p[1].base)
        self.assertEqual(len(g.p[1].shields), 6)

    def test_win_with_no_shields_and_no_base(self):
        g = bare_game()
        g.p[1].shields = []
        g.p[0].units = [Unit("U1", CARDS["U1"], 1)]
        g.attacks(0)
        self.assertEqual(g.winner, 0)

    def test_blocker_redirects_lethal_attack(self):
        g = bare_game()
        g.p[1].shields = []
        g.p[1].units = [Unit("BLK", CARDS["BLK"], 1)]
        g.p[0].units = [Unit("U1", CARDS["U1"], 1)]
        g.attacks(0)
        self.assertIsNone(g.winner)

    def test_breach_on_kill_hits_first_shield_area_card(self):
        g = bare_game()
        t = Unit("U1", CARDS["U1"], 1)
        t.rested = True
        g.p[1].units = [t]
        g.p[0].units = [Unit("BR", CARDS["BR"], 1)]
        g.attacks(0)
        self.assertEqual(g.p[1].units, [])
        self.assertEqual(len(g.p[1].shields), 5)

    def test_argama_ignores_breach_effect_damage(self):
        g = bare_game()
        g.p[1].base = {"no": "GD02-129", "hp": 5}
        self.assertFalse(g.hit_shield_area(0, 3, effect_dmg=True))
        self.assertEqual(g.p[1].base["hp"], 5)


class TestTurnAndCoverage(unittest.TestCase):
    def test_ex_resource_leaves_after_use(self):
        g = bare_game()
        P = g.p[0]
        P.deck = ["ZZ"] * 20  # unknown card = blank, never playable
        P.hand = ["BIG"]
        P.res, P.res_left, P.ex = 2, 8, 1
        g.take_turn()  # 3 Resources + EX; BIG costs 3 -> paid by normal Resources, EX stays
        self.assertEqual(P.ex, 1)
        P.hand, P.units = ["BIG", "BIG", "BIG"], []
        g.active = 0
        P.res, P.res_left = 7, 3  # next turn 8 Resources + EX = 9; three BIG cost 9 -> EX pays and leaves
        g.take_turn()
        self.assertEqual(P.ex, 0)

    def test_coverage_counts_uncoded_effect_cards(self):
        self.assertEqual(effect_sim.coverage(["U1", "FX"], CARDS), 0.5)

    def test_full_game_is_deterministic(self):
        deck = ["U1"] * 30 + ["BIG"] * 10 + ["P1"] * 10
        a = effect_sim.play_one(deck, {"X": {"share": 1.0, "decks": [deck]}}, CARDS, 11, True)
        b = effect_sim.play_one(deck, {"X": {"share": 1.0, "decks": [deck]}}, CARDS, 11, True)
        self.assertEqual(a, b)
        self.assertIn(a[1], (0.0, 0.5, 1.0))


class TestCommandsAndInput(unittest.TestCase):
    def test_second_copy_of_a_command_reaches_the_trash(self):
        # GD01-118 draws, so it can draw another copy of itself
        cmd = {"no": "GD01-118", "name": "C", "type": "COMMAND", "lv": 1, "cost": 1, "ap": None, "hp": None, "link": [],
               "keywords": [], "traits": [], "has_effect": True, "triggers": []}
        for hand, trash, deck in ((2, 1, 0), (1, 0, 3), (3, 0, 5)):
            g = Game({**CARDS, "GD01-118": cmd}, random.Random(1))
            P = g.p[0]
            P.deck, P.hand = ["U1"] * 20 + ["GD01-118"] * deck, ["GD01-118"] * hand
            P.trash, P.shields = ["GD01-118"] * trash, ["U1"] * 6
            g.p[1].deck, g.p[1].shields = ["U1"] * 20, ["U1"] * 6
            P.res = P.avail = 5
            g.turn, g.active = 3, 0
            g.play_cards(0)
            self.assertLess(P.avail, 5)
            self.assertEqual((P.hand + P.trash + P.deck).count("GD01-118"), hand + trash + deck)

    def test_vs_accepts_the_name_as_tables_print_it(self):
        saved = effect_sim.load_decklists
        effect_sim.load_decklists = lambda cards, since, kind: [{"main": {"BIG": 50}}]
        try:
            cards = {"BIG": {**CARDS["BIG"], "color": "Blue"}}
            for text in ("Blue | BIG", "Blue / BIG"):
                self.assertEqual(len(effect_sim.opponent_pools(cards, [text], "", 2)), 1, text)
        finally:
            effect_sim.load_decklists = saved


class TestEffectScorer(unittest.TestCase):
    def test_paired_scores_in_range_and_repeatable(self):
        deck = {"U1": 30, "BIG": 10, "P1": 10}
        pools = {"X": {"share": 1.0, "decks": [effect_sim.expand(deck)]}}
        sc = deck_optimize.EffectScorer(CARDS, pools)
        rand = deck_math.shuffles(6, 50, 3)
        s1, s2 = sc.per_game(deck, rand), sc.per_game(deck, rand)
        self.assertEqual(s1, s2)
        self.assertTrue(all(x in (0.0, 0.5, 1.0) for x in s1))
        self.assertEqual(set(sc.breakdown(deck, rand)), {"first", "second"})


if __name__ == "__main__":
    unittest.main()
