#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["pydantic>=2.12,<3"]
# ///

# ─── How to run ───
# PYTHONPATH=. ./.tools/uv run --script scripts/setup/manage_users.py list
# PYTHONPATH=. ./.tools/uv run --script scripts/setup/manage_users.py \
#   add --username operador1 --name "Operador Comercial" --role operator
# PYTHONPATH=. ./.tools/uv run --script scripts/setup/manage_users.py \
#   reset-admin --username admin
# ──────────────────

"""CLI helper to manage local PymePilot CRM internal users."""

from __future__ import annotations

import argparse
import getpass
import sys
import warnings

from app.services.users import ROLE_LABELS, UserRole, UserStore


class _CliArgs(argparse.Namespace):
    command: str = "list"
    username: str = ""
    name: str = ""
    role: UserRole = "operator"


def _add_user(store: UserStore, args: _CliArgs) -> int:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Contraseña para el nuevo usuario: ")
            confirmation = getpass.getpass("Repite la contraseña: ")
    except getpass.GetPassWarning:
        print("Se necesita una terminal interactiva para ingresar la contraseña.")
        return 1
    if not password or password != confirmation:
        print("La contraseña está vacía o no coincide.")
        return 1
    try:
        summary = store.create_user(args.username, args.name, args.role, password)
    except ValueError as err:
        print(f"Error: {err}")
        return 1
    role_label = ROLE_LABELS[summary.role]
    print(
        f"Usuario creado: {summary.username} ({summary.display_name}, rol={role_label})"
    )
    return 0


def _reset_admin(store: UserStore, username: str) -> int:
    try:
        target = next(
            (
                user
                for user in store.list_users()
                if user.username == username.strip().lower()
            ),
            None,
        )
        if target is None or target.role != "admin" or not target.active:
            print("No se encontró una cuenta de administrador.")
            return 1
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Nueva contraseña: ")
            confirmation = getpass.getpass("Repite la contraseña: ")
        if not password or password != confirmation:
            print("La contraseña está vacía o no coincide.")
            return 1
        _ = store.update_user(username, new_password=password)
    except getpass.GetPassWarning:
        print("Se necesita una terminal interactiva para ingresar la contraseña.")
        return 1
    except (EOFError, KeyboardInterrupt):
        print("Restablecimiento cancelado.")
        return 1
    except ValueError:
        print("No se pudo restablecer la contraseña.")
        return 1
    print("Contraseña de administrador restablecida en el almacén local.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Manage local CRM internal users without exposing hashes."""
    parser = argparse.ArgumentParser(description="Manage local PymePilot CRM users.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    _ = subparsers.add_parser("list", help="List configured internal users.")

    add_parser = subparsers.add_parser("add", help="Add a local CRM user.")
    _ = add_parser.add_argument("--username", required=True)
    _ = add_parser.add_argument("--name", required=True)
    _ = add_parser.add_argument(
        "--role", choices=("admin", "operator", "viewer"), required=True
    )

    del_parser = subparsers.add_parser("delete", help="Delete a local CRM user.")
    _ = del_parser.add_argument("--username", required=True)

    reset_parser = subparsers.add_parser(
        "reset-admin", help="Reset an administrator password."
    )
    _ = reset_parser.add_argument("--username", required=True)

    args = parser.parse_args(argv, namespace=_CliArgs())
    store = UserStore.from_environment()
    if args.command == "list":
        users = store.list_users()
        if not users:
            print("No hay usuarios configurados.")
            return 0
        for item in users:
            state = "activo" if item.active else "inactivo"
            role_label = ROLE_LABELS[item.role]
            print(
                item.username,
                item.display_name,
                role_label,
                state,
                item.source,
                sep="\t",
            )
        return 0
    if args.command == "delete":
        try:
            removed = store.delete_user(args.username)
        except ValueError as err:
            print(f"Error: {err}")
            return 1
        print(f"Usuario eliminado: {removed.username}")
        return 0
    if args.command == "reset-admin":
        return _reset_admin(store, args.username)
    return _add_user(store, args)


if __name__ == "__main__":
    sys.exit(main())
