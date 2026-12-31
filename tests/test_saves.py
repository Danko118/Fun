import base64
import json
import unittest
import zlib
from unittest.mock import patch

from fastapi import HTTPException

from app import saves
from app.models import JoinSessionRequest
from app.sessions import SessionManager


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.manager = SessionManager()
        session = self.manager.create("A")
        self.guest, _ = session.join(JoinSessionRequest(display_name="B"))
        self.data = saves.export_session(session)["data"]
        self.archive = saves.decode(self.data)

    def test_invalid_archive(self):
        raw = self.archive.model_dump(mode="json")
        for changed in [{"format_version": 2}, {"admin_token": "secret"},
                        {"players": []}, {"players": raw["players"] * 2},
                        {"host_id": "not-an-id"}]:
            packed = zlib.compress(json.dumps({**raw, **changed}).encode())
            with self.assertRaises(HTTPException):
                saves.decode("FUN1." + base64.urlsafe_b64encode(packed).decode())
        extra_stream = base64.urlsafe_b64decode(self.data[5:]) + zlib.compress(b"extra")
        for data in ["FUN1." + base64.urlsafe_b64encode(extra_stream).decode(),
                     "FUN1." + "a" * saves.MAX_TEXT, "FUN2.invalid", "FUN1.!", self.data[:-5],
                     "FUN1." + base64.urlsafe_b64encode(zlib.compress(b"x" * (saves.LIMIT+1))).decode()]:
            with self.assertRaises(HTTPException):
                saves.decode(data)

    def test_ticket_expiry_and_profile_binding(self):
        session = saves.restore(self.manager, self.archive, None, {})
        pid = next(p.id for p in session.players.values() if p.reserved)
        ticket = saves.claim(session, pid)
        status = saves.ClaimStatus(player_id=pid, ticket=ticket["ticket"])
        self.assertEqual(saves.status(session, status)["status"], "pending")
        other = saves.ClaimStatus(player_id=session.host_player_id, ticket=ticket["ticket"])
        self.assertEqual(saves.status(session, other)["status"], "expired")
        with patch("app.saves.time.monotonic", return_value=float("inf")):
            self.assertEqual(saves.status(session, status)["status"], "expired")
            with self.assertRaises(HTTPException):
                saves.approve(session, saves.ApproveInput(player_id=pid, code=ticket["code"]))
        self.assertTrue(session.players[pid].reserved)

    def test_independent_restores(self):
        a, b = [saves.restore(self.manager, self.archive, None, {}) for _ in range(2)]
        self.assertTrue(a.players.keys().isdisjoint(b.players))
        self.assertNotEqual(a.admin_token, b.admin_token)
        self.assertNotEqual(a.id, b.id)
        self.assertEqual(len(saves.decode(saves.export_session(a)["data"]).players), 2)
