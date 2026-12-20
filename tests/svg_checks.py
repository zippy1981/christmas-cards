"""Checks every generated SVG must pass (ADR 0021)."""

import xml.etree.ElementTree as ET

from christmas_cards.artwork import SVG_NS, XLINK_NS

XLINK_HREF = f"{{{XLINK_NS}}}href"


def local(tag: str) -> str:
    """An element's tag without its namespace."""
    return tag.rpartition("}")[2]


def parse(text: str) -> ET.Element:
    """Parse SVG text and check it is well-formed, namespaced SVG."""
    root = ET.fromstring(text.encode())
    assert root.tag == f"{{{SVG_NS}}}svg"
    return root


def check_svg(text: str) -> ET.Element:
    """Assert the rules every generated SVG follows, and return its root element.

    - No Inkscape or Sodipodi markup.
    - Every element has an ``id`` and a ``class``, and the ids are unique.
    - Every ``<use>`` has ``href`` and ``xlink:href``, both naming an element in the file.
    """
    assert "inkscape" not in text
    assert "sodipodi" not in text
    root = parse(text)
    ids: list[str] = []
    for node in root.iter():
        assert node.get("id"), f"<{local(node.tag)}> has no id"
        assert node.get("class"), f"<{local(node.tag)}> {node.get('id')} has no class"
        ids.append(node.get("id", ""))
    assert len(ids) == len(set(ids)), "duplicate ids"
    for node in root.iter(f"{{{SVG_NS}}}use"):
        href = node.get("href")
        assert href is not None
        assert href == node.get(XLINK_HREF)
        assert href.removeprefix("#") in ids
    return root


def by_id(root: ET.Element, id_: str) -> ET.Element:
    """The element with the given id."""
    for node in root.iter():
        if node.get("id") == id_:
            return node
    raise AssertionError(f"no element with id {id_!r}")


def with_class(root: ET.Element, class_: str) -> list[ET.Element]:
    """Elements whose class list includes ``class_``."""
    return [node for node in root.iter() if class_ in node.get("class", "").split()]
