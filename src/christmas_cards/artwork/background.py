"""The card background: a paper-colored gradient, two thin borders and scattered snowflakes.

This is the ``background`` layer of the 2026 card, made to measure. The drawing's
coordinates are the trimmed card's, so (0, 0) is the top-left corner where the card is cut.
The fill runs past the edges by the bleed, which the printer trims off, so no white edge
shows. The borders are measured in from the trim line, and should be at least 0.375 inch
(27 points) in: a border close to the edge shows the slightest off-center cut.

The "gold speckles" of the 2026 card are small snowflakes here: one snowflake in ``<defs>``,
placed in each spot by a ``<use>``.
"""

import xml.etree.ElementTree as ET

from christmas_cards.artwork import document, element, fmt, size_in_pixels, use
from christmas_cards.artwork.snowflake import BOX, snowflake_group
from christmas_cards.errors import ChristmasCardsError
from christmas_cards.palette import lighten

PAGE_WIDTH = 360.0
PAGE_HEIGHT = 504.0
"""A 5 by 7 inch card, in points."""

SPECKLES: tuple[tuple[float, float, float], ...] = (
    (48, 66, 1.2),
    (310, 76, 1.1),
    (68, 140, 0.9),
    (291, 146, 1.2),
    (45, 337, 1.0),
    (315, 345, 1.0),
    (79, 414, 0.9),
    (280, 418, 1.1),
)
"""Where the 2026 card's speckles were on its 360 by 504 page, and their relative sizes."""


def background_document(
    *,
    width: float = PAGE_WIDTH,
    height: float = PAGE_HEIGHT,
    bleed: float = 9,
    top_color: str = "#fbf7ed",
    bottom_color: str = "#f1e8d8",
    border_color: str = "#b58b4a",
    inner_border_color: str | None = None,
    outer_border_width: float = 1.2,
    inner_border_width: float = 0.6,
    border_inset: float = 27,
    border_gap: float = 6,
    speckles: bool = True,
    speckle_style: str = "diamond",
    speckle_color: str = "#bd9144",
    speckle_size: float = 8,
    speckle_opacity: float = 0.62,
    pixels_per_inch: float | None = None,
) -> ET.Element:
    """An SVG card background, ``width`` by ``height`` points plus ``bleed`` on every side.

    Parameters
    ----------
    width, height
        The trimmed card's size.
    bleed
        How far the fill runs past each edge, to be trimmed off.
    top_color, bottom_color
        The fill is a vertical gradient between these. Make them the same for a flat color.
    border_color, inner_border_color
        The outer border's color, and the inner one's (default: the outer color, lightened).
    outer_border_width, inner_border_width
        Line widths. Zero leaves that border out.
    border_inset
        How far the outer border is from the trim line.
    border_gap
        How far inside the outer border the inner border is.
    speckles
        Whether to scatter small snowflakes over the background.
    speckle_style, speckle_color, speckle_size, speckle_opacity
        The snowflake style and color, the average speckle size, and its opacity (0 to 1).
    pixels_per_inch
        Declare the size in pixels at this resolution instead of in points, for a Scribus
        image frame (see :func:`christmas_cards.artwork.size_in_pixels`).

    Raises
    ------
    ChristmasCardsError
        If a size is negative or zero where it can't be, or the borders don't fit.
    """
    if width <= 0 or height <= 0:
        raise ChristmasCardsError("The width and height must be more than zero.")
    for name, value in (
        ("bleed", bleed),
        ("outer border width", outer_border_width),
        ("inner border width", inner_border_width),
        ("border inset", border_inset),
        ("border gap", border_gap),
    ):
        if value < 0:
            raise ChristmasCardsError(f"The {name} can't be negative.")
    if not 0 <= speckle_opacity <= 1:
        raise ChristmasCardsError("The speckle opacity must be between 0 and 1.")
    if speckles and speckle_size <= 0:
        raise ChristmasCardsError("The speckle size must be more than zero.")
    inner_inset = border_inset + border_gap
    if 2 * inner_inset >= min(width, height):
        raise ChristmasCardsError("The borders don't fit: the inset and gap are too big.")

    root = document(
        width + 2 * bleed,
        height + 2 * bleed,
        (-bleed, -bleed, width + 2 * bleed, height + 2 * bleed),
        "background-svg",
        "artwork artwork-background",
    )
    defs = element(root, "defs", "background-defs", "defs")
    gradient = element(
        defs,
        "linearGradient",
        "background-gradient",
        "background-gradient",
        gradientUnits="userSpaceOnUse",
        x1=0,
        y1=-bleed,
        x2=0,
        y2=height + bleed,
    )
    element(
        gradient, "stop", "background-gradient-top", "gradient-stop", offset=0, stop_color=top_color
    )
    element(
        gradient,
        "stop",
        "background-gradient-bottom",
        "gradient-stop",
        offset=1,
        stop_color=bottom_color,
    )

    layer = element(root, "g", "background", "background")
    element(
        layer,
        "rect",
        "background-fill",
        "background-fill",
        x=-bleed,
        y=-bleed,
        width=width + 2 * bleed,
        height=height + 2 * bleed,
        fill="url(#background-gradient)",
    )
    borders = (
        ("outer", border_inset, outer_border_width, border_color, 3),
        (
            "inner",
            inner_inset,
            inner_border_width,
            inner_border_color or lighten(border_color, 0.45),
            2,
        ),
    )
    for name, inset, stroke_width, color, radius in borders:
        if stroke_width > 0:
            element(
                layer,
                "rect",
                f"background-{name}-border",
                f"border border-{name}",
                x=inset,
                y=inset,
                width=width - 2 * inset,
                height=height - 2 * inset,
                rx=radius,
                fill="none",
                stroke=color,
                stroke_width=stroke_width,
            )

    if speckles:
        snowflake_group(defs, "speckle", style=speckle_style, color=speckle_color)
        group = element(layer, "g", "background-speckles", "speckles", opacity=speckle_opacity)
        for number, (x, y, relative) in enumerate(SPECKLES, start=1):
            scale = speckle_size * relative / BOX
            cx, cy = x / PAGE_WIDTH * width, y / PAGE_HEIGHT * height
            # Scale the 100-unit snowflake about its center, then move the center to (cx, cy).
            offset_x, offset_y = cx - BOX / 2 * scale, cy - BOX / 2 * scale
            use(
                group,
                "speckle",
                f"background-speckle-{number}",
                "speckle",
                f"translate({fmt(offset_x)} {fmt(offset_y)}) scale({fmt(scale)})",
            )
    if pixels_per_inch is not None:
        size_in_pixels(root, pixels_per_inch)
    return root
