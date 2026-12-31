import asyncio
import copy
import hashlib
import inspect
import json
import logging
import secrets
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from fastapi import HTTPException, WebSocket

from .limits import MessageBudget
from .game_api import GameData, GameResult
from .models import ActionMessage, RoomOptions, StartGameRequest

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class PublicPlayer:
    id: str
    display_name: str
    connected: bool
    is_host: bool
    avatar_id: str | None
    reserved: bool = False

    def public_dict(self):
        return vars(self).copy()


@dataclass
class Player:
    id: str
    display_name: str
    rejoin_token: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)
    connected: bool = False
    is_host: bool = False
    budget: MessageBudget = field(default_factory=MessageBudget, repr=False)
    seen: bool = False
    avatar_id: str | None = None
    reserved: bool = False

    def view(self):
        return PublicPlayer(self.id, self.display_name, self.connected, self.is_host, self.avatar_id, self.reserved)

    def public_dict(self):
        return self.view().public_dict()


@dataclass
class GameContext:
    session_id: str
    game_id: str
    players: dict[str, PublicPlayer]
    scores: dict[str, int]
    broadcast: Any
    add_score: Any
    settings: GameData
    environment: GameData | None
    set_timer: Any
    finish_tool: Any


def event(kind, payload):
    return {"type": kind, "payload": payload}


async def close_socket(ws, code):
    try:
        await asyncio.wait_for(ws.close(code=code), timeout=2)
    except Exception:
        log.debug("Socket already closed or timed out")


async def invoke(method, *args):
    result = method(*args)
    return await result if inspect.isawaitable(result) else result


def checked_state(value):
    if not isinstance(value, dict):
        raise TypeError("Expected a JSON object")
    json.dumps(value, allow_nan=False)
    return value


@dataclass
class Session:
    id: str
    admin_token: str = field(repr=False)
    host_player_id: str
    options: RoomOptions = field(default_factory=RoomOptions)
    tv_code: str = ""
    displays: set[asyncio.Event] = field(default_factory=set)
    display_state: dict | None = None
    receipt_match: str | None = None
    receipts: dict[str, dict[str, tuple[bytes, str]]] = field(default_factory=dict, repr=False)
    receipt_count: int = 0
    applicants: dict = field(default_factory=dict, repr=False)
    players: dict[str, Player] = field(default_factory=dict)
    connections: dict[str, WebSocket] = field(default_factory=dict)
    scores: dict[str, int] = field(default_factory=dict)
    active_game: Any = None
    active_game_id: str | None = None
    roster: set[str] = field(default_factory=set)
    match: dict | None = None
    claims: dict = field(default_factory=dict, repr=False)
    results: list[dict] = field(default_factory=list)
    settings: GameData = field(default_factory=GameData)
    environment: GameData | None = None
    timer: asyncio.Task | None = None
    initial_scores: dict = field(default_factory=dict)
    ended: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def ensure_open(self):
        if self.ended:
            raise HTTPException(404, "Session not found")

    def public_dict(self):
        return {
            "id": self.id,
            "options": self.options.model_dump(),
            "tv_code": self.tv_code,
            "players": [p.public_dict() for p in self.players.values()],
            "scores": self.scores.copy(),
            "active_game": self.active_game_id,
            "match": self.match.copy() if self.match else None,
            "last_result": self.results[-1] if self.results else None,
        }

    def authenticate(self, player_id, token):
        self.ensure_open()
        player = self.players.get(player_id)
        if not player or player.reserved or not secrets.compare_digest(player.rejoin_token.encode(), token.encode()):
            raise HTTPException(403, "Invalid player credentials")
        return player

    def allow_new(self, name):
        self.ensure_open()
        if self.active_game is not None:
            raise HTTPException(409, "Wait until the game ends")
        if self.options.locked:
            raise HTTPException(409, "room.locked")
        if len(self.players) >= self.options.capacity:
            raise HTTPException(409, "room.full")
        if any(p.reserved and p.display_name.casefold() == name.casefold() for p in self.players.values()):
            raise HTTPException(409, "claim.reserved")

    def prune_applicants(self):
        now = time.monotonic()
        self.applicants = {pid: item for pid, item in self.applicants.items() if item[2] > now}

    async def control(self):
        self.prune_applicants()
        host = self.host_player_id
        if host in self.connections:
            waiting = [{**p.public_dict(), "code": code, "expires_in": int(expires - time.monotonic())}
                       for p, code, expires in self.applicants.values()]
            await self.send(host, self.connections[host], event("session.control", {
                "admin_token": self.admin_token, "requests": waiting}))

    async def apply_for_seat(self, body):
        self.allow_new(body.display_name)
        self.prune_applicants()
        if len(self.applicants) >= 64:
            raise HTTPException(429, "claim.limit")
        player = Player(str(uuid.uuid4()), body.display_name, avatar_id=body.avatar_id)
        code = f"{secrets.randbelow(1000000):06d}"
        self.applicants[player.id] = (player, code, time.monotonic() + 300)
        await self.control()
        return {"pending": True, "pid": player.id, "ticket": player.rejoin_token,
                "code": code, "name": player.display_name}

    async def decide(self, pid, accept):
        self.prune_applicants()
        item = self.applicants.get(pid)
        if not item:
            raise HTTPException(409, "claim.taken")
        player = item[0]
        if accept:
            self.allow_new(player.display_name)
            self.players[pid] = player
            self.scores[pid] = 0
            await self.broadcast(event("player.updated", {"player": player.public_dict()}))
        del self.applicants[pid]
        await self.control()

    def join(self, body):
        self.ensure_open()
        if body.player_id is not None:
            player = self.authenticate(body.player_id, body.rejoin_token)
            if body.display_name:
                player.display_name = body.display_name
            if body.avatar_id:
                player.avatar_id = body.avatar_id
            return player, True
        self.allow_new(body.display_name)
        if self.options.approval:
            raise HTTPException(409, "room.approval")
        player = Player(str(uuid.uuid4()), body.display_name, avatar_id=body.avatar_id)
        self.players[player.id] = player
        self.scores[player.id] = 0
        return player, False

    # Call session operations under lock, including connection replacement and cleanup.
    async def send(self, pid, ws, message):
        if self.connections.get(pid) is not ws:
            return False
        try:
            await asyncio.wait_for(ws.send_json(message), timeout=3)
            return True
        except Exception:
            await close_socket(ws, 1011)
            # A send can fail halfway through commit. Never run another turn inside it.
            if self.match and callable(getattr(self.active_game, "on_player_event", None)):
                asyncio.create_task(self.disconnect_after_turn(pid, ws))
            else:
                await self.disconnect(pid, ws)
            return False

    async def disconnect_after_turn(self, pid, ws):
        async with self.lock:
            await self.disconnect(pid, ws)

    async def broadcast(self, message):
        for changed in self.displays:
            changed.set()
        for pid, ws in list(self.connections.items()):
            await self.send(pid, ws, message)

    async def connect(self, player, ws):
        pid = player.id
        old = self.connections.get(pid)
        if old is not None:
            await close_socket(old, 4001)
        self.connections.pop(pid, None)
        player.connected = True
        if old is None and player.seen and pid in self.roster:
            await self.player_event(pid, "reconnected")
        try:
            snapshot = await self.snapshot_for(pid)
        except Exception:
            await self.abort_game()
            snapshot = await self.snapshot_for(pid)
        self.connections[pid] = ws
        if not await self.send(pid, ws, event("session.snapshot", snapshot)):
            return
        if pid == self.host_player_id:
            await self.control()
        kind = "player.reconnected" if player.seen else "player.joined"
        player.seen = True
        await self.broadcast(event(kind, {"player": player.public_dict()}))

    async def disconnect(self, pid, ws):
        if self.connections.get(pid) is ws:
            self.connections.pop(pid)
            player = self.players[pid]
            player.connected = False
            if pid in self.roster:
                await self.player_event(pid, "disconnected")
            await self.broadcast(event("player.disconnected", {"player": player.public_dict()}))

    async def kick(self, pid, *, voluntary=False):
        self.ensure_open()
        if pid == self.host_player_id:
            raise HTTPException(409, "Cannot kick host")
        if pid not in self.players:
            raise HTTPException(404, "Player not found")
        ws = self.connections.pop(pid, None)
        del self.players[pid], self.scores[pid]
        self.claims = {k: c for k, c in self.claims.items() if c.pid != pid}
        participating = pid in self.roster
        self.roster.discard(pid)
        if participating and self.match:
            self.match["player_ids"].remove(pid)
        if ws is not None:
            await close_socket(ws, 4004 if voluntary else 4002)
        await self.broadcast(event("player.left" if voluntary else "player.kicked", {"player_id": pid}))
        if participating:
            await self.player_event(pid, "left" if voluntary else "kicked")

    async def player_event(self, pid, kind):
        if self.ended or self.active_game is None:
            return
        try:
            hook = getattr(self.active_game, "on_player_event", None)
            if hook is None and kind in ("disconnected", "reconnected"):
                return
            pending = (await self.run_hook(hook, pid, kind) if hook is not None
                       else {"scores": self.scores.copy(), "events": []})
            if not self.roster:
                await self.stop_game()
                return
            await self.apply_turn(pending)
        except Exception:
            if self.active_game is not None:
                await self.abort_game()

    async def end(self):
        self.ensure_open()
        self.ended = True
        try:
            await self.stop_game()
        except HTTPException:
            pass  # A broken plugin must not prevent shutdown.
        await self.broadcast(event("session.ended", {}))
        sockets = list(self.connections.values())
        self.connections.clear()
        for player in self.players.values():
            player.connected = False
        await asyncio.gather(*(close_socket(ws, 4003) for ws in sockets))

    def context(self, pending=None, *, totals=None):
        players = {pid: self.players[pid].view() for pid in (self.match or {}).get("player_ids", [])}
        totals = self.scores if totals is None else totals
        scores = {pid: totals[pid] for pid in players}

        def add_score(pid, points):
            if self.match["api_version"]:
                raise RuntimeError("Use get_results in API 1")
            if pending is None or pid not in self.roster or type(points) is not int:
                raise ValueError("Invalid score change")
            pending["scores"][pid] += points
            scores[pid] = pending["scores"][pid]

        async def broadcast(message):
            if pending is None or not isinstance(message.get("type"), str):
                raise ValueError("Invalid game event")
            checked_state(message["payload"])
            pending["events"].append(json.loads(json.dumps(message, allow_nan=False)))

        def set_timer(seconds):
            if pending is None or not callable(getattr(self.active_game, "on_timeout", None)):
                raise RuntimeError("Timer requires on_timeout")
            if seconds is not None and (type(seconds) not in (int, float) or not 0 < seconds <= 86400):
                raise ValueError("Invalid timer")
            pending["timer"] = seconds

        def finish_tool():
            if pending is None or self.match["kind"] != "tool":
                raise RuntimeError("Only active tools can finish without results")
            pending["finish_tool"] = True

        return GameContext(self.id, self.active_game_id, players, scores, broadcast, add_score,
                           self.settings.model_copy(deep=True),
                           self.environment.model_copy(deep=True) if self.environment else None, set_timer, finish_tool)

    async def run_hook(self, method, *args):
        pending = {"scores": self.scores.copy(), "events": []}
        await invoke(method, *args, self.context(pending))
        return pending

    def arm_timer(self, seconds):
        if self.timer is not None and self.timer is not asyncio.current_task():
            self.timer.cancel()
        self.timer = None
        if seconds is not None:
            self.timer = asyncio.create_task(self.timeout(seconds))
        if self.match:
            self.match["deadline"] = time.time() + seconds if seconds is not None else None

    async def timeout(self, seconds):
        await asyncio.sleep(seconds)
        async with self.lock:
            if self.timer is not asyncio.current_task() or self.ended:
                return
            self.arm_timer(None)
            try:
                pending = await self.run_hook(self.active_game.on_timeout)
                pending.setdefault("timer", None)
                await self.apply_turn(pending)
            except Exception:
                await self.abort_game()

    async def commit(self, pending):
        if "timer" in pending and self.match:
            self.arm_timer(pending["timer"])
            await self.broadcast(event("game.timer", {"deadline": self.match["deadline"]}))
        changed = self.scores != pending["scores"]
        self.scores = pending["scores"]
        for message in pending["events"]:
            await self.broadcast(message)
        if changed:
            await self.broadcast(event("session.scores", {"scores": self.scores.copy()}))

    def clear_game(self):
        self.arm_timer(None)
        self.display_state = None
        self.match = self.environment = None
        self.settings = GameData()
        self.initial_scores = {}
        self.active_game = self.active_game_id = None
        self.roster.clear()

    async def abort_game(self):
        game_id = self.active_game_id
        log.warning("Game failed: %s", game_id)
        self.clear_game()
        await self.broadcast(event("game.stopped", {"game_id": game_id, "reason": "error"}))

    async def start_game(self, plugin, body=None):
        self.ensure_open()
        if self.active_game is not None:
            raise HTTPException(409, "A game is already running")
        body = body or StartGameRequest()
        ids = list(self.connections) if body.player_ids is None else list(body.player_ids)
        if any(pid not in self.connections for pid in ids):
            raise HTTPException(409, "game.roster")
        count = len(ids)
        if not plugin.manifest["min_players"] <= count <= plugin.manifest["max_players"]:
            raise HTTPException(400, "Invalid number of connected players")
        key, settings, environment = plugin.configure(body)
        self.settings, self.environment = settings, environment
        self.match = {
            "match_id": str(uuid.uuid4()), "game_id": plugin.game_id,
            "kind": plugin.manifest.get("kind", "game"), "player_ids": ids,
            "api_version": plugin.manifest.get("api_version", 0),
            "environment_id": key, "deadline": None,
        }
        if plugin.manifest.get("phase_guard"):
            self.match["phase_guard"] = True
        self.initial_scores = self.scores.copy()
        self.roster = set(ids)
        self.active_game_id = plugin.game_id
        try:
            self.active_game = plugin.game_class()
            pending = await self.run_hook(self.active_game.start)
            if pending.get("finish_tool"):
                raise RuntimeError("Cannot finish a tool during start")
            states = await self.states(pending["scores"])
        except Exception:
            self.clear_game()
            log.warning("Failed to start %s", plugin.game_id)
            raise HTTPException(500, "Game failed to start") from None
        self.receipts.clear()
        self.receipt_count = 0
        self.receipt_match = self.match["match_id"]
        await self.broadcast(event("game.started", self.match.copy()))
        await self.commit(pending)
        await self.publish(states)
        return states[0]

    async def stop_game(self):
        if self.active_game is None:
            return
        game_id = self.active_game_id
        try:
            pending = await self.run_hook(self.active_game.stop)
        except Exception:
            await self.abort_game()
            raise HTTPException(500, "Game failed to stop") from None
        if self.match["kind"] == "tool":
            await self.close_tool(pending)
        elif self.match["api_version"] == 0:
            delta = {pid: pending["scores"][pid] - self.initial_scores[pid] for pid in self.roster}
            await self.finish(pending, GameResult(points=delta))
        else:
            self.clear_game()
            await self.commit(pending)
            await self.broadcast(event("game.stopped", {"game_id": game_id, "reason": "cancelled"}))

    async def close_tool(self, pending):
        game_id = self.active_game_id
        self.clear_game()
        pending.pop("timer", None)
        await self.commit(pending)
        await self.broadcast(event("game.stopped", {"game_id": game_id, "reason": "closed"}))

    async def finish(self, pending, result):
        record = {**self.match, **result.model_dump(mode="json")}
        record.pop("deadline")
        record.pop("kind")
        record.pop("player_ids")
        record.pop("phase_guard", None)
        if self.match["api_version"]:
            for pid, points in result.points.items():
                pending["scores"][pid] += points
        self.results.append(record)
        self.clear_game()
        await self.commit(pending)
        await self.broadcast(event("game.finished", record))
        await self.broadcast(event("game.stopped", {"game_id": record["game_id"], "reason": "finished"}))

    async def apply_turn(self, pending):
        if pending.get("finish_tool"):
            await invoke(self.active_game.stop, self.context(pending))
            await self.close_tool(pending)
            return
        states = await self.states(pending["scores"])
        if self.match["api_version"] and self.match["kind"] == "game":
            raw = await invoke(self.active_game.get_results, self.context())
            if raw is not None:
                result = GameResult.model_validate(raw.model_dump() if isinstance(raw, GameResult) else raw)
                if (set(result.points) != self.roster or not set(result.winners) <= self.roster
                        or len(result.winners) != len(set(result.winners))):
                    raise RuntimeError("Invalid result participants")
                await invoke(self.active_game.stop, self.context(pending))
                await self.publish(states)
                await self.finish(pending, result)
                return
        await self.commit(pending)
        await self.publish(states)

    async def tracked_action(self, pid, message: ActionMessage):
        """Called under the room lock. Keep final receipts until the next successful start."""
        key = message.action_id
        if not message.match_id or message.match_id != self.receipt_match:
            return "wrong_match", False
        digest = hashlib.sha256(json.dumps(
            [message.phase_id, message.payload], sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()).digest()
        history = self.receipts.get(pid, {})
        if key in history:
            previous, status = history[key]
            return (status, True) if previous == digest else ("id_conflict", False)
        if not self.match or pid not in self.roster:
            return "not_playing", False
        if len(history) >= 4096 or self.receipt_count >= 65536:
            return "action_limit", False
        guarded = self.match.get("phase_guard")
        if guarded and message.phase_id is None:
            status = "phase_required"
        elif message.phase_id is not None and message.phase_id != (self.display_state or {}).get("phase_id"):
            status = "stale_phase"
        else:
            try:
                await self.handle_game_action(pid, message.payload)
                status = "accepted"
            except ValueError:
                status = "invalid_action" if self.match else "game_failed"
        self.receipts.setdefault(pid, {})[key] = (digest, status)
        self.receipt_count += 1
        return status, False

    async def handle_game_action(self, pid, payload):
        if self.active_game is None:
            raise ValueError("No active game")
        if pid not in self.roster:
            raise ValueError("Not playing in this game")
        try:
            pending = await self.run_hook(self.active_game.handle_action, pid, payload)
        except ValueError:
            raise ValueError("Invalid game action") from None
        except Exception:
            await self.abort_game()
            raise ValueError("Game failed") from None
        try:
            await self.apply_turn(pending)
        except Exception:
            await self.abort_game()
            raise ValueError("Game failed") from None

    async def states(self, scores):
        def read_context():
            return self.context(totals=scores)

        public = checked_state(await invoke(self.active_game.public_state, read_context()))
        if self.match.get("phase_guard"):
            phase = public.get("phase_id")
            if not isinstance(phase, str) or not 1 <= len(phase) <= 80:
                raise ValueError("Invalid public phase_id")
        private = {}
        for pid in self.connections:
            if pid in self.roster:
                private[pid] = checked_state(await invoke(self.active_game.private_state, pid, read_context()))
        return public, private

    async def publish(self, states):
        public, private = states
        self.display_state = copy.deepcopy(public)
        await self.broadcast(event("game.state", public))
        for pid, ws in list(self.connections.items()):
            if pid in private:
                await self.send(pid, ws, event("game.private_state", private[pid]))

    async def snapshot_for(self, pid):
        public = private = None
        if self.active_game is not None:
            public = checked_state(await invoke(self.active_game.public_state, self.context()))
            if pid in self.roster:
                private = checked_state(await invoke(self.active_game.private_state, pid, self.context()))
        return {"session": self.public_dict(), "game_state": public, "private_state": private}


class SessionManager:
    def __init__(self):
        self.sessions: dict[str, Session] = {}

    def create(self, host_name, avatar_id=None):
        host = Player(str(uuid.uuid4()), host_name, is_host=True, avatar_id=avatar_id)
        session = Session(str(uuid.uuid4()), secrets.token_urlsafe(32), host.id)
        session.players[host.id] = host
        session.scores[host.id] = 0
        codes = {s.tv_code for s in self.sessions.values()}
        while not session.tv_code or session.tv_code in codes:
            session.tv_code = f"{secrets.randbelow(100000000):08d}"
        self.sessions[session.id] = session
        return session

    def get(self, session_id):
        session = self.sessions.get(session_id)
        if not session:
            raise HTTPException(404, "Session not found")
        session.ensure_open()
        return session

    def delete(self, session_id):
        self.sessions.pop(session_id, None)
