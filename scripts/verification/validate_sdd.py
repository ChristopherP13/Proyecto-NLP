#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///

# ─── How to run ───
# 1. Install pinned uv: bash scripts/setup/bootstrap_uv.sh
# 2. Run:
#      ./.tools/uv run --script scripts/verification/validate_sdd.py --root .
# 3. Or make executable:
#      chmod +x scripts/verification/validate_sdd.py && \
#      scripts/verification/validate_sdd.py
# ──────────────────

"""Validate SDD documents and acceptance metadata for PymePilot."""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Final

REQUIRED_DOCUMENTS: Final[tuple[str, ...]] = (
    "SPEC.md",
    "PLAN.md",
    "TASKS.md",
    "AGENTS.md",
    "docs/MATRIZ_TRAZABILIDAD.md",
    "docs/CONTEXTO_ACADEMICO.md",
    "docs/DICCIONARIO_DATOS.md",
    "docs/LIMITACIONES.md",
    "docs/DEMO.md",
)
REQUIRED_SKILLS: Final[tuple[str, ...]] = (
    "adventureworks-data",
    "commercial-optimization",
    "n8n-webhook-contract",
    "secure-confirmed-write",
    "streamlit-crm",
    "telegram-customer-isolation",
)
STORY_ROW: Final[re.Pattern[str]] = re.compile(
    r"^\|\s*(US-\d+)\s*\|([^|]*)\|([^|]*)\|\s*$"
)
PROVENANCE_MARKERS: Final[tuple[str, ...]] = (
    "adventureworks_original",
    "adventureworks_derived",
    "synthetic_demo",
    "external_verified",
    "business_sheet",
    "source_record_id",
    "loaded_at",
)


def validate_sdd(root: Path) -> list[str]:
    """Validate required SDD documents, stories, skills, and provenance."""
    return [
        *_validate_documents(root),
        *_validate_skills(root),
        *_validate_stories(root),
        *_validate_provenance(root),
    ]


def _validate_documents(root: Path) -> list[str]:
    """Find missing or empty required documents."""
    missing = [
        f"missing required artifact: {relative_path}"
        for relative_path in REQUIRED_DOCUMENTS
        if not (root / relative_path).is_file()
    ]
    empty = [
        f"required artifact is empty: {relative_path}"
        for relative_path in REQUIRED_DOCUMENTS
        if (root / relative_path).is_file()
        and not (root / relative_path).read_text(encoding="utf-8").strip()
    ]
    return [*missing, *empty]


def _validate_skills(root: Path) -> list[str]:
    """Find missing or empty required skill procedures."""
    skill_files = [
        (skill, root / "skills" / skill / "SKILL.md") for skill in REQUIRED_SKILLS
    ]
    missing = [
        f"missing skill procedure: skills/{skill}/SKILL.md"
        for skill, skill_file in skill_files
        if not skill_file.is_file()
    ]
    empty = [
        f"skill procedure is empty: skills/{skill}/SKILL.md"
        for skill, skill_file in skill_files
        if skill_file.is_file() and not skill_file.read_text(encoding="utf-8").strip()
    ]
    return [*missing, *empty]


def _validate_stories(root: Path) -> list[str]:
    """Find malformed or duplicate acceptance stories."""
    spec_path = root / "SPEC.md"
    if not spec_path.is_file():
        return []
    spec = spec_path.read_text(encoding="utf-8")
    section = "## Historias y criterios de aceptación"
    if section not in spec:
        return [f"SPEC.md is missing section: {section}"]
    section_content = spec.split(section, maxsplit=1)[1].split("\n## ", maxsplit=1)[0]
    stories = [
        (match.group(1), match.group(2), match.group(3))
        for line in section_content.splitlines()
        if (match := STORY_ROW.fullmatch(line.strip())) is not None
    ]
    story_counts = Counter(story_id for story_id, _, _ in stories)
    findings = [
        f"duplicate acceptance story: {story_id}"
        for story_id, count in story_counts.items()
        if count > 1
    ]
    findings.extend(
        [
            f"acceptance story needs a story and observable criterion: {story_id}"
            for story_id, story, criterion in stories
            if not story.strip() or not criterion.strip()
        ]
    )
    if not stories:
        findings.append("SPEC.md acceptance section has no US-* table rows")
    return findings


def _validate_provenance(root: Path) -> list[str]:
    """Find missing provenance labels in the data dictionary."""
    dictionary_path = root / "docs/DICCIONARIO_DATOS.md"
    if not dictionary_path.is_file():
        return []
    dictionary = dictionary_path.read_text(encoding="utf-8")
    return [
        f"data dictionary is missing provenance marker: {marker}"
        for marker in PROVENANCE_MARKERS
        if marker not in dictionary
    ]


class ValidatorArguments(argparse.Namespace):
    """Typed argparse namespace for the selected project root."""

    root: Path

    def __init__(self, default_root: Path) -> None:
        """Initialize the namespace with its default root."""
        super().__init__()
        self.root = default_root


def main() -> int:
    """Run SDD validation for the selected project root."""
    parser = argparse.ArgumentParser(
        description="Validate required PymePilot SDD artifacts."
    )
    _ = parser.add_argument("--root", type=Path)
    arguments = ValidatorArguments(Path(__file__).resolve().parents[2])
    _ = parser.parse_args(namespace=arguments)
    root = arguments.root.resolve()
    if not root.is_dir():
        print(f"ERROR: project root is not a directory: {root}", file=sys.stderr)
        return 1

    findings = validate_sdd(root)
    if findings:
        for finding in findings:
            print(f"ERROR: {finding}", file=sys.stderr)
        return 1

    print(f"SDD validation passed for {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
