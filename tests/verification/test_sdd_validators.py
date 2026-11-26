from __future__ import annotations

import runpy
import shutil
import sys
from pathlib import Path
from typing import Final

import pytest

REPOSITORY_ROOT: Final[Path] = Path(__file__).resolve().parents[2]


def test_sdd_validator_rejects_missing_artifact_when_root_is_empty(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    validator = REPOSITORY_ROOT / "scripts/verification/validate_sdd.py"
    monkeypatch.setattr(sys, "argv", [str(validator), "--root", str(root)])

    with pytest.raises(SystemExit) as exit_info:
        _ = runpy.run_path(str(validator), run_name="__main__")

    assert exit_info.value.code == 1
    assert "missing required artifact: SPEC.md" in capsys.readouterr().err


def test_traceability_validator_rejects_duplicate_acceptance_id_in_matrix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "project"
    for relative_path in ("SPEC.md", "TASKS.md", "docs/MATRIZ_TRAZABILIDAD.md"):
        target = root / relative_path
        _ = target.parent.mkdir(parents=True, exist_ok=True)
        _ = shutil.copyfile(REPOSITORY_ROOT / relative_path, target)

    matrix_path = root / "docs/MATRIZ_TRAZABILIDAD.md"
    matrix = matrix_path.read_text(encoding="utf-8")
    matrix_lines = matrix.splitlines()
    acceptance_index = next(
        index for index, line in enumerate(matrix_lines) if line.startswith("| AC-01 |")
    )
    matrix_lines.insert(acceptance_index + 1, matrix_lines[acceptance_index])
    _ = matrix_path.write_text("\n".join(matrix_lines) + "\n", encoding="utf-8")
    validator = REPOSITORY_ROOT / "scripts/verification/validate_traceability.py"
    monkeypatch.setattr(sys, "argv", [str(validator), "--root", str(root)])

    with pytest.raises(SystemExit) as exit_info:
        _ = runpy.run_path(str(validator), run_name="__main__")

    assert exit_info.value.code == 1
    assert "duplicate acceptance identifier: AC-01" in capsys.readouterr().err
