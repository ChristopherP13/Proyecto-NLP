import secrets

from app.services.auth import password_verifier, verify_password


def test_verifier_accepts_only_matching_password() -> None:
    password = secrets.token_urlsafe(24)
    verifier = password_verifier(password)

    assert verify_password(password, verifier)
    assert not verify_password(secrets.token_urlsafe(24), verifier)


def test_verifiers_are_salted_and_missing_configuration_fails_closed() -> None:
    password = secrets.token_urlsafe(24)
    first = password_verifier(password)
    second = password_verifier(password)

    assert first != second
    assert not verify_password(password, "")
    assert not verify_password(password, "scrypt$invalid")
