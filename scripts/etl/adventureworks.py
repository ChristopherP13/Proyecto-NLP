#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx2[http2,brotli,zstd]==2.16.2"]
# ///

# ─── How to run ───
# 1. Install pinned uv: bash scripts/setup/bootstrap_uv.sh
# 2. Download: ./.tools/uv run --script scripts/etl/adventureworks.py download
# 3. Verify: ./.tools/uv run --script scripts/etl/adventureworks.py verify
# 4. Or make executable:
#      chmod +x scripts/etl/adventureworks.py && \
#      scripts/etl/adventureworks.py download
# ──────────────────

"""Download and verify the pinned DemoDB AdventureWorks snapshot."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import socket
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from zipfile import BadZipFile, ZipFile

import httpx2

MANIFEST_URL: Final[str] = (
    "https://demodb.dev/research-snapshots/adventureworks.manifest.json"
)
MANIFEST_SHA256: Final[str] = (
    "c48b8386f63c6d935926921d28a2105da1f03805c16f32e13959a89bc1a23c4d"
)


@dataclass(frozen=True, slots=True)
class Checksum:
    """Expected filename, optional byte count, and SHA-256 digest."""

    filename: str
    byte_count: int | None
    sha256: str


@dataclass(frozen=True, slots=True)
class RemoteArtifact:
    """An upstream file tied to its expected checksum."""

    url: str
    checksum: Checksum


MANIFEST: Final[RemoteArtifact] = RemoteArtifact(
    MANIFEST_URL,
    Checksum("manifest.json", None, MANIFEST_SHA256),
)
PARTS: Final[tuple[RemoteArtifact, ...]] = (
    RemoteArtifact(
        "https://demodb.dev/research-snapshots/adventureworks.zip.part-0001",
        Checksum(
            "adventureworks.zip.part-0001",
            20_971_520,
            "9a5d586d7779ce91fbb141f5daa5f453daf7b0e49387f892fba7f5c24c33ef30",
        ),
    ),
    RemoteArtifact(
        "https://demodb.dev/research-snapshots/adventureworks.zip.part-0002",
        Checksum(
            "adventureworks.zip.part-0002",
            20_971_520,
            "eb00b80f73cb1e124441ec4b2515e0f5bb108ac65e53d094646149424490c41b",
        ),
    ),
    RemoteArtifact(
        "https://demodb.dev/research-snapshots/adventureworks.zip.part-0003",
        Checksum(
            "adventureworks.zip.part-0003",
            20_971_520,
            "faf45183fc6b45868416010ae5e749f8a6449f2f69b7068c426ab29650cefeb8",
        ),
    ),
    RemoteArtifact(
        "https://demodb.dev/research-snapshots/adventureworks.zip.part-0004",
        Checksum(
            "adventureworks.zip.part-0004",
            20_971_520,
            "c351734b030d0f0c1fc86901706e3628ca610d643b3f88e7c10590d0d3ba8cf3",
        ),
    ),
    RemoteArtifact(
        "https://demodb.dev/research-snapshots/adventureworks.zip.part-0005",
        Checksum(
            "adventureworks.zip.part-0005",
            8_727_279,
            "502ad22fdb4bc5ce72a68f0a731e87f5c3565523bf982aaee09e7a58dce6d536",
        ),
    ),
)
ARCHIVE_CHECKSUM: Final[Checksum] = Checksum(
    "adventureworks.zip",
    92_613_359,
    "4500e5223c3784f3bee90b69a085e746a48d46373d77c931fb1f0ee52b30f800",
)
SELECTED_MEMBERS: Final[tuple[Checksum, ...]] = (
    Checksum(
        "metadata/schema.json",
        1_646_031,
        "b960a972e3a2c05071aa68670057cc81996cb08f52312e96431a756f6960d9d8",
    ),
    Checksum(
        "data/csv/adventureworks.Production.Product.csv",
        89_275,
        "31e845158531b44ce4dd545220db49d5d58b765247fc9452c0555bb22defb1cd",
    ),
    Checksum(
        "data/csv/adventureworks.Production.ProductCategory.csv",
        334,
        "7e999150740026dd666bf3dcb48a8671d3b1fcc43b2aee6142d0e4bf803a4636",
    ),
    Checksum(
        "data/csv/adventureworks.Production.ProductSubcategory.csv",
        2_864,
        "fefedc95b9eb385b0d0031e2e993929e07e7c50aa101409b778ffc5a1991a86a",
    ),
    Checksum(
        "data/csv/adventureworks.Production.ProductInventory.csv",
        81_446,
        "d9d61278b55463f3e2dde83e9207514b25df3517372736c7af4ff04e65a15e83",
    ),
    Checksum(
        "data/csv/adventureworks.Purchasing.ProductVendor.csv",
        40_335,
        "d7c80f80139ff64bfe5585fdd80668fb7a1f350e7743b98c2dd70c098d8e6f79",
    ),
    Checksum(
        "data/csv/adventureworks.Purchasing.Vendor.csv",
        7_300,
        "3587cce8721256b3bb1c3d6be697366f73d5c169e35df73d05ad3b271d30a5a8",
    ),
    Checksum(
        "data/csv/adventureworks.Purchasing.PurchaseOrderHeader.csv",
        517_110,
        "d103abcdbc97ef92c2bb7c5bcb9032b17705807e205ab8e892395eae7d6edab6",
    ),
    Checksum(
        "data/csv/adventureworks.Purchasing.PurchaseOrderDetail.csv",
        868_908,
        "2eb9e29dce22a79b734d24d95ed7cd1d62e51662c19c664a249881ee8f251a17",
    ),
)
LIMITS: Final[httpx2.Limits] = httpx2.Limits(
    max_connections=200,
    max_keepalive_connections=40,
    keepalive_expiry=30.0,
)
TIMEOUT: Final[httpx2.Timeout] = httpx2.Timeout(
    connect=5.0,
    read=30.0,
    write=10.0,
    pool=10.0,
)
SOCKET_OPTIONS: Final[tuple[tuple[int, int, int], ...]] = (
    (socket.IPPROTO_TCP, socket.TCP_NODELAY, 1),
)


def file_digest(path: Path) -> tuple[int, str]:
    """Return a file's byte count and SHA-256 digest."""
    digest = hashlib.sha256()
    byte_count = 0
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
            byte_count += len(chunk)
    return byte_count, digest.hexdigest()


def verify_file(path: Path, expected: Checksum) -> list[str]:
    """Return mismatches between a local file and its pinned checksum."""
    if not path.is_file():
        return [f"missing snapshot file: {path}"]
    byte_count, sha256 = file_digest(path)
    return verify_measurement(byte_count, sha256, expected)


def verify_measurement(
    byte_count: int,
    sha256: str,
    expected: Checksum,
) -> list[str]:
    """Compare observed size and digest with a pinned checksum."""
    findings: list[str] = []
    if expected.byte_count is not None and byte_count != expected.byte_count:
        findings.append(f"byte count mismatch for {expected.filename}")
    if sha256 != expected.sha256:
        findings.append(f"SHA-256 mismatch for {expected.filename}")
    return findings


def verify_archive_members(
    archive_path: Path,
    expected_members: tuple[Checksum, ...],
) -> list[str]:
    """Verify selected member bytes without extracting unrelated snapshot tables."""
    findings: list[str] = []
    try:
        with ZipFile(archive_path) as archive:
            for expected in expected_members:
                try:
                    content = archive.read(expected.filename)
                except KeyError:
                    findings.append(f"missing archive member: {expected.filename}")
                else:
                    findings.extend(
                        verify_measurement(
                            len(content),
                            hashlib.sha256(content).hexdigest(),
                            expected,
                        )
                    )
    except BadZipFile:
        findings.append(f"invalid ZIP archive: {archive_path}")
    return findings


def create_client() -> httpx2.Client:
    """Create an HTTP/2 client with the project's network defaults."""
    transport = httpx2.HTTPTransport(
        http2=True,
        retries=3,
        limits=LIMITS,
        socket_options=SOCKET_OPTIONS,
    )
    return httpx2.Client(
        transport=transport,
        timeout=TIMEOUT,
        follow_redirects=True,
    )


def download_artifact(
    client: httpx2.Client,
    artifact: RemoteArtifact,
    output_directory: Path,
) -> Path:
    """Stream an upstream artifact without content-encoding transformations."""
    destination = output_directory / artifact.checksum.filename
    with client.stream(
        "GET",
        artifact.url,
        headers={"Accept-Encoding": "identity"},
    ) as response:
        _ = response.raise_for_status()
        with destination.open("wb") as downloaded:
            for chunk in response.iter_raw(chunk_size=1024 * 1024):
                _ = downloaded.write(chunk)
    return destination


def assemble_archive(output_directory: Path) -> Path:
    """Concatenate the five verified parts in their pinned order."""
    archive_path = output_directory / ARCHIVE_CHECKSUM.filename
    with archive_path.open("wb") as archive:
        for part in PARTS:
            with (output_directory / part.checksum.filename).open("rb") as source:
                shutil.copyfileobj(source, archive, length=1024 * 1024)
    return archive_path


def download_snapshot(client: httpx2.Client, output_directory: Path) -> list[str]:
    """Download and verify the manifest, archive parts, and assembled ZIP."""
    output_directory.mkdir(parents=True, exist_ok=True)
    manifest_path = download_artifact(client, MANIFEST, output_directory)
    findings = verify_file(manifest_path, MANIFEST.checksum)
    if findings:
        return findings

    for part in PARTS:
        part_path = download_artifact(client, part, output_directory)
        findings = verify_file(part_path, part.checksum)
        if findings:
            return findings
        print(f"Verified {part.checksum.filename}")

    archive_path = assemble_archive(output_directory)
    findings = verify_file(archive_path, ARCHIVE_CHECKSUM)
    if findings:
        return findings
    return verify_archive_members(archive_path, SELECTED_MEMBERS)


def verify_snapshot(
    manifest_path: Path,
    archive_path: Path,
    parts_directory: Path,
) -> list[str]:
    """Verify the downloaded manifest, each part, and assembled archive."""
    artifacts = [
        (manifest_path, MANIFEST.checksum),
        *((parts_directory / part.checksum.filename, part.checksum) for part in PARTS),
        (archive_path, ARCHIVE_CHECKSUM),
    ]
    findings: list[str] = []
    for path, expected in artifacts:
        findings.extend(verify_file(path, expected))
    if findings:
        return findings
    return verify_archive_members(archive_path, SELECTED_MEMBERS)


class Arguments(argparse.Namespace):
    """Typed command-line arguments for download and verification modes."""

    download_mode: bool
    output: Path
    manifest: Path
    archive: Path
    parts_directory: Path

    def __init__(self, default_output: Path) -> None:
        """Initialize file paths relative to the raw-data directory."""
        super().__init__()
        self.download_mode = False
        self.output = default_output
        self.manifest = default_output / MANIFEST.checksum.filename
        self.archive = default_output / ARCHIVE_CHECKSUM.filename
        self.parts_directory = default_output


def main() -> int:
    """Download or verify the pinned AdventureWorks research snapshot."""
    default_output = Path(__file__).resolve().parents[2] / "data/raw"
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    download_parser = subparsers.add_parser("download")
    verify_parser = subparsers.add_parser("verify")
    _ = download_parser.add_argument("--output", type=Path, default=default_output)
    download_parser.set_defaults(download_mode=True)
    verify_parser.set_defaults(download_mode=False)
    _ = verify_parser.add_argument(
        "--manifest", type=Path, default=default_output / MANIFEST.checksum.filename
    )
    _ = verify_parser.add_argument(
        "--archive", type=Path, default=default_output / ARCHIVE_CHECKSUM.filename
    )
    _ = verify_parser.add_argument(
        "--parts-directory", type=Path, default=default_output
    )
    arguments = Arguments(default_output)
    _ = parser.parse_args(namespace=arguments)

    if arguments.download_mode:
        try:
            with create_client() as client:
                findings = download_snapshot(client, arguments.output)
        except httpx2.HTTPError as error:
            print(f"ERROR: snapshot download failed: {error}", file=sys.stderr)
            return 1
        result = f"Verified download: {arguments.output / ARCHIVE_CHECKSUM.filename}"
    else:
        findings = verify_snapshot(
            arguments.manifest,
            arguments.archive,
            arguments.parts_directory,
        )
        result = f"Verified {arguments.archive}"

    if findings:
        for finding in findings:
            print(f"ERROR: {finding}", file=sys.stderr)
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
