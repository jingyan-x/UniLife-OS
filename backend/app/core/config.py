import os
import sys
from pathlib import Path

from platformdirs import user_data_path

API_VERSION = "1"
DEV_ORIGINS = ("http://127.0.0.1:5173", "http://localhost:5173")
DESKTOP_ORIGINS = ("http://tauri.localhost", "https://tauri.localhost", "tauri://localhost")


def browser_origins() -> tuple[str, ...]:
    mode = os.getenv("UNILIFE_DESKTOP")
    if mode == "dev":
        return (*DESKTOP_ORIGINS, "http://127.0.0.1:1420")
    return DESKTOP_ORIGINS if mode == "1" else DEV_ORIGINS


def listen_port() -> int:
    value = os.environ.get("UNILIFE_PORT", "8000")
    if not (value.isascii() and value.isdecimal() and len(value) <= 5 and 1 <= int(value) <= 65535):
        raise ValueError("UNILIFE_PORT must be an integer between 1 and 65535")
    return int(value)


def data_directory(root: Path | str | None = None) -> Path:
    selected = root if root is not None else os.environ.get("UNILIFE_DATA_DIR")
    if selected:
        return Path(selected).expanduser().resolve()
    if getattr(sys, "frozen", False):
        return user_data_path("UniLife OS", appauthor=False) / "workbench"
    return Path(__file__).resolve().parents[3] / "data" / "workbench"
