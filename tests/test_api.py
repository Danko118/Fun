import json
import socket
import threading
import time
import unittest
from http.client import HTTPConnection

import uvicorn
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from app.main import app, games


def receive(ws, kind):
    for _ in range(20):
        msg = json.loads(ws.recv(timeout=3))
        if msg["type"] == kind:
            return msg["payload"]
    raise AssertionError(f"Missing event {kind}")


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, games, "games_dir", games.games_dir)
        games.games_dir = games.games_dir.parent / "examples"
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        cls.port = sock.getsockname()[1]
        config = uvicorn.Config(app, log_level="warning", access_log=False, ws="websockets-sansio")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()

        def shutdown():
            server.should_exit = True
            thread.join(5)
            sock.close()

        cls.addClassCleanup(shutdown)
        until = time.monotonic() + 5
        while not server.started:
            if time.monotonic() > until or not thread.is_alive():
                raise RuntimeError("Server startup failed")
            time.sleep(0.01)

    def request(self, path, body=None, status=200, admin=False, method="POST"):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json"}
        if admin:
            headers["X-Admin-Token"] = self.host["admin_token"]
        try:
            conn.request(method, self.base + path, json.dumps(body), headers)
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            return json.loads(response.read())
        finally:
            conn.close()

    def test_explicit_roster_and_observers(self):
        host, _ = self.open_ws()
        guest = self.request("/join", {"display_name": "A"})
        pid = guest["player"]["id"]
        credentials = {"player_id": pid, "rejoin_token": guest["rejoin_token"]}
        path = "/games/example/start"
        self.request(path, {"player_ids": [pid]}, 409, admin=True)
        other, _ = self.open_ws(credentials)
        self.request(path, {"player_ids": []}, 422, admin=True)
        self.request(path, {"player_ids": [pid, pid]}, 422, admin=True)
        self.request(path, {"player_ids": ["unknown"]}, 409, admin=True)
        self.request(path, {"player_ids": [pid]}, 403)
        started = self.request(path, {"player_ids": [pid]}, admin=True)
        self.assertEqual(started["match"]["player_ids"], [pid])
        self.assertEqual(started["state"]["clicks"], {pid: 0})
        host.send('{"type":"game.action","payload":{"action":"click"}}')
        while True:
            frame = json.loads(host.recv(timeout=3))
            self.assertNotEqual(frame["type"], "game.private_state")
            if frame["type"] == "error":
                break
        _, snapshot = self.open_ws()
        self.assertIsNone(snapshot["private_state"])
        other.send('{"type":"game.action","payload":{"action":"click"}}')
        self.assertEqual(receive(other, "session.scores")["scores"][pid], 1)
        self.request("/games/stop", admin=True)
        results = self.request("/results", method="GET")
        self.assertEqual(results["results"][0]["points"], {pid: 1})
        self.assertEqual(results["scores"][self.creds["player_id"]], 0)
        self.assertEqual(self.request("/save", admin=True)["games_played"], 1)
        self.request("/end", admin=True)

    def test_tool_keeps_previous_results(self):
        host, _ = self.open_ws()
        self.request("/games/example/start", admin=True)
        host.send('{"type":"game.action","payload":{"action":"click"}}')
        receive(host, "session.scores")
        self.request("/games/stop", admin=True)
        receive(host, "game.stopped")
        before = self.request("/results", method="GET")
        match = self.request("/games/dice/start", admin=True)["match"]
        self.assertEqual(match["kind"], "tool")
        self.request("/games/example/start", status=409, admin=True)
        self.request("/save", status=409, admin=True)
        receive(host, "game.state")
        host.send('{"type":"game.action","payload":{"action":"roll"}}')
        dice = receive(host, "game.state")["values"]
        self.assertEqual(len(dice), 2)
        self.assertTrue(all(1 <= i <= 6 for i in dice))
        self.request("/games/stop", admin=True)
        self.assertEqual(receive(host, "game.stopped")["reason"], "closed")
        self.assertEqual(before, self.request("/results", method="GET"))
        self.assertEqual(before["results"][-1], self.request("", method="GET")["last_result"])
        self.assertEqual(self.request("/save", admin=True)["games_played"], 1)
        self.request("/end", admin=True)

    def test_tv_is_read_only(self):
        host, _ = self.open_ws()
        code = self.request("", method="GET")["tv_code"]
        tv = self.enterContext(connect(f"ws://127.0.0.1:{self.port}/tv/{code}", close_timeout=2))
        self.assertEqual(len(json.loads(tv.recv(timeout=3))["session"]["players"]), 1)
        self.request("/games/example/start", admin=True)
        host.send('{"type":"game.action","payload":{"action":"click"}}')
        for _ in range(10):
            data = tv.recv(timeout=3)
            for secret in ("token", "private_state", "your_clicks", self.host["admin_token"], self.creds["rejoin_token"]):
                self.assertNotIn(secret, data)
            frame = json.loads(data)
            if frame["session"]["scores"][self.creds["player_id"]] == 1:
                break
        self.assertEqual(frame["game_state"]["clicks"], {self.creds["player_id"]: 1})
        tv.send('{"type":"game.action","payload":{"action":"click"}}')
        self.assert_closed(tv, 1008)
        self.assertEqual(self.request("", method="GET")["scores"][self.creds["player_id"]], 1)

    def test_controls(self):
        host, _ = self.open_ws()
        self.request("/options", {"locked": True}, 403)
        self.request("/options", {"locked": True}, admin=True)
        self.request("/join", {"display_name": "A"}, 409)
        self.request("/rejoin", self.creds)
        self.request("/options", {"capacity": 2, "approval": True, "name": "Party"}, admin=True)
        for choice in ("reject", "accept"):
            data = self.request("/join", {"display_name": "B"})
            pid = data["pid"]
            body = {"player_id": pid, "ticket": data["ticket"]}
            self.assertEqual(len(self.request("", method="GET")["players"]), 1)
            self.request("/rejoin", {"player_id": pid, "rejoin_token": data["ticket"]}, 403)
            self.request(f"/requests/{pid}/{choice}", admin=True)
            result = self.request("/claims/status", body)
            self.assertEqual(result["status"], "approved" if choice == "accept" else "expired")
        self.request("/options", {"capacity": 1}, 409, admin=True)
        self.request("/join", {"display_name": "C"}, 409)
        guest, _ = self.open_ws({"player_id": pid, "rejoin_token": data["ticket"]})
        self.request("/games/example/start", admin=True)
        self.request("/reset", status=409, admin=True)
        self.request("/transfer/" + pid, status=409, admin=True)
        host.send('{"type":"game.action","payload":{"action":"click"}}')
        receive(host, "session.scores")
        self.request("/games/stop", admin=True)
        self.request("/transfer/" + pid, admin=True)
        self.request("/end", status=403, admin=True)
        self.host["admin_token"] = receive(guest, "session.control")["admin_token"]
        self.request("/reset", admin=True)
        results = self.request("/results", method="GET")
        self.assertEqual(len(results["results"]), 1)
        self.assertFalse(any(results["scores"].values()))
        self.request("/leave", self.creds)
        self.request("/end", admin=True)

    def test_shared_images(self):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        paths = [f"cards/{suit}-{rank}.svg" for suit in ("hearts", "clubs", "diamonds", "spades")
                 for rank in ("a", *range(2, 11), "j", "q", "k")]
        for path in [*paths, "cards/back.svg", *(f"dice/{i}.svg" for i in range(1, 7))]:
            conn.request("GET", "/shared/" + path)
            response = conn.getresponse()
            self.assertEqual(response.status, 200, path)
            self.assertEqual(response.getheader("Content-Type"), "image/svg+xml")
            self.assertIn(b"<svg", response.read())
        for path in ("README.md", "cards/missing.svg", "dice/7.svg", "other/1.svg"):
            conn.request("GET", "/shared/" + path)
            response = conn.getresponse()
            self.assertEqual(response.status, 404, path)
            response.read()

    def setUp(self):
        self.base = "/api/sessions"
        self.host = self.request("", {})
        self.base += "/" + self.host["session_id"]
        self.creds = {"player_id": self.host["host_player"]["id"],
                      "rejoin_token": self.host["rejoin_token"]}

    def open_ws(self, creds=None):
        data = creds or self.creds
        url = (f"ws://127.0.0.1:{self.port}/ws/{self.host['session_id']}"
               f"?player_id={data['player_id']}&token={data['rejoin_token']}")
        ws = self.enterContext(connect(url, open_timeout=3, close_timeout=2))

        snapshot = json.loads(ws.recv(timeout=3))
        self.assertEqual(snapshot["type"], "session.snapshot")
        self.assertNotIn("token", json.dumps(snapshot))
        return ws, snapshot["payload"]

    def test_strict_rejoin_and_legacy(self):
        for route in ("/join", "/rejoin"):
            body = {**self.creds, "display_name": "A"}
            self.request(route, {**body, "rejoin_token": "bad"}, 403)
            self.request(route, {"player_id": "bad", "display_name": "A"}, 422)
            result = self.request(route, body)
            self.assertTrue(result["rejoined"])
            self.assertEqual(len(result["session"]["players"]), 1)
        self.request("/join", {"display_name": "   "}, 422)
        self.assertEqual(self.request("/rejoin", self.creds)["player"]["display_name"], "A")

    def test_replacement_and_scores(self):
        ws, _ = self.open_ws()
        receive(ws, "player.joined")
        self.request("/games/example/start", admin=True)
        ws.send('{"type":"game.action","payload":{"action":"click"}}')
        self.assertEqual(receive(ws, "session.scores")["scores"][self.creds["player_id"]], 1)
        new, snapshot = self.open_ws()
        self.assertEqual(snapshot["private_state"], {"your_clicks": 1})
        receive(new, "player.reconnected")
        self.assert_closed(ws, 4001)
        new.send('{"type":"game.action","payload":{"action":"click"}}')
        self.assertEqual(receive(new, "game.private_state")["your_clicks"], 2)
        self.request("/games/stop", admin=True)
        self.request("/games/example/start", admin=True)
        receive(new, "game.started")
        self.assertEqual(receive(new, "game.private_state")["your_clicks"], 0)
        self.assertEqual(self.request("", method="GET")["scores"][self.creds["player_id"]], 2)

    def assert_closed(self, ws, code):
        with self.assertRaises(ConnectionClosed):
            for _ in range(30):
                ws.recv(timeout=3)
        self.assertEqual(ws.close_code, code)

    def test_kick_and_end(self):
        host, _ = self.open_ws()
        guest = self.request("/join", {"display_name": "B"})
        pid = guest["player"]["id"]
        creds = {"player_id": pid, "rejoin_token": guest["rejoin_token"]}
        ws, _ = self.open_ws(creds)
        self.request("/games/example/start", admin=True)
        ws.send('{"type":"game.action","payload":{"action":"click"}}')
        self.assertEqual(receive(ws, "game.private_state")["your_clicks"], 0)
        self.assertEqual(receive(ws, "game.private_state")["your_clicks"], 1)
        for _ in range(2):
            self.assertEqual(receive(host, "game.private_state")["your_clicks"], 0)
        path = f"/players/{pid}/kick"
        self.request(path, status=403)
        self.request(f"/players/{self.creds['player_id']}/kick", status=409, admin=True)
        self.request(path, admin=True)
        self.assert_closed(ws, 4002)
        self.assertEqual(receive(host, "player.kicked")["player_id"], pid)
        self.assertNotIn(pid, receive(host, "game.state")["clicks"])
        self.request("/rejoin", creds, 403)
        with self.assertRaises(InvalidStatus):
            self.open_ws(creds)
        self.request("/end", admin=True)
        receive(host, "session.ended")
        self.assert_closed(host, 4003)
        self.request("", method="GET", status=404)

    def test_disconnect_and_return(self):
        host, _ = self.open_ws()
        receive(host, "player.joined")
        guest = self.request("/join", {"display_name": "Guest"})
        creds = {"player_id": guest["player"]["id"], "rejoin_token": guest["rejoin_token"]}
        ws, _ = self.open_ws(creds)
        receive(host, "player.joined")
        self.request("/games/example/start", admin=True)
        ws.send('{"type":"game.action","payload":{"action":"click"}}')
        receive(ws, "session.scores")
        ws.close()
        self.assertFalse(receive(host, "player.disconnected")["player"]["connected"])
        self.assertTrue(self.request("/rejoin", creds)["rejoined"])
        _, snapshot = self.open_ws(creds)
        self.assertEqual(snapshot["private_state"]["your_clicks"], 1)
        self.assertEqual(snapshot["session"]["scores"][creds["player_id"]], 1)
        self.assertTrue(receive(host, "player.reconnected")["player"]["connected"])

    def test_transport_limits_and_recovery(self):
        from app.limits import HTTP_BYTES, WS_BYTES
        self.request("/join", {"display_name": "A" * HTTP_BYTES}, status=413)
        ws, _ = self.open_ws()
        ws.send("ф" * (WS_BYTES // 2 + 1))
        with self.assertRaises(ConnectionClosed) as closed:
            while True:
                ws.recv(timeout=3)
        self.assertEqual(closed.exception.rcvd.code, 1009)
        fresh, _ = self.open_ws()
        fresh.send('{"type":"session.ping"}')
        receive(fresh, "session.pong")

    def test_budget_is_per_player(self):
        from unittest.mock import patch
        from app.limits import MessageBudget
        ws, _ = self.open_ws()
        with patch.object(MessageBudget, "take", return_value=False):
            ws.send('{"type":"session.ping"}')
            with self.assertRaises(ConnectionClosed) as closed:
                while True:
                    ws.recv(timeout=3)
        self.assertEqual(closed.exception.rcvd.code, 1008)
        guest = self.request("/join", {"display_name": "New"})
        other, _ = self.open_ws({"player_id": guest["player"]["id"], "rejoin_token": guest["rejoin_token"]})
        other.send('{"type":"session.ping"}')
        receive(other, "session.pong")

    def test_party_repeated_matches(self):
        sockets = [self.open_ws()[0]]
        for number in range(15):
            guest = self.request("/join", {"display_name": f"Guest {number}"})
            sockets.append(self.open_ws({"player_id": guest["player"]["id"],
                                         "rejoin_token": guest["rejoin_token"]})[0])
        for _ in range(5):
            self.request("/games/example/start", {"player_ids": [self.creds["player_id"]]}, admin=True)
            self.request("/games/stop", admin=True)
        for ws in sockets:
            ws.send('{"type":"session.ping"}')
            for _ in range(100):
                message = json.loads(ws.recv(timeout=3))
                if message["type"] == "session.pong":
                    break
            else:
                self.fail("Player lost connection")
        self.assertEqual(len(self.request("/results", method="GET")["results"]), 5)
        self.request("/end", admin=True)
        self.request("", status=404, method="GET")

    def test_bad_frames_and_permissions(self):
        self.request("/games/example/start", status=403)
        self.request("/games/example/start", status=400, admin=True)
        ws, _ = self.open_ws()
        self.request("/games/example/start", admin=True)
        self.request("/games/example/start", status=409, admin=True)
        self.request("/join", {"display_name": "Late"}, 409)
        for frame in ('{"type":"session.ping","payload":{"n":NaN}}', "{", b"bytes", "[]", '{"type":"game.action"}', '{"type":"other"}'):
            ws.send(frame)
            receive(ws, "error")
        ws.send('{"type":"session.ping"}')
        receive(ws, "session.pong")
        self.assertTrue(self.request("", method="GET")["players"][0]["connected"])


    def test_action_receipts_survive_reconnect_and_finish(self):
        ws, _ = self.open_ws()
        guest = self.request("/join", {"display_name": "Guest"})
        other, _ = self.open_ws({"player_id": guest["player"]["id"], "rejoin_token": guest["rejoin_token"]})
        match = self.request("/games/example/start", admin=True)["match"]["match_id"]
        frame = {"type": "game.action", "match_id": match,
                 "action_id": "tap-1", "payload": {"action": "click"}}

        def send(socket, **changes):
            socket.send(json.dumps({**frame, **changes}))
            return receive(socket, "game.ack")

        self.assertEqual(send(ws)["code"], "accepted")
        other.send('{"type":"session.ping"}')
        while True:
            msg = json.loads(other.recv(timeout=3))
            self.assertNotEqual(msg["type"], "game.ack")
            if msg["type"] == "session.pong":
                break
        replacement, _ = self.open_ws()
        self.assertTrue(send(replacement)["duplicate"])
        self.assertEqual(send(replacement, payload={"action": "other"})["code"], "id_conflict")
        self.assertEqual(send(replacement, action_id="tap-2")["code"], "accepted")
        self.assertFalse(send(other)["duplicate"])
        scores = self.request("", method="GET")["scores"]
        self.assertEqual(scores[self.creds["player_id"]], 2)
        self.assertEqual(scores[guest["player"]["id"]], 1)
        self.request("/games/stop", admin=True)
        self.assertTrue(send(replacement)["duplicate"])
        self.request("/games/example/start", admin=True)
        self.assertEqual(send(replacement)["code"], "wrong_match")
        self.request("/end", admin=True)

    def test_phase_and_final_receipt(self):
        ws, _ = self.open_ws()
        start = self.request("/games/quiz/start", {"environment_id": "math"}, admin=True)
        def answer(key, phase, n):
            ws.send(json.dumps({"type": "game.action", "match_id": start["match"]["match_id"],
                                "action_id": key, "phase_id": phase,
                                "payload": {"action": "answer", "round": n, "choice": 2 - n}}))
            return receive(ws, "game.ack")
        self.assertEqual(answer("one", "question-1", 1)["code"], "accepted")
        self.assertTrue(answer("one", "question-1", 1)["duplicate"])
        self.assertEqual(answer("late", "question-1", 2)["code"], "stale_phase")
        self.assertEqual(answer("two", "question-2", 2)["code"], "accepted")
        self.assertTrue(answer("two", "question-2", 2)["duplicate"])
        self.assertEqual(len(self.request("/results", method="GET")["results"]), 1)

    def test_quiz_advances_when_last_pending_player_leaves(self):
        ws, _ = self.open_ws()
        guest = self.request("/join", {"display_name": "Guest"})
        creds = {"player_id": guest["player"]["id"], "rejoin_token": guest["rejoin_token"]}
        self.open_ws(creds)
        self.request("/games/quiz/start", {"environment_id": "math"}, admin=True)
        self.assertEqual(receive(ws, "game.state")["round"], 1)
        ws.send('{"type":"game.action","payload":{"action":"answer","round":1,"choice":1}}')
        self.assertEqual(receive(ws, "game.state")["round"], 1)
        self.request("/leave", creds)
        self.assertEqual(receive(ws, "game.state")["round"], 2)
        self.request("/end", admin=True)

    def test_quiz_options_and_scoring(self):
        base = self.base
        self.base = "/api/games/quiz"
        opts = self.request("/options", method="GET")
        self.assertEqual(opts["default_environment"], "world")
        self.assertEqual(len(self.request("/environments", method="GET")), 2)
        self.assertNotIn('"answer"', json.dumps(opts))
        self.base = base
        ws, _ = self.open_ws()
        path = "/games/quiz/start"
        for bad in ({"environment_id": "../math"}, {"settings": {"seconds": 0}},
                    {"settings": {"winner_points": True}}, {"settings": {"typo": 1}}):
            self.request(path, bad, 422, admin=True)
        started = self.request(path, {"environment_id": "math", "settings": {"winner_points": 5}}, admin=True)
        self.assertIn("56", started["state"]["choices"])
        self.assertNotIn("answer", started["state"])
        self.assertEqual(receive(ws, "game.started")["environment_id"], "math")
        self.assertGreater(receive(ws, "game.timer")["deadline"], 0)
        first = '{"type":"game.action","payload":{"action":"answer","round":1,"choice":1}}'
        ws.send(first)
        ws.send(first)
        receive(ws, "error")
        ws.send('{"type":"game.action","payload":{"action":"answer","round":2,"choice":0}}')
        result = receive(ws, "game.finished")
        pid = self.creds["player_id"]
        self.assertEqual(result["points"], {pid: 5})
        self.assertEqual(result["winners"], [pid])
        self.assertEqual(receive(ws, "game.stopped")["reason"], "finished")
        self.request("/games/stop", admin=True)
        self.assertEqual(self.request("/results", method="GET"), {"scores": {pid: 5}, "results": [result]})
        self.request("/games/example/start", admin=True)
        ws.send('{"type":"game.action","payload":{"action":"click"}}')
        receive(ws, "session.scores")
        self.request("/games/stop", admin=True)
        history = self.request("/results", method="GET")
        self.assertEqual(history["scores"][pid], 6)
        self.assertEqual(history["results"][1]["points"][pid], 1)

    def test_timeout_and_cancellation(self):
        ws, _ = self.open_ws()
        for _ in range(2):
            self.request("/games/quiz/start", {"settings": {"seconds": 1}}, admin=True)
            receive(ws, "game.started")
            if _ == 0:
                self.request("/games/stop", admin=True)
                self.assertEqual(receive(ws, "game.stopped")["reason"], "cancelled")
        result = receive(ws, "game.finished")
        self.assertEqual(result["stats"], {"rounds": 2})
        self.assertFalse(result["winners"])
        self.assertEqual(self.request("/results", method="GET")["results"], [result])

    def test_private_answers_and_rejoin(self):
        host, _ = self.open_ws()
        guest = self.request("/join", {"display_name": "B"})
        creds = {"player_id": guest["player"]["id"], "rejoin_token": guest["rejoin_token"]}
        ws, _ = self.open_ws(creds)
        self.request("/games/quiz/start", admin=True)
        receive(host, "game.private_state")
        receive(ws, "game.private_state")
        ws.send('{"type":"game.action","payload":{"action":"answer","round":1,"choice":0}}')
        self.assertIsNone(receive(host, "game.private_state")["choice"])
        self.assertEqual(receive(ws, "game.private_state")["choice"], 0)
        _, snap = self.open_ws(creds)
        self.assertEqual(snap["private_state"]["choice"], 0)
        self.assertGreater(snap["session"]["match"]["deadline"], 0)
        self.request("/end", admin=True)

    def test_avatar_catalog_and_profile(self):
        base = self.base
        self.base = ""
        avatars = self.request("/api/avatars", method="GET")
        self.assertGreaterEqual(len(avatars), 2)
        first, second = [entry["id"] for entry in avatars[:2]]
        host = self.request("/api/sessions", {"host_name": "A", "avatar_id": first})
        self.assertEqual(host["host_player"]["avatar_id"], first)
        self.base = base
        ws, _ = self.open_ws()
        for invalid in ("../app/main.py", "https://example.org/a.png", "missing.webp"):
            self.request("/join", {"display_name": "B", "avatar_id": invalid}, 422)
        self.assertEqual(len(self.request("", method="GET")["players"]), 1)
        player = self.request("/join", {"display_name": "B", "avatar_id": first})
        credentials = {"player_id": player["player"]["id"], "rejoin_token": player["rejoin_token"]}
        guest, snapshot = self.open_ws(credentials)
        self.assertEqual(snapshot["session"]["players"][1]["avatar_id"], first)
        self.request("/rejoin", {**credentials, "avatar_id": second})
        updated = receive(ws, "player.updated")
        self.assertNotIn("rejoin_token", updated["player"])
        self.assertEqual(updated["player"]["avatar_id"], second)
        self.assertEqual(self.request("/rejoin", credentials)["player"]["avatar_id"], second)
        self.request("/leave", self.creds, 409)
        self.request("/leave", {**credentials, "rejoin_token": "bad"}, 403)
        self.request("/leave", credentials)
        self.assert_closed(guest, 4004)
        self.assertEqual(receive(ws, "player.left")["player_id"], credentials["player_id"])
        self.request("/rejoin", credentials, 403)

    def test_static_client(self):
        for path, mime, status in [
            ("/", "text/html", 200), ("/api/games/quiz/cover", "image/svg+xml", 200),
            ("/avatars/01-cat.svg", "image/svg+xml", 200),
            ("/avatars/missing.svg", "application/json", 404),
            ("/api/missing", "application/json", 404),
            ("/games/quiz/environments/math/data.json", "application/json", 404),
        ]:
            with self.subTest(path=path):
                conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
                try:
                    conn.request("GET", path)
                    response = conn.getresponse()
                    self.assertEqual(response.status, status)
                    self.assertTrue(response.getheader("Content-Type").startswith(mime))
                    data = response.read()
                    if path == "/":
                        self.assertIn(b"/assets/", data)
                finally:
                    conn.close()

    def test_module_public_files_and_rules(self):
        self.base = "/api/games/quiz"
        rules = self.request("/rules", method="GET")["markdown"]
        self.assertIn("##", rules)
        for path, mime, status in (
            ("/frontend/index.js", "text/javascript", 200),
            ("/frontend/style.css", "text/css", 200),
            ("/assets/cover.svg", "image/svg+xml", 200),
            ("/frontend/game.py", "application/json", 404),
            ("/assets/data.json", "application/json", 404),
            ("/frontend/../environments/math/data.json", "application/json", 404),
            ("/assets/../game.py", "application/json", 404),
        ):
            with self.subTest(path=path):
                conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
                try:
                    conn.request("GET", self.base + path)
                    response = conn.getresponse()
                    self.assertEqual(response.status, status)
                    self.assertTrue(response.getheader("Content-Type").startswith(mime))
                    self.assertNotIn(b'"answer":', response.read())
                finally:
                    conn.close()

    def test_action_from_previous_match(self):
        ws, _ = self.open_ws()
        first = self.request("/games/example/start", admin=True)
        self.request("/games/stop", admin=True)
        self.request("/games/example/start", admin=True)
        ws.send(json.dumps({"type": "game.action", "match_id": first["match"]["match_id"],
                            "payload": {"action": "click"}}))
        receive(ws, "error")
        self.assertEqual(self.request("", method="GET")["scores"][self.creds["player_id"]], 0)

    def test_backup_full_cycle(self):
        import base64
        import zlib
        ws, _ = self.open_ws()
        old_guest = self.request("/join", {"display_name":"Guest","avatar_id":"04-fox.svg"})
        old_pid = old_guest["player"]["id"]
        guest,_ = self.open_ws({"player_id":old_pid,"rejoin_token":old_guest["rejoin_token"]})
        self.request("/games/example/start", admin=True)
        self.request("/save", status=409, admin=True)
        guest.send('{"type":"game.action","payload":{"action":"click"}}')
        receive(ws,"session.scores")
        self.request("/games/stop",admin=True)
        self.request("/save",status=403)
        backup=self.request("/save",admin=True)
        data=backup["data"]
        contents=zlib.decompress(base64.urlsafe_b64decode(data[5:])).decode()
        for value in (self.host["admin_token"],self.host["session_id"],self.host["rejoin_token"],
                      old_guest["rejoin_token"],"rejoin_token","admin_token"):
            self.assertNotIn(value,contents)
        self.request("/end",admin=True)
        self.base="/api/saves"
        self.assertEqual(self.request("/preview",{"data":data})["games_played"],1)
        self.host=self.request("/restore",{"data":data})
        self.base="/api/sessions/"+self.host["session_id"]
        room=self.request("",method="GET")
        pid=room["players"][1]["id"]
        self.assertNotEqual(pid,old_pid)
        self.assertEqual(room["scores"][pid],1)
        self.assertEqual(room["players"][1]["avatar_id"],"04-fox.svg")
        self.assertTrue(room["players"][1]["reserved"])
        self.assertEqual(room["last_result"]["points"][pid],1)
        self.request("/rejoin",{"player_id":pid,"rejoin_token":old_guest["rejoin_token"]},403)
        self.request("/join",{"display_name":"Guest"},409)
        self.request("/claims",{"player_id":self.host["host_player"]["id"]},409)
        a,b=[self.request("/claims",{"player_id":pid}) for _ in range(2)]
        self.assertNotEqual(a["code"],b["code"])
        confirm={"player_id":pid,"code":a["code"]}
        self.request("/claims/approve",confirm,403)
        self.request("/rejoin",{"player_id":pid,"rejoin_token":a["ticket"]},403)
        self.request("/claims/approve",confirm,admin=True)
        self.request("/claims/approve",confirm,409,admin=True)
        for claim, expected in [(a,"approved"),(b,"expired")]:
            result=self.request("/claims/status",{"player_id":pid,"ticket":claim["ticket"]})
            self.assertEqual(result["status"],expected)
        _,snap=self.open_ws({"player_id":pid,"rejoin_token":a["ticket"]})
        self.assertEqual(len(snap["session"]["players"]),2)
        self.assertFalse(snap["session"]["players"][1]["reserved"])
        self.assertEqual(snap["session"]["scores"][pid],1)
        self.assertNotIn(a["ticket"],json.dumps(snap))

    def test_cancelled_claim_and_host_change(self):
        guest=self.request("/join",{"display_name":"B"})["player"]
        data=self.request("/save",admin=True)["data"]
        self.base="/api/saves"
        self.host=self.request("/restore",{"data":data,"host_id":guest["id"]})
        self.assertEqual(self.host["host_player"]["display_name"],"B")
        self.base="/api/sessions/"+self.host["session_id"]
        pid=self.request("",method="GET")["players"][1]["id"]
        c=self.request("/claims",{"player_id":pid})
        self.request("/claims/cancel",{"player_id":pid,"ticket":c["ticket"]})
        self.request("/claims/approve",{"player_id":pid,"code":c["code"]},422,admin=True)
        self.assertTrue(self.request("",method="GET")["players"][1]["reserved"])
