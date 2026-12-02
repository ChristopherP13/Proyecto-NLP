from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from presentacion.build_presentation import (
    PresentationDeck,
    build_presentation_bytes,
    load_deck,
    main,
)
from pydantic import TypeAdapter, ValidationError
from scripts.verification.inspect_pdfs import inspect_pdf

REPO_ROOT = Path(__file__).resolve().parents[2]
SLIDES_PATH = REPO_ROOT / "presentacion" / "slides.json"


def test_slides_json_validates_cp1252_and_excludes_secrets() -> None:
    deck = load_deck(SLIDES_PATH)
    assert 1 <= len(deck.slides) <= 10
    assert len(deck.slides) == 10

    raw_text = SLIDES_PATH.read_text(encoding="utf-8")
    assert "SUP-DEMO-01" not in raw_text
    assert not re.search(r"sk-or-[A-Za-z0-9_-]+", raw_text)
    assert not re.search(r"\b\d{8,}:[A-Za-z0-9_-]{30,}\b", raw_text)


def test_build_presentation_and_inspect_pdf_in_tmp_path(tmp_path: Path) -> None:
    output_pdf = tmp_path / "Presentacion.pdf"
    render_dir = tmp_path / "renders"

    exit_code = main(["--slides", str(SLIDES_PATH), "--output", str(output_pdf)])
    assert exit_code == 0
    assert output_pdf.is_file()

    report = inspect_pdf(
        output_pdf,
        render_dir,
        max_pages=10,
        required_texts=("PymePilot", "AdventureWorks", "synthetic_demo", "TRM"),
        forbidden_texts=("SUP-DEMO-01",),
    )
    assert report.passed is True
    assert report.page_count == 10
    assert report.extracted_text_length > 1000
    assert len(report.rendered_pages) == 10
    assert all(
        Path(page).is_file() and Path(page).stat().st_size > 0
        for page in report.rendered_pages
    )

    pdfinfo_bin = shutil.which("pdfinfo")
    assert pdfinfo_bin is not None
    info = subprocess.run(  # noqa: S603 - Fixed binary resolved via shutil.which.
        [pdfinfo_bin, str(output_pdf)],
        text=True,
        capture_output=True,
        check=True,
        timeout=15,
    )
    assert "841.89 x 473.39 pts" in info.stdout


def test_deck_model_rejects_extra_fields_and_bad_numbering() -> None:
    payload = TypeAdapter(dict[str, object]).validate_json(
        SLIDES_PATH.read_text(encoding="utf-8")
    )
    bad_extra: dict[str, object] = {**payload, "unexpected": "value"}
    with pytest.raises(ValidationError):
        _ = PresentationDeck.model_validate(bad_extra)

    deck = load_deck(SLIDES_PATH)
    first_bytes = build_presentation_bytes(deck)
    assert first_bytes.startswith(b"%PDF-")

    bad_first_slide = deck.slides[0].model_copy(update={"number": 2})
    with pytest.raises(ValidationError):
        _ = PresentationDeck(
            title=deck.title,
            footer_left=deck.footer_left,
            slides=(bad_first_slide, *deck.slides[1:]),
        )


def test_repo_presentacion_pdf_passes_inspection(tmp_path: Path) -> None:
    repo_pdf = REPO_ROOT / "Presentacion.pdf"
    assert repo_pdf.is_file()

    report = inspect_pdf(
        repo_pdf,
        tmp_path / "repo-renders",
        max_pages=10,
        required_texts=("PymePilot", "AdventureWorks", "synthetic_demo", "TRM"),
        forbidden_texts=("SUP-DEMO-01",),
    )
    assert report.passed is True
    assert report.page_count <= 10
