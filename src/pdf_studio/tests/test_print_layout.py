"""Print ticket 2: page selection, orientation, scaling, copies and strips (Qt-free)."""

from __future__ import annotations

import dataclasses
import subprocess
import sys

import pytest

from pdf_studio.core.page_ranges import PageRangeError
from pdf_studio.core.print_layout import (MAX_STRIP_BYTES, Orientation, PageSet, Placement,
                                          PrintOptions, Sizing, Subset, place_page,
                                          render_dpi, select_pages, sheet_orientation,
                                          sheet_sequence, strips)

A3 = (842.0, 1191.0)
A4 = (595.0, 842.0)
A5 = (420.0, 595.0)
LETTER = (612.0, 792.0)


def opts(**kw) -> PrintOptions:
    return PrintOptions(**kw)


# -- options ----------------------------------------------------------------------

def test_defaults_match_spec():
    o = PrintOptions()
    assert o.pages is PageSet.ALL and o.custom_range == ""
    assert o.subset is Subset.ALL and o.reverse is False
    assert o.sizing is Sizing.SHRINK and o.custom_percent == 100
    assert o.orientation is Orientation.AUTO and o.auto_rotate is True
    assert o.grayscale is False and o.annotations is True and o.high_quality is False
    assert o.copies == 1 and o.collate is True
    with pytest.raises(dataclasses.FrozenInstanceError):
        o.copies = 2  # type: ignore[misc]


@pytest.mark.parametrize("kw", [{"copies": 0}, {"custom_percent": 9},
                                {"custom_percent": 401}])
def test_invalid_options_rejected(kw):
    with pytest.raises(ValueError):
        PrintOptions(**kw)


# -- select_pages -----------------------------------------------------------------

def test_select_all_current_custom():
    assert select_pages(opts(), 12, 4) == list(range(12))
    assert select_pages(opts(pages=PageSet.CURRENT), 12, 4) == [4]
    assert select_pages(opts(pages=PageSet.CUSTOM, custom_range="1-3, 5, 8-"), 12, 0) \
        == [0, 1, 2, 4, 7, 8, 9, 10, 11]


def test_custom_range_ignored_unless_custom():
    assert select_pages(opts(custom_range="2"), 5, 0) == [0, 1, 2, 3, 4]


def test_odd_even_by_page_number():
    assert select_pages(opts(subset=Subset.ODD), 12, 0) == [0, 2, 4, 6, 8, 10]
    assert select_pages(opts(subset=Subset.EVEN), 12, 0) == [1, 3, 5, 7, 9, 11]
    # subset applies to the document page number, not the position in the range
    assert select_pages(opts(pages=PageSet.CUSTOM, custom_range="2-5",
                             subset=Subset.ODD), 12, 0) == [2, 4]


def test_odd_then_reverse():
    assert select_pages(opts(subset=Subset.ODD, reverse=True), 12, 0) == [10, 8, 6, 4, 2, 0]
    assert select_pages(opts(pages=PageSet.CUSTOM, custom_range="2-5", subset=Subset.EVEN,
                             reverse=True), 12, 0) == [3, 1]


def test_even_on_single_page_raises():
    with pytest.raises(PageRangeError, match="No pages selected"):
        select_pages(opts(pages=PageSet.CURRENT, subset=Subset.EVEN), 12, 0)
    with pytest.raises(PageRangeError):
        select_pages(opts(subset=Subset.EVEN), 1, 0)


@pytest.mark.parametrize("text", ["abc", "99", "0", "3-x"])
def test_invalid_custom_range_raises(text):
    with pytest.raises(PageRangeError):
        select_pages(opts(pages=PageSet.CUSTOM, custom_range=text), 12, 0)


# -- sheet_orientation ------------------------------------------------------------

def test_sheet_orientation_auto():
    assert sheet_orientation(opts(), A4) is Orientation.PORTRAIT
    assert sheet_orientation(opts(), (842.0, 595.0)) is Orientation.LANDSCAPE
    assert sheet_orientation(opts(), (500.0, 500.0)) is Orientation.PORTRAIT


def test_sheet_orientation_fixed():
    assert sheet_orientation(opts(orientation=Orientation.LANDSCAPE), A4) \
        is Orientation.LANDSCAPE
    assert sheet_orientation(opts(orientation=Orientation.PORTRAIT), (842.0, 595.0)) \
        is Orientation.PORTRAIT


# -- place_page -------------------------------------------------------------------

def _check(p: Placement, scale, area, page):
    aw, ah = area
    w, h = page[0] * scale, page[1] * scale
    assert p.scale == pytest.approx(scale)
    assert p.rect == pytest.approx(((aw - w) / 2, (ah - h) / 2, w, h))


def test_a4_on_letter_all_sizings():
    sheet = Orientation.PORTRAIT
    fit = min(612 / 595, 792 / 842)                 # height-bound: 0.9406
    p = place_page(A4, LETTER, opts(sizing=Sizing.FIT), sheet)
    _check(p, fit, LETTER, A4)
    assert p.rotated is False
    assert p.rect[1] == pytest.approx(0) and p.rect[3] == pytest.approx(792)
    _check(place_page(A4, LETTER, opts(sizing=Sizing.ACTUAL), sheet), 1.0, LETTER, A4)
    _check(place_page(A4, LETTER, opts(sizing=Sizing.SHRINK), sheet), fit, LETTER, A4)
    p = place_page(A4, LETTER, opts(sizing=Sizing.CUSTOM, custom_percent=50), sheet)
    _check(p, 0.5, LETTER, A4)
    assert p.rect == pytest.approx((157.25, 185.5, 297.5, 421.0))


def test_actual_size_may_overflow_area():
    p = place_page(A4, LETTER, opts(sizing=Sizing.ACTUAL), Orientation.PORTRAIT)
    x, y, w, h = p.rect
    assert y < 0 and y + h > LETTER[1]              # clipped later, still centered
    assert y == pytest.approx(-(842 - 792) / 2)


def test_shrink_only_shrinks():
    p = place_page(A3, A4, opts(), Orientation.PORTRAIT)
    assert p.scale == pytest.approx(min(595 / 842, 842 / 1191)) and p.scale < 1
    p = place_page(A5, A4, opts(), Orientation.PORTRAIT)
    assert p.scale == 1.0
    _check(p, 1.0, A4, A5)


def test_fit_scales_up():
    assert place_page(A5, A4, opts(sizing=Sizing.FIT), Orientation.PORTRAIT).scale > 1


def test_landscape_page_on_portrait_sheet():
    land = (842.0, 595.0)
    p = place_page(land, A4, opts(), Orientation.PORTRAIT)
    assert p.rotated is True and p.scale == pytest.approx(1.0)
    assert p.rect == pytest.approx((0, 0, 595, 842))   # swapped size fills the sheet
    p = place_page(land, A4, opts(auto_rotate=False), Orientation.PORTRAIT)
    assert p.rotated is False
    _check(p, 595 / 842, A4, land)


def test_portrait_page_on_landscape_sheet_rotates():
    area = (842.0, 595.0)
    p = place_page(A4, area, opts(), Orientation.LANDSCAPE)
    assert p.rotated is True and p.rect == pytest.approx((0, 0, 842, 595))


def test_rotated_page_uses_displayed_size(fixture_paths):
    from pdf_studio.pdf.engine import PdfDocument
    doc = PdfDocument.open(fixture_paths["sample.pdf"])
    try:
        info = doc.page_info(5)                      # stored with /Rotate 90
    finally:
        doc.close()
    assert info.rotation == 90
    wh = (info.width, info.height)
    page_is_land = wh[0] > wh[1]
    sheet = Orientation.PORTRAIT if page_is_land else Orientation.LANDSCAPE
    p = place_page(wh, A4 if sheet is Orientation.PORTRAIT else (842.0, 595.0),
                   opts(), sheet)
    assert p.rotated is True
    # the placed (rotated) size is the displayed size swapped, times scale
    assert p.rect[2:] == pytest.approx((wh[1] * p.scale, wh[0] * p.scale))
    assert sheet_orientation(opts(), wh) is (Orientation.LANDSCAPE if page_is_land
                                             else Orientation.PORTRAIT)


# -- sheet_sequence ---------------------------------------------------------------

def test_sheet_sequence():
    pages = [0, 1, 2]
    assert sheet_sequence(pages, 2, True, False) == [0, 1, 2, 0, 1, 2]
    assert sheet_sequence(pages, 2, False, False) == [0, 0, 1, 1, 2, 2]
    assert sheet_sequence(pages, 2, True, True) == [0, 1, 2]
    assert sheet_sequence(pages, 2, False, True) == [0, 1, 2]
    assert sheet_sequence(pages, 1, False, False) == [0, 1, 2]


# -- strips -----------------------------------------------------------------------

def _px(pt: float, dpi: int) -> int:
    return round(pt / 72 * dpi)


def test_a4_300dpi_single_strip():
    w, h = _px(595, 300), _px(842, 300)
    assert strips(w, h) == [(0, h)]


def test_a4_600dpi_strips_cover_each_row_once():
    w, h = _px(595, 600), _px(842, 600)
    bands = strips(w, h)
    assert len(bands) > 1
    assert bands[0][0] == 0 and bands[-1][1] == h
    for (a0, a1), (b0, _) in zip(bands, bands[1:]):
        assert a1 == b0                              # contiguous, no overlap
    rows = [y for y0, y1 in bands for y in range(y0, y1)]
    assert rows == list(range(h))
    assert all(y1 > y0 and (y1 - y0) * w * 3 <= MAX_STRIP_BYTES for y0, y1 in bands)


def test_strips_small_limit_and_edge_cases():
    bands = strips(100, 1000, max_bytes=100 * 3 * 7)    # 7 rows max
    assert all(y1 - y0 <= 7 for y0, y1 in bands)
    assert sum(y1 - y0 for y0, y1 in bands) == 1000
    # a single row larger than the limit still yields one row per strip
    assert strips(10, 3, max_bytes=1) == [(0, 1), (1, 2), (2, 3)]
    assert strips(0, 10) == [] and strips(10, 0) == []


# -- render_dpi -------------------------------------------------------------------

def test_render_dpi():
    assert render_dpi(1200, False) == 300
    assert render_dpi(1200, True) == 600
    assert render_dpi(150, True) == 150
    assert render_dpi(600, False) == 300
    assert render_dpi(0, False) == 300


# -- no Qt ------------------------------------------------------------------------

def test_module_imports_no_qt():
    code = ("import pdf_studio.core.print_layout, sys; "
            "assert not any(m.startswith('PyQt6') for m in sys.modules)")
    r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
