from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Final
from zipfile import ZipFile

import pytest
from scripts.etl.adventureworks import Checksum, verify_archive_members, verify_file

if TYPE_CHECKING:
    from pathlib import Path

EXPECTED_BYTES: Final[bytes] = b"snapshot"
VALID_SHA256: Final[str] = hashlib.sha256(EXPECTED_BYTES).hexdigest()
INVALID_SHA256: Final[str] = hashlib.sha256(b"tampered").hexdigest()


@pytest.mark.parametrize(
    ("expected_byte_count", "expected_sha256", "expected_finding"),
    [
        (8, VALID_SHA256, None),
        (7, VALID_SHA256, "byte count mismatch"),
        (8, INVALID_SHA256, "SHA-256 mismatch"),
    ],
)
def test_snapshot_checksum_enforces_size_and_digest(
    tmp_path: Path,
    expected_byte_count: int,
    expected_sha256: str,
    expected_finding: str | None,
) -> None:
    source = tmp_path / "snapshot.bin"
    _ = source.write_bytes(EXPECTED_BYTES)
    checksum = Checksum("snapshot.bin", expected_byte_count, expected_sha256)

    findings = verify_file(source, checksum)

    if expected_finding is None:
        assert findings == []
    else:
        assert any(expected_finding in finding for finding in findings)


@pytest.mark.parametrize(
    ("member_name", "expected_sha256", "expected_finding"),
    [
        ("snapshot.bin", VALID_SHA256, None),
        ("snapshot.bin", INVALID_SHA256, "SHA-256 mismatch"),
        ("missing.bin", VALID_SHA256, "missing archive member"),
    ],
)
def test_archive_member_verification_enforces_pinned_checksum(
    tmp_path: Path,
    member_name: str,
    expected_sha256: str,
    expected_finding: str | None,
) -> None:
    archive_path = tmp_path / "snapshot.zip"
    with ZipFile(archive_path, "w") as archive:
        archive.writestr("snapshot.bin", EXPECTED_BYTES)
    checksum = Checksum(member_name, len(EXPECTED_BYTES), expected_sha256)

    findings = verify_archive_members(archive_path, (checksum,))

    if expected_finding is None:
        assert findings == []
    else:
        assert any(expected_finding in finding for finding in findings)
