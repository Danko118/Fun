"""Portable lobby snapshots. Never serialize a Session, Player or game object."""
import base64
import binascii
import secrets
import time
import uuid
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

LIMIT = 2 * 1024 * 1024
MAX_TEXT = 1024 * 1024
CLAIM_TTL = 300
Id = Annotated[str, Field(pattern=r"^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$")]
Points = Annotated[int, Field(ge=-(2**53-1), le=2**53-1)]
Name = Annotated[str, Field(min_length=1, max_length=128)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class SavedPlayer(Strict):
    id: Id
    display_name: str = Field(min_length=1, max_length=24)
    avatar_id: Name | None
    score: Points


class SavedResult(Strict):
    match_id: Id
    game_id: Name
    api_version: int = Field(ge=0, le=1)
    environment_id: Name | None
    winners: list[Id]
    points: dict[Id, Points]
    stats: dict[Name, Points]

    @model_validator(mode="after")
    def check_winners(self):
        if not set(self.winners) <= self.points.keys() or len(set(self.winners)) != len(self.winners):
            raise ValueError("Invalid winners")
        return self


class Archive(Strict):
    format_version: int = Field(ge=1, le=1)
    saved_at: datetime
    host_id: Id
    players: list[SavedPlayer] = Field(min_length=1, max_length=256)
    results: list[SavedResult] = Field(max_length=5000)

    @model_validator(mode="after")
    def check_ids(self):
        ids = {p.id for p in self.players}
        if len(ids) != len(self.players) or self.host_id not in ids or not self.saved_at.tzinfo:
            raise ValueError("Invalid players or timestamp")
        if len({r.match_id for r in self.results}) != len(self.results):
            raise ValueError("Duplicate match")
        return self

    def summary(self):
        return {"players": self.players, "host_id": self.host_id, "saved_at": self.saved_at,
                "games_played": len(self.results), "format_version": self.format_version}


class SaveInput(Strict):
    data: str = Field(min_length=1, max_length=MAX_TEXT)


class RestoreInput(SaveInput):
    host_id: Id | None = None


def export_session(session):
    session.ensure_open()
    if session.active_game is not None:
        raise HTTPException(409, "save.active_game")
    try:
        archive = Archive(
            format_version=1, saved_at=datetime.now(timezone.utc), host_id=session.host_player_id,
            players=[SavedPlayer(id=p.id, display_name=p.display_name, avatar_id=p.avatar_id,
                                 score=session.scores[p.id]) for p in session.players.values()],
            results=session.results,
        )
    except ValidationError:
        raise HTTPException(422, "save.unsupported") from None
    raw = archive.model_dump_json().encode()
    if len(raw) > LIMIT:
        raise HTTPException(413, "save.large")
    data = "FUN1." + base64.urlsafe_b64encode(zlib.compress(raw)).decode("ascii")
    if len(data) > MAX_TEXT:
        raise HTTPException(413, "save.large")
    return {"data": data, **archive.summary()}


def decode(data):
    if len(data) > MAX_TEXT or not data.startswith("FUN1."):
        raise HTTPException(422, "save.format")
    try:
        packed = base64.b64decode(data[5:], altchars=b"-_", validate=True)
        stream = zlib.decompressobj()
        raw = stream.decompress(packed, LIMIT + 1)
        if len(raw) > LIMIT or not stream.eof or stream.unused_data:
            raise ValueError("Invalid archive")
        return Archive.model_validate_json(raw)
    except (ValueError, zlib.error, binascii.Error):
        raise HTTPException(422, "save.invalid") from None


def restore(manager, archive, host_id, avatars):
    from .sessions import Player
    host_id = host_id or archive.host_id
    host = next((p for p in archive.players if p.id == host_id), None)
    if host is None:
        raise HTTPException(422, "save.host")
    session = manager.create(host.display_name)
    mapping = {}
    for saved in archive.players:
        if saved.id == host_id:
            player = session.players[session.host_player_id]
        else:
            player = Player(str(uuid.uuid4()), saved.display_name, reserved=True)
            session.players[player.id] = player
        player.avatar_id = saved.avatar_id if saved.avatar_id in avatars else None
        session.scores[player.id] = saved.score
        mapping[saved.id] = player.id
    for result in archive.results:
        # Past matches can include participants who left before the save.
        for pid in result.points:
            if pid not in mapping:
                mapping[pid] = str(uuid.uuid4())
        session.results.append({
            **result.model_dump(), "match_id": str(uuid.uuid4()),
            "points": {mapping[pid]: score for pid, score in result.points.items()},
            "winners": [mapping[pid] for pid in result.winners],
        })
    return session


class ClaimInput(Strict):
    player_id: Id


class ApproveInput(ClaimInput):
    code: str = Field(pattern=r"^[0-9]{6}$")


class ClaimStatus(ClaimInput):
    ticket: str = Field(min_length=32, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")


@dataclass
class Claim:
    pid: str
    code: str
    expires: float


def prune(session):
    session.ensure_open()
    now = time.monotonic()
    session.claims = {key: c for key, c in session.claims.items()
                      if c.expires > now and c.pid in session.players}


def available(session, pid):
    prune(session)
    if session.active_game is not None:
        raise HTTPException(409, "save.active_game")
    player = session.players.get(pid)
    if player is None or not player.reserved or player.is_host:
        raise HTTPException(409, "claim.taken")
    return player


def claim(session, pid):
    available(session, pid)
    codes = {c.code for c in session.claims.values()}
    if len(codes) >= 512 or sum(c.pid == pid for c in session.claims.values()) >= 8:
        raise HTTPException(429, "claim.limit")
    code = f"{secrets.randbelow(1000000):06d}"
    while code in codes:
        code = f"{secrets.randbelow(1000000):06d}"
    ticket = secrets.token_urlsafe(32)
    session.claims[ticket] = Claim(pid, code, time.monotonic() + CLAIM_TTL)
    return {"ticket": ticket, "code": code, "expires_in": CLAIM_TTL}


def approve(session, body):
    player = available(session, body.player_id)
    for ticket, current in session.claims.items():
        if current.pid == player.id and secrets.compare_digest(current.code, body.code):
            # The selected phone already holds this random secret. It only becomes
            # valid for rejoin after confirmation. The short code never authenticates.
            player.rejoin_token = ticket
            player.reserved = False
            session.claims = {k: c for k, c in session.claims.items() if c.pid != player.id}
            return player
    raise HTTPException(422, "claim.code")


def status(session, body):
    prune(session)
    player = session.players.get(body.player_id)
    if player and not player.reserved and secrets.compare_digest(player.rejoin_token, body.ticket):
        return {"status": "approved", "player": player.public_dict()}
    session.prune_applicants()
    item = session.applicants.get(body.player_id)
    if item and secrets.compare_digest(item[0].rejoin_token, body.ticket):
        return {"status": "pending", "expires_in": max(0, int(item[2] - time.monotonic()))}
    pending = session.claims.get(body.ticket)
    if pending and pending.pid == body.player_id:
        return {"status": "pending", "expires_in": max(0, int(pending.expires - time.monotonic()))}
    return {"status": "expired"}
