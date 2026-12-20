"""Print a PDF straight to an IPP printer as Apple raster (URF), with no driver (ADR 0020).

Each page is rendered to an 8-bit grayscale bitmap with pypdfium2, encoded as URF (the
raster AirPrint uses, which printers like the MFC-L2740DW accept), and sent in one IPP
Print-Job with ``print-scaling=none``. The resolution is the printer's own choice of URF
resolutions, preferring 600 dpi: the MFC-L2740DW prints 200 dpi URF about 2.5% small, and
Windows' IPP Class Driver fits the page inside the margins (about 96%).

Only the standard library is used to talk IPP, so this works the same on every OS.
"""

import re
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeGuard

from christmas_cards.errors import ChristmasCardsError
from christmas_cards.printing import page_indexes

JOB_NAME = "xmascards labels"
PREFERRED_DPI = 600
LETTER_PT = (612, 792)
LETTER_MEDIA = "na_letter_8.5x11in"

# IPP operations, status codes and value tags (RFC 8010, RFC 8011).
PRINT_JOB, GET_PRINTER_ATTRIBUTES = 0x0002, 0x000B
SERVER_ERROR_BUSY = 0x0507
TAG_OPERATION, TAG_JOB, TAG_END = 0x01, 0x02, 0x03
INTEGER, ENUM, RESOLUTION = 0x21, 0x23, 0x32
TEXT_WITH_LANGUAGE, NAME_WITH_LANGUAGE = 0x35, 0x36
NAME, KEYWORD, URI, CHARSET, LANGUAGE, MIME_TYPE = 0x42, 0x44, 0x45, 0x47, 0x48, 0x49

BUSY_RETRIES = 60
BUSY_WAIT = 5.0  # seconds; the MFC-L2740DW takes one job at a time

type Post = Callable[[str, bytes], bytes]
type Attributes = dict[str, list[object]]


def is_ipp_uri(printer: str | None) -> TypeGuard[str]:
    """Whether ``printer`` is an ``ipp://`` or ``ipps://`` URI rather than a queue name."""
    return printer is not None and printer.lower().startswith(("ipp://", "ipps://"))


def http_url(uri: str) -> str:
    """The HTTP URL an ``ipp://`` (``ipps://``) URI is served at: port 631 unless given."""
    parts = urllib.parse.urlsplit(uri)
    scheme = "https" if parts.scheme.lower() == "ipps" else "http"
    if not parts.hostname:
        raise ChristmasCardsError(f"{uri!r} has no printer host.")
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    return f"{scheme}://{host}:{parts.port or 631}{parts.path or '/'}"


# --- IPP messages ----------------------------------------------------------------------


def attribute(tag: int, name: str, *values: str | int) -> bytes:
    """One IPP attribute, with extra values as additional-value entries."""
    out = bytearray()
    for i, value in enumerate(values):
        data = struct.pack(">i", value) if isinstance(value, int) else value.encode()
        key = name.encode() if i == 0 else b""
        out += struct.pack(">BH", tag, len(key)) + key + struct.pack(">H", len(data)) + data
    return bytes(out)


def _value(tag: int, raw: bytes) -> object:
    if tag in (INTEGER, ENUM) and len(raw) == 4:
        return struct.unpack(">i", raw)[0]
    if tag == RESOLUTION and len(raw) == 9:
        x, y, units = struct.unpack(">iiB", raw)
        return f"{x}x{y}{'dpi' if units == 3 else 'dpcm'}"
    if tag in (TEXT_WITH_LANGUAGE, NAME_WITH_LANGUAGE) and len(raw) >= 2:
        (lang,) = struct.unpack(">H", raw[:2])
        raw = raw[4 + lang :]
    return raw.decode(errors="replace")


def parse_response(data: bytes) -> tuple[int, list[Attributes]]:
    """The status code and attribute groups of an IPP response."""
    if len(data) < 8:
        raise ChristmasCardsError("The printer sent a truncated IPP response.")
    status = struct.unpack(">H", data[2:4])[0]
    groups: list[Attributes] = []
    i, name = 8, ""
    while i < len(data):
        tag = data[i]
        i += 1
        if tag == TAG_END:
            break
        if tag < 0x10:  # a new attribute group
            groups.append({})
            continue
        (name_len,) = struct.unpack(">H", data[i : i + 2])
        i += 2
        if name_len:
            name = data[i : i + name_len].decode()
        i += name_len
        (value_len,) = struct.unpack(">H", data[i : i + 2])
        i += 2
        if groups:
            groups[-1].setdefault(name, []).append(_value(tag, data[i : i + value_len]))
        i += value_len
    return status, groups


def _post(url: str, body: bytes) -> bytes:
    request = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/ipp"}, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            data: bytes = response.read()
    except (urllib.error.URLError, OSError) as exc:
        raise ChristmasCardsError(f"Couldn't reach the printer at {url}: {exc}") from exc
    return data


def ipp_request(
    uri: str,
    operation: int,
    attributes: bytes = b"",
    document: bytes = b"",
    *,
    post: Post = _post,
    sleep: Callable[[float], None] = time.sleep,
) -> list[Attributes]:
    """Send one IPP request to ``uri``; return the response's attribute groups.

    ``attributes`` follow the required operation attributes (charset, language, printer
    URI). A busy printer is retried every :data:`BUSY_WAIT` seconds.
    """
    body = (
        struct.pack(">BBHI", 2, 0, operation, 1)
        + bytes([TAG_OPERATION])
        + attribute(CHARSET, "attributes-charset", "utf-8")
        + attribute(LANGUAGE, "attributes-natural-language", "en")
        + attribute(URI, "printer-uri", uri)
        + attributes
        + bytes([TAG_END])
        + document
    )
    url = http_url(uri)
    for _ in range(BUSY_RETRIES):
        status, groups = parse_response(post(url, body))
        if status != SERVER_ERROR_BUSY:
            break
        sleep(BUSY_WAIT)
    if status >= 0x0100:
        message = [m for group in groups for m in group.get("status-message", [])]
        detail = f": {message[0]}" if message else ""
        raise ChristmasCardsError(
            f"The printer refused the job (IPP status 0x{status:04x}){detail}"
        )
    return groups


def printer_attributes(uri: str, *, post: Post = _post) -> Attributes:
    """The printer attributes that decide how to send it a job."""
    wanted = attribute(
        KEYWORD,
        "requested-attributes",
        "document-format-supported",
        "urf-supported",
        "printer-make-and-model",
    )
    groups = ipp_request(uri, GET_PRINTER_ATTRIBUTES, wanted, post=post)
    merged: Attributes = {}
    for group in groups[1:]:
        merged.update(group)
    return merged


def urf_resolution(attributes: Attributes) -> int:
    """The URF resolution to send: 600 dpi if offered, else the highest offered."""
    if "image/urf" not in attributes.get("document-format-supported", []):
        formats = ", ".join(map(str, attributes.get("document-format-supported", []))) or "none"
        raise ChristmasCardsError(
            "The printer doesn't accept Apple raster (image/urf), so it can't be printed to "
            f"directly (it accepts: {formats}). Use its queue name instead."
        )
    dpis = [
        int(dpi)
        for keyword in attributes.get("urf-supported", [])
        if (match := re.fullmatch(r"RS([\d-]+)", str(keyword)))
        for dpi in match.group(1).split("-")
        if dpi
    ]
    if not dpis:
        return PREFERRED_DPI
    return PREFERRED_DPI if PREFERRED_DPI in dpis else max(dpis)


# --- URF -------------------------------------------------------------------------------

# Page header flags as CUPS sends them: 8 bits per pixel, sGray, one-sided, default quality.
URF_PAGE_FLAGS = bytes([8, 0, 1, 0]) + bytes(8)
WHITE = 0xFF
_RUNS = re.compile(rb"(.)\1*", re.DOTALL)


@dataclass(frozen=True)
class Page:
    """An 8-bit grayscale page bitmap, one byte per pixel, rows top to bottom."""

    width: int
    height: int
    pixels: bytes


def encode_line(row: bytes) -> bytes:
    """URF's PackBits-style encoding of one row of 8-bit gray pixels.

    ``n`` < 128 repeats the next pixel ``n + 1`` times, ``n`` > 128 is ``257 - n`` literal
    pixels, and 128 fills the rest of the line with white.
    """
    out = bytearray()
    ink = row.rstrip(bytes([WHITE]))
    literal = bytearray()

    def flush() -> None:
        while literal:
            chunk = literal[:128]
            del literal[:128]
            if len(chunk) == 1:
                out.extend((0, chunk[0]))
            else:
                out.append(257 - len(chunk))
                out.extend(chunk)

    for match in _RUNS.finditer(ink):
        run, value = match.end() - match.start(), ink[match.start()]
        if run == 1:
            literal.append(value)
            continue
        flush()
        while run:
            take = min(run, 128)
            out.extend((take - 1, value))
            run -= take
    flush()
    if len(ink) < len(row):
        out.append(0x80)
    return bytes(out)


def encode_urf(pages: Sequence[Page], dpi: int) -> bytes:
    """A URF document of ``pages``; runs of identical rows are sent once."""
    out = bytearray(b"UNIRAST\0" + struct.pack(">I", len(pages)))
    for page in pages:
        w, h, pixels = page.width, page.height, page.pixels
        out += URF_PAGE_FLAGS + struct.pack(">III", w, h, dpi) + bytes(8)
        rows = memoryview(pixels)
        y = 0
        while y < h:
            row = rows[y * w : (y + 1) * w]
            repeat = 1
            while repeat < 256 and y + repeat < h and rows[(y + repeat) * w :][:w] == row:
                repeat += 1
            out.append(repeat - 1)
            out += encode_line(bytes(row))
            y += repeat
    return bytes(out)


def render_pages(pdf: Path, pages: str | None, dpi: int) -> tuple[list[Page], bool]:
    """Render ``pages`` of ``pdf`` (all for ``None``) at ``dpi``; say if all are US Letter."""
    try:
        import pypdfium2
    except ImportError as exc:  # pragma: no cover - a dependency on every OS
        raise ChristmasCardsError(
            "Printing to an IPP printer needs pypdfium2. Run: pip install pypdfium2"
        ) from exc

    document = pypdfium2.PdfDocument(str(pdf))
    rendered: list[Page] = []
    letter = True
    try:
        for index in page_indexes(pages, len(document)):
            page = document[index]
            width_pt, height_pt = page.get_size()
            letter &= (round(width_pt), round(height_pt)) == LETTER_PT
            size = (round(width_pt / 72 * dpi), round(height_pt / 72 * dpi))
            image = page.render(scale=dpi / 72, grayscale=True).to_pil().convert("L")
            # pdfium may round a dimension up a pixel (3301 rows at 300 dpi); the raster
            # must be exactly the page size, or the printer may scale it.
            if image.size != size:
                image = image.crop((0, 0, *size))
            rendered.append(Page(size[0], size[1], image.tobytes()))
    finally:
        document.close()
    return rendered, letter


def print_pdf_ipp(pdf: Path, uri: str, pages: str | None = None, *, post: Post = _post) -> str:
    """Print ``pages`` of ``pdf`` (all for ``None``) on the IPP printer at ``uri``."""
    dpi = urf_resolution(printer_attributes(uri, post=post))
    rendered, letter = render_pages(pdf, pages, dpi)
    job = attribute(KEYWORD, "print-scaling", "none")
    if letter:
        job += attribute(KEYWORD, "media", LETTER_MEDIA)
    operation = (
        attribute(NAME, "requesting-user-name", "xmascards")
        + attribute(NAME, "job-name", JOB_NAME)
        + attribute(MIME_TYPE, "document-format", "image/urf")
    )
    groups = ipp_request(
        uri, PRINT_JOB, operation + bytes([TAG_JOB]) + job, encode_urf(rendered, dpi), post=post
    )
    job_ids = [value for group in groups[1:] for value in group.get("job-id", [])]
    summary = f"Sent {len(rendered)} pages to {uri} at {dpi} dpi"
    return summary + (f" as job {job_ids[0]}" if job_ids else "")
