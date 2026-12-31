import asyncio
import errno
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from app.__main__ import bind_server
from app.games import GamePlugin, GameRegistry
from app.sessions import SessionManager
from examples.example.game import Game


class PortTests(unittest.TestCase):
    @patch("app.__main__.socket.socket")
    def test_permission_and_busy(self, factory):
        sockets = [MagicMock() for _ in range(4)]
        factory.side_effect = sockets
        for sock, error in zip(sockets, [errno.EACCES, errno.EADDRINUSE, errno.EADDRINUSE]):
            sock.bind.side_effect = OSError(error, "busy")
        self.assertIs(bind_server("0.0.0.0"), sockets[-1])
        for sock, port in zip(sockets, [80, 8080, 8081, 8082]):
            sock.bind.assert_called_once_with(("0.0.0.0", port))
        for sock in sockets[:-1]:
            sock.close.assert_called_once()

    @patch("app.__main__.socket.socket")
    def test_explicit_and_unexpected_errors(self, factory):
        for port, code in [(8000, errno.EADDRINUSE), (None, errno.EADDRNOTAVAIL)]:
            factory.return_value.bind.side_effect = OSError(code, "failed")
            with self.assertRaises(OSError):
                bind_server("127.0.0.1", port)
        self.assertEqual(factory.call_count, 2)


class PackTests(unittest.TestCase):
    def test_incompatible_and_invalid_packs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "quiz"
            shutil.copytree(Path(__file__).resolve().parents[1] / "examples/quiz", folder)
            packs = folder / "environments"
            meta = packs / "math/manifest.json"
            data = json.loads(meta.read_text(encoding="utf-8"))
            data["format_version"] = 2
            meta.write_text(json.dumps(data), encoding="utf-8")
            registry = GameRegistry(root)
            with self.assertLogs("app.games", level="WARNING"):
                registry.load_all()
                self.assertEqual(list(registry.get("quiz").environments), ["world"])
                (packs / "world/data.json").write_text('{"questions":[]}', encoding="utf-8")
                registry.load_all()
                self.assertFalse(registry.plugins)


class ResultTests(unittest.IsolatedAsyncioTestCase):
    async def test_timer_cannot_cross_matches(self):
        registry = GameRegistry(Path(__file__).resolve().parents[1] / "examples")
        registry.load_all()
        session = SessionManager().create("A")
        pid = session.host_player_id
        await session.connect(session.players[pid], AsyncMock())
        await session.start_game(registry.get("quiz"))
        timer = session.timer
        await session.stop_game()
        await session.start_game(registry.get("example"))
        await asyncio.sleep(0)
        self.assertTrue(timer.cancelled())
        self.assertIsNone(session.timer)
        self.assertFalse(session.results)
        self.assertEqual(session.active_game_id, "example")

    async def test_invalid_award_rolls_back(self):
        class Broken(Game):
            def handle_action(self, pid, payload, ctx):
                pass

            def get_results(self, ctx):
                return {"points": {"outsider": 123}}

        session = SessionManager().create("A")
        pid = session.host_player_id
        await session.connect(session.players[pid], AsyncMock())
        plugin = GamePlugin("test", {"api_version": 1, "min_players": 1, "max_players": 2}, Broken)
        await session.start_game(plugin)
        with self.assertRaises(ValueError):
            await session.handle_game_action(pid, {})
        self.assertEqual(session.scores, {pid: 0})
        self.assertFalse(session.results)
        self.assertIsNone(session.active_game)
