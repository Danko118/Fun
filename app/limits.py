"""Inbound budgets for the single-process LAN server."""
import time
from dataclasses import dataclass, field

from starlette.responses import JSONResponse

WS_BYTES = 128 * 1024
HTTP_BYTES = 2 * 1024 * 1024
BURST = 60
PER_SECOND = 30


@dataclass
class MessageBudget:
    remaining: float = BURST
    last: float = field(default_factory=time.monotonic)

    def take(self):
        now = time.monotonic()
        self.remaining = min(BURST, self.remaining + (now - self.last) * PER_SECOND)
        self.last = now
        if self.remaining < 1:
            return False
        self.remaining -= 1
        return True


class BodyLimit:
    """Check streamed JSON before FastAPI parses it, including chunked requests."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)
        body = bytearray()
        while True:
            frame = await receive()
            if frame["type"] == "http.disconnect":
                return
            data = frame.get("body", b"")
            if len(body) + len(data) > HTTP_BYTES:
                return await JSONResponse({"detail": "Request too large"}, 413)(scope, receive, send)
            body.extend(data)
            if not frame.get("more_body"):
                break

        async def replay():
            nonlocal body
            if body is None:
                return await receive()
            data, body = bytes(body), None
            return {"type": "http.request", "body": data, "more_body": False}

        await self.app(scope, replay, send)
