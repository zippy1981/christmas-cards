"""Send a label PDF straight to a printer, with no ``lp`` pipeline (see ADRs 0019, 0020).

A printer given as an ``ipp://`` or ``ipps://`` URI gets the job directly over IPP, as a
600 dpi Apple raster, on every OS (see :mod:`christmas_cards.ipp`). Otherwise:

On Linux and macOS the PDF goes to CUPS through ``lp``, at actual size and 600 dpi: the
MFC-L2740DW prints CUPS's default 200 dpi raster about 2.5% small (see
PrintingFromLinux.md).

Windows has no ``lp``, and printers like the MFC-L2740DW don't accept PDF, so each page is
rendered to a bitmap at the printer's resolution with pypdfium2 and drawn through the
Windows printing API (pywin32), placed so the page's corner lands on the paper's corner.
pywin32 is installed on Windows only. Windows' generic IPP Class Driver fits the page inside
the printer's margins (about 96% on the MFC-L2740DW), so for that driver, print to the
printer's URI instead.
"""

import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from christmas_cards.errors import ChristmasCardsError

#: Actual size, and 600 dpi rather than CUPS's default 200 dpi.
LP_OPTIONS = ("print-scaling=none", "print-quality=5")
JOB_NAME = "xmascards labels"

IPP_CLASS_DRIVER = "Microsoft IPP Class Driver"

# GetDeviceCaps indexes (wingdi.h).
LOGPIXELSX, LOGPIXELSY = 88, 90
PHYSICALOFFSETX, PHYSICALOFFSETY = 112, 113

_PAGES = re.compile(r"^\d+(-\d+)?(,\d+(-\d+)?)*$")


def check_pages(pages: str | None) -> None:
    """Reject a page list that isn't like ``1``, ``2-4`` or ``1,3-5``."""
    if pages is not None and not _PAGES.match(pages.replace(" ", "")):
        raise ChristmasCardsError(f"Pages must look like 1, 2-4 or 1,3-5, not {pages!r}.")


def page_indexes(pages: str | None, count: int) -> list[int]:
    """Zero-based page indexes for ``pages`` (all pages for ``None``), within ``count``."""
    if pages is None:
        return list(range(count))
    check_pages(pages)
    indexes: list[int] = []
    for part in pages.replace(" ", "").split(","):
        first, _, last = part.partition("-")
        start, end = int(first), int(last or first)
        indexes.extend(i - 1 for i in range(start, end + 1) if 1 <= i <= count)
    if not indexes:
        raise ChristmasCardsError(f"The PDF has {count} pages; none of {pages!r} exist.")
    return indexes


def print_pdf(pdf: Path, printer: str | None = None, pages: str | None = None) -> str:
    """Print ``pdf`` on ``printer`` (the system default for ``None``); return a job summary.

    ``printer`` is a queue name (a CUPS queue, or a Windows printer), or an ``ipp://`` or
    ``ipps://`` URI to send the job straight to the printer.
    """
    check_pages(pages)
    from christmas_cards import ipp

    if ipp.is_ipp_uri(printer):
        return ipp.print_pdf_ipp(pdf, printer, pages)
    if sys.platform == "win32":
        return print_with_windows(pdf, printer, pages)
    return print_with_lp(pdf, printer, pages)


def print_with_lp(pdf: Path, printer: str | None, pages: str | None) -> str:
    """Print ``pdf`` through CUPS's ``lp``; return what ``lp`` says, such as its job id."""
    exe = shutil.which("lp")
    if exe is None:
        raise ChristmasCardsError(
            "lp was not found. Install the CUPS client tools (cups-client), or write the PDF "
            "to a file and print it yourself."
        )
    command = [exe]
    if printer:
        command += ["-d", printer]
    for option in LP_OPTIONS:
        command += ["-o", option]
    if pages:
        command += ["-P", pages]
    command += ["-t", JOB_NAME, "--", str(pdf)]
    result = subprocess.run(command, text=True, check=False, capture_output=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise ChristmasCardsError(f"lp failed: {detail}")
    return result.stdout.strip()


def draw_bitmap(hdc: int, image: Any, box: tuple[int, int, int, int]) -> None:
    """Draw a Pillow image onto a Windows device context, stretched to ``box``."""
    from PIL import ImageWin

    ImageWin.Dib(image).draw(hdc, box)


def print_with_windows(
    pdf: Path,
    printer: str | None,
    pages: str | None,
    *,
    draw: Callable[[int, Any, tuple[int, int, int, int]], None] = draw_bitmap,
) -> str:
    """Print ``pdf`` through the Windows printing API, one page bitmap at a time."""
    try:
        import pypdfium2
        import win32print
        import win32ui
    except ImportError as exc:
        raise ChristmasCardsError(
            f"Printing on Windows needs pypdfium2 and pywin32 ({exc.name} is missing). "
            "Reinstall xmascards, or run: pip install pypdfium2 pywin32"
        ) from exc

    name = printer or win32print.GetDefaultPrinter()
    document = pypdfium2.PdfDocument(str(pdf))
    indexes = page_indexes(pages, len(document))
    dc = win32ui.CreateDC()
    try:
        dc.CreatePrinterDC(name)
        dpi_x, dpi_y = dc.GetDeviceCaps(LOGPIXELSX), dc.GetDeviceCaps(LOGPIXELSY)
        # Drawing coordinates start at the printable area's corner, this far from the paper's.
        offset_x, offset_y = dc.GetDeviceCaps(PHYSICALOFFSETX), dc.GetDeviceCaps(PHYSICALOFFSETY)
        dc.StartDoc(JOB_NAME)
        for index in indexes:
            page = document[index]
            width_pt, height_pt = page.get_size()
            image = page.render(scale=dpi_x / 72, grayscale=True).to_pil()
            box = (
                -offset_x,
                -offset_y,
                round(width_pt / 72 * dpi_x) - offset_x,
                round(height_pt / 72 * dpi_y) - offset_y,
            )
            dc.StartPage()
            draw(dc.GetHandleOutput(), image, box)
            dc.EndPage()
        dc.EndDoc()
    finally:
        dc.DeleteDC()
    summary = f"Sent {len(indexes)} pages to {name} at {dpi_x} dpi"
    if driver_name(win32print, name) == IPP_CLASS_DRIVER:
        summary += (
            f". Warning: the {IPP_CLASS_DRIVER} prints the page about 4% small. To print at "
            "actual size, give the printer's URI instead, such as "
            "--printer ipp://192.168.1.5/ipp/print"
        )
    return summary


def driver_name(win32print: Any, printer: str) -> str:
    """The Windows driver behind ``printer``, or "" if it can't be found out."""
    try:
        handle = win32print.OpenPrinter(printer)
        try:
            return str(win32print.GetPrinter(handle, 2)["pDriverName"])
        finally:
            win32print.ClosePrinter(handle)
    except Exception:  # only used for a hint, so any failure just means no hint
        return ""
