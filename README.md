<p align="center">
  <img src="docs/screenshots/logo.png" width="96" height="96" alt="PDF Studio">
</p>

<h1 align="center">PDF Studio</h1>

<p align="center">
  <b>Annotate, sign, organize and edit PDFs. Free, offline and fast.</b><br>
  It handles the everyday Acrobat jobs with no subscription and no sign-in.
</p>

<p align="center">
  <a href="https://github.com/Nikita-Yasenkov/PDFStudio/releases/latest/download/PDFStudio-win64.zip"><b>⬇ Windows</b></a>
  &nbsp;·&nbsp; <a href="https://github.com/Nikita-Yasenkov/PDFStudio/releases/latest/download/PDFStudio-macos-arm64.dmg"><b>⬇ macOS (Apple silicon)</b></a>
  &nbsp;·&nbsp; <a href="https://github.com/Nikita-Yasenkov/PDFStudio/releases/latest/download/PDFStudio-macos-x86_64.dmg"><b>⬇ macOS (Intel)</b></a>
  <br><a href="#quick-setup">Quick setup</a>
  &nbsp;·&nbsp; <a href="#features">Features</a>
  &nbsp;·&nbsp; <a href="#pdf-studio-vs-acrobat">vs. Acrobat</a>
  &nbsp;·&nbsp; <a href="#build-from-source">Build from source</a>
</p>

![PDF Studio showing a contract with a highlight, sticky note, circled date, arrow and comment, with the annotation inspector open](docs/screenshots/hero.png)

## Why PDF Studio

- **Free, with no account.** There is no subscription, no sign-in and no trial.
- **Private.** It connects to the internet only when you choose **Help → Check
  for Updates**: no telemetry and no cloud uploads. Your documents and saved
  signatures stay on your computer.
- **Fast on big files.** Pages render in tiles that are cached, so scrolling
  and zooming stay smooth with hundreds of pages.
- **Forgiving.** Almost every action can be undone, even after you save:
  annotations, page moves, text edits and redactions.
- **Windows and Mac.** On Windows it runs without installing, and the
  optional install needs no administrator rights.

## Quick setup

### Windows

1. **Download** [`PDFStudio-win64.zip`](https://github.com/Nikita-Yasenkov/PDFStudio/releases/latest/download/PDFStudio-win64.zip).
   It needs Windows 10 or 11, 64-bit.
2. **Unzip** it anywhere.
3. **Run** `PDFStudio\PDFStudio.exe`. It works straight from the folder.

> **Windows shows "Windows protected your PC"?** SmartScreen warns about apps
> it hasn't seen often yet. Click **More info → Run anyway**.

### macOS

1. **Download** the disk image for your Mac:
   [Apple silicon](https://github.com/Nikita-Yasenkov/PDFStudio/releases/latest/download/PDFStudio-macos-arm64.dmg)
   (M1 and newer) or
   [Intel](https://github.com/Nikita-Yasenkov/PDFStudio/releases/latest/download/PDFStudio-macos-x86_64.dmg).
   It needs macOS 13 Ventura or later.
2. **Open** it and drag **PDF Studio** onto **Applications**.
3. **Open PDF Studio** from Applications.

> **macOS says it can't verify PDF Studio?** That happens with builds Apple
> hasn't notarized. Open **System Settings → Privacy & Security**, scroll down
> and click **Open Anyway**. You only do this once.

**To make it your default PDF app,** select any PDF in Finder, press **⌘I**
(Get Info), choose PDF Studio under **Open with**, and click **Change All…**.

### Install it on Windows and open PDFs with it

In the app, open **Help → PDF Studio on This Computer…** and click
**Install for this user**. This:

- copies the app to `%LOCALAPPDATA%\Programs\PDF Studio`,
- adds **PDF Studio** shortcuts to the Desktop and the Start menu,
- registers it for `.pdf` files, so it appears in *Open with* and *Default apps*,
  and adds an uninstall entry to *Settings → Apps*.

`PDFStudio.exe --install` does the same from a terminal.

**To make it your default PDF app,** click **Make default PDF app…** in the same
dialog. Windows only lets you set the default yourself, so it opens Settings on
PDF Studio's page, where you choose it for `.pdf`. You can also right-click any
PDF, choose **Open with → Choose another app**, pick PDF Studio and select
**Always**.

After that, double-clicking a PDF opens it in PDF Studio. If PDF Studio is
already running, the file opens in a new tab.

**To uninstall,** use *Settings → Apps → PDF Studio → Uninstall*, or run
`PDFStudio.exe --uninstall`. This removes the app, its shortcuts and the file
association.

### Update

Choose **Help → Check for Updates…** (on a Mac, it's in the **PDF Studio**
menu). If there's a newer version, PDF Studio shows what's new.

- **Windows:** click **Update**, then **Restart Now** when the download is
  ready. PDF Studio closes, installs the new version in place and opens again
  with your documents. It asks you to save any unsaved changes first.
- **macOS:** click **Download** to save the disk image to your Downloads
  folder, then install it the same way as the first time.

Your settings and saved signatures are kept.

## Features

### Annotate

Highlight, underline and strike through text. Add sticky notes, text boxes,
freehand ink, rectangles, ellipses, lines and arrows. Click any annotation to
move or resize it, or to change its color, opacity and comment in the floating
inspector. The screenshot at the top shows these tools.

### Sign

Draw your signature with a mouse, pen or touchpad, or import it from an image.
Then place it on the page. Saved signatures are one click away next time.
Rubber stamps such as *Approved*, *Confidential* and *Draft* are included.

| Choose a signature | Placed on the page |
|---|---|
| ![Signature dialog with a saved signature](docs/screenshots/sign.png) | ![A placed signature, selected on the page](docs/screenshots/signed.png) |

> Signatures are visual: an image on the page. They are not certificate-based
> digital signatures.

### Edit text, redact, replace images

Select text, press **E** and type the replacement. The original text is
removed from the page rather than covered up. The new text keeps the
original's size and color in a similar font, and a live preview shows the
result. **Redact** (**X**) permanently deletes the text and images under the
box. The **Image** tool (**G**) replaces a picture when you click it, or places
a new one in a box you drag.

![Replace text dialog with font, size, alignment, color and a live preview](docs/screenshots/edit-text.png)

### Organize pages

Drag thumbnails to reorder pages. You can rotate, delete and duplicate pages,
insert blank pages or pages from another PDF, and extract, split or combine
documents. These changes can be undone like any other edit.

![Dark theme: multi-selected thumbnails and the Insert pages dialog](docs/screenshots/organize.png)

### Print

**Print** (**Ctrl+P**) with a live preview: page ranges like 1-3, 5, odd or
even pages, reverse order, fit, actual size or shrink oversized pages,
auto-rotate, grayscale, and with or without annotations. Pages print as they
look on screen, including signatures, stamps and changes you haven't saved
yet. **Printer properties…** opens the system options for duplex and paper
trays.

### Read

The viewer offers continuous, single-page and two-page views, smooth zoom,
thumbnails, bookmarks, tabs and search that shows results as you type. Light
and dark themes are included, and it opens password-protected PDFs.

![Dark theme, two-page view with search results for "payment"](docs/screenshots/dark-search.png)

## PDF Studio vs. Acrobat

| | PDF Studio | Acrobat Reader (free) | Acrobat Pro |
|---|:-:|:-:|:-:|
| Price | **Free** | Free | Subscription |
| Account or sign-in | **None** | Optional | Required |
| Highlights, notes, shapes, ink | ✅ | ✅ | ✅ |
| Visual signatures and stamps | ✅ | ✅ | ✅ |
| Reorder, rotate, insert, delete pages | ✅ | — | ✅ |
| Extract, split, combine PDFs | ✅ | — | ✅ |
| Edit existing text | ✅ replace selected text | — | ✅ full paragraph editing |
| Redaction | ✅ | — | ✅ |

**Where Acrobat still wins.** PDF Studio does not (yet) do:

- OCR for scanned documents,
- filling in or creating PDF forms,
- certificate-based digital signatures and e-signature workflows,
- exporting to Word or Excel,
- mobile apps.

If your day is mostly reading, marking up, signing and reshuffling PDFs, PDF
Studio covers it.

## Keyboard shortcuts

**Help → Keyboard Shortcuts** (**F1**) lists all of them. On a Mac, use **⌘**
where the table says Ctrl. The most used:

| Action | Keys | Action | Keys |
|---|---|---|---|
| Open / Save / Save As | Ctrl+O / Ctrl+S / Ctrl+Shift+S | Undo / Redo | Ctrl+Z / Ctrl+Shift+Z |
| Find / next / previous | Ctrl+F / F3 / Shift+F3 | Zoom in / out | Ctrl++ / Ctrl+- |
| Fit page / actual size / fit width | Ctrl+0 / Ctrl+1 / Ctrl+2 | Continuous / single / two-page | Ctrl+4 / 5 / 6 |
| Next / previous page | PgDn / PgUp | Go to page | Ctrl+G |
| Select / Hand | V / H | Highlight / Underline / Strike | M / U / K |
| Note / Text box / Draw | N / T / P | Rectangle / Ellipse / Line / Arrow | R / O / L / A |
| Edit text / Redact / Image / Sign | E / X / G / S | Rotate right / left | Ctrl+R / Ctrl+Shift+R |
| Pan temporarily | hold Space | Sidebar / dark theme | F4 / Ctrl+Shift+L |
| Print | Ctrl+P | Close tab | Ctrl+W |

## Build from source

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```powershell
git clone https://github.com/Nikita-Yasenkov/PDFStudio.git
cd PDFStudio
uv venv --python 3.12
uv pip install -e ".[dev]"
.venv\Scripts\activate

pdf-studio                          # run the app (pdf-studiow: no console window)
pdf-studio file.pdf other.pdf       # open files in tabs
python -m pytest -q                 # headless test suite, about a minute
```

On macOS or Linux, activate with `source .venv/bin/activate` instead.

The only runtime dependencies are **PyQt6** and **PyMuPDF**. Test documents
are generated on demand by `python -m pdf_studio.tests.fixtures.make_fixtures`;
`encrypted.pdf` opens with the password `secret`.

**Release builds.** These scripts build the app with PyInstaller in a clean uv
environment and run a headless self-test of the result:

```powershell
.\scripts\build_pdf_studio.ps1 -Smoke -Zip      # Windows: dist\PDFStudio-win64.zip (-Install installs it)
```

```bash
scripts/build_pdf_studio_macos.sh --smoke       # macOS: dist/PDFStudio-macos-<arch>.dmg
```

**Releasing.** GitHub Actions tests and builds every push and pull request on
Windows and macOS. To publish a version, change `__version__` in
`src/pdf_studio/__init__.py`, add a matching section to
[`CHANGELOG.md`](CHANGELOG.md) and push to `main`. The workflow signs the
Windows app and publishes the release with all downloads.
[`docs/RELEASING.md`](docs/RELEASING.md) covers the details, including the
one-time code-signing setup.

**Screenshots.** Run `python scripts\make_screenshots.py` to regenerate the
images in this README from the real app, using a fictional demo contract.

### How it's built

```
src/pdf_studio/
  pdf/          Qt-free PyMuPDF facade: rendering, text, annotations, page ops, editing
  core/         Qt-free logic: document session, undo commands, layout, caches, search
  ui/           PyQt6 app: main window, canvas, tools, panels, dialogs, themes
  integration/  Windows install, .pdf registration and in-place updates
  packaging/    PyInstaller builds for Windows and macOS
  tests/        pytest suite and fixture generator
```

`pdf/` and `core/` never import Qt, and `ui/` and `core/` never import
PyMuPDF; a test enforces both rules. For the design, see
[`ARCHITECTURE.md`](src/pdf_studio/docs/ARCHITECTURE.md). For what each of the
42 build tickets delivered, see
[`PROGRESS.md`](src/pdf_studio/docs/PROGRESS.md).

## Built with

- [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) (GPL v3), the Qt 6 user interface
- [PyMuPDF](https://pymupdf.readthedocs.io/) (AGPL v3), PDF rendering and editing on MuPDF
- [PyInstaller](https://pyinstaller.org/), the Windows bundle

## License

PDF Studio is free software under the [GNU Affero General Public License v3.0](LICENSE).
