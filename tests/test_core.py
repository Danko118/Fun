import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from fastapi import HTTPException

from app.games import GamePlugin, GameRegistry
from app.models import JoinSessionRequest
from app.sessions import SessionManager
from examples.example.game import Game


def plugin(cls=Game, minimum=1, maximum=20):
    return GamePlugin("test", {"min_players": minimum, "max_players": maximum}, cls)


class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.s = SessionManager().create("A")
        self.pid = self.s.host_player_id
        self.ws = AsyncMock()
        await self.s.connect(self.s.players[self.pid], self.ws)

    async def test_old_disconnect(self):
        new = AsyncMock()
        await self.s.connect(self.s.players[self.pid], new)
        await self.s.disconnect(self.pid, self.ws)
        self.assertIs(self.s.connections[self.pid], new)
        self.assertTrue(self.s.players[self.pid].connected)
        await self.s.disconnect(self.pid, new)
        self.assertFalse(self.s.players[self.pid].connected)

    async def test_connected_limits_and_roster(self):
        guest, _ = self.s.join(JoinSessionRequest(display_name="B"))
        with self.assertRaises(HTTPException):
            await self.s.start_game(plugin(minimum=2))
        await self.s.connect(guest, AsyncMock())
        with self.assertRaises(HTTPException):
            await self.s.start_game(plugin(maximum=1))
        await self.s.disconnect(guest.id, self.s.connections[guest.id])
        await self.s.start_game(plugin(maximum=1))
        await self.s.connect(guest, AsyncMock())
        self.assertIsNone((await self.s.snapshot_for(guest.id))["private_state"])
        with self.assertRaises(ValueError):
            await self.s.handle_game_action(guest.id, {"action": "click"})

    async def test_context_isolated(self):
        await self.s.start_game(plugin())
        ctx = self.s.context()
        self.assertFalse(hasattr(ctx.players[self.pid], "rejoin_token"))
        ctx.players.clear()
        ctx.scores[self.pid] = 100
        self.assertIn(self.pid, self.s.players)
        self.assertEqual(self.s.scores[self.pid], 0)

    async def test_failed_start_rolls_back(self):
        class Broken(Game):
            async def start(self, ctx):
                ctx.add_score(next(iter(ctx.players)), 12)
                await ctx.broadcast({"type": "test.failed", "payload": {}})
                await asyncio.sleep(0)
                raise RuntimeError("internal detail")

        with self.assertRaises(HTTPException) as error:
            await self.s.start_game(plugin(Broken))
        self.assertNotIn("internal detail", error.exception.detail)
        self.assertNotIn("test.failed", str(self.ws.send_json.call_args_list))
        self.assertEqual(self.s.scores[self.pid], 0)
        self.assertIsNone(self.s.active_game_id)
        await self.s.start_game(plugin())

    async def test_bad_state_does_not_commit_score(self):
        class Broken(Game):
            def private_state(self, pid, ctx):
                return {"bad": object()} if self.clicks[pid] else {}

        await self.s.start_game(plugin(Broken))
        with self.assertRaises(ValueError):
            await self.s.handle_game_action(self.pid, {"action": "click"})
        self.assertIsNone(self.s.active_game)
        self.assertEqual(self.s.scores[self.pid], 0)

    async def test_stop_failure_and_end(self):
        class Broken(Game):
            def stop(self, ctx):
                raise RuntimeError()

        await self.s.start_game(plugin(Broken))
        with self.assertRaises(HTTPException):
            await self.s.stop_game()
        await self.s.start_game(plugin(Broken))
        await self.s.end()
        self.ws.close.assert_awaited_once_with(code=4003)
        self.assertFalse(self.s.connections)
        self.assertTrue(self.s.ended)

    async def test_failed_send(self):
        self.ws.send_json.side_effect = OSError()
        await self.s.broadcast({"type": "test", "payload": {}})
        self.assertFalse(self.s.connections)
        self.assertFalse(self.s.players[self.pid].connected)


class RegistryTests(unittest.TestCase):
    def test_bad_plugins_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, changes in [
                ("ok", {}), ("missing", {"version": None}), ("blank", {"name": " "}),
                ("range", {"max_players": 0}), ("reversed", {"min_players": 3}),
                ("type", {"min_players": True}), ("wrong", {"id": "other"}), ("broken", {}),
            ]:
                folder = root / name
                folder.mkdir()
                data = dict(id=name, name=name, version="1", min_players=1, max_players=2)
                data.update(changes)
                (folder / "manifest.json").write_text(json.dumps(data), encoding="utf-8")
                code = "class Game: pass" if name == "broken" else "from examples.example.game import Game"
                (folder / "game.py").write_text(code, encoding="utf-8")
            registry = GameRegistry(root)
            with self.assertLogs("app.games", level="WARNING"):
                registry.load_all()
            self.assertEqual(list(registry.plugins), ["ok"])

    def test_frontend_compatibility_and_file_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, version in (("future", 2), ("missing", 1), ("valid", 1), ("legacy", None)):
                folder = root / name
                (folder / "frontend").mkdir(parents=True)
                (folder / "assets/icons").mkdir(parents=True)
                data = dict(id=name, name=name, version="1", min_players=1, max_players=2)
                if version is not None:
                    data["frontend_api_version"] = version
                (folder / "manifest.json").write_text(json.dumps(data), encoding="utf-8")
                (folder / "game.py").write_text("from examples.example.game import Game", encoding="utf-8")
                if name == "valid":
                    for entry in ("frontend/index.js", "assets/icons/test.webp", "assets/demo.py",
                                  "frontend/secrets.json", "assets/script.js", "assets/.hidden.png"):
                        (folder / entry).touch()
            registry = GameRegistry(root)
            with self.assertLogs("app.games", level="WARNING"):
                registry.load_all()
            self.assertEqual(set(registry.plugins), {"valid", "legacy"})
            self.assertEqual(set(registry.get("valid").files), {"frontend/index.js", "assets/icons/test.webp"})
            self.assertIsNone(registry.get("legacy").public_manifest()["frontend_api_version"])
