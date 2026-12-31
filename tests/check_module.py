"""Run from the project root after npm ci in frontend. No build step here."""
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.main import app, games


def check():
    doc = (ROOT / "docs/GAME_CREATION.md").read_text(encoding="utf-8")
    bundle = (ROOT / "frontend/dist/index.html").read_bytes()
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        games.games_dir = Path(tmp)
        for name in ("manifest.json", "game.py", "frontend/index.js", "frontend/style.css", "rules.md"):
            pattern = r"^### " + re.escape(name) + r"\n\n```\w+\n(.*?)\n```"
            code = re.search(pattern, doc, re.MULTILINE | re.DOTALL)
            assert code, name
            path = Path(tmp, "demo", name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(code.group(1), encoding="utf-8")
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            until = time.monotonic() + 6
            while not server.started:
                if not thread.is_alive() or time.monotonic() > until:
                    raise RuntimeError("Server did not start")
                time.sleep(0.01)
            assert list(games.plugins) == ["demo"]
            subprocess.run(["node", "test-module.cjs", url], cwd=ROOT / "frontend", check=True, timeout=60)
            assert (ROOT / "frontend/dist/index.html").read_bytes() == bundle
        finally:
            server.should_exit = True
            thread.join(5)


if __name__ == "__main__":
    check()
