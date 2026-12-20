"""An evergreen wreath, optionally with a square frame that turns a square photo round.

This is the ``wreath`` of the 2026 card, rebuilt so every repeated part is placed by a
transform: the needle sprays and berry clusters are drawn once in ``<defs>`` and rotated into
place, and the gold ornaments are one ball moved into place. The drawing is centered on
(0, 0).

The optional frame is a square with a round hole under the wreath, like the
``transparentCircleMask`` of the 2026 card: put a square photo under it, and the frame hides
the photo's corners while the wreath covers the edge of the hole.

The wreath's ring is set by its inner and outer diameters. The needles and berries scale with
the ring's width, which is 17 points on the 2026 card.
"""

import math
import xml.etree.ElementTree as ET

from christmas_cards.artwork import document, element, fmt, use
from christmas_cards.errors import ChristmasCardsError
from christmas_cards.palette import darken, lighten

RING_WIDTH_2026 = 17.0
"""The 2026 wreath's ring width; the needles and berries were drawn for it."""

DARK_SPRAY = ((-12, -22), (-1, -27), (12, -23))
LIGHT_SPRAY = ((-11, -25), (3, -26))
"""Needle ends, relative to where a spray leaves the ring, for a 17-point ring."""

NEEDLE_REACH = 28.0
"""How far past the ring's center line the longest needle reaches, for a 17-point ring."""

ORNAMENT_SIZES = (8.0, 5.0, 6.0, 5.0)
"""Gold ornament radii, repeated around the wreath from the top: a bigger one at the top."""

BERRIES = ((-5.0, 0.0, 4.6), (5.0, -3.0, 4.1))
"""A berry cluster: each berry's x, y and radius, for a 17-point ring."""


def _point(radius: float, angle: float) -> tuple[float, float]:
    """The point ``radius`` from the center, ``angle`` degrees clockwise from the top."""
    return radius * math.sin(math.radians(angle)), -radius * math.cos(math.radians(angle))


def _spray_path(base: float, spokes: tuple[tuple[int, int], ...], scale: float) -> str:
    start = f"M0,{fmt(-base)}"
    return " ".join(f"{start} l{fmt(dx * scale)},{fmt(dy * scale)}" for dx, dy in spokes)


def wreath_document(
    *,
    outer_diameter: float = 185,
    inner_diameter: float = 151,
    frame: bool = True,
    frame_size: float = 226,
    frame_color: str = "#f1e8d8",
    ring_color: str = "#254b3a",
    needle_color: str = "#183d30",
    ornament_color_1: str = "#bd9144",
    ornament_color_2: str = "#9e3b2b",
    sprays: int = 8,
    ornaments: int = 4,
    berry_clusters: int = 4,
) -> ET.Element:
    """An SVG wreath centered in a square drawing.

    Parameters
    ----------
    outer_diameter, inner_diameter
        The ring's outside and inside diameters, in points.
    frame
        Whether to draw the square frame with a round hole, to put over a square photo.
    frame_size
        The frame's width and height. The hole is as wide as the middle of the ring, so the
        ring covers the photo's edge.
    frame_color
        The frame's color: match it to what's around the wreath.
    ring_color, needle_color
        The ring's color, and the dark needles'. The light needles and the ring's highlights
        are lighter versions of the ring color.
    ornament_color_1, ornament_color_2
        The ornament balls' color, and the berries'.
    sprays
        How many sprays of needles, spaced equally; as many lighter sprays go between them.
    ornaments
        How many ornament balls, spaced equally from the top.
    berry_clusters
        How many pairs of berries, spaced equally between the balls.

    Raises
    ------
    ChristmasCardsError
        If the diameters or counts make no sense, or the frame is smaller than its hole.
    """
    if not 0 < inner_diameter < outer_diameter:
        raise ChristmasCardsError(
            "The inner diameter must be more than zero and less than the outer diameter."
        )
    if min(sprays, ornaments, berry_clusters) < 0:
        raise ChristmasCardsError("The numbers of sprays, ornaments and berries can't be negative.")
    radius = (outer_diameter + inner_diameter) / 4
    ring_width = (outer_diameter - inner_diameter) / 2
    if frame and frame_size < 2 * radius:
        raise ChristmasCardsError(
            f"The frame must be at least {fmt(2 * radius)} points, the width of its hole."
        )
    scale = ring_width / RING_WIDTH_2026
    reach = radius + NEEDLE_REACH * scale
    size = max(frame_size if frame else 0, 2 * reach + 4)

    root = document(
        size, size, (-size / 2, -size / 2, size, size), "wreath-svg", "artwork artwork-wreath"
    )
    defs = element(root, "defs", "wreath-defs", "defs")
    gradient = element(
        defs, "radialGradient", "wreath-gold", "ornament-gradient", cx=0.4, cy=0.35, r=0.65
    )
    element(
        gradient,
        "stop",
        "wreath-gold-light",
        "gradient-stop",
        offset=0,
        stop_color=lighten(ornament_color_1, 0.75),
    )
    element(
        gradient, "stop", "wreath-gold-dark", "gradient-stop", offset=1, stop_color=ornament_color_1
    )

    if frame:
        half = frame_size / 2
        element(
            root,
            "path",
            "wreath-frame",
            "wreath-frame",
            d=(
                f"M{fmt(-half)},{fmt(-half)} H{fmt(half)} V{fmt(half)} H{fmt(-half)} Z "
                f"M{fmt(-radius)},0 a{fmt(radius)},{fmt(radius)} 0 1,0 {fmt(2 * radius)},0 "
                f"a{fmt(radius)},{fmt(radius)} 0 1,0 {fmt(-2 * radius)},0 Z"
            ),
            fill=frame_color,
            fill_rule="evenodd",
        )

    wreath = element(root, "g", "wreath", "wreath", fill="none", stroke_linecap="round")
    element(
        wreath,
        "circle",
        "wreath-ring",
        "wreath-ring",
        r=radius,
        stroke=ring_color,
        stroke_width=ring_width,
        opacity=0.96,
    )
    element(
        wreath,
        "circle",
        "wreath-ring-highlight",
        "wreath-ring-highlight",
        r=radius,
        stroke=lighten(ring_color, 0.2),
        stroke_width=ring_width * 9 / 17,
        stroke_dasharray=f"{fmt(2 * scale)} {fmt(8 * scale)}",
    )

    if sprays:
        element(
            defs,
            "path",
            "wreath-spray-dark",
            "wreath-spray wreath-spray-dark",
            d=_spray_path(radius + scale, DARK_SPRAY, scale),
            stroke=needle_color,
            stroke_width=2.2 * scale,
            stroke_linecap="round",
            fill="none",
        )
        element(
            defs,
            "path",
            "wreath-spray-light",
            "wreath-spray wreath-spray-light",
            d=_spray_path(radius, LIGHT_SPRAY, scale),
            stroke=lighten(ring_color, 0.3),
            stroke_width=1.5 * scale,
            stroke_linecap="round",
            fill="none",
        )
        group = element(wreath, "g", "wreath-sprays", "wreath-sprays")
        step = 360 / sprays
        for index in range(sprays):
            angle = step * index
            use(
                group,
                "wreath-spray-dark",
                f"wreath-spray-dark-{index + 1}",
                "wreath-spray-copy",
                f"rotate({fmt(angle)})",
            )
            use(
                group,
                "wreath-spray-light",
                f"wreath-spray-light-{index + 1}",
                "wreath-spray-copy",
                f"rotate({fmt(angle + step / 2)})",
            )

    decorations = element(wreath, "g", "wreath-ornaments", "wreath-ornaments")
    if berry_clusters:
        cluster = element(
            defs,
            "g",
            "wreath-berries",
            "wreath-berries",
            fill=ornament_color_2,
            stroke=darken(ornament_color_2, 0.25),
            stroke_width=0.7,
        )
        for number, (x, y, berry) in enumerate(BERRIES, start=1):
            element(
                cluster,
                "circle",
                f"wreath-berry-{number}",
                "wreath-berry",
                cx=x * scale,
                cy=y * scale,
                r=berry * scale,
            )
        step = 360 / berry_clusters
        for index in range(berry_clusters):
            angle = step * (index + 0.5)
            use(
                decorations,
                "wreath-berries",
                f"wreath-berries-{index + 1}",
                "wreath-berries-copy",
                f"rotate({fmt(angle)}) translate(0 {fmt(-radius)})",
            )

    if ornaments:
        # One ball of radius 6, moved and scaled into place. It isn't rotated, so every ball's
        # highlight is on the same side.
        element(
            defs,
            "circle",
            "wreath-ornament",
            "wreath-ornament",
            r=6,
            fill="url(#wreath-gold)",
            stroke=darken(ornament_color_1, 0.2),
            stroke_width=0.7,
        )
        step = 360 / ornaments
        for index in range(ornaments):
            x, y = _point(radius + ring_width * 0.3, step * index)
            ball = ORNAMENT_SIZES[index % len(ORNAMENT_SIZES)] * scale / 6
            use(
                decorations,
                "wreath-ornament",
                f"wreath-ornament-{index + 1}",
                "wreath-ornament-copy",
                f"translate({fmt(x)} {fmt(y)}) scale({fmt(ball)})",
            )
    return root
