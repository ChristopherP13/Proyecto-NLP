#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["pydantic>=2.12,<3"]
# ///

# --- How to run ---
# 1. Bootstrap project uv: bash scripts/setup/bootstrap_uv.sh
# 2. Run:
#      ./.tools/uv run --script scripts/verification/inspect_pdfs.py \
#        --pdf evidencias/pdf-publico/cotizacion-publica-demo.pdf \
#        --render-dir evidencias/pdf-publico
# 3. Or execute after chmod +x: ./scripts/verification/inspect_pdfs.py --pdf ...
# ------------------

"""Verify generated PDFs using pdfinfo, pdftotext, and pdftoppm page renders."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from collections.abc import Sequence

_PAGES_RE = re.compile(r"^Pages:\s*(\d+)\s*$", re.MULTILINE)


class PdfInspectionReport(BaseModel):
    """Structured inspection outcome for a generated PDF."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    pdf_path: str
    render_dir: str
    page_count: int
    extracted_text_length: int
    rendered_pages: tuple[str, ...]
    missing_required: tuple[str, ...]
    forbidden_hits: tuple[str, ...]
    findings: tuple[str, ...]
    passed: bool


def _require_tool(name: str) -> str:
    tool_path = shutil.which(name)
    if tool_path is None:
        msg = f"Required PDF inspection binary not found in PATH: {name}"
        raise RuntimeError(msg)
    return tool_path


def _run_tool(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - Fixed binary path resolved via shutil.which.
        argv,
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )


def parse_pdfinfo_pages(output: str) -> int:
    """Extract total page count from `pdfinfo` output."""
    match = _PAGES_RE.search(output)
    if match is None:
        msg = "pdfinfo output does not include a Pages line"
        raise ValueError(msg)
    return int(match.group(1))


def _page_sort_key(path: Path) -> int:
    suffix = path.stem.rsplit("-", maxsplit=1)[-1]
    return int(suffix) if suffix.isdigit() else 0


def _collect_text_findings(
    extracted_text: str,
    required_texts: Sequence[str],
    forbidden_texts: Sequence[str],
) -> tuple[list[str], list[str], list[str]]:
    findings: list[str] = []
    lowered = extracted_text.lower()
    missing_required = [item for item in required_texts if item.lower() not in lowered]
    forbidden_hits = [item for item in forbidden_texts if item.lower() in lowered]
    if not extracted_text.strip():
        findings.append("pdftotext extracted empty text")
    findings.extend(f"missing required text: {item}" for item in missing_required)
    findings.extend(f"forbidden text present: {item}" for item in forbidden_hits)
    return missing_required, forbidden_hits, findings


def inspect_pdf(
    pdf_path: Path,
    render_dir: Path,
    *,
    max_pages: int | None = None,
    required_texts: Sequence[str] = (),
    forbidden_texts: Sequence[str] = (),
) -> PdfInspectionReport:
    """Inspect a PDF file, validate text rules, and render all pages to PNG."""
    if not pdf_path.is_file():
        return PdfInspectionReport(
            pdf_path=str(pdf_path),
            render_dir=str(render_dir),
            page_count=0,
            extracted_text_length=0,
            rendered_pages=(),
            missing_required=tuple(required_texts),
            forbidden_hits=(),
            findings=(f"PDF file not found: {pdf_path}",),
            passed=False,
        )

    findings: list[str] = []
    header = pdf_path.read_bytes()[:5]
    if header != b"%PDF-":
        findings.append(f"invalid PDF header: {header!r}")

    pdfinfo_bin = _require_tool("pdfinfo")
    pdftotext_bin = _require_tool("pdftotext")
    pdftoppm_bin = _require_tool("pdftoppm")

    info_proc = _run_tool([pdfinfo_bin, str(pdf_path)])
    page_count = parse_pdfinfo_pages(info_proc.stdout)
    if page_count < 1:
        findings.append("PDF has zero pages")
    if max_pages is not None and page_count > max_pages:
        findings.append(f"page count {page_count} exceeds max {max_pages}")

    text_proc = _run_tool([pdftotext_bin, str(pdf_path), "-"])
    extracted_text = text_proc.stdout
    missing_required, forbidden_hits, text_findings = _collect_text_findings(
        extracted_text, required_texts, forbidden_texts
    )
    findings.extend(text_findings)

    render_dir.mkdir(parents=True, exist_ok=True)
    for stale in render_dir.glob("page-*.png"):
        stale.unlink()

    prefix = render_dir / "page"
    _ = _run_tool([pdftoppm_bin, "-png", "-r", "150", str(pdf_path), str(prefix)])

    rendered = sorted(render_dir.glob("page-*.png"), key=_page_sort_key)
    findings.extend(
        f"rendered image is empty: {png.name}"
        for png in rendered
        if png.stat().st_size == 0
    )
    if len(rendered) != page_count:
        findings.append(
            f"rendered {len(rendered)} PNG page(s) but pdfinfo reported {page_count}"
        )

    return PdfInspectionReport(
        pdf_path=str(pdf_path),
        render_dir=str(render_dir),
        page_count=page_count,
        extracted_text_length=len(extracted_text),
        rendered_pages=tuple(str(item) for item in rendered),
        missing_required=tuple(missing_required),
        forbidden_hits=tuple(forbidden_hits),
        findings=tuple(findings),
        passed=not findings,
    )


class _CliArgs(argparse.Namespace):
    pdf: Path = Path()
    render_dir: Path = Path()
    max_pages: int | None = None
    require_text: list[str]
    forbid_text: list[str]
    report: Path | None = None

    def __init__(self) -> None:
        super().__init__()
        self.require_text = []
        self.forbid_text = []


def main() -> int:
    """CLI entrypoint for inspecting one PDF and saving its PNG renders."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--pdf", type=Path, required=True)
    _ = parser.add_argument("--render-dir", type=Path, required=True)
    _ = parser.add_argument("--max-pages", type=int, default=None)
    _ = parser.add_argument("--require-text", action="append", default=[])
    _ = parser.add_argument("--forbid-text", action="append", default=[])
    _ = parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(namespace=_CliArgs())

    result = inspect_pdf(
        args.pdf,
        args.render_dir,
        max_pages=args.max_pages,
        required_texts=args.require_text,
        forbidden_texts=args.forbid_text,
    )
    report_json = result.model_dump_json(indent=2)
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        _ = args.report.write_text(f"{report_json}\n", encoding="utf-8")

    print(report_json)
    if not result.passed:
        print(
            f"PDF inspection failed: {'; '.join(result.findings)}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
