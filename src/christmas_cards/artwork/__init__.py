"""Build card artwork as plain SVG that Scribus imports cleanly (ADR 0021).

The shapes are written from code, not exported from Inkscape, so the files carry no
``inkscape:`` or ``sodipodi:`` markup. Every element gets an ``id`` and a ``class``, so the
parts can be found and restyled by name. Repeated parts are drawn once and copied with
``<use>`` and ``transform``. Two things are needed for Scribus 1.6's SVG importer:

- Every ``<use>`` carries ``xlink:href`` as well as the SVG 2 ``href``. Scribus drops a
  ``<use>`` that only has ``href``.
- A shape that is reused at different sizes is a ``<g>`` in ``<defs>``, placed with
  ``transform="translate(...) scale(...)"``. Scribus ignores the ``viewBox`` of a
  ``<symbol>``, so a symbol can't be resized with ``width`` and ``height``.

Lengths are in points (1/72 inch), the unit Scribus uses, so a ``viewBox`` width of 360 is 5
inches.
"""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from christmas_cards.errors import ChristmasCardsError

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"

type Value = str | float | int


def fmt(value: float) -> str:
    """A number as short SVG text: at most three decimals, with no trailing zeros."""
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if text in {"", "-0"} else text


def _attr_name(name: str) -> str:
    """A Python keyword argument as an SVG attribute name: ``stroke_width`` → ``stroke-width``."""
    return name.rstrip("_").replace("_", "-")


def _attr_value(value: Value) -> str:
    return value if isinstance(value, str) else fmt(value)


def element(
    parent: ET.Element | None, tag: str, id_: str, class_: str, **attrs: Value | None
) -> ET.Element:
    """Make an SVG element with an ``id`` and a ``class``, appended to ``parent`` if given.

    Keyword arguments become attributes, with underscores turned into hyphens. Numbers are
    written with :func:`fmt`, and ``None`` leaves the attribute out.
    """
    node = ET.Element(tag) if parent is None else ET.SubElement(parent, tag)
    node.set("id", id_)
    node.set("class", class_)
    for name, value in attrs.items():
        if value is not None:
            node.set(_attr_name(name), _attr_value(value))
    return node


def use(
    parent: ET.Element, href_id: str, id_: str, class_: str, transform: str | None = None
) -> ET.Element:
    """A ``<use>`` copy of the element ``href_id``, linked with ``href`` and ``xlink:href``."""
    node = element(parent, "use", id_, class_)
    node.set("href", f"#{href_id}")
    node.set("xlink:href", f"#{href_id}")
    if transform:
        node.set("transform", transform)
    return node


def document(
    width: float, height: float, view_box: tuple[float, float, float, float], id_: str, class_: str
) -> ET.Element:
    """A root ``<svg>`` element ``width`` by ``height`` points."""
    root = element(None, "svg", id_, class_)
    root.set("xmlns", SVG_NS)
    root.set("xmlns:xlink", XLINK_NS)
    root.set("version", "1.1")
    root.set("width", f"{fmt(width)}pt")
    root.set("height", f"{fmt(height)}pt")
    root.set("viewBox", " ".join(fmt(value) for value in view_box))
    return root


def size_in_pixels(root: ET.Element, pixels_per_inch: float) -> None:
    """Declare the document's size in pixels at ``pixels_per_inch``, keeping its ``viewBox``.

    For an SVG placed in a Scribus *image frame*, which Scribus turns into a bitmap with one
    pixel per declared pixel: a 5.25-inch SVG declared in points becomes a 72 dpi bitmap,
    blurry in print, but declared as 1575 px at 300 per inch it becomes a sharp 300 dpi one.
    Don't use it for *Import Vector File*, which would make the drawing that many points wide.

    Raises
    ------
    ChristmasCardsError
        If ``pixels_per_inch`` isn't positive.
    """
    if pixels_per_inch <= 0:
        raise ChristmasCardsError("The pixels per inch must be more than zero.")
    for name in ("width", "height"):
        points = float(root.get(name, "0").removesuffix("pt"))
        root.set(name, f"{fmt(points / 72 * pixels_per_inch)}px")


def to_text(root: ET.Element) -> str:
    """The SVG document as text, indented, with an XML declaration."""
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, "unicode") + "\n"


def write(root: ET.Element, path: Path) -> None:
    """Write the SVG document to ``path`` (``-`` for standard output) as UTF-8."""
    with path.open("w", encoding="utf-8", newline="\n") as out:
        out.write(to_text(root))


_NAMESPACED = re.compile(r"^\{(.*)\}(.*)$")


def parse_fragment(markup: str, what: str) -> ET.Element:
    """Parse user-supplied SVG markup into an element without namespace prefixes.

    Elements and attributes in the SVG namespace (with or without an ``xmlns``) are kept
    under their plain names, so they serialize like the rest of the document.

    Raises
    ------
    ChristmasCardsError
        If the markup isn't well-formed XML, or uses a namespace other than SVG or xlink.
    """
    try:
        root = ET.fromstring(markup)
    except ET.ParseError as exc:
        raise ChristmasCardsError(f"{what} is not valid SVG markup: {exc}") from exc
    for node in root.iter():
        match = _NAMESPACED.match(node.tag)
        if match:
            if match.group(1) != SVG_NS:
                raise ChristmasCardsError(f"{what} uses an element outside SVG: <{node.tag}>")
            node.tag = match.group(2)
        for name in list(node.attrib):
            match = _NAMESPACED.match(name)
            if match is None:
                continue
            value = node.attrib.pop(name)
            if match.group(1) == XLINK_NS:
                node.set(f"xlink:{match.group(2)}", value)
            else:
                raise ChristmasCardsError(f"{what} uses an attribute outside SVG: {name}")
    return root
