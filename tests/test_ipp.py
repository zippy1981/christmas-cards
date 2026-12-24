"""Tests for printing straight to an IPP printer as Apple raster (URF)."""

import struct
from pathlib import Path

import pytest

from christmas_cards import ipp, labels, printing
from christmas_cards.errors import ChristmasCardsError
from christmas_cards.ipp import Page

# --- helpers -------------------------------------------------------------------------------


def response(status: int, *groups: tuple[int, bytes]) -> bytes:
    """An IPP response: operation attributes first, then the given (tag, attributes) groups."""
    body = struct.pack(">BBHI", 2, 0, status, 1)
    body += bytes([ipp.TAG_OPERATION]) + ipp.attribute(ipp.CHARSET, "attributes-charset", "utf-8")
    for tag, attributes in groups:
        body += bytes([tag]) + attributes
    return body + bytes([ipp.TAG_END])


def split_request(body: bytes) -> tuple[int, dict[str, list[object]], bytes]:
    """The operation, all attributes, and the document data of an IPP request."""
    operation = struct.unpack(">H", body[2:4])[0]
    end = body.index(bytes([ipp.TAG_END]) + b"UNIRAST") if b"UNIRAST" in body else len(body) - 1
    _, groups = ipp.parse_response(body[: end + 1])
    merged: dict[str, list[object]] = {}
    for group in groups:
        merged.update(group)
    return operation, merged, body[end + 1 :]


PRINTER_ATTRIBUTES = ipp.attribute(
    ipp.MIME_TYPE, "document-format-supported", "application/octet-stream", "image/urf"
) + ipp.attribute(ipp.KEYWORD, "urf-supported", "W8", "RS200-300-600", "V1.3")


class FakePrinter:
    """Answers Get-Printer-Attributes and Print-Job like the MFC-L2740DW."""

    def __init__(self, printer_attributes: bytes = PRINTER_ATTRIBUTES, busy: int = 0) -> None:
        self.printer_attributes = printer_attributes
        self.busy = busy
        self.requests: list[tuple[str, int, dict[str, list[object]], bytes]] = []

    def __call__(self, url: str, body: bytes) -> bytes:
        operation, attributes, document = split_request(body)
        self.requests.append((url, operation, attributes, document))
        if operation == ipp.PRINT_JOB and self.busy:
            self.busy -= 1
            return response(ipp.SERVER_ERROR_BUSY)
        if operation == ipp.GET_PRINTER_ATTRIBUTES:
            return response(0, (0x04, self.printer_attributes))
        return response(0, (ipp.TAG_JOB, ipp.attribute(ipp.INTEGER, "job-id", 581)))


def decode_urf(data: bytes) -> list[tuple[int, int, int, bytes]]:
    """(width, height, dpi, pixels) of each page of a URF document."""
    assert data[:8] == b"UNIRAST\0"
    (count,) = struct.unpack(">I", data[8:12])
    p, pages = 12, []
    for _ in range(count):
        bpp, colorspace, duplex, _quality = data[p : p + 4]
        assert (bpp, colorspace, duplex) == (8, 0, 1)
        w, h, dpi = struct.unpack(">III", data[p + 12 : p + 24])
        p += 32
        rows: list[bytes] = []
        while len(rows) < h:
            repeat = data[p] + 1
            p += 1
            line = bytearray()
            while len(line) < w:
                n = data[p]
                p += 1
                if n == 128:
                    line += b"\xff" * (w - len(line))
                elif n < 128:
                    line += data[p : p + 1] * (n + 1)
                    p += 1
                else:
                    line += data[p : p + 257 - n]
                    p += 257 - n
            assert len(line) == w
            rows += [bytes(line)] * repeat
        assert len(rows) == h
        pages.append((w, h, dpi, b"".join(rows)))
    assert p == len(data)
    return pages


# --- URIs ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("printer", "expected"),
    [("ipp://p/ipp/print", True), ("IPPS://p", True), ("MFCL2740DW", False), (None, False)],
)
def test_is_ipp_uri(printer: str | None, expected: bool) -> None:
    assert ipp.is_ipp_uri(printer) == expected


@pytest.mark.parametrize(
    ("uri", "url"),
    [
        ("ipp://192.168.1.5/ipp/print", "http://192.168.1.5:631/ipp/print"),
        ("ipps://printer.local:8443/ipp/print", "https://printer.local:8443/ipp/print"),
        ("ipp://[fe80::1]", "http://[fe80::1]:631/"),
    ],
)
def test_http_url(uri: str, url: str) -> None:
    assert ipp.http_url(uri) == url


def test_http_url_needs_a_host() -> None:
    with pytest.raises(ChristmasCardsError, match="no printer host"):
        ipp.http_url("ipp:///ipp/print")


# --- URF -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "row",
    [
        b"\xff" * 10,  # all white: just the fill code
        b"\x00" * 300,  # a run longer than 128
        bytes(range(256)) * 2,  # literals longer than 128
        b"\x10\xff\xff\x20\xff",  # single pixels between runs, white to the end
        b"\x05",
    ],
)
def test_encode_line_round_trips(row: bytes) -> None:
    [(_, _, _, pixels)] = decode_urf(ipp.encode_urf([Page(len(row), 1, row)], 300))
    assert pixels == row


def test_encode_line_fills_white_tail() -> None:
    assert ipp.encode_line(b"\x00\x00" + b"\xff" * 50) == bytes([1, 0, 0x80])


def test_encode_urf_repeats_rows_and_pages() -> None:
    blank, ink = b"\xff" * 4, b"\x00\x80\x80\x00"
    page = Page(4, 600, blank * 300 + ink + blank * 299)
    data = ipp.encode_urf([page, page], 600)
    assert data[8:12] == struct.pack(">I", 2)
    assert decode_urf(data) == [(4, 600, 600, page.pixels)] * 2
    # 300 blank rows need two repeat counts (at most 256 rows each); the page stays tiny.
    assert len(data) < 12 + 2 * (32 + 20)


def test_render_pages_letter_at_exact_size(tmp_path: Path) -> None:
    pdf = tmp_path / "t.pdf"
    labels.create_template(pdf)
    # 300 dpi is where pdfium renders a row too many; the raster must be exactly Letter.
    [page], letter = ipp.render_pages(pdf, None, 300)
    assert (page.width, page.height, letter) == (2550, 3300, True)
    assert len(page.pixels) == 2550 * 3300
    assert min(page.pixels) < 128  # the outlines were drawn


# --- IPP -----------------------------------------------------------------------------------


def test_attribute_and_parse_round_trip() -> None:
    attributes = (
        ipp.attribute(ipp.KEYWORD, "urf-supported", "W8", "RS300-600")
        + ipp.attribute(ipp.INTEGER, "job-id", 7)
        + bytes([ipp.NAME_WITH_LANGUAGE, 0, 8])
        + b"job-name"
        + struct.pack(">H", 2 + 5 + 2 + 3)
        + struct.pack(">H", 5)
        + b"en-us"
        + struct.pack(">H", 3)
        + b"abc"
        + bytes([ipp.RESOLUTION, 0, 3])
        + b"res"
        + struct.pack(">HiiB", 9, 600, 600, 3)
    )
    status, groups = ipp.parse_response(response(0x0001, (ipp.TAG_JOB, attributes)))
    assert status == 1
    assert groups[1] == {
        "urf-supported": ["W8", "RS300-600"],
        "job-id": [7],
        "job-name": ["abc"],
        "res": ["600x600dpi"],
    }


def test_parse_truncated_response() -> None:
    with pytest.raises(ChristmasCardsError, match="truncated"):
        ipp.parse_response(b"\x02\x00")


@pytest.mark.parametrize(
    ("urf_supported", "dpi"),
    [(["RS200-300-600"], 600), (["RS200-300"], 300), (["RS300-1200"], 1200), ([], 600)],
)
def test_urf_resolution(urf_supported: list[object], dpi: int) -> None:
    attributes: ipp.Attributes = {
        "document-format-supported": ["image/urf"],
        "urf-supported": urf_supported,
    }
    assert ipp.urf_resolution(attributes) == dpi


def test_urf_resolution_needs_urf() -> None:
    attributes: ipp.Attributes = {"document-format-supported": ["application/pdf"]}
    with pytest.raises(ChristmasCardsError, match=r"accepts: application/pdf"):
        ipp.urf_resolution(attributes)


def test_ipp_error_status() -> None:
    def refuse(url: str, body: bytes) -> bytes:
        return response(0x040A, (ipp.TAG_OPERATION, ipp.attribute(0x41, "status-message", "nope")))

    with pytest.raises(ChristmasCardsError, match=r"IPP status 0x040a\): nope"):
        ipp.ipp_request("ipp://p/ipp/print", ipp.PRINT_JOB, post=refuse)


def test_busy_printer_is_retried() -> None:
    printer = FakePrinter(busy=2)
    waits: list[float] = []
    groups = ipp.ipp_request("ipp://p/x", ipp.PRINT_JOB, post=printer, sleep=waits.append)
    assert groups[1]["job-id"] == [581]
    assert waits == [ipp.BUSY_WAIT] * 2


def test_unreachable_printer(monkeypatch: pytest.MonkeyPatch) -> None:
    import urllib.error
    import urllib.request

    def fail(*args: object, **kwargs: object) -> None:
        raise urllib.error.URLError("timed out")

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    with pytest.raises(ChristmasCardsError, match=r"Couldn't reach the printer at http://p:631/"):
        ipp.ipp_request("ipp://p/", ipp.GET_PRINTER_ATTRIBUTES)


# --- printing a PDF ------------------------------------------------------------------------


def test_print_pdf_ipp_sends_600_dpi_actual_size(tmp_path: Path) -> None:
    pdf = tmp_path / "t.pdf"
    labels.create_template(pdf)
    printer = FakePrinter()
    result = ipp.print_pdf_ipp(pdf, "ipp://192.168.1.5/ipp/print", post=printer)
    assert result == "Sent 1 pages to ipp://192.168.1.5/ipp/print at 600 dpi as job 581"
    [query, job] = printer.requests
    assert query[:2] == ("http://192.168.1.5:631/ipp/print", ipp.GET_PRINTER_ATTRIBUTES)
    _, operation, attributes, document = job
    assert operation == ipp.PRINT_JOB
    assert attributes["printer-uri"] == ["ipp://192.168.1.5/ipp/print"]
    assert attributes["document-format"] == ["image/urf"]
    assert attributes["print-scaling"] == ["none"]
    assert attributes["media"] == [ipp.LETTER_MEDIA]
    [(w, h, dpi, _)] = decode_urf(document)
    assert (w, h, dpi) == (5100, 6600, 600)


def test_print_pdf_ipp_pages_and_non_letter(tmp_path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    pdf = tmp_path / "a4.pdf"
    c = canvas.Canvas(str(pdf), pagesize=A4)
    for _ in range(3):
        c.showPage()
    c.save()
    printer = FakePrinter(
        ipp.attribute(ipp.MIME_TYPE, "document-format-supported", "image/urf")
        + ipp.attribute(ipp.KEYWORD, "urf-supported", "RS300")
    )
    assert ipp.print_pdf_ipp(pdf, "ipp://p/", "2-3", post=printer).startswith(
        "Sent 2 pages to ipp://p/ at 300 dpi"
    )
    _, _, attributes, document = printer.requests[1]
    assert "media" not in attributes  # only Letter is named; otherwise the printer's default
    assert len(decode_urf(document)) == 2


def test_print_pdf_routes_uris_to_ipp(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[Path, str, str | None]] = []

    def fake(pdf: Path, uri: str, pages: str | None = None) -> str:
        calls.append((pdf, uri, pages))
        return "sent"

    monkeypatch.setattr(ipp, "print_pdf_ipp", fake)
    assert printing.print_pdf(Path("t.pdf"), "ipp://p/ipp/print", "1") == "sent"
    assert calls == [(Path("t.pdf"), "ipp://p/ipp/print", "1")]
