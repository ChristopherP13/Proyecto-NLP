from __future__ import annotations

import getpass
import secrets
import warnings
from typing import TYPE_CHECKING

import pytest
from app.services.auth import password_verifier
from app.services.users import UserStore
from scripts.setup import manage_users

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[UserStore, str]:
    old_password = secrets.token_urlsafe(20)
    monkeypatch.setenv("PYME_USERS_FILE", str(tmp_path / "users.json"))
    monkeypatch.setenv("PYME_ADMIN_PASSWORD_HASH", password_verifier(old_password))
    return UserStore.from_environment(), old_password


def test_reset_admin_updates_local_verifier_and_preserves_other_users(
    store: tuple[UserStore, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    users, old_password = store
    other_password = secrets.token_urlsafe(20)
    new_password = secrets.token_urlsafe(20)
    _ = users.create_user("operator", "Operator", "operator", other_password)
    before = users.list_users()
    answers = iter((new_password, new_password))

    def prompt(_prompt: str) -> str:
        return next(answers)

    monkeypatch.setattr(getpass, "getpass", prompt)

    result = manage_users.main(["reset-admin", "--username", "admin"])

    assert result == 0
    assert users.authenticate("admin", old_password) is None
    auth = users.authenticate("admin", new_password)
    assert auth is not None
    assert auth.source == "local_store"
    assert users.authenticate("operator", other_password) is not None
    assert users.list_users()[1] == before[1]
    path = tmp_path / "users.json"
    assert path.stat().st_mode & 0o777 == 0o600
    output = capsys.readouterr()
    assert new_password not in output.out + output.err
    assert "scrypt$" not in output.out + output.err


def test_reset_rejects_inactive_admin_before_prompt_or_write(
    store: tuple[UserStore, str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    users, old_password = store
    _ = users.create_user("admin2", "Second Admin", "admin", secrets.token_urlsafe(20))
    _ = users.update_user("admin", active=False)
    original = (tmp_path / "users.json").read_bytes()
    prompted: list[bool] = []
    replacement = secrets.token_urlsafe(20)

    def prompt(_prompt: str) -> str:
        prompted.append(True)
        return replacement

    monkeypatch.setattr(getpass, "getpass", prompt)
    result = manage_users.main(["reset-admin", "--username", "admin"])

    assert result == 1
    assert not prompted
    assert (tmp_path / "users.json").read_bytes() == original
    _ = users.update_user("admin", active=True)
    assert users.authenticate("admin", old_password) is not None
    assert users.authenticate("admin", replacement) is None


@pytest.mark.parametrize("entries", [("", ""), ("first", "second")])
def test_reset_rejects_empty_or_mismatched_passwords(
    store: tuple[UserStore, str],
    monkeypatch: pytest.MonkeyPatch,
    entries: tuple[str, str],
    tmp_path: Path,
) -> None:
    users, old_password = store
    answers = iter(entries)

    def prompt(_prompt: str) -> str:
        return next(answers)

    monkeypatch.setattr(getpass, "getpass", prompt)

    assert manage_users.main(["reset-admin", "--username", "admin"]) == 1
    assert users.authenticate("admin", old_password) is not None
    assert not (tmp_path / "users.json").exists()


@pytest.mark.parametrize(
    "failure", [getpass.GetPassWarning, EOFError, KeyboardInterrupt]
)
def test_reset_aborts_when_secure_prompt_is_unavailable(
    store: tuple[UserStore, str],
    monkeypatch: pytest.MonkeyPatch,
    failure: type[BaseException],
    tmp_path: Path,
) -> None:
    users, old_password = store

    def prompt(_prompt: str) -> str:
        if failure is getpass.GetPassWarning:
            warnings.warn("unsafe", getpass.GetPassWarning, stacklevel=1)
        raise failure

    monkeypatch.setattr(getpass, "getpass", prompt)
    assert manage_users.main(["reset-admin", "--username", "admin"]) == 1
    assert users.authenticate("admin", old_password) is not None
    assert not (tmp_path / "users.json").exists()
