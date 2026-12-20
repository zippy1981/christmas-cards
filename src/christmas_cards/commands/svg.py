"""``xmascards svg``: generate card artwork as SVG files that import cleanly into Scribus."""

from cyclopts import App
from cyclopts.types import StdioPath

from christmas_cards import artwork
from christmas_cards.artwork import fmt
from christmas_cards.artwork.background import background_document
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


@app.command
def background(
    output: StdioPath = StdioPath("background.svg"),
    *,
    width: float = 360,
    height: float = 504,
    bleed: float = 9,
    top_color: str = "Warm Cream",
    bottom_color: str = "Parchment",
    border_color: str = "Antique Gold",
    inner_border_color: str | None = None,
    outer_border_width: float = 1.2,
    inner_border_width: float = 0.6,
    border_inset: float = 27,
    border_gap: float = 6,
    speckles: bool = True,
    speckle_style: StyleName = "diamond",
    speckle_color: str = "Ochre Gold",
    speckle_size: float = 8,
    speckle_opacity: float = 0.62,
) -> str | None:
    """Draw a card background: a paper gradient, two thin borders and scattered snowflakes.

    Sizes are in points (72 per inch); the default is a 5 by 7 inch card. The drawing is
    the trimmed card's size plus the bleed on every side, so the fill runs past the cut.

    Parameters
    ----------
    output
        Where to write the SVG, or ``-`` for standard output.
    width
        Width of the trimmed card.
    height
        Height of the trimmed card.
    bleed
        How far the fill runs past each edge (0.125 inch by default), to be trimmed off.
    top_color
        Color at the top of the gradient: a palette name or a hex color.
    bottom_color
        Color at the bottom of the gradient. Use the top color for a flat fill.
    border_color
        Color of the outer border.
    inner_border_color
        Color of the inner border. Defaults to the outer border's color, lightened.
    outer_border_width
        Line width of the outer border. 0 leaves it out.
    inner_border_width
        Line width of the inner border. 0 leaves it out.
    border_inset
        Distance from the trim line to the outer border. Keep it at least 27 (0.375 inch),
        or an off-center cut shows.
    border_gap
        Distance from the outer border to the inner one.
    speckles
        Scatter small snowflakes over the background (--no-speckles to leave them out).
    speckle_style
        The speckles' snowflake style; see ``xmascards svg snowflake --help``.
    speckle_color
        The speckles' color.
    speckle_size
        Average speckle width.
    speckle_opacity
        Speckle opacity, from 0 (invisible) to 1 (solid).
    """
    root = background_document(
        width=width,
        height=height,
        bleed=bleed,
        top_color=parse_color(top_color),
        bottom_color=parse_color(bottom_color),
        border_color=parse_color(border_color),
        inner_border_color=parse_color(inner_border_color) if inner_border_color else None,
        outer_border_width=outer_border_width,
        inner_border_width=inner_border_width,
        border_inset=border_inset,
        border_gap=border_gap,
        speckles=speckles,
        speckle_style=speckle_style,
        speckle_color=parse_color(speckle_color),
        speckle_size=speckle_size,
        speckle_opacity=speckle_opacity,
    )
    artwork.write(root, output)
    size = f"{fmt(width)} by {fmt(height)} pt"
    return report(f"Wrote a {size} background to {describe(output)}", output)
