"""Snowflakes: one arm drawn once, then copied around the center at equal angles.

The styles are the Gemini-drawn snowflakes from the 2026 card. Each is drawn in a 100 by 100
box centered on (50, 50), with its arm pointing straight up from the center. The other arms
are ``<use>`` copies rotated about the center, so changing the arm changes every arm.

A style can also have an alternate arm that takes every other position, as in ``crossbar``,
whose four long arms with crossbars alternate with four short arms with dots.
"""

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Literal

from christmas_cards.artwork import Value, document, element, fmt, parse_fragment, use
from christmas_cards.errors import ChristmasCardsError

CENTER = 50.0
"""The center of the 100 by 100 box a snowflake is drawn in."""

BOX = 100.0

type StyleName = Literal["arrow", "crossbar", "diamond", "fern", "hexagon"]


@dataclass(frozen=True)
class Part:
    """One shape in an arm. ``filled`` shapes are filled with the snowflake color, not stroked."""

    tag: str
    name: str
    attrs: dict[str, Value]
    filled: bool = False


@dataclass(frozen=True)
class Style:
    """A snowflake design."""

    description: str
    stroke_width: float
    arm: tuple[Part, ...]
    alternate: tuple[Part, ...] = ()
    center: Literal["none", "dot", "polygon"] = "none"
    arms: int = 6


def _line(name: str, x1: float, y1: float, x2: float, y2: float) -> Part:
    return Part("line", name, {"x1": x1, "y1": y1, "x2": x2, "y2": y2})


def _chevron(name: str, points: str) -> Part:
    return Part("polyline", name, {"points": points})


STYLES: dict[str, Style] = {
    "arrow": Style(
        "Six plain arms, each tipped with a chevron.",
        3.5,
        (_line("stem", 50, 50, 50, 10), _chevron("chevron", "41,22 50,13 59,22")),
    ),
    "crossbar": Style(
        "Long arms with a crossbar, alternating with short arms tipped with a dot.",
        3,
        (_line("stem", 50, 50, 50, 10), _line("crossbar", 44, 18, 56, 18)),
        alternate=(
            _line("stem", 50, 50, 50, 24),
            Part("circle", "dot", {"cx": 50, "cy": 20, "r": 2.5}, filled=True),
        ),
        arms=8,
    ),
    "diamond": Style(
        "A center dot and arms tipped with a diamond above a crossbar.",
        2.5,
        (
            _line("stem", 50, 50, 50, 22),
            Part("polygon", "diamond", {"points": "50,8 56,15 50,22 44,15"}),
            _line("crossbar", 42, 30, 58, 30),
        ),
        center="dot",
    ),
    "fern": Style(
        "Arms with three nested chevrons, like fern fronds.",
        2.5,
        (
            _line("stem", 50, 50, 50, 8),
            _chevron("chevron-outer", "43,20 50,14 57,20"),
            _chevron("chevron-middle", "39,31 50,23 61,31"),
            _chevron("chevron-inner", "43,40 50,35 57,40"),
        ),
    ),
    "hexagon": Style(
        "A hollow center with a corner at each arm, and arms tipped with a chevron and a dot.",
        2.5,
        (
            _line("stem", 50, 50, 50, 10),
            _chevron("chevron", "43,24 50,16 57,24"),
            Part("circle", "dot", {"cx": 50, "cy": 8, "r": 2.5}, filled=True),
        ),
        center="polygon",
    ),
}
"""The snowflake styles, by name."""

CENTER_DOT_RADIUS = 6.0
CENTER_POLYGON_RADIUS = 16.0


def _rotate(angle: float) -> str:
    return f"rotate({fmt(angle)} {fmt(CENTER)} {fmt(CENTER)})"


def _arm(parent: ET.Element, id_: str, parts: tuple[Part, ...], color: str) -> ET.Element:
    group = element(parent, "g", id_, "snowflake-arm")
    for part in parts:
        attrs: dict[str, Value | None] = dict(part.attrs)
        if part.filled:
            attrs |= {"fill": color, "stroke": "none"}
        element(group, part.tag, f"{id_}-{part.name}", f"snowflake-{part.name}", **attrs)
    return group


def _custom_arm(parent: ET.Element, id_: str, markup: str) -> ET.Element:
    """The user's own arm markup, given an id and class, wrapped in a ``<g>`` if need be."""
    fragment = parse_fragment(markup, "The arm")
    if fragment.tag != "g":
        group = ET.Element("g")
        group.append(fragment)
        fragment = group
    fragment.set("id", id_)
    fragment.set("class", " ".join(filter(None, ["snowflake-arm", fragment.get("class")])))
    for number, node in enumerate(fragment.iter(), start=0):
        if node is fragment:
            continue
        node.attrib.setdefault("id", f"{id_}-part-{number}")
        node.attrib.setdefault("class", "snowflake-arm-part")
    parent.append(fragment)
    return fragment


def snowflake_group(
    parent: ET.Element | None,
    prefix: str,
    *,
    style: str = "diamond",
    arms: int | None = None,
    color: str = "#bd9144",
    stroke_width: float | None = None,
    arm: str | None = None,
) -> ET.Element:
    """A ``<g>`` holding a snowflake drawn in the 100 by 100 box centered on (50, 50).

    Parameters
    ----------
    parent
        Element to append the group to, if any.
    prefix
        The group's ``id``. The ids inside it start with it, so two snowflakes in one
        document need different prefixes.
    style
        A name from :data:`STYLES`.
    arms
        How many arms, spaced equally around the center. Defaults to the style's number.
    color
        Stroke color, and the fill of dots.
    stroke_width
        Line width in the 100-unit box. Defaults to the style's width.
    arm
        Raw SVG markup for one arm, pointing up from (50, 50), used instead of the style's arm.
        It is copied and rotated like a built-in arm.

    Raises
    ------
    ChristmasCardsError
        For an unknown style, fewer than one arm, an odd number of arms for a style with
        alternating arms, or invalid arm markup.
    """
    if style not in STYLES:
        raise ChristmasCardsError(f"Unknown snowflake style {style!r}.")
    design = STYLES[style]
    count = design.arms if arms is None else arms
    if count < 1:
        raise ChristmasCardsError("A snowflake needs at least one arm.")
    alternating = bool(design.alternate) and arm is None
    if alternating and count % 2:
        raise ChristmasCardsError(
            f"The {style} style alternates two kinds of arm, so it needs an even number of arms."
        )
    width = design.stroke_width if stroke_width is None else stroke_width
    if width <= 0:
        raise ChristmasCardsError("The stroke width must be more than zero.")

    group = element(
        parent,
        "g",
        prefix,
        f"snowflake snowflake-{style if arm is None else 'custom'}",
        stroke=color,
        stroke_width=width,
        stroke_linecap="round",
        stroke_linejoin="round",
        fill="none",
    )
    step = 360 / count
    if design.center == "dot":
        element(
            group,
            "circle",
            f"{prefix}-center",
            "snowflake-center",
            cx=CENTER,
            cy=CENTER,
            r=CENTER_DOT_RADIUS,
            fill=color,
            stroke="none",
        )
    elif design.center == "polygon" and count >= 3:
        corners = (
            (
                CENTER + CENTER_POLYGON_RADIUS * math.sin(math.radians(step * index)),
                CENTER - CENTER_POLYGON_RADIUS * math.cos(math.radians(step * index)),
            )
            for index in range(count)
        )
        points = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in corners)
        element(group, "polygon", f"{prefix}-center", "snowflake-center", points=points)

    arm_id = f"{prefix}-arm"
    if arm is None:
        _arm(group, arm_id, design.arm, color)
    else:
        _custom_arm(group, arm_id, arm)
    alternate_id = f"{prefix}-arm-alternate"
    if alternating:
        # Drawn already turned to the second position, so it isn't hidden under the first arm.
        _arm(group, alternate_id, design.alternate, color).set("transform", _rotate(step))

    for index in range(1, count):
        if alternating and index % 2:
            if index == 1:
                continue
            use(
                group,
                alternate_id,
                f"{prefix}-arm-{index}",
                "snowflake-arm-copy",
                _rotate(step * (index - 1)),
            )
        else:
            use(group, arm_id, f"{prefix}-arm-{index}", "snowflake-arm-copy", _rotate(step * index))
    return group


def snowflake_document(
    size: float = 100,
    *,
    style: str = "diamond",
    arms: int | None = None,
    color: str = "#bd9144",
    stroke_width: float | None = None,
    arm: str | None = None,
) -> ET.Element:
    """A standalone SVG of one snowflake, ``size`` points square.

    The other parameters are those of :func:`snowflake_group`.

    Raises
    ------
    ChristmasCardsError
        If ``size`` isn't positive, or the other parameters are invalid.
    """
    if size <= 0:
        raise ChristmasCardsError("The size must be more than zero.")
    root = document(size, size, (0, 0, BOX, BOX), "snowflake-svg", "artwork artwork-snowflake")
    snowflake_group(
        root,
        "snowflake",
        style=style,
        arms=arms,
        color=color,
        stroke_width=stroke_width,
        arm=arm,
    )
    return root
