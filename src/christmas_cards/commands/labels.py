"""``xmascards labels``: prepare and print Avery 5160 labels."""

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


MIN_SCALE, MAX_SCALE = 0.8, 1.2


def _page_scale(scale_x: float | None, scale_y: float | None) -> labels.PageScale:
    """The page scale from the options, else the ``label_scale_*`` settings, else 1.0."""
    settings = get_settings()
    x = scale_x if scale_x is not None else float(settings.get("label_scale_x", 1.0))
    y = scale_y if scale_y is not None else float(settings.get("label_scale_y", 1.0))
    for axis, value in (("x", x), ("y", y)):
        if not MIN_SCALE <= value <= MAX_SCALE:
            raise ChristmasCardsError(
                f"The {axis} scale must be between {MIN_SCALE} and {MAX_SCALE}, not {value}. "
                "It corrects a printer that prints slightly small, so it should be close to 1."
            )
    return labels.PageScale(x, y)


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
    output_pdf: StdioPath = StdioPath("avery_5160_labels.pdf"),
    *,
    borders: bool = False,
    scale_x: float | None = None,
    scale_y: float | None = None,
) -> str | None:
    """Render the mailing labels as a PDF.

    Parameters
    ----------
    labels_csv
        Output of ``xmascards labels prepare``, or ``-`` for standard input.
    output_pdf
        PDF to write, or ``-`` for standard output. Print it at 100% scale (see
        PrintingFromLinux.md).
    borders
        Also draw each label's outline (solid) and the text padding inside it (dashed), as
        ``xmascards labels template`` does, to see where the text falls. For test prints
        on plain paper.
    scale_x
        Stretch the page across by this factor, to undo a printer that prints small: the
        expected width divided by the measured one, such as 1.025. Defaults to
        ``label_scale_x`` in the settings, then 1.0.
    scale_y
        Stretch the page down by this factor. Defaults to ``label_scale_y``, then 1.0.
    """
    scale = _page_scale(scale_x, scale_y)
    count = labels.create_address_labels(labels_csv, output_pdf, borders=borders, scale=scale)
    return report(f"Wrote {count} labels to {describe(output_pdf)}", output_pdf)


@app.command
def template(
    output_pdf: StdioPath = StdioPath("avery_5160_template.pdf"),
    *,
    scale_x: float | None = None,
    scale_y: float | None = None,
) -> str | None:
    """Render a page of label outlines to check the layout lines up with a label sheet.

    Solid boxes are the exact size and position of each Avery 5160 label; the dashed box
    inside each marks the padding the address text stays within.

    Parameters
    ----------
    output_pdf
        PDF to write, or ``-`` for standard output. Print it at 100% scale on plain paper
        (see PrintingFromLinux.md).
    scale_x
        Stretch the page across by this factor, to undo a printer that prints small: the
        expected width divided by the measured one, such as 1.025. Defaults to
        ``label_scale_x`` in the settings, then 1.0.
    scale_y
        Stretch the page down by this factor. Defaults to ``label_scale_y``, then 1.0.
    """
    labels.create_template(output_pdf, scale=_page_scale(scale_x, scale_y))
    return report(f"Wrote the label template to {describe(output_pdf)}", output_pdf)


@app.command
def return_address(
    output_pdf: StdioPath = StdioPath("avery_5160_return_addresses.pdf"),
    *,
    address: str | None = None,
    scale_x: float | None = None,
    scale_y: float | None = None,
) -> str | None:
    """Render a page of return-address labels as a PDF.

    Parameters
    ----------
    output_pdf
        PDF to write, or ``-`` for standard output.
    address
        Return address, one line per label line. Defaults to ``return_address`` in the settings.
    scale_x
        Stretch the page across by this factor, to undo a printer that prints small: the
        expected width divided by the measured one, such as 1.025. Defaults to
        ``label_scale_x`` in the settings, then 1.0.
    scale_y
        Stretch the page down by this factor. Defaults to ``label_scale_y``, then 1.0.
    """
    address = address or get_settings().get("return_address")
    if not address:
        raise ChristmasCardsError(
            "No return address. Pass --address or set return_address in settings.toml."
        )
    labels.create_return_address_labels(address, output_pdf, scale=_page_scale(scale_x, scale_y))
    return report(f"Wrote return-address labels to {describe(output_pdf)}", output_pdf)
