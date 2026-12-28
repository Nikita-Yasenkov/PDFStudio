"""Print layout: page selection, sheet orientation, scaling, copies and
render strips (Qt-free).

All sizes are in PDF points (1/72 in) unless a name says ``_px``. Page
indices are 0-based; the odd/even subset uses 1-based page numbers.
"""

from __future__ import annotations

import enum
import math
from dataclasses import dataclass
from typing import List, Sequence, Tuple

from .page_ranges import PageRangeError, parse_ranges

__all__ = [
    "PageSet", "Subset", "Sizing", "Orientation", "PrintOptions", "Placement",
    "PageRangeError", "DEFAULT_DPI_CAP", "HIGH_QUALITY_DPI_CAP", "MAX_STRIP_BYTES",
    "MIN_PERCENT", "MAX_PERCENT", "page_orientation", "select_pages",
    "sheet_orientation", "place_page", "sheet_sequence", "strips", "render_dpi",
]

DEFAULT_DPI_CAP = 300
HIGH_QUALITY_DPI_CAP = 600
#: largest page raster (in bytes) rendered in one piece
MAX_STRIP_BYTES = 64 << 20
MIN_PERCENT = 10
MAX_PERCENT = 400


class PageSet(str, enum.Enum):
    ALL = "all"
    CURRENT = "current"
    CUSTOM = "custom"


class Subset(str, enum.Enum):
    ALL = "all"
    ODD = "odd"
    EVEN = "even"


class Sizing(str, enum.Enum):
    FIT = "fit"
    ACTUAL = "actual"
    SHRINK = "shrink"
    CUSTOM = "custom"


class Orientation(str, enum.Enum):
    AUTO = "auto"
    PORTRAIT = "portrait"
    LANDSCAPE = "landscape"


@dataclass(frozen=True)
class PrintOptions:
    pages: PageSet = PageSet.ALL
    custom_range: str = ""
    subset: Subset = Subset.ALL
    reverse: bool = False
    sizing: Sizing = Sizing.SHRINK
    custom_percent: int = 100          # MIN_PERCENT..MAX_PERCENT
    orientation: Orientation = Orientation.AUTO
    auto_rotate: bool = True           # auto-rotate and center
    grayscale: bool = False
    annotations: bool = True
    high_quality: bool = False         # 600 instead of 300 dpi cap
    copies: int = 1
    collate: bool = True

    def __post_init__(self) -> None:
        if self.copies < 1:
            raise ValueError("Copies must be at least 1")
        if not MIN_PERCENT <= self.custom_percent <= MAX_PERCENT:
            raise ValueError(f"Custom size must be {MIN_PERCENT}–{MAX_PERCENT} %")


@dataclass(frozen=True)
class Placement:
    """Where a page lands on the sheet. ``rect`` is ``(x, y, w, h)`` in points,
    relative to the top-left of the printable area; it may extend past the
    area (the excess is clipped when painting). ``w``/``h`` are the size on
    the sheet, i.e. already swapped when ``rotated``."""
    scale: float
    rotated: bool
    rect: Tuple[float, float, float, float]


def page_orientation(wh: Tuple[float, float]) -> Orientation:
    """Landscape when wider than tall; a square page counts as portrait."""
    w, h = wh
    return Orientation.LANDSCAPE if w > h else Orientation.PORTRAIT


def select_pages(opts: PrintOptions, count: int, current: int) -> List[int]:
    """0-based page indices to print, in print order. Raises
    :class:`PageRangeError` for a bad custom range or an empty result."""
    if opts.pages is PageSet.CURRENT:
        if not 0 <= current < count:
            raise PageRangeError("No pages selected")
        pages = [current]
    elif opts.pages is PageSet.CUSTOM:
        pages = parse_ranges(opts.custom_range, count)
    else:
        pages = list(range(count))
    if opts.subset is Subset.ODD:
        pages = [i for i in pages if (i + 1) % 2 == 1]
    elif opts.subset is Subset.EVEN:
        pages = [i for i in pages if (i + 1) % 2 == 0]
    if opts.reverse:
        pages.reverse()
    if not pages:
        raise PageRangeError("No pages selected")
    return pages


def sheet_orientation(opts: PrintOptions, first_page_wh: Tuple[float, float]) -> Orientation:
    """The job's sheet orientation (never AUTO): fixed, or from the first
    selected page's displayed size."""
    if opts.orientation is Orientation.AUTO:
        return page_orientation(first_page_wh)
    return opts.orientation


def place_page(page_wh: Tuple[float, float], area_wh: Tuple[float, float],
               opts: PrintOptions, sheet: Orientation) -> Placement:
    """Scale, rotate and center a page (displayed size ``page_wh``) in the
    printable area ``area_wh``. ``sheet`` is the job orientation from
    :func:`sheet_orientation`; AUTO is treated as "match the page" (no
    rotation)."""
    pw, ph = page_wh
    aw, ah = area_wh
    rotated = (opts.auto_rotate and sheet is not Orientation.AUTO
               and page_orientation(page_wh) is not sheet)
    if rotated:
        pw, ph = ph, pw
    fit = min(aw / pw, ah / ph) if pw > 0 and ph > 0 else 1.0
    if opts.sizing is Sizing.FIT:
        scale = fit
    elif opts.sizing is Sizing.ACTUAL:
        scale = 1.0
    elif opts.sizing is Sizing.CUSTOM:
        scale = opts.custom_percent / 100.0
    else:
        scale = min(1.0, fit)
    w, h = pw * scale, ph * scale
    return Placement(scale, rotated, ((aw - w) / 2.0, (ah - h) / 2.0, w, h))


def sheet_sequence(indices: Sequence[int], copies: int, collate: bool,
                   device_copies: bool) -> List[int]:
    """Pages in the order they are sent to the printer. With
    ``device_copies`` the printer makes the copies, so each page is sent
    once; otherwise copies are expanded here (collated: 1 2 3 1 2 3;
    not collated: 1 1 2 2 3 3)."""
    indices = list(indices)
    copies = max(1, int(copies))
    if device_copies or copies == 1:
        return indices
    if collate:
        return indices * copies
    return [i for i in indices for _ in range(copies)]


def strips(width_px: int, height_px: int, bytes_per_px: int = 3,
           max_bytes: int = MAX_STRIP_BYTES) -> List[Tuple[int, int]]:
    """Split a ``width_px`` × ``height_px`` raster into horizontal bands
    ``(y0, y1)`` of whole rows, each at most ``max_bytes``. The bands are
    contiguous, don't overlap and cover ``[0, height_px)``; they are equal
    in height except possibly the last."""
    if width_px <= 0 or height_px <= 0:
        return []
    row_bytes = width_px * bytes_per_px
    if row_bytes * height_px <= max_bytes:
        return [(0, height_px)]
    max_rows = max(1, max_bytes // row_bytes)
    n = math.ceil(height_px / max_rows)
    band = math.ceil(height_px / n)
    return [(y, min(y + band, height_px)) for y in range(0, height_px, band)]


def render_dpi(printer_dpi: int, high_quality: bool) -> int:
    """Raster resolution: the printer's, capped at 300 (600 in high quality).
    A printer reporting no resolution gets the cap."""
    cap = HIGH_QUALITY_DPI_CAP if high_quality else DEFAULT_DPI_CAP
    if printer_dpi <= 0:
        return cap
    return min(int(printer_dpi), cap)
