"""Exercise the rules of isolated test modules without running a browser."""
import unittest
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace


class ScenarioRules(unittest.TestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(players=dict.fromkeys("abcd"), set_timer=lambda seconds: None)

    def start(self, name):
        path = Path(__file__).parent / "scenarios" / name / "game.py"
        self.game = run_path(str(path))["Game"]()
        self.game.start(self.ctx)
        return self.game

    def act(self, pid, **payload):
        self.game.handle_action(pid, payload, self.ctx)

    def test_vote_once(self):
        g = self.start("ballot")
        self.assertRaises(ValueError, self.act, "a", vote=False)
        self.act("a", vote=0)
        self.assertRaises(ValueError, self.act, "a", vote=1)
        self.assertIsNone(g.public_state(self.ctx)["tally"])
        self.assertEqual(g.private_state("a", self.ctx)["my_vote"], 0)

    def test_no_early_reveal(self):
        g = self.start("hands")
        self.assertRaises(ValueError, self.act, "b", finish=True)
        self.assertRaises(ValueError, self.act, "b", card=-1)
        self.act("a", card=1)
        self.assertRaises(ValueError, self.act, "a", card=0)
        self.assertEqual(g.public_state(self.ctx)["cards"], [])
        g.on_timeout(self.ctx)
        self.assertEqual(g.get_results(self.ctx)["winners"], ["a"])

    def test_role_votes(self):
        g = self.start("roles")
        self.assertRaises(ValueError, self.act, "a", target="absent")
        self.act("a", target="b")
        self.assertRaises(ValueError, self.act, "a", target="c")
        g.on_timeout(self.ctx)
        self.assertEqual(g.get_results(self.ctx)["winners"], [g.spy])

    def test_drawing_limits(self):
        g = self.start("sketch")
        self.assertRaises(ValueError, self.act, "b", stroke=[[0, 0]])
        for stroke in ([], [[0, 2]], [[True, 1]], [[0, 0]] * 2049):
            self.assertRaises(ValueError, self.act, "a", stroke=stroke)
        for _ in range(4):
            self.act("a", stroke=[[0, 0]] * 2048)
        self.assertRaises(ValueError, self.act, "a", stroke=[[0, 0]])
        self.assertEqual(len(g.public_state(self.ctx)["strokes"]), 4)

    def test_relay_turn_order(self):
        g = self.start("relay")
        baton = {"pass": True}
        self.assertRaises(ValueError, self.act, "c", **baton)
        self.act("b", **baton)
        self.assertRaises(ValueError, self.act, "b", **baton)
        self.assertIsNone(g.get_results(self.ctx))
        self.act("d", **baton)
        self.assertEqual(g.get_results(self.ctx)["winners"], ["b", "d"])
