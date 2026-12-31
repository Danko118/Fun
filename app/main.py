import asyncio
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from . import saves
from .limits import BodyLimit, WS_BYTES
from .web import DIST, catalog, router, validate_avatar
from .games import GameRegistry
from .models import RoomOptions, ActionMessage, CreateSessionRequest, JoinSessionRequest, RejoinRequest, StartGameRequest
from .sessions import SessionManager, close_socket, event

BASE_DIR = Path(__file__).resolve().parent.parent
sessions = SessionManager()
games = GameRegistry(BASE_DIR / "games")


@asynccontextmanager
async def lifespan(app: FastAPI):
    games.load_all()
    network = getattr(app.state, "network", None)
    try:
        if network:
            tools = sum(p.manifest["kind"] == "tool" for p in games.plugins.values())
            src = BASE_DIR / "frontend" / "src"
            themes = len(list((src / "themes").glob("*.json")))
            languages = len(list((src / "locales").glob("*.json")))
            network.inventory = (tools, themes, languages)
            await network.start(app.version, len(games.plugins) - tools, len(catalog()))
        yield
    finally:
        if network:
            await network.stop()
        for session in list(sessions.sessions.values()):
            async with session.lock:
                if not session.ended:
                    await session.end()
                sessions.delete(session.id)


app = FastAPI(title="Fun Local Games API", version="1.0.0", lifespan=lifespan)
app.include_router(router)
if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
app.add_middleware(BodyLimit)


def require_admin(session_id: str, token: str | None):
    session = sessions.get(session_id)
    if not token or not secrets.compare_digest(token.encode(), session.admin_token.encode()):
        raise HTTPException(403, "Invalid admin token")
    return session


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api/games")
async def list_games():
    return games.list_games()


@app.get("/api/games/{game_id}/cover", include_in_schema=False)
async def game_cover(game_id: str):
    plugin = games.get(game_id)
    for ext in ("webp", "png", "jpg", "svg"):
        cover = plugin.files.get(f"assets/cover.{ext}")
        if cover:
            return public_file(cover)
    raise HTTPException(404, "Missing cover")


def public_file(path: Path | None):
    if not path or path.is_symlink() or not path.is_file():
        raise HTTPException(404, "Missing game file")
    mime = {".js": "text/javascript", ".css": "text/css"}.get(path.suffix)
    return FileResponse(path, media_type=mime, headers={
        "Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
    })


@app.get("/api/games/{game_id}/frontend/{name:path}", include_in_schema=False)
async def game_frontend(game_id: str, name: str):
    plugin = games.get(game_id)
    if not plugin.manifest["frontend_api_version"]:
        raise HTTPException(404, "No frontend")
    return public_file(plugin.files.get("frontend/" + name))


@app.get("/api/games/{game_id}/assets/{name:path}", include_in_schema=False)
async def game_asset(game_id: str, name: str):
    return public_file(games.get(game_id).files.get("assets/" + name))


@app.get("/api/games/{game_id}/rules")
async def game_rules(game_id: str):
    return {"markdown": games.get(game_id).rules}


@app.get("/api/games/{game_id}/options")
async def game_options(game_id: str):
    return games.get(game_id).options()


@app.get("/api/games/{game_id}/environments")
async def environments(game_id: str):
    return games.get(game_id).options()["environments"]


@app.get("/api/sessions/{session_id}/results")
async def results(session_id: str):
    session = sessions.get(session_id)
    async with session.lock:
        session.ensure_open()
        return {"results": list(session.results), "scores": session.scores.copy()}


@app.post("/api/sessions")
async def create_session(body: CreateSessionRequest):
    session = sessions.create(body.host_name, validate_avatar(body.avatar_id))
    return host_credentials(session)


def host_credentials(session):
    host = session.players[session.host_player_id]
    return {
        "session_id": session.id,
        "rejoin_token": host.rejoin_token,
        "admin_token": session.admin_token,
        "host_player": host.public_dict(),
    }


@app.post("/api/sessions/{session_id}/save")
async def save_session(session_id: str, x_admin_token: str | None = Header(default=None)):
    session = sessions.get(session_id)
    async with session.lock:
        require_admin(session_id, x_admin_token)
        return saves.export_session(session)


@app.post("/api/saves/preview")
def preview_save(body: saves.SaveInput):
    return saves.decode(body.data).summary()


@app.post("/api/saves/restore")
async def restore_save(body: saves.RestoreInput):
    archive = saves.decode(body.data)
    session = saves.restore(sessions, archive, body.host_id, catalog())
    return host_credentials(session)


@app.post("/api/sessions/{session_id}/claims")
async def request_seat(session_id: str, body: saves.ClaimInput):
    session = sessions.get(session_id)
    async with session.lock:
        result = saves.claim(session, body.player_id)
        host = session.host_player_id
        if host in session.connections:
            await session.send(host, session.connections[host],
                               event("seat.requested", {"player_id": body.player_id}))
        return result


@app.post("/api/sessions/{session_id}/claims/status")
async def claim_status(session_id: str, body: saves.ClaimStatus):
    session = sessions.get(session_id)
    async with session.lock:
        return saves.status(session, body)


@app.post("/api/sessions/{session_id}/claims/cancel")
async def cancel_claim(session_id: str, body: saves.ClaimStatus):
    session = sessions.get(session_id)
    async with session.lock:
        current = saves.status(session, body)
        if current["status"] == "approved":
            return current
        if current["status"] == "pending":
            if body.player_id in session.applicants:
                del session.applicants[body.player_id]
                await session.control()
            else:
                del session.claims[body.ticket]
        return {"status": "cancelled"}


@app.post("/api/sessions/{session_id}/claims/approve")
async def approve_seat(session_id: str, body: saves.ApproveInput,
                       x_admin_token: str | None = Header(default=None)):
    session = sessions.get(session_id)
    async with session.lock:
        require_admin(session_id, x_admin_token)
        player = saves.approve(session, body)
        await session.broadcast(event("player.updated", {"player": player.public_dict()}))
        return {"ok": True}


@app.get("/api/sessions/{session_id}")
async def get_session(session_id: str):
    session = sessions.get(session_id)
    async with session.lock:
        session.ensure_open()
        return session.public_dict()


@app.post("/api/sessions/{session_id}/join")
async def join_session(session_id: str, body: JoinSessionRequest):
    return await register_player(session_id, body)


async def register_player(session_id: str, body: JoinSessionRequest | RejoinRequest):
    session = sessions.get(session_id)
    async with session.lock:
        validate_avatar(body.avatar_id)
        if body.player_id is None and session.options.approval:
            return await session.apply_for_seat(body)
        player, rejoined = session.join(body)
        if rejoined and (body.display_name or body.avatar_id):
            await session.broadcast(event("player.updated", {"player": player.public_dict()}))
        return {
            "player": player.public_dict(),
            "rejoin_token": player.rejoin_token,
            "rejoined": rejoined,
            "session": session.public_dict(),
        }


@app.post("/api/sessions/{session_id}/rejoin")
async def rejoin_session(session_id: str, body: RejoinRequest):
    return await register_player(session_id, body)


@app.post("/api/sessions/{session_id}/leave")
async def leave_session(session_id: str, body: RejoinRequest):
    session = sessions.get(session_id)
    async with session.lock:
        session.authenticate(body.player_id, body.rejoin_token)
        await session.kick(body.player_id, voluntary=True)
        return {"ok": True}


@app.post("/api/sessions/{session_id}/players/{player_id}/kick")
async def kick_player(session_id: str, player_id: str, x_admin_token: str | None = Header(default=None)):
    session = sessions.get(session_id)
    async with session.lock:
        require_admin(session_id, x_admin_token)
        await session.kick(player_id)
        return {"ok": True, "session": session.public_dict()}


@app.post("/api/sessions/{session_id}/games/{game_id}/start")
async def start_game(session_id: str, game_id: str, body: StartGameRequest | None = None,
                     x_admin_token: str | None = Header(default=None)):
    session = sessions.get(session_id)
    async with session.lock:
        require_admin(session_id, x_admin_token)
        state = await session.start_game(games.get(game_id), body)
        return {"ok": True, "game": game_id, "state": state, "match": session.match}


@app.post("/api/sessions/{session_id}/games/stop")
async def stop_game(session_id: str, x_admin_token: str | None = Header(default=None)):
    session = sessions.get(session_id)
    async with session.lock:
        require_admin(session_id, x_admin_token)
        session.ensure_open()
        await session.stop_game()
        return {"ok": True, "session": session.public_dict()}


@app.post("/api/sessions/{session_id}/end")
async def end_session(session_id: str, x_admin_token: str | None = Header(default=None)):
    session = sessions.get(session_id)
    async with session.lock:
        require_admin(session_id, x_admin_token)
        await session.end()
        sessions.delete(session_id)
        return {"ok": True}


async def dispatch(session, pid, ws, frame):
    try:
        if frame.get("text") is None:
            raise ValueError("Expected text JSON")
        raw = json.loads(frame["text"])
        # Reject non-finite numbers and lone surrogates before sending data to plugins.
        json.dumps(raw, ensure_ascii=False, allow_nan=False).encode()
        message = ActionMessage.model_validate(raw)
    except (ValueError, RecursionError):
        response = event("error", {"message": "Invalid message"})
    else:
        if message.type == "game.action" and message.action_id is not None:
            try:
                code, repeated = await session.tracked_action(pid, message)
            except (ValueError, RecursionError):
                code, repeated = "invalid_action", False
            response = event("game.ack", {"match_id": message.match_id, "action_id": message.action_id,
                                          "code": code, "duplicate": repeated})
        elif message.type == "game.action":
            try:
                if message.phase_id is not None or (session.match and session.match.get("phase_guard")):
                    raise ValueError("action_id required")
                if message.match_id is not None and (
                    not session.match or session.match["match_id"] != message.match_id
                ):
                    raise ValueError("This match has ended")
                await session.handle_game_action(pid, message.payload)
                return
            except ValueError as exc:
                response = event("error", {"message": str(exc)})
        elif message.type == "session.ping":
            response = event("session.pong", {})
        else:
            response = event("error", {"message": "Unsupported message type"})
    await session.send(pid, ws, response)


@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str, player_id: str, token: str):
    try:
        session = sessions.get(session_id)
    except HTTPException:
        await close_socket(websocket, 4403)
        return
    try:
        async with session.lock:
            try:
                player = session.authenticate(player_id, token)
            except HTTPException:
                await close_socket(websocket, 4403)
                return
            await websocket.accept()
            await session.connect(player, websocket)
        while session.connections.get(player_id) is websocket:
            frame = await websocket.receive()
            if frame["type"] == "websocket.disconnect":
                break
            if len((frame.get("text") or "").encode()) + len(frame.get("bytes") or b"") > WS_BYTES:
                await close_socket(websocket, 1009)
                break
            if not player.budget.take():
                await close_socket(websocket, 1008)
                break
            async with session.lock:
                if session.connections.get(player_id) is not websocket:
                    break
                await dispatch(session, player_id, websocket, frame)
    except WebSocketDisconnect:
        pass
    finally:
        async with session.lock:
            await session.disconnect(player_id, websocket)


@app.post("/api/sessions/{session_id}/options")
async def update_options(session_id: str, body: RoomOptions, x_admin_token: str | None = Header(default=None)):
    session = sessions.get(session_id)
    async with session.lock:
        require_admin(session_id, x_admin_token)
        if body.capacity < len(session.players):
            raise HTTPException(409, "room.capacity")
        session.options = body
        if body.locked or not body.approval:
            session.applicants.clear()
            await session.control()
        await session.broadcast(event("session.options", body.model_dump()))
        return {"ok": True}


@app.post("/api/sessions/{session_id}/requests/{pid}/{choice}")
async def decide_request(session_id: str, pid: str, choice: str, x_admin_token: str | None = Header(default=None)):
    session = sessions.get(session_id)
    async with session.lock:
        require_admin(session_id, x_admin_token)
        if choice not in ("accept", "reject"):
            raise HTTPException(422, "Invalid decision")
        await session.decide(pid, choice == "accept")
        return {"ok": True}


@app.post("/api/sessions/{session_id}/transfer/{pid}")
async def transfer(session_id: str, pid: str, x_admin_token: str | None = Header(default=None)):
    session = sessions.get(session_id)
    async with session.lock:
        require_admin(session_id, x_admin_token)
        old = session.host_player_id
        if session.match or pid == old or pid not in session.connections:
            raise HTTPException(409, "room.transfer")
        session.players[old].is_host = False
        session.players[pid].is_host = True
        session.host_player_id = pid
        session.admin_token = secrets.token_urlsafe(32)
        await session.broadcast(event("session.host", {"player_id": pid}))
        await session.control()
        return {"ok": True}


@app.post("/api/sessions/{session_id}/reset")
async def reset_scores(session_id: str, x_admin_token: str | None = Header(default=None)):
    session = sessions.get(session_id)
    async with session.lock:
        require_admin(session_id, x_admin_token)
        if session.match:
            raise HTTPException(409, "save.active_game")
        session.scores = dict.fromkeys(session.players, 0)
        await session.broadcast(event("session.scores", {"scores": session.scores}))
        return {"ok": True}


@app.websocket("/tv/{code}")
async def television(ws: WebSocket, code: str):
    # This socket never enters the player registry or dispatches client actions.
    await ws.accept()
    session = next((s for s in sessions.sessions.values() if s.tv_code == code), None)
    if not session or session.ended:
        await close_socket(ws, 4003)
        return
    changed = asyncio.Event()
    changed.set()
    session.displays.add(changed)
    incoming = asyncio.create_task(ws.receive())
    waiter = None
    try:
        while True:
            waiter = asyncio.create_task(changed.wait())
            await asyncio.wait((incoming, waiter), return_when=asyncio.FIRST_COMPLETED)
            if incoming.done():
                if incoming.result()["type"] != "websocket.disconnect":
                    await close_socket(ws, 1008)
                return
            async with session.lock:
                changed.clear()
                if session.ended:
                    break
                frame = {"session": session.public_dict(), "game_state": session.display_state}
            await asyncio.wait_for(ws.send_json(frame), timeout=5)
        await close_socket(ws, 4003)
    except (WebSocketDisconnect, OSError, asyncio.TimeoutError):
        await close_socket(ws, 1011)
    finally:
        session.displays.discard(changed)
        tasks = [task for task in (incoming, waiter) if task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
