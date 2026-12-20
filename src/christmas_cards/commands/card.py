"""``xmascards card``: start a new year's card in Scribus."""

import datetime
from pathlib import Path

from cyclopts import App

from christmas_cards.errors import ChristmasCardsError
from christmas_cards.scribus import init_card

app = App(name="card", help="Start a new year's card in Scribus.")


@app.command
def init(
    year: int | None = None,
    *,
    folder: Path | None = None,
    landscape: bool = False,
    pixels_per_inch: float = 300,
    force: bool = False,
) -> str:
    """Make the year's folder with a two-page 5 by 7 inch Scribus card and its background.

    Writes ``<folder>/card/background.svg`` (from ``xmascards svg background``) and
    ``<folder>/card/Christmas <year> Card.sla``. The card's front and back each show the
    background on a locked Background layer, with an Artwork layer on top for the design.
    Its colors are the card palette.

    Each page is the size of the file to upload: the card plus 0.125 inch of bleed on every
    side (5.25 by 7.25 inches, 1575 by 2100 pixels at 300 dpi). The cyan guides mark the
    trim line, and the margins mark the safe area 0.25 inch inside it. Export each page with
    File > Export > Save as Image at 300 dpi.

    Parameters
    ----------
    year
        The card's year. Defaults to this year.
    folder
        The year's folder. Defaults to a folder named after the year, in the current
        directory.
    landscape
        Make the card 7 by 5 inches instead of 5 by 7.
    pixels_per_inch
        Resolution the background prints at. Scribus turns an SVG in an image frame into a
        bitmap, at the SVG's declared size.
    force
        Overwrite the card and background if they already exist.
    """
    year = datetime.date.today().year if year is None else year
    if not 1 <= year <= 9999:
        raise ChristmasCardsError(f"{year} is not a year.")
    files = init_card(
        Path(str(year)) if folder is None else folder,
        year,
        landscape=landscape,
        pixels_per_inch=pixels_per_inch,
        force=force,
    )
    return f"Wrote {files.document} and {files.background}"
