from __future__ import annotations

import getpass
import re
import runpy
import secrets
import shutil
import stat
from pathlib import Path
from typing import TYPE_CHECKING, Final

from app.services.auth import verify_password

if TYPE_CHECKING:
    import pytest

ROOT: Final[Path] = Path(__file__).resolve().parents[2]


def test_creates_private_env_with_fresh_internal_secrets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = tmp_path / "scripts" / "setup" / "bootstrap_local_env.py"
    script.parent.mkdir(parents=True)
    _ = shutil.copyfile(ROOT / "scripts/setup/bootstrap_local_env.py", script)
    _ = shutil.copyfile(ROOT / ".env.example", tmp_path / ".env.example")

    _ = runpy.run_path(str(script), run_name="__main__")
    output = capsys.readouterr()

    env = tmp_path / ".env"
    lines = env.read_text(encoding="utf-8").splitlines()
    values = dict(
        line.split("=", 1) for line in lines if line and not line.startswith("#")
    )
    sizes = (
        ("POSTGRES_PASSWORD", 64),
        ("N8N_ENCRYPTION_KEY", 64),
        ("PYME_N8N_SERVICE_TOKEN", 48),
        ("TELEGRAM_INTERNAL_TOKEN", 48),
    )
    for key, length in sizes:
        assert bool(re.fullmatch(r"[0-9a-f]+", values[key]))
        assert len(values[key]) == length
        assert values[key] not in output.out + output.err
    assert len({values[key] for key, _ in sizes}) == 4
    assert all(
        values[key] == ""
        for key in (
            "OPENROUTER_API_KEY",
            "GOOGLE_SHEETS_SPREADSHEET_ID",
            "TELEGRAM_BOT_TOKEN",
            "PYME_ADMIN_PASSWORD_HASH",
        )
    )
    assert stat.S_IMODE(env.stat().st_mode) == 0o600


def test_existing_env_is_left_byte_for_byte_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = tmp_path / "scripts" / "setup" / "bootstrap_local_env.py"
    script.parent.mkdir(parents=True)
    _ = shutil.copyfile(ROOT / "scripts/setup/bootstrap_local_env.py", script)
    env = tmp_path / ".env"
    original = b"existing local configuration\r\n"
    _ = env.write_bytes(original)

    _ = runpy.run_path(str(script), run_name="__main__")
    output = capsys.readouterr()

    assert env.read_bytes() == original
    assert "exists" in output.out
    assert original.decode().strip() not in output.out + output.err


def test_admin_setup_writes_only_a_verifier_without_printing_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "scripts" / "setup" / "set_admin_password.py"
    script.parent.mkdir(parents=True)
    _ = shutil.copyfile(ROOT / "scripts/setup/set_admin_password.py", script)
    env = tmp_path / ".env"
    _ = env.write_text("OTHER=value\nPYME_ADMIN_PASSWORD_HASH=\n", encoding="utf-8")
    password = secrets.token_urlsafe(32)

    def prompt(_message: str) -> str:
        return password

    monkeypatch.setattr("getpass.getpass", prompt)

    _ = runpy.run_path(str(script), run_name="__main__")

    output = capsys.readouterr()
    lines = env.read_text(encoding="utf-8").splitlines()
    verifier = lines[1].split("=", 1)[1].strip("'")
    assert lines[0] == "OTHER=value"
    assert verify_password(password, verifier)
    assert password not in output.out + output.err
    assert verifier not in output.out + output.err
    assert stat.S_IMODE(env.stat().st_mode) == 0o600


def test_admin_setup_refuses_to_prompt_when_input_cannot_be_hidden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "scripts" / "setup" / "set_admin_password.py"
    script.parent.mkdir(parents=True)
    _ = shutil.copyfile(ROOT / "scripts/setup/set_admin_password.py", script)
    env = tmp_path / ".env"
    original = "PYME_ADMIN_PASSWORD_HASH=\n"
    _ = env.write_text(original, encoding="utf-8")

    def insecure_prompt(_message: str) -> str:
        raise getpass.GetPassWarning

    monkeypatch.setattr("getpass.getpass", insecure_prompt)
    _ = runpy.run_path(str(script), run_name="__main__")

    assert env.read_text(encoding="utf-8") == original
