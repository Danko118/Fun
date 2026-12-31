"""Local web assets. Only the server operator can add files."""
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "frontend" / "dist"
AVATARS = ROOT / "avatars"
router = APIRouter()


def catalog():
    return {path.name: path for path in sorted(AVATARS.glob("*"))
            if re.fullmatch(r"[a-zA-Z0-9_-]+\.(svg|png|jpg|webp)", path.name)
            and not path.is_symlink() and path.is_file()}


def validate_avatar(avatar_id):
    if avatar_id is not None and avatar_id not in catalog():
        raise HTTPException(422, "Unknown avatar")
    return avatar_id


@router.get("/api/avatars")
def list_avatars():
    return [{"id": name, "url": f"/avatars/{name}"} for name in catalog()]


@router.get("/avatars/{name}", include_in_schema=False)
def avatar(name: str):
    path = catalog().get(name)
    if path is None:
        raise HTTPException(404, "Avatar not found")
    return FileResponse(path, headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


@router.get("/shared/{group}/{name}", include_in_schema=False)
def shared_image(group: str, name: str):
    directory = ROOT / "shared" / group
    path = directory / name
    if (group not in {"cards", "dice"}
            or not re.fullmatch(r"[a-z0-9-]+\.svg", name)
            or directory.is_symlink() or path.is_symlink() or not path.is_file()):
        raise HTTPException(404, "Shared image not found")
    return FileResponse(path, media_type="image/svg+xml", headers={
        "Content-Security-Policy": "default-src 'none'; img-src 'self'",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/api/network")
def network(request: Request):
    local = bool(request.client and request.client.host in ("127.0.0.1", "::1"))
    server_ip, port = request.scope.get("server") or ("127.0.0.1", 80)
    service = getattr(request.app.state, "network", None)
    if service:
        return service.public(local, server_ip)
    # Direct ASGI deployment: no reliable knowledge of the bind interface.
    return {"addresses": [], "interfaces": [], "port": port, "domain": None,
            "mdns": "disabled", "primary": None if local else server_ip}


@router.get("/", include_in_schema=False)
def index():
    page = DIST / "index.html"
    if not page.is_file():
        raise HTTPException(503, "Build frontend with npm run build")
    return FileResponse(page, headers={"Cache-Control": "no-cache"})
