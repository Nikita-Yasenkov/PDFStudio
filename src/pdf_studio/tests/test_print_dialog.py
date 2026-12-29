"""Print ticket 4: PrintDialog options, validation, preview and printer handling."""

from __future__ import annotations

import pytest
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo
from PyQt6.QtTest import QTest

from pdf_studio.core.print_layout import Orientation, PageSet, PrintOptions, Sizing, Subset
from pdf_studio.pdf import PdfDocument
from pdf_studio.pdf.models import Rect
from pdf_studio.tests.conftest import pump
from pdf_studio.ui.dialogs import print_dialog
from pdf_studio.ui.dialogs.print_dialog import NO_PRINTERS, PrintDialog


@pytest.fixture
def doc(qapp, sample_pdf):
    d = PdfDocument.open(sample_pdf)
    yield d
    d.close()


class FakePrinterInfo:
    """Stands in for an installed printer (CI runners may have none)."""

    def __init__(self, name: str):
        self._name = name

    def printerName(self) -> str:  # noqa: N802
        return self._name

    def isNull(self) -> bool:  # noqa: N802
        return False


FAKE_PRINTERS = [FakePrinterInfo("Test Printer A"), FakePrinterInfo("Test Printer B")]


def pdf_printer_for(info) -> QPrinter:
    """A PDF-output QPrinter for a fake printer; ``fake_name`` records which."""
    p = QPrinter(QPrinter.PrinterMode.HighResolution)
    p.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    p.fake_name = info.printerName() if info is not None else None
    return p


@pytest.fixture
def real_printers():
    """Request this to see the machine's real printers instead of the fakes."""


@pytest.fixture(autouse=True)
def fake_printers(monkeypatch, request):
    """Two installed printers, whatever the machine has. Tests of real
    discovery (``real_printers``) and of the no-printers state opt out."""
    if "real_printers" in request.fixturenames:
        return None
    monkeypatch.setattr(QPrinterInfo, "availablePrinters", staticmethod(lambda: FAKE_PRINTERS))
    monkeypatch.setattr(QPrinterInfo, "defaultPrinter", staticmethod(lambda: FAKE_PRINTERS[0]))
    monkeypatch.setattr(PrintDialog, "_make_printer", staticmethod(pdf_printer_for))
    return FAKE_PRINTERS


@pytest.fixture(autouse=True)
def no_native_dialog(monkeypatch):
    """Fail loudly if anything tries to open the system print dialog."""
    def boom(self, printer):
        raise AssertionError("native print dialog opened in a test")
    monkeypatch.setattr(PrintDialog, "_run_native_dialog", boom)


@pytest.fixture
def dlg(doc):
    d = PrintDialog(None, doc, 0)
    yield d
    d.reject()


def image_bytes(d: PrintDialog) -> bytes:
    d.refresh_preview()
    img = d.preview_image()
    assert img is not None and not img.isNull()
    return bytes(img.constBits().asstring(img.sizeInBytes()))


# ----------------------------------------------------------------- defaults

def test_defaults_match_print_options(dlg):
    assert dlg.options() == PrintOptions()
    assert dlg.r_shrink.isChecked() and dlg.r_all.isChecked()
    assert dlg.annotations.isChecked() and dlg.auto_rotate.isChecked()
    assert not dlg.collate.isEnabled()                    # one copy
    assert dlg.print_button.isDefault()
    assert dlg.sheet_label.text() == "Sheet 1 of 12"
    assert dlg.r_current.text() == "Current page (1)"


def test_current_page_label_and_selection(doc):
    d = PrintDialog(None, doc, 6)
    d.r_current.setChecked(True)
    assert d.r_current.text() == "Current page (7)"
    assert d.options().pages is PageSet.CURRENT
    assert d.selected_pages() == [6]


# ----------------------------------------------------------- control mapping

def test_each_control_maps_to_its_field(dlg):
    dlg.copies.setValue(3)
    assert dlg.collate.isEnabled()
    dlg.collate.setChecked(False)
    dlg.subset.setCurrentIndex(2)
    dlg.reverse.setChecked(True)
    dlg.r_fit.setChecked(True)
    dlg.orientation.setCurrentIndex(2)
    dlg.auto_rotate.setChecked(False)
    dlg.grayscale.setChecked(True)
    dlg.annotations.setChecked(False)
    dlg.high_quality.setChecked(True)
    assert dlg.options() == PrintOptions(
        copies=3, collate=False, subset=Subset.EVEN, reverse=True, sizing=Sizing.FIT,
        orientation=Orientation.LANDSCAPE, auto_rotate=False, grayscale=True,
        annotations=False, high_quality=True)
    dlg.r_actual.setChecked(True)
    assert dlg.options().sizing is Sizing.ACTUAL
    dlg.orientation.setCurrentIndex(1)
    assert dlg.options().orientation is Orientation.PORTRAIT
    dlg.subset.setCurrentIndex(1)
    assert dlg.options().subset is Subset.ODD


def test_percent_selects_custom_size(dlg):
    dlg.percent.setValue(55)
    assert dlg.r_scale.isChecked()
    o = dlg.options()
    assert o.sizing is Sizing.CUSTOM and o.custom_percent == 55


def test_typing_a_range_selects_custom(dlg):
    dlg.range_edit.setFocus()
    QTest.keyClicks(dlg.range_edit, "2-4")
    assert dlg.r_custom.isChecked()
    o = dlg.options()
    assert o.pages is PageSet.CUSTOM and o.custom_range == "2-4"
    assert dlg.selected_pages() == [1, 2, 3]


# -------------------------------------------------------------- navigation

def test_range_odd_sheet_navigation(dlg):
    QTest.keyClicks(dlg.range_edit, "1-3")
    dlg.subset.setCurrentIndex(1)                          # odd
    assert dlg.sheet_label.text() == "Sheet 1 of 2"
    assert dlg.current_sheet_page() == 0
    assert not dlg.prev_button.isEnabled() and dlg.next_button.isEnabled()
    dlg.next_button.click()
    assert dlg.sheet_label.text() == "Sheet 2 of 2"
    assert dlg.current_sheet_page() == 2                   # page 3
    assert not dlg.next_button.isEnabled()
    dlg.prev_button.click()
    assert dlg.current_sheet_page() == 0


def test_story_even_reverse_shows_page_4_first(dlg):
    QTest.keyClicks(dlg.range_edit, "2-5")
    dlg.subset.setCurrentIndex(2)
    dlg.reverse.setChecked(True)
    assert dlg.sheet_label.text() == "Sheet 1 of 2"
    assert dlg.selected_pages() == [3, 1]
    assert dlg.current_sheet_page() == 3


# -------------------------------------------------------------- validation

@pytest.mark.parametrize("text", ["abc", "99"])
def test_invalid_range_disables_print(dlg, text):
    QTest.keyClicks(dlg.range_edit, text)
    assert not dlg.print_button.isEnabled()
    assert not dlg.range_error.isHidden() and dlg.range_error.text()
    assert dlg.sheet_label.text() == "No sheets"
    dlg.refresh_preview()
    assert dlg.preview_image() is None                     # preview off while invalid
    dlg.range_edit.setText("2-5")
    assert dlg.print_button.isEnabled()
    assert dlg.range_error.isHidden()
    assert dlg.sheet_label.text() == "Sheet 1 of 4"


def test_even_on_current_single_page_is_invalid(dlg):
    dlg.r_current.setChecked(True)
    dlg.subset.setCurrentIndex(2)
    assert not dlg.print_button.isEnabled()
    assert "No pages selected" in dlg.range_error.text()


# ------------------------------------------------------------------ preview

def test_preview_is_debounced(dlg):
    dlg.refresh_preview()
    dlg.grayscale.setChecked(True)
    assert dlg._preview_timer.isActive()
    pump(print_dialog.PREVIEW_DELAY_MS + 150)
    assert not dlg._preview_timer.isActive()


def test_preview_changes_with_options_and_page(dlg):
    base = image_bytes(dlg)
    dlg.grayscale.setChecked(True)
    gray = image_bytes(dlg)
    assert gray != base
    dlg.grayscale.setChecked(False)
    assert image_bytes(dlg) == base
    dlg.orientation.setCurrentIndex(2)                      # landscape sheet
    image_bytes(dlg)
    land = dlg.preview_image()
    assert land.width() > land.height()
    dlg.orientation.setCurrentIndex(0)
    dlg.r_actual.setChecked(True)                           # A4 on margined A4: not shrunk
    assert image_bytes(dlg) != base
    dlg.r_shrink.setChecked(True)
    dlg.next_button.click()
    assert image_bytes(dlg) != base                         # page 2


def test_landscape_page_rotated_on_auto_sheet(dlg):
    QTest.keyClicks(dlg.range_edit, "1, 5")
    dlg.next_button.click()
    image_bytes(dlg)
    img = dlg.preview_image()
    assert img.width() < img.height()                       # sheet from page 1 stays portrait


def test_preview_fits_box(dlg):
    image_bytes(dlg)
    img = dlg.preview_image()
    size = print_dialog.PREVIEW_SIZE
    dpr = img.devicePixelRatio()
    assert img.width() / dpr <= size.width() + 1 and img.height() / dpr <= size.height() + 1


# ------------------------------------------------------------ stamp warning

def test_stamp_warning(doc):
    doc.place_stamp(1, Rect(60, 60, 220, 102), name="Approved")
    d = PrintDialog(None, doc, 0)
    assert d.stamp_warning.isHidden()
    d.annotations.setChecked(False)
    assert not d.stamp_warning.isHidden()
    assert d.stamp_warning.text() == "Signatures and stamps won't print."
    QTest.keyClicks(d.range_edit, "3-4")                    # no stamp there
    assert d.stamp_warning.isHidden()
    d.range_edit.setText("2")
    assert not d.stamp_warning.isHidden()
    d.annotations.setChecked(True)
    assert d.stamp_warning.isHidden()


def test_no_stamp_warning_without_stamps(dlg):
    dlg.annotations.setChecked(False)                       # sample has only a highlight
    assert dlg.stamp_warning.isHidden()


# ---------------------------------------------------------- printer handling

def test_printer_properties_uses_same_printer(dlg, monkeypatch):
    calls = []
    monkeypatch.setattr(PrintDialog, "_run_native_dialog",
                        lambda self, printer: calls.append(printer) or True)
    before = dlg.options()
    dlg.refresh_preview()
    dlg.properties_button.click()
    assert len(calls) == 1 and calls[0] is dlg._printer
    assert dlg._preview_timer.isActive()                    # refresh scheduled
    assert dlg.options() == before                          # our options are kept


def test_printer_is_configured_from_options(dlg):
    dlg.grayscale.setChecked(True)
    dlg.orientation.setCurrentIndex(2)
    p = dlg.printer()
    assert isinstance(p, QPrinter)
    assert p.colorMode() == QPrinter.ColorMode.GrayScale
    assert p.fullPage() is False
    assert p.pageLayout().orientation().name == "Landscape"


def test_auto_orientation_follows_first_selected_page(dlg):
    QTest.keyClicks(dlg.range_edit, "5, 1")                 # landscape page first
    assert dlg.sheet_orientation() is Orientation.LANDSCAPE
    assert dlg.printer().pageLayout().orientation().name == "Landscape"


def test_default_printer_selected(dlg):
    assert dlg.has_printers() and dlg.print_button.isEnabled()
    assert [dlg.printer_combo.itemText(i) for i in range(dlg.printer_combo.count())]         == ["Test Printer A", "Test Printer B"]
    assert dlg.printer_combo.currentText() == "Test Printer A"
    assert dlg._printer.fake_name == "Test Printer A"
    assert dlg.no_printers.isHidden()


def test_changing_printer_rebuilds_it_and_keeps_options(dlg):
    dlg.grayscale.setChecked(True)
    old = dlg._printer
    dlg.printer_combo.setCurrentIndex(1)
    assert dlg._printer is not old
    assert dlg._printer.fake_name == "Test Printer B"
    assert dlg.options().grayscale is True
    assert dlg.printer() is dlg._printer


def test_real_printer_discovery(doc, real_printers):
    """With the machine's real printers (none on some CI runners) the dialog
    opens, and Print is enabled exactly when a printer exists."""
    d = PrintDialog(None, doc, 0)
    try:
        installed = bool(QPrinterInfo.availablePrinters())
        assert d.has_printers() is installed
        assert d.print_button.isEnabled() is installed
        assert d.no_printers.isHidden() is installed
        assert d.options() == PrintOptions()
    finally:
        d.reject()


def test_no_printers(doc, monkeypatch):
    """On purpose: no printers installed (e.g. the macOS CI runner)."""
    monkeypatch.setattr(QPrinterInfo, "availablePrinters", staticmethod(lambda: []))
    monkeypatch.setattr(QPrinterInfo, "defaultPrinter", staticmethod(lambda: QPrinterInfo()))
    d = PrintDialog(None, doc, 0)
    assert not d.has_printers()
    assert not d.print_button.isEnabled()
    assert not d.no_printers.isHidden() and d.no_printers.text() == NO_PRINTERS
    assert d.printer_combo.currentText() == NO_PRINTERS
    assert not d.printer_combo.isEnabled() and not d.properties_button.isEnabled()
    QTest.keyClicks(d.range_edit, "2")                      # a valid range keeps Print off
    assert not d.print_button.isEnabled()


def test_dialog_fits_small_screen(dlg):
    hint = dlg.sizeHint()
    assert hint.width() <= 1280 and hint.height() <= 760
