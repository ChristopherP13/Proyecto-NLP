#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///

# ─── How to run ───
# 1. Install pinned uv: bash scripts/setup/bootstrap_uv.sh
# 2. Run:
#      ./.tools/uv run --script \
#      scripts/verification/validate_traceability.py --root .
# 3. Or make executable:
#      chmod +x scripts/verification/validate_traceability.py && \
#      scripts/verification/validate_traceability.py
# ──────────────────

"""Validate acceptance, task, and test traceability for PymePilot."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Final

TABLE_SEPARATOR: Final[re.Pattern[str]] = re.compile(r":?-{3,}:?")
STORY_ID: Final[re.Pattern[str]] = re.compile(r"US-\d+")
ACCEPTANCE_ID: Final[re.Pattern[str]] = re.compile(r"AC-\d+")
TASK_ID: Final[re.Pattern[str]] = re.compile(r"[A-Z][A-Z0-9]*-\d+")
REQUIRED_FILES: Final[tuple[str, ...]] = (
    "SPEC.md",
    "TASKS.md",
    "docs/MATRIZ_TRAZABILIDAD.md",
)
SPEC_HEADER: Final[tuple[str, ...]] = ("ID", "Historia", "Criterio observable")
TASK_HEADER: Final[tuple[str, ...]] = (
    "ID",
    "Objetivo",
    "Dependencias",
    "Archivos",
    "Pruebas requeridas",
    "Evidencia",
    "Estado",
)
MATRIX_HEADER: Final[tuple[str, ...]] = (
    "ID",
    "Requisito / aceptación",
    "Archivo o componente responsable",
    "Prueba principal",
    "Evidencia",
    "Estado inicial",
)


def markdown_tables(text: str) -> list[list[list[str]]]:
    """Parse contiguous Markdown pipe-table rows without separator rows."""
    tables: list[list[list[str]]] = []
    current: list[list[str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or not stripped.endswith("|"):
            if current:
                tables.append(current)
                current = []
            continue
        cells = [cell.strip() for cell in stripped[1:-1].split("|")]
        if cells and all(TABLE_SEPARATOR.fullmatch(cell) is not None for cell in cells):
            continue
        current.append(cells)
    if current:
        tables.append(current)
    return tables


def find_table(text: str, header: tuple[str, ...]) -> list[list[str]] | None:
    """Return the table with the requested header, if the document contains it."""
    for table in markdown_tables(text):
        if table[0] == list(header):
            return table
    return None


def check_ids(rows: list[list[str]], pattern: re.Pattern[str], label: str) -> list[str]:
    """Check identifiers in the first table column for shape and uniqueness."""
    findings: list[str] = []
    seen: set[str] = set()
    for row in rows:
        identifier = row[0] if row else ""
        if pattern.fullmatch(identifier) is None:
            findings.append(
                f"{label} row has invalid identifier: {identifier or '<empty>'}"
            )
        elif identifier in seen:
            findings.append(f"duplicate {label} identifier: {identifier}")
        seen.add(identifier)
    if not rows:
        findings.append(f"{label} table has no data rows")
    return findings


def validate_traceability(root: Path) -> list[str]:
    """Validate story, task, and acceptance traceability tables."""
    missing = [
        f"missing required traceability input: {relative_path}"
        for relative_path in REQUIRED_FILES
        if not (root / relative_path).is_file()
    ]
    if missing:
        return missing
    spec = (root / "SPEC.md").read_text(encoding="utf-8")
    tasks = (root / "TASKS.md").read_text(encoding="utf-8")
    matrix = (root / "docs/MATRIZ_TRAZABILIDAD.md").read_text(encoding="utf-8")
    return [
        *_validate_story_table(spec),
        *_validate_task_table(tasks),
        *_validate_acceptance_table(matrix),
    ]


def _validate_story_table(spec: str) -> list[str]:
    """Find malformed or duplicate user story rows."""
    story_table = find_table(spec, SPEC_HEADER)
    if story_table is None:
        return ["SPEC.md is missing the user story table with observable criteria"]
    rows = story_table[1:]
    findings = check_ids(rows, STORY_ID, "story")
    findings.extend(
        [
            f"story row lacks observable criteria: {row[0] if row else '<empty>'}"
            for row in rows
            if len(row) != len(SPEC_HEADER) or not row[1] or not row[2]
        ]
    )
    return findings


def _validate_task_table(tasks: str) -> list[str]:
    """Find malformed task rows or missing test and evidence fields."""
    task_table = find_table(tasks, TASK_HEADER)
    if task_table is None:
        return ["TASKS.md is missing the task table with test and evidence columns"]
    rows = task_table[1:]
    findings = check_ids(rows, TASK_ID, "task")
    findings.extend(
        [
            f"task row has {len(row)} columns, expected {len(TASK_HEADER)}"
            for row in rows
            if len(row) != len(TASK_HEADER)
        ]
    )
    required_columns = (
        "Objetivo",
        "Archivos",
        "Pruebas requeridas",
        "Evidencia",
        "Estado",
    )
    findings.extend(
        [
            f"task row lacks objective, files, test, evidence, or state: {row[0]}"
            for row in rows
            if len(row) == len(TASK_HEADER)
            and any(not row[TASK_HEADER.index(column)] for column in required_columns)
        ]
    )
    return findings


def _validate_acceptance_table(matrix: str) -> list[str]:
    """Find malformed acceptance rows or missing owner/test/evidence fields."""
    acceptance_table = find_table(matrix, MATRIX_HEADER)
    if acceptance_table is None:
        return ["docs/MATRIZ_TRAZABILIDAD.md is missing its acceptance table"]
    rows = acceptance_table[1:]
    findings = check_ids(rows, ACCEPTANCE_ID, "acceptance")
    findings.extend(
        [
            f"acceptance row has {len(row)} columns, expected {len(MATRIX_HEADER)}"
            for row in rows
            if len(row) != len(MATRIX_HEADER)
        ]
    )
    required_columns = (
        "Requisito / aceptación",
        "Archivo o componente responsable",
        "Prueba principal",
        "Evidencia",
        "Estado inicial",
    )
    findings.extend(
        [
            f"acceptance row lacks required field: {row[0]}"
            for row in rows
            if len(row) == len(MATRIX_HEADER)
            and any(not row[MATRIX_HEADER.index(column)] for column in required_columns)
        ]
    )
    return findings


class ValidatorArguments(argparse.Namespace):
    """Typed argparse namespace for the selected project root."""

    root: Path

    def __init__(self, default_root: Path) -> None:
        """Initialize the namespace with its default root."""
        super().__init__()
        self.root = default_root


def main() -> int:
    """Run traceability validation for the selected project root."""
    parser = argparse.ArgumentParser(
        description="Validate PymePilot stories, tasks, and acceptance evidence."
    )
    _ = parser.add_argument("--root", type=Path)
    arguments = ValidatorArguments(Path(__file__).resolve().parents[2])
    _ = parser.parse_args(namespace=arguments)
    root = arguments.root.resolve()
    if not root.is_dir():
        print(f"ERROR: project root is not a directory: {root}", file=sys.stderr)
        return 1

    findings = validate_traceability(root)
    if findings:
        for finding in findings:
            print(f"ERROR: {finding}", file=sys.stderr)
        return 1

    print(f"Traceability validation passed for {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
