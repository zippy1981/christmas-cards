"""``xmascards labels``: prepare and print Avery 5160 labels."""

from pathlib import Path

from cyclopts import App

from christmas_cards import labels
from christmas_cards.config import get_settings
from christmas_cards.errors import ChristmasCardsError

app = App(name="labels", help="Prepare and print Avery 5160 mailing and return-address labels.")


DEFAULT_GEOCODED_CSV = Path("Geocoded_Addresses.csv")


@app.command
def prepare(
    geocoded_csv: Path | None = None,
    labels_csv: Path = Path("labels.csv"),
    *,
    spreadsheet: str | None = None,
    worksheet: str | None = None,
) -> str:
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
        Output of ``xmascards geocode csv``. Giving it reads the CSV even when
        ``google_sheet_id`` is set.
    labels_csv
        Where to write the label fields.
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
        return f"Wrote {count} addresses to {labels_csv}" + _validation_warning(data)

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
        f"Wrote {count} addresses from the Google Sheet to {labels_csv}; "
        f"skipped {selection.blank} without an address."
    )
    if selection.stale:
        message += (
            f"\nWarning: {len(selection.stale)} addresses changed since they were geocoded "
            f"({', '.join(selection.stale)}). Run xmascards geocode sheet, then prepare again."
        )
    return message + _validation_warning(data)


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
    labels_csv: Path = Path("labels.csv"),
    output_pdf: Path = Path("avery_5160_labels.pdf"),
) -> str:
    """Render the mailing labels as a PDF.

    Parameters
    ----------
    labels_csv
        Output of ``xmascards labels prepare``.
    output_pdf
        PDF to write. Print it at 100% scale (see PrintingFromLinux.md).
    """
    count = labels.create_address_labels(labels_csv, output_pdf)
    return f"Wrote {count} labels to {output_pdf}"


@app.command
def return_address(
    output_pdf: Path = Path("avery_5160_return_addresses.pdf"),
    *,
    address: str | None = None,
) -> str:
    """Render a page of return-address labels as a PDF.

    Parameters
    ----------
    output_pdf
        PDF to write.
    address
        Return address, one line per label line. Defaults to ``return_address`` in the settings.
    """
    address = address or get_settings().get("return_address")
    if not address:
        raise ChristmasCardsError(
            "No return address. Pass --address or set return_address in settings.toml."
        )
    labels.create_return_address_labels(address, output_pdf)
    return f"Wrote return-address labels to {output_pdf}"
