"""Print ticket 5: Print action, menu/toolbar wiring and the end-to-end job."""

from __future__ import annotations

import os

import pymupdf as fitz  # test helper only: inspects the printed PDF
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QDialog, QProgressDialog, QToolBar

from pdf_studio.core.annotation_commands import AddAnnotationCommand
from pdf_studio.pdf.models import AnnotationKind as K
from pdf_studio.pdf.models import Point, Rect
from pdf_studio.pdf.stamps import stamp_model
from pdf_studio.tests.conftest import pump
from pdf_studio.ui import icons as icons_mod
from pdf_studio.ui import main_window as mw
from pdf_studio.ui.dialogs.print_dialog import PrintDialog
from pdf_studio.tests.test_print_dialog import FAKE_PRINTERS, pdf_printer_for

STAMP_RECT = Rect(60, 60, 220, 102)


def pdf_printer(path) -> QPrinter:
    p = QPrinter(QPrinter.PrinterMode.HighResolution)
    p.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    p.setOutputFileName(str(path))
    return p


@pytest.fixture
def accept_print(monkeypatch, tmp_path):
    """Accept the print dialog without showing it and print to a PDF file.
    Returns a dict that records the dialog and the output path."""
    out = {"path": str(tmp_path / "printed.pdf"), "dialogs": [], "range": None}

    def fake_exec(self):
        out["dialogs"].append(self)
        if out["range"] is not None:
            self.range_edit.setText(out["range"])
            self.r_custom.setChecked(True)
        return QDialog.DialogCode.Accepted

    # behave the same whether or not the machine has printers (CI may have none)
    monkeypatch.setattr(QPrinterInfo, "availablePrinters", staticmethod(lambda: FAKE_PRINTERS))
    monkeypatch.setattr(QPrinterInfo, "defaultPrinter", staticmethod(lambda: FAKE_PRINTERS[0]))
    monkeypatch.setattr(PrintDialog, "_make_printer", staticmethod(pdf_printer_for))
    monkeypatch.setattr(PrintDialog, "exec", fake_exec)
    monkeypatch.setattr(PrintDialog, "printer", lambda self: pdf_printer(out["path"]))
    monkeypatch.setattr(PrintDialog, "_run_native_dialog",
                        lambda self, p: pytest.fail("native dialog opened"))
    return out


@pytest.fixture
def view(window, sample_pdf):
    window.open_path(sample_pdf)
    pump(50)
    return window.view


@pytest.fixture
def toasts(view, monkeypatch):
    seen = []
    monkeypatch.setattr(view, "toast", lambda text, *a, **k: seen.append(text))
    return seen


def red_pixels(page) -> int:
    pix = page.get_pixmap(dpi=72)
    s, n = pix.samples, pix.n
    return sum(1 for i in range(0, len(s), n) if s[i] > 170 and s[i + 1] < 110 and s[i + 2] < 110)


# ------------------------------------------------------------------ action

def test_print_action_shortcut_icon_tooltip(window):
    a = window.actions["print"]
    assert a.text() == "&Print…"
    assert a.shortcuts() == list(QKeySequence.keyBindings(QKeySequence.StandardKey.Print))
    assert a.property("icon_name") == "printer"
    first = a.shortcuts()[0].toString(QKeySequence.SequenceFormat.NativeText)
    assert a.toolTip() == f"Print  ({first})"
    assert not icons_mod.icons.icon("printer").pixmap(24, 24).isNull()
    assert "printer" in icons_mod.ICONS


def test_file_menu_order(window):
    file_menu = window.menuBar().actions()[0].menu()
    names = []
    for act in file_menu.actions():
        if act.isSeparator():
            names.append("|")
        else:
            key = next((k for k, v in window.actions.items() if v is act), act.text())
            names.append(key)
    i = names.index("print")
    assert names[i - 2:i + 3] == ["save_as", "|", "print", "|", "close"]
    assert names.index("save") < names.index("save_as") < i < names.index("close_all")


def test_toolbar_print_after_save(window):
    tb = window.findChild(QToolBar, "MainToolbar")
    acts = tb.actions()
    assert acts.index(window.actions["print"]) == acts.index(window.actions["save"]) + 1


def test_enabled_state_follows_tabs(window, sample_pdf):
    a = window.actions["print"]
    assert not a.isEnabled()
    window.open_path(sample_pdf)
    pump(30)
    assert a.isEnabled()
    window.close_all()
    pump(30)
    assert not a.isEnabled()
    assert window.print_document() is False                # no view: nothing happens


def test_shortcuts_dialog_lists_print(window):
    rows = window.shortcut_rows()
    assert any(row[0] == "File" and row[1] == "Print" for row in rows)


# -------------------------------------------------------------- end to end

def test_print_unsaved_edit_without_saving(window, view, accept_print, toasts, sample_pdf):
    before = os.path.getmtime(sample_pdf)
    view.execute(AddAnnotationCommand(view.session.page_id(1),
                                      stamp_model(STAMP_RECT, "Approved")))
    assert view.session.dirty
    window.actions["print"].trigger()
    out = fitz.open(accept_print["path"])
    assert out.page_count == view.session.page_count == 12
    assert red_pixels(out[1]) > 100                         # the unsaved stamp printed
    assert red_pixels(out[0]) == 0
    assert view.session.dirty                               # printing did not save
    assert os.path.getmtime(sample_pdf) == before
    assert toasts and toasts[-1].startswith("Sent 12 pages to ")
    assert accept_print["dialogs"][0].r_current.text() == "Current page (1)"


def test_print_uses_current_page(window, view, accept_print, toasts):
    view.go_to_page(4)
    pump(30)
    assert window.print_document() is True
    dlg = accept_print["dialogs"][0]
    assert dlg.r_current.text() == f"Current page ({view.current_page + 1})"


def test_cancel_stops_the_job(window, view, accept_print, toasts, monkeypatch):
    class CancelAfterFirst(QProgressDialog):
        def wasCanceled(self):  # noqa: N802
            return self.value() >= 1

    monkeypatch.setattr(mw, "QProgressDialog", CancelAfterFirst)
    assert window.print_document() is False
    assert toasts[-1] == "Printing cancelled"
    assert not window.errors


def test_print_error_is_reported(window, view, accept_print, toasts, tmp_path):
    accept_print["path"] = str(tmp_path / "missing" / "dir" / "x.pdf")
    assert window.print_document() is False
    assert window.errors and window.errors[-1][1] == "Could not print"
    assert not toasts


def test_rejected_dialog_prints_nothing(window, view, monkeypatch, tmp_path, toasts):
    monkeypatch.setattr(PrintDialog, "exec", lambda self: QDialog.DialogCode.Rejected)
    called = []
    monkeypatch.setattr("pdf_studio.ui.print_job.print_document",
                        lambda *a, **k: called.append(a))
    assert window.print_document() is False
    assert not called and not toasts


def test_custom_range_prints_selection(window, view, accept_print, toasts):
    accept_print["range"] = "2, 4"
    window.print_document()
    assert fitz.open(accept_print["path"]).page_count == 2
    assert toasts[-1].startswith("Sent 2 pages to ")


# ------------------------------------------------------------ inline editor

def test_open_text_box_is_committed_before_printing(window, view, accept_print, toasts):
    window.set_tool("free_text")
    pos = view.canvas.pdf_to_widget(0, Point(100, 500)).toPoint()
    QTest.mouseClick(view.canvas.viewport(), Qt.MouseButton.LeftButton, pos=pos)
    editor = view.tools.tools["free_text"].editor
    assert editor is not None
    QTest.keyClicks(editor, "Typed before printing")
    window.print_document()
    texts = [a.contents for a in view.session.annotations(0) if a.kind == K.FREE_TEXT]
    assert texts == ["Typed before printing"]
    assert fitz.open(accept_print["path"]).page_count == 12


def test_open_note_is_committed_before_printing(window, view, accept_print, toasts):
    window.set_tool("note")
    pos = view.canvas.pdf_to_widget(0, Point(300, 300)).toPoint()
    QTest.mouseClick(view.canvas.viewport(), Qt.MouseButton.LeftButton, pos=pos)
    popup = view.tools.tools["note"].popup
    QTest.keyClicks(popup.edit, "Note in progress")
    window.print_document()
    notes = [a.contents for a in view.session.annotations(0) if a.kind == K.NOTE]
    assert notes == ["Note in progress"]
