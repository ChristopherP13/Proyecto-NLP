#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["fpdf2==2.9.0", "pydantic>=2.12,<3"]
# ///

# --- How to run ---
# 1. Bootstrap project uv: bash scripts/setup/bootstrap_uv.sh && make sync
# 2. Run from repo root:
#      ./.tools/uv run python presentacion/build_presentation.py \
#        --output Presentacion.pdf
# ------------------

"""Build the PymePilot AI academic presentation PDF from structured JSON."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Final, Literal, Self, final, override

from fpdf import FPDF
from fpdf.enums import MethodReturnValue, XPos, YPos
from pydantic import BaseModel, ConfigDict, Field, model_validator

PAGE_WIDTH_MM: Final[float] = 297.0
PAGE_HEIGHT_MM: Final[float] = 167.0
MARGIN_X_MM: Final[float] = 12.0
CONTENT_WIDTH_MM: Final[float] = PAGE_WIDTH_MM - 2.0 * MARGIN_X_MM
FOOTER_Y_MM: Final[float] = 156.5
MAX_BODY_BOTTOM_MM: Final[float] = 152.5
TAKEAWAY_HEIGHT_MM: Final[float] = 10.0
TAKEAWAY_Y_MM: Final[float] = 141.5
WIDTH_TOLERANCE_MM: Final[float] = 0.5
COVER_CARDS_COUNT: Final[int] = 4
MIN_FLOW_STEPS: Final[int] = 3
COMPACT_BULLET_THRESHOLD: Final[int] = 4
THREE_COL_MIN_CARDS: Final[int] = 5
THREE_COL_EXACT_CARDS: Final[int] = 3
FONT_NAME: Final[str] = "helvetica"

type AccentColor = Literal["teal", "slate", "navy", "amber", "red"]
type SlideLayout = Literal["cover", "two_column", "cards_grid", "flow", "table"]
type RgbTuple = tuple[int, int, int]

ACCENT_PRIMARY: Final[dict[AccentColor, RgbTuple]] = {
    "teal": (15, 118, 110),
    "slate": (51, 65, 85),
    "navy": (30, 64, 175),
    "amber": (180, 83, 9),
    "red": (185, 28, 28),
}
ACCENT_FILL: Final[dict[AccentColor, RgbTuple]] = {
    "teal": (240, 253, 250),
    "slate": (248, 250, 252),
    "navy": (239, 246, 255),
    "amber": (255, 251, 235),
    "red": (254, 242, 242),
}
ACCENT_BORDER: Final[dict[AccentColor, RgbTuple]] = {
    "teal": (153, 246, 228),
    "slate": (203, 213, 225),
    "navy": (191, 219, 254),
    "amber": (253, 230, 138),
    "red": (254, 202, 202),
}

INK_DARK: Final[RgbTuple] = (15, 23, 42)
INK_BODY: Final[RgbTuple] = (51, 65, 85)
INK_MUTED: Final[RgbTuple] = (100, 116, 139)
SLATE_HERO: Final[RgbTuple] = (15, 23, 42)
HEADER_DARK: Final[RgbTuple] = (30, 41, 59)
BORDER_LIGHT: Final[RgbTuple] = (203, 213, 225)
ROW_ALT_BG: Final[RgbTuple] = (248, 250, 252)
WHITE: Final[RgbTuple] = (255, 255, 255)


def _cp1252_safe(text: str) -> str:
    """Normalize text for CP1252 core PDF fonts without raising encoding errors."""
    cleaned = " ".join(text.replace("\r", " ").replace("\n", " ").split())
    return cleaned.encode("cp1252", errors="replace").decode("cp1252")


def _check_cp1252_clean(text: str) -> str:
    """Ensure text contains no characters lost by CP1252 encoding."""
    cleaned = " ".join(text.replace("\r", " ").replace("\n", " ").split())
    encoded = cleaned.encode("cp1252", errors="replace").decode("cp1252")
    if encoded != cleaned:
        msg = f"Text contains non-CP1252 characters: {text!r}"
        raise ValueError(msg)
    return cleaned


class MetricPill(BaseModel):
    """Compact metric pill displayed at the top of a slide."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    label: str = Field(min_length=1, max_length=40)
    value: str = Field(min_length=1, max_length=40)
    accent: AccentColor = "teal"


class SlideCard(BaseModel):
    """Structured content card with title, optional badge, and bullet points."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=1, max_length=90)
    badge: str | None = Field(default=None, max_length=40)
    bullets: tuple[str, ...] = Field(min_length=1, max_length=8)
    accent: AccentColor = "slate"
    column: Literal["left", "right"] | None = None


class FlowStep(BaseModel):
    """Sequential step box for horizontal flow diagrams."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    step: str = Field(min_length=1, max_length=12)
    title: str = Field(min_length=1, max_length=48)
    detail: str = Field(min_length=1, max_length=140)
    accent: AccentColor = "teal"


class TableSpec(BaseModel):
    """Table layout specification with explicit millimeter column widths."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    headers: tuple[str, ...] = Field(min_length=2, max_length=5)
    col_widths: tuple[float, ...] = Field(min_length=2, max_length=5)
    rows: tuple[tuple[str, ...], ...] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def validate_dimensions(self) -> Self:
        """Verify column counts and total width fit within content width."""
        col_count = len(self.headers)
        if len(self.col_widths) != col_count:
            msg = "col_widths length must match headers length"
            raise ValueError(msg)
        if abs(sum(self.col_widths) - CONTENT_WIDTH_MM) > WIDTH_TOLERANCE_MM:
            msg = f"col_widths must sum to {CONTENT_WIDTH_MM} mm"
            raise ValueError(msg)
        for row in self.rows:
            if len(row) != col_count:
                msg = "Each table row must match header column count"
                raise ValueError(msg)
        return self


class SlideSpec(BaseModel):
    """Complete specification for one 16:9 slide."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    number: int = Field(ge=1, le=10)
    layout: SlideLayout
    kicker: str = Field(min_length=1, max_length=60)
    title: str = Field(min_length=1, max_length=95)
    subtitle: str = Field(min_length=1, max_length=180)
    metrics: tuple[MetricPill, ...] = Field(default=(), max_length=5)
    cards: tuple[SlideCard, ...] = Field(default=(), max_length=6)
    flow_steps: tuple[FlowStep, ...] = Field(default=(), max_length=5)
    table: TableSpec | None = None
    callout: str | None = Field(default=None, max_length=260)
    takeaway: str | None = Field(default=None, max_length=220)
    cover_meta: tuple[str, ...] = Field(default=(), max_length=5)

    @model_validator(mode="after")
    def validate_layout_requirements(self) -> Self:
        """Validate required fields for the selected slide layout."""
        if self.layout == "cover" and len(self.cards) != COVER_CARDS_COUNT:
            msg = f"cover layout requires exactly {COVER_CARDS_COUNT} highlight cards"
            raise ValueError(msg)
        if self.layout == "flow" and len(self.flow_steps) < MIN_FLOW_STEPS:
            msg = f"flow layout requires at least {MIN_FLOW_STEPS} flow_steps"
            raise ValueError(msg)
        if self.layout == "table" and self.table is None:
            msg = "table layout requires a table definition"
            raise ValueError(msg)
        if self.layout in {"two_column", "cards_grid"} and not self.cards:
            msg = f"{self.layout} layout requires at least 1 card"
            raise ValueError(msg)
        return self


def _collect_slide_texts(slide: SlideSpec) -> list[str]:
    """Gather all display strings inside one slide for CP1252 validation."""
    texts: list[str] = [slide.kicker, slide.title, slide.subtitle, *slide.cover_meta]
    if slide.callout is not None:
        texts.append(slide.callout)
    if slide.takeaway is not None:
        texts.append(slide.takeaway)
    for pill in slide.metrics:
        texts.extend([pill.label, pill.value])
    for step in slide.flow_steps:
        texts.extend([step.step, step.title, step.detail])
    for card in slide.cards:
        texts.append(card.title)
        if card.badge is not None:
            texts.append(card.badge)
        texts.extend(card.bullets)
    if slide.table is not None:
        texts.extend(slide.table.headers)
        for row in slide.table.rows:
            texts.extend(row)
    return texts


class PresentationDeck(BaseModel):
    """Root validated deck model loaded from slides.json."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=1, max_length=80)
    footer_left: str = Field(min_length=1, max_length=110)
    slides: tuple[SlideSpec, ...] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def validate_slide_sequence_and_cp1252(self) -> Self:
        """Ensure slide numbers are sequential 1..N and strings are CP1252-clean."""
        expected = list(range(1, len(self.slides) + 1))
        actual = [slide.number for slide in self.slides]
        if actual != expected:
            msg = f"Slide numbers must be sequential {expected}, got {actual}"
            raise ValueError(msg)

        texts: list[str] = [self.title, self.footer_left]
        for slide in self.slides:
            texts.extend(_collect_slide_texts(slide))
        for text in texts:
            _ = _check_cp1252_clean(text)
        return self


@dataclass(frozen=True, slots=True)
class _CardBox:
    """Geometry and typography settings for rendering one card."""

    x: float
    y: float
    width: float
    height: float
    font_size: float = 8.2
    line_height: float = 4.0


@final
class _DeckPdf(FPDF):
    """16:9 landscape PDF canvas with consistent footer."""

    _footer_left: str
    _total_slides: int

    def __init__(self, footer_left: str, total_slides: int) -> None:
        super().__init__(
            orientation="L",
            unit="mm",
            format=(PAGE_HEIGHT_MM, PAGE_WIDTH_MM),
        )
        self._footer_left = _cp1252_safe(footer_left)
        self._total_slides = total_slides
        self.core_fonts_encoding = "cp1252"
        self.set_margins(MARGIN_X_MM, 10.0, MARGIN_X_MM)
        self.set_auto_page_break(auto=False)

    @override
    def footer(self) -> None:
        self.set_draw_color(*BORDER_LIGHT)
        self.set_line_width(0.25)
        self.line(
            MARGIN_X_MM,
            FOOTER_Y_MM - 1.5,
            PAGE_WIDTH_MM - MARGIN_X_MM,
            FOOTER_Y_MM - 1.5,
        )
        self.set_xy(MARGIN_X_MM, FOOTER_Y_MM)
        self.set_font(FONT_NAME, size=7.5)
        self.set_text_color(*INK_MUTED)
        _ = self.cell(
            210.0,
            5.0,
            text=self._footer_left,
            new_x=XPos.RIGHT,
            new_y=YPos.TOP,
        )
        _ = self.cell(
            CONTENT_WIDTH_MM - 210.0,
            5.0,
            text=_cp1252_safe(f"Diapositiva {self.page_no()} / {self._total_slides}"),
            align="R",
            new_x=XPos.LMARGIN,
            new_y=YPos.TOP,
        )


def _measure_wrapped_lines(
    pdf: _DeckPdf,
    width: float,
    line_height: float,
    text: str,
) -> int:
    result = pdf.multi_cell(
        width,
        line_height,
        text=_cp1252_safe(text),
        dry_run=True,
        output=MethodReturnValue.LINES,
    )
    if isinstance(result, list):
        return max(1, len(result))
    return 1


def _draw_slide_header(pdf: _DeckPdf, slide: SlideSpec) -> float:
    """Render standard content slide header and return Y coordinate below it."""
    pdf.set_fill_color(*ACCENT_PRIMARY["teal"])
    pdf.rect(0.0, 0.0, PAGE_WIDTH_MM, 3.2, style="F")

    pdf.set_xy(MARGIN_X_MM, 6.0)
    pdf.set_font(FONT_NAME, style="B", size=8.0)
    pdf.set_text_color(*ACCENT_PRIMARY["teal"])
    _ = pdf.cell(
        CONTENT_WIDTH_MM,
        4.2,
        text=_cp1252_safe(slide.kicker),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    pdf.set_x(MARGIN_X_MM)
    pdf.set_font(FONT_NAME, style="B", size=16.5)
    pdf.set_text_color(*INK_DARK)
    _ = pdf.cell(
        CONTENT_WIDTH_MM,
        7.5,
        text=_cp1252_safe(slide.title),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    pdf.set_x(MARGIN_X_MM)
    pdf.set_font(FONT_NAME, size=9.2)
    pdf.set_text_color(*INK_BODY)
    _ = pdf.cell(
        CONTENT_WIDTH_MM,
        4.8,
        text=_cp1252_safe(slide.subtitle),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    rule_y = 24.5
    pdf.set_draw_color(*BORDER_LIGHT)
    pdf.set_line_width(0.3)
    pdf.line(MARGIN_X_MM, rule_y, PAGE_WIDTH_MM - MARGIN_X_MM, rule_y)
    return 27.5


def _draw_metric_pills(
    pdf: _DeckPdf,
    pills: tuple[MetricPill, ...],
    y: float,
) -> float:
    """Render horizontal KPI pill strip and return Y coordinate below it."""
    if not pills:
        return y
    gap = 4.5
    count = len(pills)
    pill_w = (CONTENT_WIDTH_MM - gap * (count - 1)) / count
    pill_h = 12.5
    for idx, pill in enumerate(pills):
        x = MARGIN_X_MM + idx * (pill_w + gap)
        fill_rgb = ACCENT_FILL[pill.accent]
        border_rgb = ACCENT_BORDER[pill.accent]
        primary_rgb = ACCENT_PRIMARY[pill.accent]

        pdf.set_fill_color(*fill_rgb)
        pdf.set_draw_color(*border_rgb)
        pdf.set_line_width(0.3)
        pdf.rect(x, y, pill_w, pill_h, style="DF")

        pdf.set_fill_color(*primary_rgb)
        pdf.rect(x, y, 1.8, pill_h, style="F")

        pdf.set_xy(x + 3.6, y + 1.4)
        pdf.set_font(FONT_NAME, size=7.5)
        pdf.set_text_color(*INK_MUTED)
        _ = pdf.cell(
            pill_w - 5.0,
            3.8,
            text=_cp1252_safe(pill.label),
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        pdf.set_xy(x + 3.6, y + 5.6)
        pdf.set_font(FONT_NAME, style="B", size=10.0)
        pdf.set_text_color(*primary_rgb)
        _ = pdf.cell(
            pill_w - 5.0,
            5.2,
            text=_cp1252_safe(pill.value),
            new_x=XPos.LMARGIN,
            new_y=YPos.TOP,
        )
    return y + pill_h + 4.0


def _draw_card(pdf: _DeckPdf, card: SlideCard, box: _CardBox) -> None:
    """Draw a bordered card with colored header strip and wrapped bullets."""
    primary_rgb = ACCENT_PRIMARY[card.accent]
    fill_rgb = ACCENT_FILL[card.accent]
    border_rgb = ACCENT_BORDER[card.accent]

    pdf.set_fill_color(*WHITE)
    pdf.set_draw_color(*border_rgb)
    pdf.set_line_width(0.35)
    pdf.rect(box.x, box.y, box.width, box.height, style="DF")

    header_h = 8.2
    pdf.set_fill_color(*fill_rgb)
    pdf.rect(box.x, box.y, box.width, header_h, style="F")
    pdf.set_fill_color(*primary_rgb)
    pdf.rect(box.x, box.y, 2.0, header_h, style="F")
    pdf.line(box.x, box.y + header_h, box.x + box.width, box.y + header_h)

    title_w = box.width - 6.0 if card.badge is None else box.width - 44.0
    pdf.set_xy(box.x + 3.8, box.y + 1.6)
    pdf.set_font(FONT_NAME, style="B", size=9.2)
    pdf.set_text_color(*INK_DARK)
    _ = pdf.cell(
        title_w,
        5.0,
        text=_cp1252_safe(card.title),
        new_x=XPos.RIGHT,
        new_y=YPos.TOP,
    )

    if card.badge is not None:
        pdf.set_xy(box.x + box.width - 40.0, box.y + 1.6)
        pdf.set_font(FONT_NAME, style="B", size=7.2)
        pdf.set_text_color(*primary_rgb)
        _ = pdf.cell(
            37.0,
            5.0,
            text=_cp1252_safe(card.badge),
            align="R",
            new_x=XPos.LMARGIN,
            new_y=YPos.TOP,
        )

    cur_y = box.y + header_h + 2.5
    inner_w = box.width - 9.0
    max_y = box.y + box.height - 2.0
    bullet_gap = 1.6 if len(card.bullets) <= COMPACT_BULLET_THRESHOLD else 1.2

    for bullet in card.bullets:
        if cur_y + box.line_height > max_y:
            break
        pdf.set_fill_color(*primary_rgb)
        pdf.rect(box.x + 3.6, cur_y + 1.4, 1.4, 1.4, style="F")

        pdf.set_xy(box.x + 6.6, cur_y)
        pdf.set_font(FONT_NAME, size=box.font_size)
        pdf.set_text_color(*INK_BODY)
        lines = _measure_wrapped_lines(pdf, inner_w, box.line_height, bullet)
        _ = pdf.multi_cell(
            inner_w,
            box.line_height,
            text=_cp1252_safe(bullet),
            align="L",
            new_x=XPos.LMARGIN,
            new_y=YPos.TOP,
        )
        cur_y += lines * box.line_height + bullet_gap


def _draw_takeaway(pdf: _DeckPdf, text: str | None) -> None:
    """Render bottom takeaway callout banner when present."""
    if text is None:
        return
    pdf.set_fill_color(*ACCENT_FILL["teal"])
    pdf.set_draw_color(*ACCENT_BORDER["teal"])
    pdf.set_line_width(0.3)
    pdf.rect(
        MARGIN_X_MM,
        TAKEAWAY_Y_MM,
        CONTENT_WIDTH_MM,
        TAKEAWAY_HEIGHT_MM,
        style="DF",
    )
    pdf.set_fill_color(*ACCENT_PRIMARY["teal"])
    pdf.rect(MARGIN_X_MM, TAKEAWAY_Y_MM, 2.2, TAKEAWAY_HEIGHT_MM, style="F")

    pdf.set_xy(MARGIN_X_MM + 4.5, TAKEAWAY_Y_MM + 2.3)
    pdf.set_font(FONT_NAME, style="B", size=8.4)
    pdf.set_text_color(*INK_DARK)
    _ = pdf.cell(
        CONTENT_WIDTH_MM - 7.0,
        5.2,
        text=_cp1252_safe(text),
        new_x=XPos.LMARGIN,
        new_y=YPos.TOP,
    )


def _render_cover_slide(pdf: _DeckPdf, slide: SlideSpec) -> None:
    """Render the dark-hero cover slide with 4 summary cards."""
    hero_h = 74.0
    pdf.set_fill_color(*SLATE_HERO)
    pdf.rect(0.0, 0.0, PAGE_WIDTH_MM, hero_h, style="F")

    pdf.set_fill_color(*ACCENT_PRIMARY["teal"])
    pdf.rect(0.0, 0.0, PAGE_WIDTH_MM, 4.0, style="F")

    pdf.set_xy(MARGIN_X_MM, 11.0)
    pdf.set_font(FONT_NAME, style="B", size=9.0)
    pdf.set_text_color(94, 234, 212)
    _ = pdf.cell(
        CONTENT_WIDTH_MM,
        5.0,
        text=_cp1252_safe(slide.kicker),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    pdf.set_xy(MARGIN_X_MM, 18.0)
    pdf.set_font(FONT_NAME, style="B", size=28.0)
    pdf.set_text_color(*WHITE)
    _ = pdf.cell(
        CONTENT_WIDTH_MM,
        12.0,
        text=_cp1252_safe(slide.title),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    pdf.set_xy(MARGIN_X_MM, 33.5)
    pdf.set_font(FONT_NAME, size=11.5)
    pdf.set_text_color(226, 232, 240)
    _ = pdf.multi_cell(
        CONTENT_WIDTH_MM - 20.0,
        5.8,
        text=_cp1252_safe(slide.subtitle),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    if slide.cover_meta:
        chip_y = 55.0
        chip_x = MARGIN_X_MM
        pdf.set_font(FONT_NAME, style="B", size=8.0)
        for meta in slide.cover_meta:
            safe_meta = _cp1252_safe(meta)
            chip_w = pdf.get_string_width(safe_meta) + 8.0
            pdf.set_fill_color(30, 41, 59)
            pdf.set_draw_color(71, 85, 105)
            pdf.set_line_width(0.3)
            pdf.rect(chip_x, chip_y, chip_w, 7.2, style="DF")
            pdf.set_xy(chip_x, chip_y + 1.3)
            pdf.set_text_color(203, 213, 225)
            _ = pdf.cell(chip_w, 4.6, text=safe_meta, align="C")
            chip_x += chip_w + 4.0

    gap = 5.0
    card_w = (CONTENT_WIDTH_MM - gap * 3.0) / COVER_CARDS_COUNT
    card_y = 80.5
    card_h = 56.5
    for idx, card in enumerate(slide.cards):
        box = _CardBox(
            x=MARGIN_X_MM + idx * (card_w + gap),
            y=card_y,
            width=card_w,
            height=card_h,
            font_size=8.1,
            line_height=4.0,
        )
        _draw_card(pdf, card, box)

    _draw_takeaway(pdf, slide.takeaway)


def _render_two_column_slide(pdf: _DeckPdf, slide: SlideSpec, top_y: float) -> None:
    """Render two balanced columns of stacked cards."""
    bottom_y = TAKEAWAY_Y_MM - 3.5 if slide.takeaway else MAX_BODY_BOTTOM_MM
    avail_h = bottom_y - top_y
    gap_x = 6.0
    gap_y = 4.5
    col_w = (CONTENT_WIDTH_MM - gap_x) / 2.0

    left_cards = [c for c in slide.cards if c.column == "left"]
    right_cards = [c for c in slide.cards if c.column == "right"]
    if not left_cards and not right_cards:
        mid = (len(slide.cards) + 1) // 2
        left_cards = list(slide.cards[:mid])
        right_cards = list(slide.cards[mid:])

    for col_idx, col_cards in enumerate((left_cards, right_cards)):
        if not col_cards:
            continue
        x = MARGIN_X_MM + col_idx * (col_w + gap_x)
        count = len(col_cards)
        card_h = (avail_h - gap_y * (count - 1)) / count
        for row_idx, card in enumerate(col_cards):
            y = top_y + row_idx * (card_h + gap_y)
            _draw_card(
                pdf,
                card,
                _CardBox(x=x, y=y, width=col_w, height=card_h),
            )


def _render_cards_grid_slide(pdf: _DeckPdf, slide: SlideSpec, top_y: float) -> None:
    """Render cards in a clean 2x2 or 3x2 grid."""
    bottom_y = TAKEAWAY_Y_MM - 3.5 if slide.takeaway else MAX_BODY_BOTTOM_MM
    avail_h = bottom_y - top_y
    count = len(slide.cards)
    cols = 3 if (count >= THREE_COL_MIN_CARDS or count == THREE_COL_EXACT_CARDS) else 2
    rows = (count + cols - 1) // cols
    gap_x = 5.0
    gap_y = 4.5
    card_w = (CONTENT_WIDTH_MM - gap_x * (cols - 1)) / cols
    card_h = (avail_h - gap_y * (rows - 1)) / rows

    for idx, card in enumerate(slide.cards):
        row = idx // cols
        col = idx % cols
        box = _CardBox(
            x=MARGIN_X_MM + col * (card_w + gap_x),
            y=top_y + row * (card_h + gap_y),
            width=card_w,
            height=card_h,
            font_size=8.1,
            line_height=3.9,
        )
        _draw_card(pdf, card, box)


def _render_flow_slide(pdf: _DeckPdf, slide: SlideSpec, top_y: float) -> None:
    """Render horizontal step boxes connected by arrows, plus lower detail cards."""
    bottom_y = TAKEAWAY_Y_MM - 3.5 if slide.takeaway else MAX_BODY_BOTTOM_MM
    steps = slide.flow_steps
    count = len(steps)
    arrow_gap = 6.5
    box_w = (CONTENT_WIDTH_MM - arrow_gap * (count - 1)) / count
    box_h = 43.0 if slide.cards else (bottom_y - top_y)

    for idx, step in enumerate(steps):
        x = MARGIN_X_MM + idx * (box_w + arrow_gap)
        primary_rgb = ACCENT_PRIMARY[step.accent]
        fill_rgb = ACCENT_FILL[step.accent]
        border_rgb = ACCENT_BORDER[step.accent]

        pdf.set_fill_color(*fill_rgb)
        pdf.set_draw_color(*border_rgb)
        pdf.set_line_width(0.35)
        pdf.rect(x, top_y, box_w, box_h, style="DF")

        pdf.set_fill_color(*primary_rgb)
        pdf.rect(x, top_y, box_w, 6.8, style="F")

        pdf.set_xy(x + 2.5, top_y + 1.2)
        pdf.set_font(FONT_NAME, style="B", size=8.0)
        pdf.set_text_color(*WHITE)
        _ = pdf.cell(box_w - 5.0, 4.4, text=_cp1252_safe(step.step), align="C")

        pdf.set_xy(x + 2.5, top_y + 8.5)
        pdf.set_font(FONT_NAME, style="B", size=8.8)
        pdf.set_text_color(*INK_DARK)
        title_lines = _measure_wrapped_lines(pdf, box_w - 5.0, 4.0, step.title)
        _ = pdf.multi_cell(
            box_w - 5.0,
            4.0,
            text=_cp1252_safe(step.title),
            align="C",
            new_x=XPos.LMARGIN,
            new_y=YPos.TOP,
        )

        detail_y = top_y + 9.5 + title_lines * 4.0 + 1.2
        pdf.set_xy(x + 2.8, detail_y)
        pdf.set_font(FONT_NAME, size=7.8)
        pdf.set_text_color(*INK_BODY)
        _ = pdf.multi_cell(
            box_w - 5.6,
            3.8,
            text=_cp1252_safe(step.detail),
            align="L",
            new_x=XPos.LMARGIN,
            new_y=YPos.TOP,
        )

        if idx < count - 1:
            ax1 = x + box_w + 1.0
            ax2 = x + box_w + arrow_gap - 1.0
            ay = top_y + box_h / 2.0
            pdf.set_draw_color(*INK_MUTED)
            pdf.set_line_width(0.55)
            pdf.line(ax1, ay, ax2 - 1.5, ay)
            pdf.line(ax2 - 2.3, ay - 1.6, ax2 - 0.5, ay)
            pdf.line(ax2 - 2.3, ay + 1.6, ax2 - 0.5, ay)

    if slide.cards:
        cards_top = top_y + box_h + 5.0
        cards_h = bottom_y - cards_top
        gap_x = 5.5
        cols = len(slide.cards)
        card_w = (CONTENT_WIDTH_MM - gap_x * (cols - 1)) / cols
        for idx, card in enumerate(slide.cards):
            box = _CardBox(
                x=MARGIN_X_MM + idx * (card_w + gap_x),
                y=cards_top,
                width=card_w,
                height=cards_h,
                font_size=8.1,
                line_height=3.9,
            )
            _draw_card(pdf, card, box)


def _draw_table_header(pdf: _DeckPdf, table: TableSpec, cur_y: float) -> float:
    """Render styled dark header row and return next Y coordinate."""
    header_h = 7.8
    x_pos = MARGIN_X_MM
    pdf.set_fill_color(*HEADER_DARK)
    pdf.set_draw_color(*HEADER_DARK)
    pdf.set_text_color(*WHITE)
    pdf.set_font(FONT_NAME, style="B", size=8.4)
    for col_idx, header in enumerate(table.headers):
        col_w = table.col_widths[col_idx]
        pdf.rect(x_pos, cur_y, col_w, header_h, style="DF")
        pdf.set_xy(x_pos + 2.2, cur_y + 1.6)
        _ = pdf.cell(col_w - 4.4, 4.6, text=_cp1252_safe(header))
        x_pos += col_w
    return cur_y + header_h


def _measure_row_height(
    pdf: _DeckPdf,
    table: TableSpec,
    row: tuple[str, ...],
) -> float:
    """Calculate exact row height in millimeters for wrapped cell contents."""
    line_h = 3.8
    cell_pad_y = 2.0
    max_lines = 1
    for col_idx, cell_text in enumerate(row):
        col_w = table.col_widths[col_idx]
        pdf.set_font(FONT_NAME, style="B" if col_idx == 0 else "", size=7.9)
        lines = _measure_wrapped_lines(pdf, col_w - 4.4, line_h, cell_text)
        max_lines = max(max_lines, lines)
    return max(7.8, max_lines * line_h + 2.0 * cell_pad_y)


def _draw_table_row(
    pdf: _DeckPdf,
    table: TableSpec,
    row: tuple[str, ...],
    row_idx: int,
    cur_y: float,
) -> float:
    """Render one wrapped table row and return next Y coordinate."""
    line_h = 3.8
    cell_pad_y = 2.0
    row_h = _measure_row_height(pdf, table, row)

    bg_rgb = WHITE if row_idx % 2 == 0 else ROW_ALT_BG
    x_pos = MARGIN_X_MM
    for col_idx, cell_text in enumerate(row):
        col_w = table.col_widths[col_idx]
        pdf.set_fill_color(*bg_rgb)
        pdf.set_draw_color(*BORDER_LIGHT)
        pdf.set_line_width(0.25)
        pdf.rect(x_pos, cur_y, col_w, row_h, style="DF")

        pdf.set_xy(x_pos + 2.2, cur_y + cell_pad_y)
        pdf.set_font(FONT_NAME, style="B" if col_idx == 0 else "", size=7.9)
        pdf.set_text_color(*INK_DARK if col_idx == 0 else INK_BODY)
        _ = pdf.multi_cell(
            col_w - 4.4,
            line_h,
            text=_cp1252_safe(cell_text),
            align="L",
            new_x=XPos.LMARGIN,
            new_y=YPos.TOP,
        )
        x_pos += col_w
    return cur_y + row_h


def _draw_callout(pdf: _DeckPdf, callout: str, callout_y: float) -> None:
    """Render an amber summary callout box below a table."""
    callout_h = 12.5
    pdf.set_fill_color(*ACCENT_FILL["amber"])
    pdf.set_draw_color(*ACCENT_BORDER["amber"])
    pdf.set_line_width(0.3)
    pdf.rect(MARGIN_X_MM, callout_y, CONTENT_WIDTH_MM, callout_h, style="DF")
    pdf.set_fill_color(*ACCENT_PRIMARY["amber"])
    pdf.rect(MARGIN_X_MM, callout_y, 2.0, callout_h, style="F")
    pdf.set_xy(MARGIN_X_MM + 4.2, callout_y + 2.1)
    pdf.set_font(FONT_NAME, size=8.0)
    pdf.set_text_color(*INK_DARK)
    _ = pdf.multi_cell(
        CONTENT_WIDTH_MM - 7.0,
        4.1,
        text=_cp1252_safe(callout),
        align="L",
        new_x=XPos.LMARGIN,
        new_y=YPos.TOP,
    )


def _render_table_slide(pdf: _DeckPdf, slide: SlideSpec, top_y: float) -> None:
    """Render a styled multi-line table with optional callout box below."""
    if slide.table is None:
        msg = "table layout requires a table definition"
        raise ValueError(msg)
    table = slide.table
    bottom_y = TAKEAWAY_Y_MM - 3.5 if slide.takeaway else MAX_BODY_BOTTOM_MM
    if slide.callout is not None:
        bottom_y -= 15.5

    cur_y = _draw_table_header(pdf, table, top_y)
    for row_idx, row in enumerate(table.rows):
        row_h = _measure_row_height(pdf, table, row)
        if cur_y + row_h > bottom_y:
            break
        cur_y = _draw_table_row(pdf, table, row, row_idx, cur_y)

    if slide.callout is not None:
        callout_y = min(cur_y + 5.5, bottom_y + 2.5)
        _draw_callout(pdf, slide.callout, callout_y)


def build_presentation_bytes(deck: PresentationDeck) -> bytes:
    """Render a validated PresentationDeck to PDF bytes."""
    pdf = _DeckPdf(deck.footer_left, len(deck.slides))
    pdf.set_title(_cp1252_safe(deck.title))
    pdf.set_author("PymePilot AI")

    for slide in deck.slides:
        pdf.add_page()
        if slide.layout == "cover":
            _render_cover_slide(pdf, slide)
            continue

        top_y = _draw_slide_header(pdf, slide)
        top_y = _draw_metric_pills(pdf, slide.metrics, top_y)
        if slide.layout == "two_column":
            _render_two_column_slide(pdf, slide, top_y)
        elif slide.layout == "cards_grid":
            _render_cards_grid_slide(pdf, slide, top_y)
        elif slide.layout == "flow":
            _render_flow_slide(pdf, slide, top_y)
        elif slide.layout == "table":
            _render_table_slide(pdf, slide, top_y)
        _draw_takeaway(pdf, slide.takeaway)

    return bytes(pdf.output())


def load_deck(slides_path: Path) -> PresentationDeck:
    """Load and validate a presentation specification JSON file."""
    raw = slides_path.read_text(encoding="utf-8")
    return PresentationDeck.model_validate_json(raw)


class _CliArgs(argparse.Namespace):
    slides: Path = Path("presentacion/slides.json")
    output: Path = Path("Presentacion.pdf")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint to generate Presentacion.pdf from slides.json."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument(
        "--slides",
        type=Path,
        default=Path("presentacion/slides.json"),
        help="Path to slides specification JSON.",
    )
    _ = parser.add_argument(
        "--output",
        type=Path,
        default=Path("Presentacion.pdf"),
        help="Output PDF file path.",
    )
    args = parser.parse_args(argv, namespace=_CliArgs())

    deck = load_deck(args.slides)
    pdf_bytes = build_presentation_bytes(deck)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    _ = args.output.write_bytes(pdf_bytes)
    _ = sys.stdout.write(
        f"Generated presentation ({len(deck.slides)} slides): {args.output}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
