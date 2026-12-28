"""Print job: rasterise pages and paint them onto a ``QPrinter``.

Layout decisions (page selection, sheet orientation, scaling, copies,
strips, DPI cap) live in the Qt-free :mod:`pdf_studio.core.print_layout`;
this module only applies them. :func:`paint_page` is shared by printing and
the dialog preview (:func:`render_preview`) so both look the same.

Painter convention: device pixels, origin at the top-left of the printable
area (``QPrinter.setFullPage(False)``). Each page is rendered at the capped
print DPI, in horizontal strips when large, and each strip is wrapped in a
``QImage`` without copying, drawn, then dropped.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPageLayout, QPainter, QPen
from PyQt6.QtPrintSupport import QPrinter

from ..core.print_layout import (MAX_STRIP_BYTES, Orientation, Placement, PrintOptions,
                                 place_page, render_dpi, select_pages, sheet_orientation,
                                 sheet_sequence, strips)
from ..pdf.models import Rect

__all__ = ["PrintError", "PrintResult", "ProgressCallback", "job_sheet",
           "configure_printer", "paint_page", "print_document", "render_preview"]

#: ``progress(done, total) -> keep_going``; return False to cancel the job
ProgressCallback = Callable[[int, int], bool]

_QT_ORIENTATION = {Orientation.PORTRAIT: QPageLayout.Orientation.Portrait,
                   Orientation.LANDSCAPE: QPageLayout.Orientation.Landscape}


class PrintError(RuntimeError):
    pass


@dataclass(frozen=True)
class PrintResult:
    printed: int          # sheets sent to the printer
    cancelled: bool = False


def _page_wh(doc, index: int) -> Tuple[float, float]:
    info = doc.page_info(index)
    return info.width, info.height


def job_sheet(doc, opts: PrintOptions, current: int) -> Orientation:
    """Sheet orientation for the whole job (from the first selected page when
    Auto). Raises ``PageRangeError`` for an invalid selection."""
    pages = select_pages(opts, doc.page_count, current)
    return sheet_orientation(opts, _page_wh(doc, pages[0]))


def configure_printer(printer: QPrinter, opts: PrintOptions,
                      sheet: Optional[Orientation] = None) -> None:
    """Apply ``opts`` to ``printer`` (call before ``QPainter.begin``).

    ``sheet`` is the job orientation from :func:`job_sheet`; when omitted a
    fixed Portrait/Landscape option is applied and Auto leaves the printer's
    orientation unchanged. Copies go to the device when it supports them;
    otherwise the device copy count is 1 and :func:`print_document` repeats
    the sheets itself."""
    printer.setFullPage(False)
    sheet = sheet if sheet is not None else opts.orientation
    if sheet in _QT_ORIENTATION:
        printer.setPageOrientation(_QT_ORIENTATION[sheet])
    printer.setColorMode(QPrinter.ColorMode.GrayScale if opts.grayscale
                         else QPrinter.ColorMode.Color)
    if printer.supportsMultipleCopies():
        printer.setCopyCount(opts.copies)
        printer.setCollateCopies(opts.collate)
    else:
        printer.setCopyCount(1)


def paint_page(painter: QPainter, doc, index: int, placement: Placement, dpi: int,
               opts: PrintOptions, area_wh: Tuple[float, float],
               px_per_pt: Optional[float] = None) -> None:
    """Draw page ``index`` as placed by :func:`place_page`.

    The painter works in device pixels with its origin at the top-left of
    the printable area ``area_wh`` (points). ``px_per_pt`` is the device's
    pixels per point (default: the device's logical DPI / 72). The page is
    rendered at ``dpi`` (the capped print DPI) times ``placement.scale`` and
    drawn into the target rect; the device scales the remainder."""
    if px_per_pt is None:
        px_per_pt = painter.device().logicalDpiX() / 72.0
    pw, ph = _page_wh(doc, index)
    scale = dpi / 72.0 * placement.scale
    full_w = max(1, math.ceil(pw * scale - 0.001))
    full_h = max(1, math.ceil(ph * scale - 0.001))
    x, y, w, h = (v * px_per_pt for v in placement.rect)

    painter.save()
    try:
        painter.setClipRect(QRectF(0, 0, area_wh[0] * px_per_pt, area_wh[1] * px_per_pt))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if placement.rotated:
            # rotate 90° clockwise: the page's top edge lands on the right
            painter.translate(x + w, y)
            painter.rotate(90)
            tw, th = h, w            # target size in the unrotated page frame
        else:
            painter.translate(x, y)
            tw, th = w, h
        kx, ky = tw / full_w, th / full_h
        for y0, y1 in strips(full_w, full_h, max_bytes=MAX_STRIP_BYTES):
            clip = None if (y0, y1) == (0, full_h) else Rect(0, y0 / scale, pw, y1 / scale)
            raw = doc.render(index, scale, clip=clip, annots=opts.annotations)
            data = raw.data          # keep the buffer alive until drawn
            img = QImage(data, raw.width, raw.height, raw.stride, QImage.Format.Format_RGB888)
            if opts.grayscale:
                img = img.convertToFormat(QImage.Format.Format_Grayscale8)
            painter.drawImage(QRectF(raw.x * kx, raw.y * ky, raw.width * kx, raw.height * ky),
                              img)
            del img, data, raw
    finally:
        painter.restore()


def _area_pt(printer: QPrinter) -> Tuple[float, float]:
    r = printer.pageRect(QPrinter.Unit.Point)
    return r.width(), r.height()


def print_document(printer: QPrinter, doc, opts: PrintOptions, current: int,
                   progress: Optional[ProgressCallback] = None) -> PrintResult:
    """Print ``doc`` (the live in-memory document, so unsaved edits print).

    Configures ``printer`` from ``opts``, then sends one sheet per entry of
    :func:`sheet_sequence`. ``progress(done, total)`` runs after each sheet;
    returning False aborts the job. Raises ``PageRangeError`` for a bad
    selection and :class:`PrintError` when the printer cannot be opened."""
    pages = select_pages(opts, doc.page_count, current)
    sheet = sheet_orientation(opts, _page_wh(doc, pages[0]))
    configure_printer(printer, opts, sheet)
    sequence = sheet_sequence(pages, opts.copies, opts.collate,
                              device_copies=printer.supportsMultipleCopies())
    dpi = render_dpi(printer.resolution(), opts.high_quality)
    px_per_pt = printer.resolution() / 72.0
    area = _area_pt(printer)
    total = len(sequence)

    painter = QPainter()
    if not painter.begin(printer):
        raise PrintError("The printer could not be opened.")
    done = 0
    cancelled = False
    try:
        for k, index in enumerate(sequence):
            if k and not printer.newPage():
                raise PrintError("The printer did not accept a new page.")
            placement = place_page(_page_wh(doc, index), area, opts, sheet)
            paint_page(painter, doc, index, placement, dpi, opts, area, px_per_pt)
            done += 1
            if progress is not None and not progress(done, total) and done < total:
                printer.abort()
                cancelled = True
                break
    finally:
        if painter.isActive():
            painter.end()
    return PrintResult(done, cancelled)


def render_preview(doc, opts: PrintOptions, page_layout: QPageLayout, index: int,
                   max_px: int, sheet: Optional[Orientation] = None) -> QImage:
    """A screen-resolution picture of the sheet that page ``index`` prints on.

    ``page_layout`` gives the paper and margins (e.g. ``printer.pageLayout()``).
    ``sheet`` is the job orientation from :func:`job_sheet`; when omitted it
    is decided from this page alone. The longer side of the image is
    ``max_px``. Uses :func:`paint_page`, so it matches the printed output."""
    if sheet is None:
        sheet = sheet_orientation(opts, _page_wh(doc, index))
    layout = QPageLayout(page_layout)
    layout.setOrientation(_QT_ORIENTATION[sheet])
    full = layout.fullRect(QPageLayout.Unit.Point)
    paint = layout.paintRect(QPageLayout.Unit.Point)
    k = max_px / max(full.width(), full.height())
    img = QImage(max(1, round(full.width() * k)), max(1, round(full.height() * k)),
                 QImage.Format.Format_RGB32)
    img.fill(QColor("white"))
    area = (paint.width(), paint.height())
    placement = place_page(_page_wh(doc, index), area, opts, sheet)
    painter = QPainter(img)
    try:
        pen = QPen(QColor(0, 0, 0, 40))
        pen.setCosmetic(True)
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawRect(QRectF(paint.x() * k, paint.y() * k,
                                paint.width() * k, paint.height() * k))
        painter.translate(paint.x() * k, paint.y() * k)
        paint_page(painter, doc, index, placement, max(1, round(72 * k)), opts, area, k)
    finally:
        painter.end()
    return img
