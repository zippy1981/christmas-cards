"""Tests for label layout and the ``xmascards labels`` subcommand group."""

import csv
import json
from itertools import islice
from pathlib import Path

import pytest
from reportlab import rl_config
from reportlab.pdfbase.pdfmetrics import stringWidth

from christmas_cards import labels
from christmas_cards.errors import ChristmasCardsError
from tests.conftest import RunCli


def write_geocoded(path: Path, count: int) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, ["First Name", "Last Name", "Azure Address"])
        writer.writeheader()
        for i in range(count):
            address = {
                "countryCode": "US",
                "streetNumber": str(i),
                "streetName": "Main St",
                "municipality": "Cranford",
                "countrySubdivision": "NJ",
                "extendedPostalCode": "07016-1234",
            }
            if i == 0:
                address["unexpected"] = "only on one row"
            writer.writerow(
                {
                    "First Name": f"Person{i}",
                    "Last Name": "Smith",
                    "Azure Address": json.dumps(address),
                }
            )


def test_label_positions_wrap_rows_and_pages() -> None:
    positions = list(islice(labels.label_positions(), 31))
    first_x, first_y, first_new = positions[0]
    assert first_x == labels.MARGIN_X
    assert first_y == labels.PAGE_HEIGHT - labels.MARGIN_Y - labels.LABEL_HEIGHT
    assert not first_new
    assert positions[1][0] == labels.MARGIN_X + labels.LABEL_WIDTH + labels.SPACING_X
    assert positions[3][:2] == (labels.MARGIN_X, first_y - labels.LABEL_HEIGHT)
    assert [new for *_, new in positions].count(True) == 1
    assert positions[30] == (first_x, first_y, True)


def test_prepare_and_print(run_cli: RunCli, tmp_path: Path) -> None:
    write_geocoded(tmp_path / "Geocoded_Addresses.csv", 31)

    assert run_cli(["labels", "prepare"]) == "Wrote 31 addresses to labels.csv"
    with (tmp_path / "labels.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["unexpected"] == "only on one row"
    assert rows[1]["unexpected"] == ""
    assert labels.address_lines(rows[1]) == [
        "Person1 Smith",
        "1 Main St",
        "Cranford, NJ 07016-1234",
    ]

    assert run_cli(["labels", "print"]) == "Wrote 31 labels to avery_5160_labels.pdf"
    pdf = (tmp_path / "avery_5160_labels.pdf").read_bytes()
    assert pdf.startswith(b"%PDF")
    assert b"/Count 2" in pdf


@pytest.mark.parametrize(
    ("codes", "expected"),
    [
        ({"extendedPostalCode": "07016-1234", "postalCode": "07016"}, "Cranford, NJ 07016-1234"),
        ({"extendedPostalCode": "", "postalCode": "6200"}, "Cranford, NJ 6200"),
        ({"postalCode": "07006"}, "Cranford, NJ 07006"),
    ],
)
def test_postal_code_falls_back_to_postal_code(codes: dict[str, str], expected: str) -> None:
    row = {"First Name": "A", "Last Name": "B", "municipality": "Cranford"}
    row |= {"countrySubdivision": "NJ", **codes}
    assert labels.address_lines(row)[2] == expected


@pytest.mark.parametrize(
    ("country", "expected"),
    [
        ({"countryCode": "US", "country": "United States"}, None),
        ({}, None),
        ({"countryCode": "ch", "country": "Schweiz"}, "SWITZERLAND"),
        ({"countryCode": "BE", "country": "België"}, "BELGIUM"),
        ({"countryCode": "ZZ", "country": "Elbonia"}, "ELBONIA"),
        ({"countryCode": "ZZ"}, "ZZ"),
    ],
)
def test_country_line(country: dict[str, str], expected: str | None) -> None:
    row = {"First Name": "A", "Last Name": "B", "municipality": "Town", **country}
    lines = labels.address_lines(row)
    if expected is None:
        assert len(lines) == 3
    else:
        assert lines[3] == expected


@pytest.mark.parametrize(
    ("names", "town"),
    [
        ({"municipality": "Roxbury", "localName": "Succasunna"}, "Succasunna"),
        ({"municipality": "Cranford", "localName": ""}, "Cranford"),
        ({"municipality": "Cranford"}, "Cranford"),
    ],
)
def test_label_uses_postal_town(names: dict[str, str], town: str) -> None:
    row = {"First Name": "A", "Last Name": "B", "countrySubdivision": "NJ", **names}
    row["postalCode"] = "07876"
    assert labels.address_lines(row)[2] == f"{town}, NJ 07876"


def test_prepare_handles_failed_geocode() -> None:
    [row] = labels.prepare_label_rows([{"First Name": "A", "Last Name": "B", "Azure Address": ""}])
    assert row == {"First Name": "A", "Last Name": "B"}
    assert labels.address_lines(row) == ["A B", " ", ",  "]


def test_return_address_from_settings(run_cli: RunCli, tmp_path: Path) -> None:
    (tmp_path / "settings.toml").write_text('return_address = "Me\\n1 Main St"\n')
    result = run_cli(["labels", "return-address"])
    assert result == "Wrote return-address labels to avery_5160_return_addresses.pdf"
    assert (tmp_path / "avery_5160_return_addresses.pdf").read_bytes().startswith(b"%PDF")


def test_return_address_option(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["labels", "return-address", "r.pdf", "--address", "Me"])
    assert (tmp_path / "r.pdf").exists()


def test_return_address_required(run_cli: RunCli) -> None:
    with pytest.raises(ChristmasCardsError, match="No return address"):
        run_cli(["labels", "return-address"])


# --- wrapping long and multi-line fields ---------------------------------------------------


def text_width(line: str, size: float) -> float:
    return stringWidth(line, labels.FONT_NAME, size)


def test_wrap_keeps_embedded_newline() -> None:
    # The sheet cell is "Remollo\nc/o Guidance And Testing Division"; the newline must survive.
    name = "Rochelle Marie Remollo\nc/o Guidance And Testing Division"
    assert labels.wrap_line(name, labels.FONT_SIZE) == [
        "Rochelle Marie Remollo",
        "c/o Guidance And Testing Division",
    ]


def test_wrap_long_line_without_newline() -> None:
    line = "Rochelle Marie Remollo care of the Guidance And Testing Division of Silliman University"
    wrapped = labels.wrap_line(line, labels.FONT_SIZE)
    assert len(wrapped) > 1
    assert " ".join(wrapped) == line
    assert all(text_width(w, labels.FONT_SIZE) <= labels.TEXT_WIDTH for w in wrapped)


def test_wrap_breaks_a_word_wider_than_the_label() -> None:
    word = "Llanfairpwllgwyngyllgogerychwyrndrobwllllantysiliogogogoch" * 2
    wrapped = labels.wrap_line(f"to {word}", labels.FONT_SIZE)
    assert "".join(wrapped[1:]) == word
    assert all(text_width(w, labels.FONT_SIZE) <= labels.TEXT_WIDTH for w in wrapped)


def test_wrap_keeps_blank_lines() -> None:
    assert labels.wrap_line(" ", labels.FONT_SIZE) == [""]
    assert labels.wrap_line("", labels.FONT_SIZE) == [""]


def test_fit_lines_keeps_normal_labels_at_full_size() -> None:
    lines = ["Ann Lee", "1 Main St", "Cranford, NJ 07016"]
    assert labels.fit_lines(lines) == (labels.FONT_SIZE, lines)
    # Up to four lines keep the original position on the label.
    assert labels.first_baseline(0, labels.FONT_SIZE, 4) == labels.FIRST_BASELINE


def test_fit_lines_shrinks_text_that_would_overflow() -> None:
    lines = ["A very long name " * 6, "Some street " * 4, "Somewhere, ST 00000"]
    size, wrapped = labels.fit_lines(lines)
    assert size < labels.FONT_SIZE
    assert len(wrapped) * size * labels.LEADING <= labels.LABEL_HEIGHT - 2 * labels.TEXT_PAD
    top = labels.first_baseline(0, size, len(wrapped))
    assert top < labels.FIRST_BASELINE + labels.LABEL_HEIGHT
    assert top > labels.FIRST_BASELINE


def test_fit_lines_gives_up_at_minimum_size() -> None:
    size, _ = labels.fit_lines(["word " * 400])
    assert size == labels.MIN_FONT_SIZE


@pytest.fixture
def uncompressed_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    """Write PDF page streams uncompressed, so tests can look for the drawn text."""
    monkeypatch.setattr(rl_config, "pageCompression", 0)


@pytest.mark.usefixtures("uncompressed_pdf")
def test_print_wraps_multiline_name(run_cli: RunCli, tmp_path: Path) -> None:
    with (tmp_path / "labels.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, ["First Name", "Last Name", "streetName"])
        writer.writeheader()
        writer.writerow(
            {
                "First Name": "Rochelle Marie",
                "Last Name": "Remollo\nc/o Guidance And Testing Division",
                "streetName": "Silliman Street",
            }
        )
    run_cli(["labels", "print"])
    pdf = (tmp_path / "avery_5160_labels.pdf").read_bytes()
    assert b"(Rochelle Marie Remollo) Tj" in pdf
    assert b"(c/o Guidance And Testing Division) Tj" in pdf
    assert b"Remolloc/o" not in pdf


@pytest.mark.usefixtures("uncompressed_pdf")
def test_return_address_wraps_long_lines(run_cli: RunCli, tmp_path: Path) -> None:
    long_line = "The Very Long Household Name of the Dearing Family " * 2
    run_cli(["labels", "return-address", "--address", long_line.strip()])
    pdf = (tmp_path / "avery_5160_return_addresses.pdf").read_bytes()
    assert b"(The Very Long Household Name of the) Tj" in pdf


# --- labels prepare from the Google Sheet -------------------------------------------------

AZURE = json.dumps(
    {
        "countryCode": "US",
        "countrySubdivision": "NJ",
        "postalCode": "07016",
        "streetNumber": "1",
        "streetName": "Main St",
        "municipality": "Cranford",
    }
)


class SheetStub:
    """Just enough of a worksheet for :func:`google_sheets.read_rows`."""

    def __init__(self, rows: list[list[str]]) -> None:
        self.rows = rows

    def get_all_values(self) -> list[list[str]]:
        return self.rows


@pytest.fixture
def sheet(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """Serve a geocoded sheet from ``open_worksheet``; records what was opened."""
    from christmas_cards import google_sheets
    from christmas_cards.geocoding import address_hash

    opened: dict[str, object] = {
        "rows": [
            ["First Name", "Last Name", "Address", "Azure Address", "Address Hash", ""],
            ["Ann", "Lee", "1 Main St", AZURE, address_hash("1 Main St"), ""],
            ["Bob", "Ray", "2 Oak Ave", AZURE, address_hash("old address"), ""],
            ["No", "Address", "  ", "", "", ""],
        ]
    }

    def open_worksheet(spreadsheet: str, worksheet: str | None = None) -> SheetStub:
        opened["spreadsheet"], opened["worksheet"] = spreadsheet, worksheet
        return SheetStub(opened["rows"])  # type: ignore[arg-type]

    monkeypatch.setattr(google_sheets, "open_worksheet", open_worksheet)
    return opened


def test_prepare_uses_configured_sheet(
    run_cli: RunCli, tmp_path: Path, sheet: dict[str, object]
) -> None:
    (tmp_path / "settings.toml").write_text(
        'google_sheet_id = "sheet-key"\ngoogle_worksheet = "Addresses"\n'
    )
    # A stale CSV must not be used when a sheet is configured.
    write_geocoded(tmp_path / "Geocoded_Addresses.csv", 5)

    result = run_cli(["labels", "prepare"])

    assert sheet["spreadsheet"] == "sheet-key"
    assert sheet["worksheet"] == "Addresses"
    assert result == (
        "Wrote 2 addresses from the Google Sheet to labels.csv; skipped 1 without an "
        "address.\nWarning: 1 addresses changed since they were geocoded (Bob Ray). "
        "Run xmascards geocode sheet, then prepare again."
    )
    with (tmp_path / "labels.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [labels.address_lines(r)[:2] for r in rows] == [
        ["Ann Lee", "1 Main St"],
        ["Bob Ray", "1 Main St"],
    ]


def test_prepare_spreadsheet_option(run_cli: RunCli, sheet: dict[str, object]) -> None:
    sheet["rows"] = sheet["rows"][:2]  # type: ignore[index]
    result = run_cli(["labels", "prepare", "--spreadsheet", "other", "--worksheet", "Tab"])
    assert (sheet["spreadsheet"], sheet["worksheet"]) == ("other", "Tab")
    assert result == (
        "Wrote 1 addresses from the Google Sheet to labels.csv; skipped 0 without an address."
    )


def test_prepare_csv_argument_overrides_configured_sheet(
    run_cli: RunCli, tmp_path: Path, sheet: dict[str, object]
) -> None:
    (tmp_path / "settings.toml").write_text('google_sheet_id = "sheet-key"\n')
    write_geocoded(tmp_path / "mine.csv", 3)
    assert run_cli(["labels", "prepare", "mine.csv"]) == "Wrote 3 addresses to labels.csv"
    assert "spreadsheet" not in sheet


def test_prepare_csv_and_spreadsheet_conflict(run_cli: RunCli) -> None:
    with pytest.raises(ChristmasCardsError, match="not both"):
        run_cli(["labels", "prepare", "mine.csv", "--spreadsheet", "k"])


def test_prepare_sheet_not_geocoded(run_cli: RunCli, sheet: dict[str, object]) -> None:
    sheet["rows"] = [["First Name", "Last Name", "Address"], ["A", "B", "1 Main St"]]
    with pytest.raises(ChristmasCardsError, match="Run: xmascards geocode sheet"):
        run_cli(["labels", "prepare", "--spreadsheet", "k"])


def test_prepare_empty_sheet(run_cli: RunCli, sheet: dict[str, object]) -> None:
    sheet["rows"] = []
    assert run_cli(["labels", "prepare", "--spreadsheet", "k"]).startswith("Wrote 0 addresses")


def test_template(run_cli: RunCli, tmp_path: Path) -> None:
    assert run_cli(["labels", "template"]) == (
        "Wrote the label template to avery_5160_template.pdf"
    )
    assert (tmp_path / "avery_5160_template.pdf").read_bytes().startswith(b"%PDF")


@pytest.mark.usefixtures("uncompressed_pdf")
@pytest.mark.parametrize(("argv", "rects"), [([], 1), (["--borders"], 1 + 2 * 2 * 30)])
def test_print_borders(run_cli: RunCli, tmp_path: Path, argv: list[str], rects: int) -> None:
    write_geocoded(tmp_path / "Geocoded_Addresses.csv", 31)
    run_cli(["labels", "prepare"])
    assert run_cli(["labels", "print", *argv]) == ("Wrote 31 labels to avery_5160_labels.pdf")
    pdf = (tmp_path / "avery_5160_labels.pdf").read_bytes()
    # The page-edge border, then with --borders a solid and a dashed box for every label
    # slot on both pages.
    assert pdf.count(b" re ") == rects
    assert (b"[3 2] 0 d" in pdf) == bool(argv)


# --- scaling the page to undo a printer that prints small ----------------------------------


class RecordingCanvas:
    """Records the transforms :class:`labels.PageScale` applies."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, float, float]] = []

    def translate(self, dx: float, dy: float) -> None:
        self.calls.append(("translate", dx, dy))

    def scale(self, x: float, y: float) -> None:
        self.calls.append(("scale", x, y))


def transform(calls: list[tuple[str, float, float]], x: float, y: float) -> tuple[float, float]:
    """Where ``(x, y)`` lands after ``calls``, applied the way PDF composes them."""
    for name, a, b in reversed(calls):
        x, y = (x + a, y + b) if name == "translate" else (x * a, y * b)
    return x, y


def test_page_scale_keeps_top_left_corner() -> None:
    c = RecordingCanvas()
    labels.PageScale(1.025, 1.02).apply(c)  # type: ignore[arg-type]
    assert transform(c.calls, 0, labels.PAGE_HEIGHT) == pytest.approx((0, labels.PAGE_HEIGHT))
    x, y = transform(c.calls, 100, labels.PAGE_HEIGHT - 100)
    assert (x, labels.PAGE_HEIGHT - y) == pytest.approx((102.5, 102))


def test_actual_size_does_nothing() -> None:
    c = RecordingCanvas()
    labels.ACTUAL_SIZE.apply(c)  # type: ignore[arg-type]
    assert c.calls == []


@pytest.mark.usefixtures("uncompressed_pdf")
def test_template_scale_option(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["labels", "template", "--scale-x", "1.025", "--scale-y", "1.02"])
    assert b"1.025 0 0 1.02 0 -15.84 cm" in (tmp_path / "avery_5160_template.pdf").read_bytes()


@pytest.mark.usefixtures("uncompressed_pdf")
def test_print_scale_from_settings_on_every_page(run_cli: RunCli, tmp_path: Path) -> None:
    (tmp_path / "settings.toml").write_text("label_scale_x = 1.03\n")
    write_geocoded(tmp_path / "Geocoded_Addresses.csv", 31)
    run_cli(["labels", "prepare"])
    run_cli(["labels", "print"])
    pdf = (tmp_path / "avery_5160_labels.pdf").read_bytes()
    assert pdf.count(b"1.03 0 0 1 0 0 cm") == 2


@pytest.mark.usefixtures("uncompressed_pdf")
def test_return_address_scale_option(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["labels", "return-address", "--address", "Me", "--scale-y", "1.01"])
    assert b"1 0 0 1.01 0 -7.92 cm" in (tmp_path / "avery_5160_return_addresses.pdf").read_bytes()


def test_scale_out_of_range(run_cli: RunCli) -> None:
    with pytest.raises(
        ChristmasCardsError, match=r"x scale must be between 0\.8 and 1\.2, not 2\.5"
    ):
        run_cli(["labels", "template", "--scale-x", "2.5"])
