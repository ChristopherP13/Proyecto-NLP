"""Password verifier for the single configured administrator."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Final

SCRYPT_N: Final = 16384
SCRYPT_R: Final = 8
SCRYPT_P: Final = 1
SALT_BYTES: Final = 16
KEY_BYTES: Final = 32


def password_verifier(password: str) -> str:
    """Create a salted verifier for a nonempty password."""
    if not password:
        msg = "La contraseña no puede estar vacía."
        raise ValueError(msg)
    salt = secrets.token_bytes(SALT_BYTES)
    key = hashlib.scrypt(
        password.encode(),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=KEY_BYTES,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${key.hex()}"


def verify_password(password: str, verifier: str) -> bool:
    """Fail closed for empty, malformed, or unsupported verifier values."""
    if not password or not verifier:
        return False
    try:
        algorithm, n, r, p, salt_hex, key_hex = verifier.split("$")
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(key_hex)
        if (
            algorithm != "scrypt"
            or (n, r, p) != (str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P))
            or len(salt) != SALT_BYTES
            or len(expected) != KEY_BYTES
        ):
            return False
        actual = hashlib.scrypt(
            password.encode(),
            salt=salt,
            n=SCRYPT_N,
            r=SCRYPT_R,
            p=SCRYPT_P,
            dklen=KEY_BYTES,
        )
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)
