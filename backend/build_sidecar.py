"""Build the standalone local API executable with the current platform's Python."""

import os
import platform
import shutil
import sys
import sysconfig
import tempfile
from pathlib import Path


def native_target() -> str:
    if sys.platform == "win32":
        arch = {"win-amd64": "x86_64", "win-arm64": "aarch64"}.get(sysconfig.get_platform())
        suffix = "pc-windows-msvc"
    else:
        arch = {"arm64": "aarch64", "aarch64": "aarch64", "x86_64": "x86_64"}.get(platform.machine().lower())
        suffix = {"darwin": "apple-darwin", "linux": "unknown-linux-gnu"}.get(sys.platform)
        if sys.platform == "linux" and "musl" in str(sysconfig.get_config_var("MULTIARCH")):
            suffix = "unknown-linux-musl"
    if not arch or not suffix:
        raise ValueError(f"Unsupported native sidecar platform: {sysconfig.get_platform()}")
    return f"{arch}-{suffix}"


def stage_sidecar(backend: Path) -> Path:
    extension = ".exe" if sys.platform == "win32" else ""
    source = backend / "dist" / ("unilife-backend" + extension)
    folder = backend.parent / "src-tauri" / "binaries"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"unilife-backend-{native_target()}{extension}"
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as output:
        temp = Path(output.name)
    try:
        shutil.copy2(source, temp)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    return target


def main() -> None:
    import PyInstaller.__main__
    from pydantic.plugin import _schema_validator

    backend = Path(__file__).resolve().parent
    build = backend / "build"
    os.environ.setdefault("PYINSTALLER_CONFIG_DIR", str(build / "cache"))
    PyInstaller.__main__.run(
        [
            "--name",
            "unilife-backend",
            "--onefile",
            "--noupx",
            "--distpath",
            str(backend / "dist"),
            "--specpath",
            str(build),
            "--workpath",
            str(build / "work"),
            "--paths",
            str(backend),
            "--paths",
            str(backend.parent),
            "--add-data",
            f"{backend.parent / 'integrations' / 'suat'}:integrations/suat",
            # These packages read their installed distribution metadata at runtime.
            "--recursive-copy-metadata",
            "pydantic-ai",
            # Logfire inspects this validator's Python source when FastAPI first creates a model.
            "--add-data",
            f"{_schema_validator.__file__}:pydantic/plugin",
            "--exclude-module",
            "pytest",
            "--exclude-module",
            "playwright",
            str(backend / "sidecar.py"),
        ]
    )
    print(f"Tauri sidecar: {stage_sidecar(backend)}")


if __name__ == "__main__":
    main()
