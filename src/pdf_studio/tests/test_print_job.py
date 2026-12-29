"""Print ticket 3: render and paint pages onto a QPrinter (PDF output, offscreen)."""

from __future__ import annotations

import sys

import pymupdf as fitz  # test helper only: inspects the printed PDF
import pytest
from PyQt6.QtPrintSupport import QPrinter

from pdf_studio.core.annotation_commands import AddAnnotationCommand
from pdf_studio.core.print_layout import (Orientation, PageSet, PrintOptions, Sizing,
                                          place_page)
from pdf_studio.core.session import DocumentSession
from pdf_studio.pdf import PdfDocument
from pdf_studio.pdf.models import Rect
from pdf_studio.pdf.stamps import stamp_model
from pdf_studio.ui import print_job
from pdf_studio.ui.print_job import (PrintError, PrintResult, configure_printer, job_sheet,
                                     print_document, render_preview)

STAMP_RECT = Rect(60, 60, 220, 102)


@pytest.fixture
def doc(qapp, sample_pdf):
    d = PdfDocument.open(sample_pdf)
    yield d
    d.close()


def pdf_printer(path, cls=QPrinter) -> QPrinter:
    p = cls(QPrinter.PrinterMode.HighResolution)
    p.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    p.setOutputFileName(str(path))
    return p


def run(doc, tmp_path, name="out.pdf", current=0, printer=None, progress=None, **kw):
    printer = printer or pdf_printer(tmp_path / name)
    result = print_document(printer, doc, PrintOptions(**kw), current, progress)
    return result, fitz.open(printer.outputFileName())


def samples(page, dpi=40, clip=None, gray=False):
    pix = page.get_pixmap(dpi=dpi, clip=clip, colorspace=fitz.csGRAY if gray else fitz.csRGB)
    return pix


def red_pixels(page, clip=None) -> int:
    pix = samples(page, dpi=72, clip=clip)
    s, n = pix.samples, pix.n
    return sum(1 for i in range(0, len(s), n) if s[i] > 170 and s[i + 1] < 110 and s[i + 2] < 110)


def page_signature(page, clip, size=(40, 56)):
    """Grayscale thumbnail of ``clip`` (sheet points) resampled to ``size``."""
    m = fitz.Matrix(size[0] / clip.width, size[1] / clip.height)
    pix = page.get_pixmap(matrix=m, clip=clip, colorspace=fitz.csGRAY)
    return pix.samples, pix.width, pix.height


def diff(a, b) -> float:
    (sa, wa, ha), (sb, wb, hb) = a, b
    w, h = min(wa, wb), min(ha, hb)
    return sum(abs(sa[y * wa + x] - sb[y * wb + x]) for y in range(h) for x in range(w)) / (w * h)


def placed_clip(printer: QPrinter, doc, index, opts, sheet) -> fitz.Rect:
    """Where ``index`` lands on the output sheet (sheet points)."""
    paint = printer.pageLayout().paintRect()        # points, offset by the margins
    area = (paint.width(), paint.height())
    info = doc.page_info(index)
    x, y, w, h = place_page((info.width, info.height), area, opts, sheet).rect
    return fitz.Rect(paint.x() + x, paint.y() + y, paint.x() + x + w, paint.y() + y + h)


def source_sig(doc_path, index, size=(40, 56)):
    src = fitz.open(doc_path)
    page = src[index]
    return page_signature(page, page.rect, size)


def best_match(out_page, printer, doc, doc_path, opts, sheet, candidates):
    scores = {}
    for i in candidates:
        clip = placed_clip(printer, doc, i, opts, sheet)
        scores[i] = diff(page_signature(out_page, clip), source_sig(doc_path, i))
    return min(scores, key=scores.get)


# ------------------------------------------------------------------- basics

def test_import_pulls_qtprintsupport():
    assert "PyQt6.QtPrintSupport" in sys.modules
    assert not hasattr(print_job, "to_qimage")


def test_all_pages_one_image_each_constant_orientation(doc, tmp_path):
    result, out = run(doc, tmp_path)
    assert result == PrintResult(12, False)
    assert out.page_count == 12
    first = out[0].rect
    assert first.width < first.height                     # Auto from page 1 (portrait)
    for page in out:
        assert len(page.get_images()) >= 1
        assert (page.rect.width, page.rect.height) == (first.width, first.height)


def test_custom_range_reverse_order(doc, sample_pdf, tmp_path):
    opts = PrintOptions(pages=PageSet.CUSTOM, custom_range="2, 4-5", reverse=True,
                        orientation=Orientation.PORTRAIT, auto_rotate=False)
    printer = pdf_printer(tmp_path / "range.pdf")
    print_document(printer, doc, opts, 0)
    out = fitz.open(printer.outputFileName())
    assert out.page_count == 3
    got = [best_match(out[k], printer, doc, sample_pdf, opts, Orientation.PORTRAIT,
                      [1, 3, 4]) for k in range(3)]
    assert got == [4, 3, 1]


def test_current_page_only(doc, tmp_path):
    result, out = run(doc, tmp_path, current=7, pages=PageSet.CURRENT)
    assert result.printed == 1 and out.page_count == 1


# -------------------------------------------------------------- annotations

def test_annotations_on_off(doc, tmp_path):
    doc.place_stamp(0, STAMP_RECT, name="Approved")
    _, with_annots = run(doc, tmp_path, "on.pdf", pages=PageSet.CURRENT)
    _, without = run(doc, tmp_path, "off.pdf", pages=PageSet.CURRENT, annotations=False)
    assert red_pixels(with_annots[0]) > 100
    assert red_pixels(without[0]) == 0


def test_unsaved_session_edit_prints(qapp, sample_pdf, tmp_path):
    session = DocumentSession.open(sample_pdf)
    try:
        assert session.stack.push(AddAnnotationCommand(session.page_id(1),
                                                       stamp_model(STAMP_RECT, "Approved")))
        assert session.dirty
        _, out = run(session.doc, tmp_path, current=1, pages=PageSet.CURRENT)
        assert red_pixels(out[0]) > 100
        assert session.dirty                              # printing does not save
    finally:
        session.close()


# ---------------------------------------------------------------- grayscale

def test_grayscale_output(doc, tmp_path):
    doc.place_stamp(0, STAMP_RECT, name="Approved")
    _, out = run(doc, tmp_path, pages=PageSet.CURRENT, grayscale=True)
    pix = samples(out[0], dpi=50)
    s = pix.samples
    assert all(s[i] == s[i + 1] == s[i + 2] for i in range(0, len(s), 3))
    assert min(s) < 128                                   # not blank


# ----------------------------------------------------------------- rotation

def _blue_bbox(page):
    """Bounding box of the strong-blue header bar, in output pixels at 40 dpi."""
    pix = samples(page)
    s, w = pix.samples, pix.width
    xs, ys = [], []
    for i in range(0, len(s), 3):
        if s[i + 2] > 150 and s[i] < 100 and s[i + 1] < 150:
            xs.append((i // 3) % w)
            ys.append((i // 3) // w)
    assert xs, "header bar not found"
    return min(xs), min(ys), max(xs), max(ys), pix.width, pix.height


def test_landscape_page_rotated_onto_portrait_sheet(doc, tmp_path):
    # "1, 5": Auto takes portrait from page 1; page 5 is landscape
    _, out = run(doc, tmp_path, pages=PageSet.CUSTOM, custom_range="1, 5")
    page = out[1]
    assert page.rect.width < page.rect.height             # sheet stays portrait
    x0, y0, x1, y1, w, h = _blue_bbox(page)
    assert (y1 - y0) > 4 * (x1 - x0)                      # header bar now vertical
    assert x0 > w / 2                                     # top edge turned to the right (90° cw)
    _, flat = run(doc, tmp_path, "flat.pdf", pages=PageSet.CUSTOM, custom_range="1, 5",
                  auto_rotate=False)
    x0, y0, x1, y1, w, h = _blue_bbox(flat[1])
    assert (x1 - x0) > 4 * (y1 - y0)                      # not rotated: bar horizontal


def test_landscape_first_page_gives_landscape_sheet(doc, tmp_path):
    _, out = run(doc, tmp_path, pages=PageSet.CUSTOM, custom_range="6, 1")   # /Rotate 90 page
    assert all(p.rect.width > p.rect.height for p in out)
    assert job_sheet(doc, PrintOptions(pages=PageSet.CUSTOM, custom_range="6, 1"), 0) \
        is Orientation.LANDSCAPE


# ------------------------------------------------------------------- strips

SEVEN_ROWS = 2600 * 3 * 7          # ~7-row strips for an A4 page at 300 dpi


def test_strips_match_single_render_in_pdf(doc, tmp_path, monkeypatch):
    # Qt's PDF writer stores images as JPEG, so compare coarsely here; the
    # exact comparison is the lossless test below.
    opts = dict(pages=PageSet.CURRENT, sizing=Sizing.FIT)
    _, whole = run(doc, tmp_path, "whole.pdf", **opts)
    monkeypatch.setattr(print_job, "MAX_STRIP_BYTES", SEVEN_ROWS)
    _, banded = run(doc, tmp_path, "banded.pdf", **opts)
    assert len(whole[0].get_images()) == 1
    assert len(banded[0].get_images()) > 50               # really drawn in strips
    boxes = [fitz.Rect(i["bbox"]) for i in banded[0].get_image_info()]
    full = fitz.Rect(whole[0].get_image_info()[0]["bbox"])
    assert boxes[0].y0 == pytest.approx(full.y0, abs=1e-3)
    assert boxes[-1].y1 == pytest.approx(full.y1, abs=1e-3)
    for a, b in zip(boxes, boxes[1:]):
        assert b.y0 == pytest.approx(a.y1, abs=1e-3)      # edge to edge, no gap/overlap
    a = samples(whole[0], dpi=150, gray=True)
    b = samples(banded[0], dpi=150, gray=True)
    sa, sb = a.samples, b.samples                         # .samples copies: read once
    assert len(sa) == len(sb)
    assert sum(abs(x - y) for x, y in zip(sa, sb)) / len(sa) < 2


def test_strips_leave_no_seams_on_solid_page(qapp, tmp_path, monkeypatch):
    src = fitz.open()
    page = src.new_page(width=595, height=842)
    page.draw_rect(page.rect, color=None, fill=(0.2, 0.3, 0.6))
    path = tmp_path / "solid.pdf"
    src.save(str(path))
    doc = PdfDocument.open(str(path))
    try:
        monkeypatch.setattr(print_job, "MAX_STRIP_BYTES", SEVEN_ROWS)
        _, out = run(doc, tmp_path, pages=PageSet.CURRENT, sizing=Sizing.FIT)
    finally:
        doc.close()
    assert len(out[0].get_images()) > 50
    info = out[0].get_image_info()
    box = fitz.Rect(info[0]["bbox"]) | fitz.Rect(info[-1]["bbox"])
    inner = fitz.Rect(box.x0 + 2, box.y0 + 2, box.x1 - 2, box.y1 - 2)
    pix = samples(out[0], dpi=300, clip=inner, gray=True)
    s = pix.samples
    w = pix.width
    row_means = [sum(s[y * w:(y + 1) * w]) / w for y in range(pix.height)]
    assert max(row_means) - min(row_means) < 3            # no lighter seam rows
    assert max(s) - min(s) < 12


def test_strips_identical_when_painted_losslessly(doc, qapp, monkeypatch):
    from PyQt6.QtGui import QImage, QPainter
    from pdf_studio.core.print_layout import Placement
    pw, ph = 595.0, 842.0
    dpi = 100
    k = dpi / 72

    def paint():
        img = QImage(round(pw * k), round(ph * k), QImage.Format.Format_RGB32)
        img.fill(0xFFFFFFFF)
        painter = QPainter(img)
        print_job.paint_page(painter, doc, 0, Placement(1.0, False, (0, 0, pw, ph)), dpi,
                             PrintOptions(), (pw, ph), k)
        painter.end()
        return bytes(img.constBits().asstring(img.sizeInBytes()))

    whole = paint()
    monkeypatch.setattr(print_job, "MAX_STRIP_BYTES", 900 * 3 * 5)   # 5-row strips
    banded = paint()
    assert len(whole) == len(banded)
    assert sum(abs(a - b) for a, b in zip(whole, banded)) / len(whole) < 0.5


# ------------------------------------------------------------------- copies

def test_copies_repeated_when_printer_cannot(doc, sample_pdf, tmp_path):
    opts = PrintOptions(pages=PageSet.CUSTOM, custom_range="1, 7, 8", copies=2, collate=True)
    printer = pdf_printer(tmp_path / "c.pdf")
    printer.supportsMultipleCopies = lambda: False
    assert print_document(printer, doc, opts, 0).printed == 6
    out = fitz.open(printer.outputFileName())
    assert out.page_count == 6
    assert printer.copyCount() == 1
    sheet = Orientation.PORTRAIT
    got = [best_match(out[k], printer, doc, sample_pdf, opts, sheet, [0, 6, 7])
           for k in range(6)]
    assert got == [0, 6, 7, 0, 6, 7]

    opts = PrintOptions(pages=PageSet.CUSTOM, custom_range="1, 7, 8", copies=2, collate=False)
    printer = pdf_printer(tmp_path / "u.pdf")
    printer.supportsMultipleCopies = lambda: False
    print_document(printer, doc, opts, 0)
    out = fitz.open(printer.outputFileName())
    got = [best_match(out[k], printer, doc, sample_pdf, opts, sheet, [0, 6, 7])
           for k in range(6)]
    assert got == [0, 0, 6, 6, 7, 7]


def test_device_copies_sent_once(doc, tmp_path):
    printer = pdf_printer(tmp_path / "d.pdf")
    printer.supportsMultipleCopies = lambda: True
    result, out = run(doc, tmp_path, printer=printer, pages=PageSet.CUSTOM,
                      custom_range="1-3", copies=2, collate=False)
    assert result.printed == 3 and out.page_count == 3
    assert printer.copyCount() == 2 and printer.collateCopies() is False


# ------------------------------------------------------------ cancel/errors

class AbortSpy(QPrinter):
    aborted = 0

    def abort(self):
        AbortSpy.aborted += 1
        return super().abort()


def test_cancel_aborts(doc, tmp_path):
    AbortSpy.aborted = 0
    printer = pdf_printer(tmp_path / "cancel.pdf", AbortSpy)
    calls = []

    def progress(done, total):
        calls.append((done, total))
        return False

    result = print_document(printer, doc, PrintOptions(), 0, progress)
    assert result == PrintResult(1, True)
    assert calls == [(1, 12)]
    assert AbortSpy.aborted == 1


def test_progress_reports_every_sheet(doc, tmp_path):
    calls = []
    result, _ = run(doc, tmp_path, progress=lambda d, t: calls.append((d, t)) or True,
                    pages=PageSet.CUSTOM, custom_range="1-3")
    assert result == PrintResult(3, False)
    assert calls == [(1, 3), (2, 3), (3, 3)]


def test_unopenable_printer_raises(doc, tmp_path):
    printer = pdf_printer(tmp_path / "missing" / "dir" / "x.pdf")
    with pytest.raises(PrintError):
        print_document(printer, doc, PrintOptions(), 0)


def test_configure_printer(qapp, tmp_path):
    printer = pdf_printer(tmp_path / "cfg.pdf")
    configure_printer(printer, PrintOptions(grayscale=True, orientation=Orientation.LANDSCAPE))
    assert printer.fullPage() is False
    assert printer.colorMode() == QPrinter.ColorMode.GrayScale
    assert printer.pageLayout().orientation().name == "Landscape"


# ------------------------------------------------------------------ preview

def test_render_preview(doc, qapp):
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    layout = printer.pageLayout()
    paper = layout.fullRect()
    portrait = render_preview(doc, PrintOptions(), layout, 0, 600)
    assert not portrait.isNull() and max(portrait.width(), portrait.height()) == 600
    ratio = min(paper.width(), paper.height()) / max(paper.width(), paper.height())
    assert portrait.width() / portrait.height() == pytest.approx(ratio, abs=0.01)
    landscape = render_preview(doc, PrintOptions(), layout, 4, 600)    # Auto, landscape page
    assert landscape.width() > landscape.height()
    on_portrait = render_preview(doc, PrintOptions(), layout, 4, 600, Orientation.PORTRAIT)
    assert on_portrait.width() < on_portrait.height()


def test_preview_follows_options(doc, qapp):
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)   # no installed printer needed
    layout = printer.pageLayout()

    def raw(**kw):
        img = render_preview(doc, PrintOptions(**kw), layout, 0, 400)
        return bytes(img.constBits().asstring(img.sizeInBytes()))

    base = raw()
    assert raw(grayscale=True) != base
    assert raw(sizing=Sizing.CUSTOM, custom_percent=50) != base
    doc.place_stamp(0, STAMP_RECT, name="Approved")
    assert raw() != raw(annotations=False)
