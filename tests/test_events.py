import json
import unittest

from app.main import dispatch
from unittest.mock import AsyncMock

from app.games import GamePlugin
from app.models import ActionMessage, JoinSessionRequest
from app.sessions import SessionManager
from examples.example.game import Game


class Rounds(Game):
    def start(self, ctx):
        self.events = []
        self.turn = 0

    async def on_player_event(self, pid, event, ctx):
        self.events.append((pid, event, pid in ctx.players))
        if event == "disconnected":
            ctx.set_timer(60)
        elif event == "reconnected":
            ctx.set_timer(None)

    def on_timeout(self, ctx):
        pass

    def handle_action(self, pid, payload, ctx):
        self.turn += 1

    def public_state(self, ctx):
        return {"phase_id": str(self.turn), "events": len(self.events)}

    def private_state(self, pid, ctx):
        return {}

    def get_results(self, ctx):
        return None


class EventTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        s = self.s = SessionManager().create("A")
        self.host = s.host_player_id
        self.guest, _ = s.join(JoinSessionRequest(display_name="B"))
        await s.connect(s.players[self.host], AsyncMock())
        await s.connect(self.guest, AsyncMock())
        await s.start_game(GamePlugin("rounds", {"min_players": 1, "max_players": 4,
                                               "api_version": 1, "phase_guard": True}, Rounds))
        self.game = s.active_game
        self.addAsyncCleanup(s.end)

    async def test_disconnect_resume_and_leave(self):
        s, pid = self.s, self.guest.id
        old = s.connections[pid]
        new = AsyncMock()
        await s.connect(self.guest, new)
        await s.disconnect(pid, old)
        self.assertEqual(self.game.events, [])
        await s.disconnect(pid, new)
        self.assertIsNotNone(s.timer)
        back = AsyncMock()
        await s.connect(self.guest, back)
        self.assertIsNone(s.timer)
        first = back.send_json.call_args_list[0].args[0]
        self.assertEqual(first["payload"]["game_state"]["events"], 2)
        await s.kick(pid, voluntary=True)
        await s.disconnect(pid, back)
        self.assertEqual(self.game.events, [(pid, "disconnected", True),
                                           (pid, "reconnected", True), (pid, "left", False)])
        self.assertEqual(s.display_state["events"], 3)

    async def test_kick_and_hook_failure(self):
        await self.s.kick(self.guest.id)
        self.assertEqual(self.game.events, [(self.guest.id, "kicked", False)])
        self.game.on_player_event = AsyncMock(side_effect=RuntimeError())
        await self.s.disconnect(self.host, self.s.connections[self.host])
        self.assertIsNone(self.s.match)
        self.assertEqual(self.s.results, [])

    async def test_guard_cannot_be_bypassed_by_legacy_message(self):
        ws = self.s.connections[self.host]
        async def submit(**fields):
            frame = {"text": json.dumps({"type": "game.action", **fields})}
            await dispatch(self.s, self.host, ws, frame)
            return ws.send_json.call_args.args[0]
        self.assertEqual((await submit())["type"], "error")
        self.assertEqual((await submit(phase_id="0"))["type"], "error")
        self.assertEqual((await submit(action_id="a", phase_id="0"))["payload"]["code"], "wrong_match")
        self.assertEqual(self.game.turn, 0)
        receipt = await submit(action_id="a", phase_id="0", match_id=self.s.match["match_id"])
        self.assertEqual(receipt["payload"]["code"], "accepted")
        self.assertEqual(self.game.turn, 1)

    async def test_guard_and_limits(self):
        s = self.s
        async def send(key, phase=None):
            m = ActionMessage(type="game.action", match_id=s.match["match_id"],
                              action_id=key, phase_id=phase)
            return await s.tracked_action(self.host, m)
        self.assertEqual(await send("missing"), ("phase_required", False))
        self.assertEqual(await send("a", "0"), ("accepted", False))
        self.assertEqual(await send("b", "0"), ("stale_phase", False))
        self.assertEqual(await send("a", "0"), ("accepted", True))
        s.receipt_count = 65536
        self.assertEqual(await send("c", "1"), ("action_limit", False))
        self.assertEqual(await send("a", "0"), ("accepted", True))
        self.assertEqual(self.game.turn, 1)
