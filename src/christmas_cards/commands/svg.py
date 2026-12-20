"""``xmascards svg``: generate card artwork as SVG files that import cleanly into Scribus."""

from cyclopts import App
from cyclopts.types import StdioPath

from christmas_cards import artwork
from christmas_cards.artwork.snowflake import StyleName, snowflake_document
from christmas_cards.palette import parse_color
from christmas_cards.streams import describe, report

app = App(name="svg", help="Generate card artwork (snowflakes, backgrounds, wreaths) as SVG.")


@app.command
def snowflake(
    output: StdioPath = StdioPath("snowflake.svg"),
    *,
    style: StyleName = "diamond",
    arms: int | None = None,
    color: str = "Ochre Gold",
    stroke_width: float | None = None,
    arm: str | None = None,
    size: float = 100,
) -> str | None:
    """Draw a snowflake: one arm, copied around the center at equal angles.

    Styles: ``arrow`` (chevron tips), ``crossbar`` (long arms with crossbars alternating with
    short dotted arms; needs an even number of arms), ``diamond`` (center dot, diamond tips),
    ``fern`` (three chevrons per arm) and ``hexagon`` (hollow center, chevron and dot tips).

    Parameters
    ----------
    output
        Where to write the SVG, or ``-`` for standard output.
    style
        Which snowflake design to draw.
    arms
        How many arms, spaced equally around the center. Defaults to 6, or 8 for crossbar.
    color
        A palette color name (such as "Ochre Gold") or a hex color such as #bd9144.
    stroke_width
        Line width, in a 100-unit box. Defaults to the style's width (2.5 to 3.5).
    arm
        Your own SVG markup for one arm, used instead of the style's arm. Draw it in a 100 by
        100 box, pointing straight up from the center (50, 50), such as
        '<g><line x1="50" y1="50" x2="50" y2="12"/></g>'. It inherits the stroke color and
        width, and is copied and rotated like a built-in arm. The center (a dot or a hollow
        polygon) still comes from --style; use --style arrow or fern for no center.
    size
        Width and height of the SVG, in points (72 per inch).
    """
    root = snowflake_document(
        size,
        style=style,
        arms=arms,
        color=parse_color(color),
        stroke_width=stroke_width,
        arm=arm,
    )
    artwork.write(root, output)
    kind = style if arm is None else "custom"
    return report(f"Wrote a snowflake ({kind}) to {describe(output)}", output)
