# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///
# Run: PYTHONPATH=. ./.tools/uv run --script scripts/setup/set_admin_password.py
"""Interactively replace the administrator verifier in the private local environment."""

from __future__ import annotations

import getpass
import os
import tempfile
import warnings
from pathlib import Path

from app.services.auth import password_verifier


def main() -> None:
    """Prompt for a password and atomically update only its environment entry."""
    root = Path(__file__).resolve().parents[2]
    destination = root / ".env"
    if destination.is_symlink() or not destination.is_file():
        print("Se necesita un archivo .env local regular.")
        return
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Contraseña de administración: ")
            confirmation = getpass.getpass("Repite la contraseña: ")
    except getpass.GetPassWarning:
        print("No se puede ocultar la contraseña; se necesita una terminal.")
        return
    if not password or password != confirmation:
        print("La contraseña está vacía o no coincide; no se cambió la configuración.")
        return
    verifier = password_verifier(password)
    lines = destination.read_text(encoding="utf-8").splitlines(keepends=True)
    entries = [
        index
        for index, line in enumerate(lines)
        if line.startswith("PYME_ADMIN_PASSWORD_HASH=")
    ]
    if len(entries) != 1:
        print("La configuración debe contener una sola entrada de administrador.")
        return
    lines[entries[0]] = f"PYME_ADMIN_PASSWORD_HASH='{verifier}'\n"
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=root, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            os.fchmod(temporary.fileno(), 0o600)
            _ = temporary.writelines(lines)
        _ = temporary_path.replace(destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    print("Contraseña de administración configurada.")


if __name__ == "__main__":
    main()
