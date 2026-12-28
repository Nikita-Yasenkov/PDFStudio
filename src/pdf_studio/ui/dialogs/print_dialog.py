"""Print dialog: printer, pages, size, orientation and a live preview.

Collects :class:`~pdf_studio.core.print_layout.PrintOptions` and a configured
``QPrinter``; the caller runs the job (:func:`pdf_studio.ui.print_job.print_document`).
Driver options (duplex, trays, quality) stay in the native dialog behind
**Printer properties…**, which edits the same ``QPrinter``.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                             QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QRadioButton, QSpinBox, QToolButton, QVBoxLayout,
                             QWidget)

from ...core.page_ranges import PageRangeError
from ...core.print_layout import (MAX_PERCENT, MIN_PERCENT, Orientation, PageSet,
                                  PrintOptions, Sizing, Subset, select_pages,
                                  sheet_orientation)
from ...pdf.models import AnnotationKind
from ..icons import icons
from ..print_job import configure_printer, render_preview
from ..qtutil import label

NO_PRINTERS = "No printers installed"
STAMP_WARNING = "Signatures and stamps won't print."
PREVIEW_SIZE = QSize(340, 440)
PREVIEW_DELAY_MS = 150

_SUBSETS = ((Subset.ALL, "All pages"), (Subset.ODD, "Odd pages only"),
            (Subset.EVEN, "Even pages only"))
_ORIENTATIONS = ((Orientation.AUTO, "Auto"), (Orientation.PORTRAIT, "Portrait"),
                 (Orientation.LANDSCAPE, "Landscape"))


class PrintDialog(QDialog):
    """``PrintDialog(parent, doc, current_index)``; after ``exec()`` returns
    Accepted, read :meth:`options` and :meth:`printer`."""

    def __init__(self, parent: Optional[QWidget], doc, current_index: int,
                 page_count: Optional[int] = None):
        super().__init__(parent)
        self.setWindowTitle("Print")
        self.setModal(True)
        self._doc = doc
        self._count = page_count if page_count is not None else doc.page_count
        self._current = max(0, min(current_index, self._count - 1))
        self._pages: List[int] = []           # selected pages, in print order
        self._sheet = 0                        # index into _pages shown in the preview
        self._error: Optional[str] = None
        self._stamps: Dict[int, bool] = {}     # page index -> has a stamp annotation
        self._preview_image: Optional[QImage] = None
        self._printers: List[QPrinterInfo] = list(QPrinterInfo.availablePrinters())
        self._printer = self._make_printer(self._initial_printer())

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(PREVIEW_DELAY_MS)
        self._preview_timer.timeout.connect(self.refresh_preview)

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(20)
        root.addLayout(self._build_options(), 0)
        root.addLayout(self._build_preview(), 1)
        self._connect()
        self._update()
        self.refresh_preview()

    # ------------------------------------------------------------- building
    def _build_options(self) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setSpacing(8)

        col.addWidget(label("PRINTER", "section"))
        row = QHBoxLayout()
        self.printer_combo = QComboBox(self)
        self.printer_combo.setMinimumWidth(220)
        # long driver names must not widen the dialog
        self.printer_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.printer_combo.setMinimumContentsLength(24)
        self.properties_button = QPushButton("Printer properties…", self)
        self.properties_button.setToolTip("Duplex, paper tray, quality and other driver options")
        row.addWidget(self.printer_combo, 1)
        row.addWidget(self.properties_button)
        col.addLayout(row)
        self.no_printers = label(NO_PRINTERS, "error")
        col.addWidget(self.no_printers)
        if self._printers:
            default = self._initial_printer()
            for i, info in enumerate(self._printers):
                self.printer_combo.addItem(info.printerName())
                if default is not None and info.printerName() == default.printerName():
                    self.printer_combo.setCurrentIndex(i)
            self.no_printers.hide()
        else:
            self.printer_combo.addItem(NO_PRINTERS)
            self.printer_combo.setEnabled(False)
            self.properties_button.setEnabled(False)

        row = QHBoxLayout()
        row.addWidget(QLabel("Copies", self))
        self.copies = QSpinBox(self)
        self.copies.setRange(1, 999)
        row.addWidget(self.copies)
        self.collate = QCheckBox("Collate", self)
        self.collate.setChecked(True)
        row.addWidget(self.collate)
        row.addStretch(1)
        col.addLayout(row)

        col.addSpacing(4)
        col.addWidget(label("PAGES", "section"))
        self.pages_group = QButtonGroup(self)
        self.r_all = QRadioButton("All", self)
        self.r_current = QRadioButton(f"Current page ({self._current + 1})", self)
        self.r_custom = QRadioButton("Custom", self)
        self._page_sets = {self.r_all: PageSet.ALL, self.r_current: PageSet.CURRENT,
                           self.r_custom: PageSet.CUSTOM}
        for rb in self._page_sets:
            self.pages_group.addButton(rb)
        self.r_all.setChecked(True)
        self.range_edit = QLineEdit(self)
        self.range_edit.setPlaceholderText("e.g. 1-3, 5, 8-")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        grid.addWidget(self.r_all, 0, 0)
        grid.addWidget(self.r_current, 0, 1)
        grid.addWidget(self.r_custom, 1, 0)
        grid.addWidget(self.range_edit, 1, 1)
        grid.setColumnStretch(1, 1)
        col.addLayout(grid)
        self.range_error = label("", "error", wrap=True)
        self.range_error.hide()
        col.addWidget(self.range_error)
        row = QHBoxLayout()
        self.subset = QComboBox(self)
        for _value, text in _SUBSETS:
            self.subset.addItem(text)
        self.reverse = QCheckBox("Reverse order", self)
        row.addWidget(self.subset)
        row.addWidget(self.reverse)
        row.addStretch(1)
        col.addLayout(row)

        col.addSpacing(4)
        col.addWidget(label("SIZE", "section"))
        self.size_group = QButtonGroup(self)
        self.r_fit = QRadioButton("Fit", self)
        self.r_actual = QRadioButton("Actual size", self)
        self.r_shrink = QRadioButton("Shrink oversized pages", self)
        self.r_scale = QRadioButton("Custom", self)
        self._sizings = {self.r_fit: Sizing.FIT, self.r_actual: Sizing.ACTUAL,
                         self.r_shrink: Sizing.SHRINK, self.r_scale: Sizing.CUSTOM}
        for rb in self._sizings:
            self.size_group.addButton(rb)
        self.r_shrink.setChecked(True)
        self.percent = QSpinBox(self)
        self.percent.setRange(MIN_PERCENT, MAX_PERCENT)
        self.percent.setValue(100)
        self.percent.setSuffix(" %")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        grid.addWidget(self.r_fit, 0, 0)
        grid.addWidget(self.r_actual, 0, 1)
        grid.addWidget(self.r_shrink, 1, 0, 1, 2)
        scale_row = QHBoxLayout()
        scale_row.addWidget(self.r_scale)
        scale_row.addWidget(self.percent)
        scale_row.addStretch(1)
        grid.addLayout(scale_row, 2, 0, 1, 2)
        col.addLayout(grid)

        col.addSpacing(4)
        col.addWidget(label("ORIENTATION", "section"))
        row = QHBoxLayout()
        self.orientation = QComboBox(self)
        for _value, text in _ORIENTATIONS:
            self.orientation.addItem(text)
        self.auto_rotate = QCheckBox("Auto-rotate and center", self)
        self.auto_rotate.setChecked(True)
        row.addWidget(self.orientation)
        row.addWidget(self.auto_rotate)
        row.addStretch(1)
        col.addLayout(row)

        col.addSpacing(4)
        col.addWidget(label("OPTIONS", "section"))
        self.grayscale = QCheckBox("Print in grayscale", self)
        self.annotations = QCheckBox("Print annotations", self)
        self.annotations.setChecked(True)
        self.high_quality = QCheckBox("High quality (600 dpi)", self)
        self.high_quality.setToolTip("Slower and uses more memory; the default is 300 dpi")
        for cb in (self.grayscale, self.annotations, self.high_quality):
            col.addWidget(cb)
        self.stamp_warning = label(STAMP_WARNING, "error", wrap=True)
        self.stamp_warning.hide()
        col.addWidget(self.stamp_warning)
        col.addStretch(1)

        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                               QDialogButtonBox.StandardButton.Cancel, self)
        self.print_button = box.button(QDialogButtonBox.StandardButton.Ok)
        self.print_button.setText("Print")
        self.print_button.setProperty("variant", "primary")
        self.print_button.setDefault(True)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        col.addWidget(box)
        return col

    def _build_preview(self) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setSpacing(8)
        col.addWidget(label("PREVIEW", "section"))
        self.preview = QLabel(self)
        self.preview.setFixedSize(PREVIEW_SIZE)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFrameShape(QFrame.Shape.NoFrame)
        col.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignHCenter)
        row = QHBoxLayout()
        self.prev_button = QToolButton(self)
        self.prev_button.setIcon(icons.icon("chevron-left"))
        self.prev_button.setToolTip("Previous sheet")
        self.next_button = QToolButton(self)
        self.next_button.setIcon(icons.icon("chevron-right"))
        self.next_button.setToolTip("Next sheet")
        self.sheet_label = label("", "muted")
        self.sheet_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addStretch(1)
        row.addWidget(self.prev_button)
        row.addWidget(self.sheet_label)
        row.addWidget(self.next_button)
        row.addStretch(1)
        col.addLayout(row)
        col.addStretch(1)
        return col

    def _connect(self) -> None:
        changed = lambda *_: self._update()  # noqa: E731
        for sig in (self.pages_group.buttonToggled, self.size_group.buttonToggled,
                    self.range_edit.textChanged, self.subset.currentIndexChanged,
                    self.reverse.toggled, self.percent.valueChanged,
                    self.orientation.currentIndexChanged, self.auto_rotate.toggled,
                    self.grayscale.toggled, self.annotations.toggled,
                    self.copies.valueChanged):
            sig.connect(changed)
        self.range_edit.textEdited.connect(lambda *_: self.r_custom.setChecked(True))
        self.percent.valueChanged.connect(lambda *_: self.r_scale.setChecked(True))
        self.printer_combo.currentIndexChanged.connect(self._printer_changed)
        self.properties_button.clicked.connect(self._printer_properties)
        self.prev_button.clicked.connect(lambda: self.step(-1))
        self.next_button.clicked.connect(lambda: self.step(1))

    # -------------------------------------------------------------- printer
    def _initial_printer(self) -> Optional[QPrinterInfo]:
        if not self._printers:
            return None
        default = QPrinterInfo.defaultPrinter()
        if not default.isNull():
            for info in self._printers:
                if info.printerName() == default.printerName():
                    return info
        return self._printers[0]

    @staticmethod
    def _make_printer(info: Optional[QPrinterInfo]) -> QPrinter:
        if info is None:
            return QPrinter(QPrinter.PrinterMode.HighResolution)
        return QPrinter(info, QPrinter.PrinterMode.HighResolution)

    def _printer_changed(self, index: int) -> None:
        if not 0 <= index < len(self._printers):
            return
        self._printer = self._make_printer(self._printers[index])
        self._schedule_preview()

    def _printer_properties(self) -> None:
        self._run_native_dialog(self._printer)
        self._schedule_preview()               # paper size or margins may have changed

    def _run_native_dialog(self, printer: QPrinter) -> bool:
        """Open the system print dialog on ``printer`` for driver options.
        Page selection stays in this dialog. Overridden in tests."""
        dlg = QPrintDialog(printer, self)
        dlg.setWindowTitle("Printer Properties")
        dlg.setMinMax(0, 0)
        for opt in (QPrintDialog.PrintDialogOption.PrintPageRange,
                    QPrintDialog.PrintDialogOption.PrintCurrentPage,
                    QPrintDialog.PrintDialogOption.PrintSelection):
            dlg.setOption(opt, False)
        return dlg.exec() == QDialog.DialogCode.Accepted

    # -------------------------------------------------------------- options
    def options(self) -> PrintOptions:
        return PrintOptions(
            pages=self._page_sets[self.pages_group.checkedButton()],
            custom_range=self.range_edit.text().strip(),
            subset=_SUBSETS[self.subset.currentIndex()][0],
            reverse=self.reverse.isChecked(),
            sizing=self._sizings[self.size_group.checkedButton()],
            custom_percent=self.percent.value(),
            orientation=_ORIENTATIONS[self.orientation.currentIndex()][0],
            auto_rotate=self.auto_rotate.isChecked(),
            grayscale=self.grayscale.isChecked(),
            annotations=self.annotations.isChecked(),
            high_quality=self.high_quality.isChecked(),
            copies=self.copies.value(),
            collate=self.collate.isChecked(),
        )

    def selected_pages(self) -> List[int]:
        """Pages to print, in order (empty while the selection is invalid)."""
        return list(self._pages)

    def current_sheet_page(self) -> Optional[int]:
        """Page index shown in the preview."""
        return self._pages[self._sheet] if self._pages else None

    def sheet_orientation(self) -> Optional[Orientation]:
        """The job's sheet orientation (decided from the first selected page)."""
        if not self._pages:
            return None
        info = self._doc.page_info(self._pages[0])
        return sheet_orientation(self.options(), (info.width, info.height))

    def printer(self) -> QPrinter:
        """The chosen printer, configured from :meth:`options`."""
        configure_printer(self._printer, self.options(), self.sheet_orientation())
        return self._printer

    def has_printers(self) -> bool:
        return bool(self._printers)

    # ---------------------------------------------------------------- state
    def _update(self) -> None:
        opts = self.options()
        self.collate.setEnabled(opts.copies > 1)
        try:
            pages = select_pages(opts, self._count, self._current)
            self._error = None
        except PageRangeError as exc:
            pages = []
            self._error = str(exc)
        if pages != self._pages:
            self._sheet = 0
        self._pages = pages
        self.range_error.setText(self._error or "")
        self.range_error.setVisible(self._error is not None)
        self.print_button.setEnabled(self._error is None and self.has_printers())
        self.stamp_warning.setVisible(not opts.annotations and
                                      any(self._has_stamp(i) for i in pages))
        self._update_nav()
        self._schedule_preview()

    def _update_nav(self) -> None:
        n = len(self._pages)
        self.sheet_label.setText(f"Sheet {self._sheet + 1} of {n}" if n else "No sheets")
        self.prev_button.setEnabled(self._sheet > 0)
        self.next_button.setEnabled(self._sheet < n - 1)

    def step(self, delta: int) -> None:
        if not self._pages:
            return
        sheet = max(0, min(len(self._pages) - 1, self._sheet + delta))
        if sheet != self._sheet:
            self._sheet = sheet
            self._update_nav()
            self._schedule_preview()

    def _has_stamp(self, index: int) -> bool:
        found = self._stamps.get(index)
        if found is None:
            found = any(a.kind == AnnotationKind.STAMP for a in self._doc.annotations(index))
            self._stamps[index] = found
        return found

    # -------------------------------------------------------------- preview
    def _schedule_preview(self) -> None:
        self._preview_timer.start()

    def preview_image(self) -> Optional[QImage]:
        return self._preview_image

    def done(self, result: int) -> None:
        self._preview_timer.stop()
        super().done(result)

    def refresh_preview(self) -> None:
        self._preview_timer.stop()
        if getattr(self._doc, "closed", False):
            return
        page = self.current_sheet_page()
        if page is None:
            self._preview_image = None
            self.preview.setPixmap(QPixmap())
            self.preview.setText(self._error or "")
            return
        dpr = self.devicePixelRatioF() or 1.0
        box = PREVIEW_SIZE
        layout = self._printer.pageLayout()
        paper = layout.fullRect()
        # fit the sheet (in either orientation) inside the preview box
        sheet = self.sheet_orientation()
        w, h = paper.width(), paper.height()
        if (sheet is Orientation.LANDSCAPE) != (w > h):
            w, h = h, w
        fit = min(box.width() / w, box.height() / h)
        max_px = max(1, round(max(w, h) * fit * dpr))
        img = render_preview(self._doc, self.options(), layout, page, max_px, sheet)
        img.setDevicePixelRatio(dpr)
        self._preview_image = img
        self.preview.setPixmap(QPixmap.fromImage(img))
