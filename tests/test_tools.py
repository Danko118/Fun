import unittest
from unittest.mock import AsyncMock

from pydantic import ValidationError

from app.games import GamePlugin
from app.models import GameManifest, StartGameRequest
from app.sessions import SessionManager
from examples.dice.game import Game


class Tools(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.s = SessionManager().create("A")
        self.pid = self.s.host_player_id
        await self.s.connect(self.s.players[self.pid], AsyncMock())
        self.addAsyncCleanup(self.s.end)
        self.manifest = dict(id="tool", name="Test", version="1", kind="tool", api_version=1,
                             min_players=1, max_players=1)

    def test_manifest(self):
        with self.assertRaises(ValidationError):
            GameManifest(**{**self.manifest, "api_version": 0})
        with self.assertRaises(ValidationError):
            GameManifest(**{**self.manifest, "kind": "other"})

    async def test_close_from_module(self):
        class Tool(Game):
            def handle_action(self, pid, payload, ctx):
                ctx.finish_tool()

            def get_results(self, ctx):
                raise AssertionError("Tool must not calculate results")

            def stop(self, ctx):
                self.stopped = True

        await self.s.start_game(GamePlugin("tool", self.manifest, Tool))
        tool = self.s.active_game
        await self.s.handle_game_action(self.pid, {})
        self.assertTrue(tool.stopped)
        self.assertIsNone(self.s.match)
        self.assertFalse(self.s.results)
        self.assertEqual(self.s.scores[self.pid], 0)

    async def test_tool_cannot_award_points(self):
        class Invalid(Game):
            def handle_action(self, pid, payload, ctx):
                ctx.add_score(pid, 100)

        await self.s.start_game(GamePlugin("tool", self.manifest, Invalid), StartGameRequest())
        with self.assertRaises(ValueError):
            await self.s.handle_game_action(self.pid, {})
        self.assertIsNone(self.s.match)
        self.assertEqual(self.s.scores[self.pid], 0)
        self.assertFalse(self.s.results)
