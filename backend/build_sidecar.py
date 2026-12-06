"""Build the standalone local API executable with the current platform's Python."""

import os
from pathlib import Path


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


if __name__ == "__main__":
    main()
