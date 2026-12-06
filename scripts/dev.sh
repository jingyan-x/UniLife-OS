#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
for python in "$root/backend/.venv/bin/python" "$root/backend/.venv/Scripts/python.exe"; do
  if [[ -x "$python" ]]; then
    exec "$python" "$root/scripts/dev.py"
  fi
done
exec python3 "$root/scripts/dev.py"
