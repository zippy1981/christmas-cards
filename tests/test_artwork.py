"""Tests for the shared SVG helpers."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from christmas_cards import artwork
from christmas_cards.errors import ChristmasCardsError
from tests.svg_checks import XLINK_HREF, check_svg


@pytest.mark.parametrize(
    ("value", "text"),
    [(1, "1"), (1.0, "1"), (0.5, "0.5"), (1 / 3, "0.333"), (-0.0001, "0"), (12.3456, "12.346")],
)
def test_fmt(value: float, text: str) -> None:
    assert artwork.fmt(value) == text


def test_element_attributes() -> None:
    node = artwork.element(
        None, "rect", "box", "frame", stroke_width=1.5, fill="none", rx=None, class_extra="x"
    )
    assert node.attrib == {
        "id": "box",
        "class": "frame",
        "stroke-width": "1.5",
        "fill": "none",
        "class-extra": "x",
    }


def test_document_and_use_round_trip(tmp_path: Path) -> None:
    root = artwork.document(360, 504, (0, 0, 360, 504), "page", "artwork")
    shape = artwork.element(root, "circle", "dot", "dot", r=2)
    artwork.use(root, "dot", "dot-copy", "dot-copy", "translate(10 0)")
    artwork.use(root, "dot", "dot-copy-2", "dot-copy")
    assert shape.get("r") == "2"
    path = tmp_path / "out.svg"
    artwork.write(root, path)
    text = path.read_text(encoding="utf-8")
    assert text.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<svg ')
    parsed = check_svg(text)
    assert parsed.get("width") == "360pt"
    assert parsed.get("height") == "504pt"
    assert parsed.get("viewBox") == "0 0 360 504"
    uses = list(parsed.iter(f"{{{artwork.SVG_NS}}}use"))
    assert [node.get(XLINK_HREF) for node in uses] == ["#dot", "#dot"]
    assert uses[0].get("transform") == "translate(10 0)"
    assert uses[1].get("transform") is None


def test_parse_fragment_strips_svg_namespace() -> None:
    markup = (
        f'<g xmlns="{artwork.SVG_NS}" xmlns:xlink="{artwork.XLINK_NS}">'
        '<use xlink:href="#a"/><line x1="0"/></g>'
    )
    node = artwork.parse_fragment(markup, "The arm")
    assert [child.tag for child in node.iter()] == ["g", "use", "line"]
    assert node[0].get("xlink:href") == "#a"
    # Serializes without namespace prefixes.
    assert "ns0" not in ET.tostring(node, "unicode")


@pytest.mark.parametrize(
    ("markup", "message"),
    [
        ("<g><line></g>", "not valid SVG markup"),
        ('<x:g xmlns:x="urn:other"/>', "element outside SVG"),
        ('<g xmlns:x="urn:other" x:foo="1"/>', "attribute outside SVG"),
    ],
)
def test_parse_fragment_rejects(markup: str, message: str) -> None:
    with pytest.raises(ChristmasCardsError, match=message):
        artwork.parse_fragment(markup, "The arm")
