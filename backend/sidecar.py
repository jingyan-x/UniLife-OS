"""Local API entry point shared by the development launcher and frozen executable."""

from multiprocessing import freeze_support


def main() -> None:
    from app.core.config import listen_port

    try:
        port = listen_port()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    import uvicorn
    from app.main import app

    uvicorn.run(app, host="127.0.0.1", port=port, loop="asyncio", http="h11", ws="none")


if __name__ == "__main__":
    freeze_support()
    main()
