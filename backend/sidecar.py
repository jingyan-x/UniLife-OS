"""Local API entry point shared by the development launcher and frozen executable."""

from multiprocessing import freeze_support
import errno
import os
import socket
import sys
from threading import Thread


def run_desktop(app, port: int) -> None:
    import uvicorn

    class DesktopServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if self.started:
                # The shell trusts the listener reported by its own child over this private pipe.
                print(f"UNILIFE_READY {listener.getsockname()[1]}", flush=True)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        if sys.platform == "win32":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            listener.bind(("127.0.0.1", port))
        except OSError as exc:
            if exc.errno not in (errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", 10048)):
                raise
            # Another instance won the small race after the shell probed the port.
            listener.bind(("127.0.0.1", 0))
        config = uvicorn.Config(app, loop="asyncio", http="h11", ws="none", access_log=False)
        server = DesktopServer(config)

        def watch_parent():
            try:
                os.read(sys.stdin.fileno(), 1)
            finally:
                server.should_exit = True

        Thread(target=watch_parent, name="desktop-lifetime", daemon=True).start()
        server.run(sockets=[listener])


def main() -> None:
    from app.core.config import listen_port

    try:
        port = listen_port()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    import uvicorn
    from app.main import app

    if os.getenv("UNILIFE_DESKTOP") in ("1", "dev"):
        run_desktop(app, port)
    else:
        uvicorn.run(app, host="127.0.0.1", port=port, loop="asyncio", http="h11", ws="none")


if __name__ == "__main__":
    freeze_support()
    main()
