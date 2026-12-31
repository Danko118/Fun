"""Run with python -m app. Pass the bound socket directly to Uvicorn."""
import argparse
import errno
import socket
import sys

from itertools import chain

import uvicorn

from .limits import WS_BYTES
from .network import Network


def bind_server(host, port=None):
    ports = [port] if port is not None else chain([80], range(8080, 65536))
    for candidate in ports:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((host, candidate))
            sock.listen(128)
            return sock
        except OSError as exc:
            sock.close()
            if port is not None or exc.errno not in (errno.EACCES, errno.EPERM, errno.EADDRINUSE):
                raise
    raise OSError("No available port in 80, 8080..65535")


def main():
    if sys.argv[1:] == ["validate"]:
        from .validate import validate
        raise SystemExit(1 if validate() else 0)
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-mdns", action="store_true", help="Disable multicast DNS")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, help="Require this port instead of automatic selection")
    args = parser.parse_args()
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("port must be 1..65535")
    with bind_server(args.host, args.port) as sock:
        port = sock.getsockname()[1]
        from .main import app
        app.state.network = Network(sock.getsockname()[0], port, not args.no_mdns)
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(errors="replace")
        config = uvicorn.Config(app, host=args.host, port=port, access_log=False,
                                log_level="warning", ws_max_size=WS_BYTES, ws_max_queue=16,
                                ws_ping_interval=15, ws_ping_timeout=15)
        uvicorn.Server(config).run(sockets=[sock])


if __name__ == "__main__":
    main()
