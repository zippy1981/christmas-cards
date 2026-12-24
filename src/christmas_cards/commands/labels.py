"""``xmascards labels``: prepare and print Avery 5160 labels."""

import tempfile
from collections.abc import Callable
from pathlib import Path

from cyclopts import App
from cyclopts.types import StdioPath

from christmas_cards import labels
from christmas_cards.config import get_settings
from christmas_cards.errors import ChristmasCardsError
from christmas_cards.streams import describe, report

app = App(name="labels", help="Prepare and print Avery 5160 mailing and return-address labels.")


DEFAULT_GEOCODED_CSV = Path("Geocoded_Addresses.csv")


@app.command
def prepare(
    geocoded_csv: StdioPath | None = None,
    labels_csv: StdioPath = StdioPath("labels.csv"),
    *,
    spreadsheet: str | None = None,
    worksheet: str | None = None,
) -> str | None:
    """Turn the geocoded address list into one row of label fields per recipient.

    Every address is checked offline against Google's per-country address rules (required
    fields, postal-code formats, states and provinces), and any problems are listed. They
    are still written, so check them by hand.

    The addresses come from the Google Sheet that ``xmascards geocode sheet`` filled in when
    ``--spreadsheet`` or the ``google_sheet_id`` setting is given, unless a CSV is passed.
    Otherwise they come from ``Geocoded_Addresses.csv``. Sheet rows without an address are
    skipped.

    Parameters
    ----------
    geocoded_csv
        Output of ``xmascards geocode csv``, or ``-`` for standard input. Giving it reads
        the CSV even when ``google_sheet_id`` is set.
    labels_csv
        Where to write the label fields, or ``-`` for standard output.
    spreadsheet
        Geocoded Google Sheet URL or key. Defaults to ``google_sheet_id`` in the settings.
    worksheet
        Worksheet (tab) name. Defaults to ``google_worksheet`` in the settings, then the first tab.
    """
    settings = get_settings()
    if geocoded_csv is None:
        spreadsheet = spreadsheet or settings.get("google_sheet_id")
    elif spreadsheet:
        raise ChristmasCardsError("Give either a geocoded CSV or --spreadsheet, not both.")
    if not spreadsheet:
        csv_path = geocoded_csv or DEFAULT_GEOCODED_CSV
        data = labels.read_geocoded_csv(csv_path)
        count = labels.write_label_csv(data, labels_csv)
        return report(
            f"Wrote {count} addresses to {describe(labels_csv)}" + _validation_warning(data),
            labels_csv,
        )

    # Imported here so the Google libraries only load when a sheet is used.
    from christmas_cards import google_sheets

    ws = google_sheets.open_worksheet(spreadsheet, worksheet or settings.get("google_worksheet"))
    rows = google_sheets.read_rows(ws)
    if rows and "Azure Address" not in rows[0]:
        raise ChristmasCardsError(
            "The sheet has no 'Azure Address' column. Run: xmascards geocode sheet"
        )
    selection = labels.select_sheet_rows(rows)
    data = labels.prepare_label_rows(selection.rows)
    count = labels.write_label_csv(data, labels_csv)
    message = (
        f"Wrote {count} addresses from the Google Sheet to {describe(labels_csv)}; "
        f"skipped {selection.blank} without an address."
    )
    if selection.stale:
        message += (
            f"\nWarning: {len(selection.stale)} addresses changed since they were geocoded "
            f"({', '.join(selection.stale)}). Run xmascards geocode sheet, then prepare again."
        )
    return report(message + _validation_warning(data), labels_csv)


def _validation_warning(data: list[dict[str, str]]) -> str:
    """A warning listing labels whose address is incomplete or inconsistent, or nothing."""
    from christmas_cards.address_validation import validate_rows

    problems = validate_rows(data)
    if not problems:
        return ""
    lines = "".join(f"\n  {problem}" for problem in problems)
    return (
        f"\nWarning: {len(problems)} addresses look incomplete or inconsistent "
        f"(still written; check them in the sheet):{lines}"
    )


@app.command(name="print")
def print_labels(
    labels_csv: StdioPath = StdioPath("labels.csv"),
    output_pdf: StdioPath | None = None,
    *,
    borders: bool = False,
    send: bool = False,
    printer: str | None = None,
    pages: str | None = None,
) -> str | None:
    """Render the mailing labels as a PDF, or print them.

    Parameters
    ----------
    labels_csv
        Output of ``xmascards labels prepare``, or ``-`` for standard input.
    output_pdf
        PDF to write, or ``-`` for standard output. Defaults to ``avery_5160_labels.pdf``,
        or no file with ``--send``. Print it at 100% scale (see PrintingFromLinux.md).
    borders
        Also draw each label's outline (solid) and the text padding inside it (dashed), as
        ``xmascards labels template`` does, to see where the text falls. For test prints
        on plain paper.
    send
        Send the PDF to a printer instead of writing a file: ``label_printer`` in the
        settings, else the system default. It prints at actual size, at 600 dpi on Linux
        and macOS (see PrintingFromLinux.md).
    printer
        Printer to send the PDF to, which implies ``--send``: a queue name, or an
        ``ipp://`` URI to send it straight to the printer at actual size.
    pages
        With ``--send``, only these pages, such as ``1``, ``2-4`` or ``1,3-5``.
    """

    def render(path: Path) -> str:
        count = labels.create_address_labels(labels_csv, path, borders=borders)
        return f"{count} labels"

    return _render_or_send(
        render, output_pdf, Path("avery_5160_labels.pdf"), send=send, printer=printer, pages=pages
    )


@app.command
def template(
    output_pdf: StdioPath | None = None,
    *,
    watermark: str | None = None,
    send: bool = False,
    printer: str | None = None,
    pages: str | None = None,
) -> str | None:
    """Render a page of label outlines to check the layout lines up with a label sheet.

    Solid boxes are the exact size and position of each Avery 5160 label; the dashed box
    inside each marks the padding the address text stays within.

    Parameters
    ----------
    output_pdf
        PDF to write, or ``-`` for standard output. Defaults to
        ``avery_5160_template.pdf``, or no file with ``--send``. Print it at 100% scale on
        plain paper (see PrintingFromLinux.md).
    watermark
        Text to mark the page with, such as "Windows, 300 dpi", to tell test prints apart.
        It is drawn in light gray across the page, under the outlines, and small in the
        top margin.
    send
        Send the PDF to a printer instead of writing a file: ``label_printer`` in the
        settings, else the system default.
    printer
        Printer to send the PDF to, which implies ``--send``: a queue name, or an
        ``ipp://`` URI to send it straight to the printer at actual size.
    pages
        With ``--send``, only these pages.
    """

    def render(path: Path) -> str:
        labels.create_template(path, watermark=watermark)
        return "the label template"

    return _render_or_send(
        render,
        output_pdf,
        Path("avery_5160_template.pdf"),
        send=send,
        printer=printer,
        pages=pages,
    )


@app.command
def return_address(
    output_pdf: StdioPath | None = None,
    *,
    address: str | None = None,
    send: bool = False,
    printer: str | None = None,
    pages: str | None = None,
) -> str | None:
    """Render a page of return-address labels as a PDF, or print it.

    Parameters
    ----------
    output_pdf
        PDF to write, or ``-`` for standard output. Defaults to
        ``avery_5160_return_addresses.pdf``, or no file with ``--send``.
    address
        Return address, one line per label line. Defaults to ``return_address`` in the settings.
    send
        Send the PDF to a printer instead of writing a file: ``label_printer`` in the
        settings, else the system default.
    printer
        Printer to send the PDF to, which implies ``--send``: a queue name, or an
        ``ipp://`` URI to send it straight to the printer at actual size.
    pages
        With ``--send``, only these pages.
    """
    address = address or get_settings().get("return_address")
    if not address:
        raise ChristmasCardsError(
            "No return address. Pass --address or set return_address in settings.toml."
        )
    return_address_text: str = address

    def render(path: Path) -> str:
        labels.create_return_address_labels(return_address_text, path)
        return "return-address labels"

    return _render_or_send(
        render,
        output_pdf,
        Path("avery_5160_return_addresses.pdf"),
        send=send,
        printer=printer,
        pages=pages,
    )


def _render_or_send(
    render: Callable[[Path], str],
    output_pdf: Path | None,
    default_pdf: Path,
    *,
    send: bool,
    printer: str | None,
    pages: str | None,
) -> str | None:
    """Write the PDF that ``render`` makes, send it to a printer, or both.

    ``render`` writes the PDF to the path it's given and returns what it rendered, such as
    "31 labels". Without ``send`` or ``printer`` the PDF goes to ``output_pdf`` (default
    ``default_pdf``). With them it goes to the printer, and also to ``output_pdf`` if given.
    """
    if not send and printer is None:
        if pages is not None:
            raise ChristmasCardsError("--pages only applies when printing (--send or --printer).")
        path = output_pdf or default_pdf
        what = render(path)
        return report(f"Wrote {what} to {describe(path)}", path)

    # Imported here so writing a PDF doesn't load the printing code.
    from christmas_cards import printing

    printing.check_pages(pages)
    printer = printer or get_settings().get("label_printer") or None
    with tempfile.TemporaryDirectory(prefix="xmascards-") as tmp:
        pdf = Path(tmp) / default_pdf.name
        what = render(pdf)
        outputs: list[Path] = []
        if output_pdf is not None:
            with output_pdf.open("wb") as out:
                out.write(pdf.read_bytes())
            outputs.append(output_pdf)
        job = printing.print_pdf(pdf, printer, pages)
    message = f"Sent {what} to {printer or 'the default printer'}"
    if output_pdf is not None:
        message += f" and wrote them to {describe(output_pdf)}"
    if job:
        message += f" ({job})"
    return report(message, *outputs)
