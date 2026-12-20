"""A divider: two short rules either side of a small diamond.

This is the ``symbolVerticalBreak`` of the 2026 card, which separated the letter from the
photo. The left rule is drawn once and mirrored to the right with a transform, and the
drawing is centered on (0, 0).
"""

import xml.etree.ElementTree as ET

from christmas_cards.artwork import document, element, fmt, use
from christmas_cards.errors import ChristmasCardsError


def vertical_break_document(
    *,
    width: float = 170,
    gap: float = 50,
    diamond_width: float = 8,
    diamond_height: float = 10,
    color: str = "#b58b4a",
    stroke_width: float = 1,
) -> ET.Element:
    """An SVG divider ``width`` points wide.

    Parameters
    ----------
    width
        From the left end of the left rule to the right end of the right rule.
    gap
        The space between the two rules, with the diamond in the middle of it.
    diamond_width, diamond_height
        The diamond's size. Zero for either leaves the diamond out.
    color
        The rules' and diamond's color.
    stroke_width
        The rules' line width.

    Raises
    ------
    ChristmasCardsError
        If a size is negative, or the gap leaves no room for the rules.
    """
    if min(gap, diamond_width, diamond_height) < 0 or stroke_width <= 0:
        raise ChristmasCardsError("Sizes can't be negative, and the line width must be over zero.")
    if gap >= width:
        raise ChristmasCardsError("The gap must be narrower than the divider.")
    half_width, half_gap = width / 2, gap / 2
    height = max(diamond_height, stroke_width)
    root = document(
        width,
        height,
        (-half_width, -height / 2, width, height),
        "vertical-break-svg",
        "artwork artwork-vertical-break",
    )
    group = element(root, "g", "vertical-break", "vertical-break")
    element(
        group,
        "path",
        "vertical-break-rule",
        "vertical-break-rule",
        d=f"M{fmt(-half_width)},0 H{fmt(-half_gap)}",
        stroke=color,
        stroke_width=stroke_width,
        fill="none",
    )
    use(
        group,
        "vertical-break-rule",
        "vertical-break-rule-right",
        "vertical-break-rule-copy",
        "scale(-1 1)",
    )
    if diamond_width and diamond_height:
        x, y = diamond_width / 2, diamond_height / 2
        element(
            group,
            "path",
            "vertical-break-diamond",
            "vertical-break-diamond",
            d=f"M0,{fmt(-y)} L{fmt(x)},0 L0,{fmt(y)} L{fmt(-x)},0 Z",
            fill=color,
        )
    return root
