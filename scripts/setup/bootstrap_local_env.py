#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///

# --- How to run ---
# 1. Bootstrap project uv: bash scripts/setup/bootstrap_uv.sh
# 2. Run: ./.tools/uv run --script scripts/setup/bootstrap_local_env.py
# 3. Or run after setting executable permission: ./scripts/setup/bootstrap_local_env.py
# ------------------
"""Create the local environment without replacing existing configuration."""

from __future__ import annotations

import os
import secrets
import tempfile
from pathlib import Path
from typing import Final

SECRET_SIZES: Final[tuple[tuple[str, int], ...]] = (
    ("POSTGRES_PASSWORD", 32),
    ("N8N_ENCRYPTION_KEY", 32),
    ("PYME_N8N_SERVICE_TOKEN", 24),
    ("TELEGRAM_INTERNAL_TOKEN", 24),
)


def main() -> None:
    """Publish a complete private environment file without overwriting one."""
    root = Path(__file__).resolve().parents[2]
    destination = root / ".env"
    if destination.exists() or destination.is_symlink():
        print(".env already exists; left unchanged.")
        return

    template = (root / ".env.example").read_text(encoding="utf-8")
    for key, size in SECRET_SIZES:
        template = template.replace(f"{key}=\n", f"{key}={secrets.token_hex(size)}\n")

    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=root) as temporary:
        os.fchmod(temporary.fileno(), 0o600)
        _ = temporary.write(template)
        temporary.flush()
        try:
            os.link(temporary.name, destination)
        except FileExistsError:
            print(".env already exists; left unchanged.")
            return
    print(".env created with private permissions.")


if __name__ == "__main__":
    main()
