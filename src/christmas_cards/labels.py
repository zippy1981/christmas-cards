"""Lay out Avery 5160 address labels (30 per US Letter page) as a PDF."""

import csv
import json
import math
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from christmas_cards.geocoding import ADDRESS_HASH_COLUMN, address_hash, has_address

PAGE_WIDTH, PAGE_HEIGHT = letter
LABEL_WIDTH = 2.625 * inch
LABEL_HEIGHT = 1.0 * inch
MARGIN_X = 0.1875 * inch
MARGIN_Y = 0.5 * inch
SPACING_X = 0.125 * inch
SPACING_Y = 0.0 * inch
COLUMNS = 3
LABELS_PER_PAGE = 30
FONT_NAME = "Helvetica"
FONT_SIZE = 10
MIN_FONT_SIZE = 6
LEADING = 1.2  # line spacing as a multiple of the font size (ReportLab's default)
TEXT_INSET = 0.1 * inch  # left and right padding inside a label
TEXT_PAD = 0.06 * inch  # top and bottom padding inside a label
TEXT_WIDTH = LABEL_WIDTH - 2 * TEXT_INSET
FIRST_BASELINE = 0.6 * inch  # above the label's bottom, for labels that fit at full size

type Row = dict[str, str]


def label_positions() -> Iterator[tuple[float, float, bool]]:
    """Yield ``(x, y, new_page)`` for the bottom-left corner of each label, forever.

    ``new_page`` is true for the first label of every page after the first.
    """
    count = 0
    while True:
        index = count % LABELS_PER_PAGE
        row, column = divmod(index, COLUMNS)
        x = MARGIN_X + column * (LABEL_WIDTH + SPACING_X)
        y = PAGE_HEIGHT - MARGIN_Y - LABEL_HEIGHT - row * (LABEL_HEIGHT + SPACING_Y)
        yield x, y, count > 0 and index == 0
        count += 1


def prepare_label_rows(geocoded_rows: Iterable[Row]) -> list[Row]:
    """Flatten each row's ``Azure Address`` JSON, keeping the names alongside it."""
    data: list[Row] = []
    for row in geocoded_rows:
        azure = row.get("Azure Address") or "{}"
        address: Row = {k: str(v) for k, v in json.loads(azure).items()}
        address["First Name"] = row["First Name"]
        address["Last Name"] = row["Last Name"]
        data.append(address)
    return data


def read_geocoded_csv(geocoded_csv: Path) -> list[Row]:
    """Read ``geocoded_csv`` and return its label rows (see :func:`prepare_label_rows`)."""
    with geocoded_csv.open(newline="", encoding="utf-8") as infile:
        return prepare_label_rows(csv.DictReader(infile))


def prepare_label_csv(geocoded_csv: Path, labels_csv: Path) -> int:
    """Write the label data for ``geocoded_csv`` to ``labels_csv``; return the row count."""
    return write_label_csv(read_geocoded_csv(geocoded_csv), labels_csv)


@dataclass
class SheetSelection:
    """Rows of a geocoded Google Sheet sorted into those to label and those to skip."""

    rows: list[Row] = field(default_factory=list)
    blank: int = 0
    stale: list[str] = field(default_factory=list)


def select_sheet_rows(sheet_rows: Iterable[Row]) -> SheetSelection:
    """Keep the rows with an address; note those not geocoded since the address changed.

    Stale rows are still labelled, from their last geocoding result.
    """
    selection = SheetSelection()
    for row in sheet_rows:
        if not has_address(row):
            selection.blank += 1
            continue
        if row.get(ADDRESS_HASH_COLUMN, "") != address_hash(row["Address"]):
            selection.stale.append(
                f"{row.get('First Name', '')} {row.get('Last Name', '')}".strip()
            )
        selection.rows.append(row)
    return selection


def write_label_csv(data: list[Row], labels_csv: Path) -> int:
    """Write label rows from :func:`prepare_label_rows` to ``labels_csv``; return the count."""
    # Not every address has every field, so collect the columns from all rows.
    columns = sorted({column for row in data for column in row})
    with labels_csv.open("w", newline="", encoding="utf-8") as outfile:
        writer = csv.DictWriter(outfile, columns)
        writer.writeheader()
        writer.writerows(data)
    return len(data)


HOME_COUNTRY = "US"

#: English names for countries Azure Maps names in their own language. USPS wants the
#: destination country in English, in capitals, on the last line. Codes not listed fall back
#: to Azure's ``country``.
COUNTRY_NAMES = {
    "AT": "Austria",
    "BE": "Belgium",
    "CA": "Canada",
    "CH": "Switzerland",
    "CN": "China",
    "DE": "Germany",
    "DK": "Denmark",
    "ES": "Spain",
    "FR": "France",
    "GB": "United Kingdom",
    "IT": "Italy",
    "JP": "Japan",
    "KR": "South Korea",
    "MX": "Mexico",
    "NL": "Netherlands",
    "NO": "Norway",
    "PH": "Philippines",
    "PL": "Poland",
    "PT": "Portugal",
    "SE": "Sweden",
}


def country_line(row: Row) -> str | None:
    """The destination country in capitals, or ``None`` for a domestic or unknown address."""
    code = row.get("countryCode", "").upper()
    if not code or code == HOME_COUNTRY:
        return None
    return (COUNTRY_NAMES.get(code) or row.get("country") or code).upper()


def postal_town(row: Row) -> str:
    """The town to address mail to: the postal ``localName``, else the ``municipality``."""
    return row.get("localName") or row.get("municipality", "")


def address_lines(row: Row) -> list[str]:
    """The lines printed on a mailing label for ``row``.

    The town is Azure Maps' ``localName``, the postal name the post office uses (Succasunna,
    not the township of Roxbury), falling back to ``municipality``. The ZIP+4
    (``extendedPostalCode``) is used when Azure Maps has one; otherwise the plain
    ``postalCode``, which is all it returns for many countries and some US addresses. Mail
    leaving the US gets the country on a last line of its own.
    """
    town = postal_town(row)
    postal_code = row.get("extendedPostalCode") or row.get("postalCode", "")
    country = country_line(row)
    return [
        f"{row['First Name']} {row['Last Name']}",
        f"{row.get('streetNumber', '')} {row.get('streetName', '')}",
        f"{town}, {row.get('countrySubdivision', '')} {postal_code}",
        *([country] if country else []),
    ]


def _split_word(word: str, font_size: float, width: float) -> list[str]:
    """Break a word wider than ``width`` into pieces that fit, character by character."""
    pieces: list[str] = []
    piece = ""
    for char in word:
        if piece and stringWidth(piece + char, FONT_NAME, font_size) > width:
            pieces.append(piece)
            piece = char
        else:
            piece += char
    return [*pieces, piece]


def wrap_line(line: str, font_size: float, width: float = TEXT_WIDTH) -> list[str]:
    """Split ``line`` at its own newlines, then word-wrap each part to ``width`` points.

    Words wider than ``width`` are broken between characters. A blank part stays one blank
    line, so the label keeps its shape.
    """
    wrapped: list[str] = []
    for part in line.splitlines() or [""]:
        current = ""
        for word in part.split():
            pieces = (
                _split_word(word, font_size, width)
                if stringWidth(word, FONT_NAME, font_size) > width
                else [word]
            )
            for piece in pieces:
                candidate = f"{current} {piece}" if current else piece
                if current and stringWidth(candidate, FONT_NAME, font_size) > width:
                    wrapped.append(current)
                    current = piece
                else:
                    current = candidate
        wrapped.append(current if current else part.strip())
    return wrapped


def fit_lines(lines: Iterable[str]) -> tuple[float, list[str]]:
    """Wrap ``lines`` to the label width, shrinking the font until they fit its height.

    Returns the font size and the wrapped lines. Below :data:`MIN_FONT_SIZE` the text is
    left at that size even if it still overflows.
    """
    lines = list(lines)
    usable_height = LABEL_HEIGHT - 2 * TEXT_PAD
    size = float(FONT_SIZE)
    while True:
        wrapped = [w for line in lines for w in wrap_line(line, size)]
        if len(wrapped) * size * LEADING <= usable_height or size <= MIN_FONT_SIZE:
            return size, wrapped
        size -= 0.5


def first_baseline(label_y: float, font_size: float, line_count: int) -> float:
    """Where the first line goes: the usual spot if everything fits below it, else the top."""
    descent = 0.25 * font_size
    below = (line_count - 1) * font_size * LEADING + descent
    if font_size == FONT_SIZE and below <= FIRST_BASELINE - TEXT_PAD:
        return label_y + FIRST_BASELINE
    return label_y + LABEL_HEIGHT - TEXT_PAD - 0.75 * font_size


def draw_label_outlines(c: canvas.Canvas) -> None:
    """Outline every label on the current page.

    A solid box is the exact size and position of each Avery 5160 label. Inside it, a dashed
    box marks the padding (:data:`TEXT_INSET` left and right, :data:`TEXT_PAD` top and
    bottom) that the address text is kept within.
    """
    c.saveState()
    c.setLineWidth(0.5)
    for _, (x, y, _new_page) in zip(range(LABELS_PER_PAGE), label_positions(), strict=False):
        c.setDash()
        c.rect(x, y, LABEL_WIDTH, LABEL_HEIGHT, stroke=1, fill=0)
        c.setDash(3, 2)
        inner_height = LABEL_HEIGHT - 2 * TEXT_PAD
        c.rect(x + TEXT_INSET, y + TEXT_PAD, TEXT_WIDTH, inner_height, stroke=1, fill=0)
    c.restoreState()


def create_address_labels(labels_csv: Path, output_pdf: Path, *, borders: bool = False) -> int:
    """Render one mailing label per row of ``labels_csv``; return the label count.

    With ``borders``, every page also gets the label outlines from
    :func:`draw_label_outlines`, to see where the text falls on each label.
    """
    with labels_csv.open(newline="", encoding="utf-8") as infile:
        rows = list(csv.DictReader(infile))

    with output_pdf.open("wb") as out:
        c = canvas.Canvas(out, pagesize=letter)

        # A border around the first page helps check the printer isn't scaling the page.
        border_thickness = 2  # px
        c.setLineWidth(border_thickness / 72 * inch)
        c.rect(0, 0, PAGE_WIDTH - 2, PAGE_HEIGHT - 2, stroke=1, fill=0)
        if borders:
            draw_label_outlines(c)

        for row, (x, y, new_page) in zip(rows, label_positions(), strict=False):
            if new_page:
                c.showPage()
                if borders:
                    draw_label_outlines(c)
            size, lines = fit_lines(address_lines(row))
            text = c.beginText(x + TEXT_INSET, first_baseline(y, size, len(lines)))
            text.setFont(FONT_NAME, size, size * LEADING)
            for line in lines:
                text.textLine(line)
            c.drawText(text)
        c.save()
    return len(rows)


def create_return_address_labels(return_address: str, output_pdf: Path) -> None:
    """Render a full page of ``return_address`` labels."""
    lines = [w for raw in return_address.splitlines() for w in wrap_line(raw, FONT_SIZE)]
    with output_pdf.open("wb") as out:
        c = canvas.Canvas(out, pagesize=letter)
        for _, (x, y, _new_page) in zip(range(LABELS_PER_PAGE), label_positions(), strict=False):
            c.setFont(FONT_NAME, FONT_SIZE)
            text_y = y + 0.8 * inch
            for line in lines:
                c.drawString(x + TEXT_INSET, text_y, line)
                text_y -= 0.13 * inch
        c.save()


WATERMARK_GRAY = 0.8  # light enough that every outline stays visible through it
WATERMARK_MAX_SIZE = 72
WATERMARK_NOTE_SIZE = 9
WATERMARK_NOTE_Y = PAGE_HEIGHT - 0.35 * inch  # in the top margin, above the first row


def draw_watermark(c: canvas.Canvas, text: str) -> None:
    """Mark the current page with ``text``, to tell test prints apart.

    The text runs large and light gray corner to corner, and again small and black in the
    top margin, which stays readable in a photo. Draw it before anything that must stay
    on top of it.
    """
    c.saveState()
    c.setFillGray(WATERMARK_GRAY)
    diagonal = (PAGE_WIDTH**2 + PAGE_HEIGHT**2) ** 0.5
    width = stringWidth(text, FONT_NAME, WATERMARK_MAX_SIZE)
    size = min(WATERMARK_MAX_SIZE, WATERMARK_MAX_SIZE * 0.8 * diagonal / width)
    c.translate(PAGE_WIDTH / 2, PAGE_HEIGHT / 2)
    c.rotate(math.degrees(math.atan2(PAGE_HEIGHT, PAGE_WIDTH)))
    c.setFont(FONT_NAME, size)
    c.drawCentredString(0, -size / 3, text)
    c.restoreState()

    c.saveState()
    c.setFont(FONT_NAME, WATERMARK_NOTE_SIZE)
    c.drawCentredString(PAGE_WIDTH / 2, WATERMARK_NOTE_Y, text)
    c.restoreState()


def create_template(output_pdf: Path, *, watermark: str | None = None) -> None:
    """Render one page of label outlines, to check the layout against a sheet of labels.

    See :func:`draw_label_outlines`. Print it at 100% scale on plain paper and hold it
    against a label sheet up to the light. ``watermark``, if given, is drawn under the
    outlines (see :func:`draw_watermark`).
    """
    with output_pdf.open("wb") as out:
        c = canvas.Canvas(out, pagesize=letter)
        if watermark:
            draw_watermark(c, watermark)
        draw_label_outlines(c)
        c.save()
