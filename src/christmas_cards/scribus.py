"""Write a new year's card as a Scribus 1.6 document (``.sla``).

The card is two pages, front and back, each with the background SVG from
``xmascards svg background`` in a locked frame on a locked ``Background`` layer, and an empty
``Artwork`` layer on top for the year's design. The color list is just the card palette.

The page is the size of the file the printer wants: the trimmed card plus the bleed on every
side (5.25 by 7.25 inches for a 5 by 7 card). Guides mark the trim line, and the margins mark
the safe area, 0.25 inch inside the trim, where text and faces belong. See ADR 0022.
"""

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from christmas_cards import artwork
from christmas_cards.artwork import fmt
from christmas_cards.artwork.background import background_document
from christmas_cards.errors import ChristmasCardsError
from christmas_cards.palette import PALETTE

POINTS_PER_INCH = 72.0

SCRATCH_LEFT = 100.0
SCRATCH_TOP = 20.0
PAGE_GAP = 40.0
"""Where Scribus puts the pages on its pasteboard: they are stacked top to bottom."""


@dataclass(frozen=True)
class CardLayout:
    """A card's size and margins, in points."""

    trim_width: float
    trim_height: float
    bleed: float
    safe: float

    @property
    def page_width(self) -> float:
        """The page (and exported image) width: the trimmed card plus the bleed."""
        return self.trim_width + 2 * self.bleed

    @property
    def page_height(self) -> float:
        """The page (and exported image) height: the trimmed card plus the bleed."""
        return self.trim_height + 2 * self.bleed

    @property
    def margin(self) -> float:
        """From the page edge to the safe area."""
        return self.bleed + self.safe


def layout(
    width: float = 5, height: float = 7, bleed: float = 0.125, safe: float = 0.25
) -> CardLayout:
    """A card layout from sizes in inches."""
    return CardLayout(
        width * POINTS_PER_INCH,
        height * POINTS_PER_INCH,
        bleed * POINTS_PER_INCH,
        safe * POINTS_PER_INCH,
    )


def _color(parent: ET.Element, name: str, hex_value: str) -> None:
    digits = hex_value.lstrip("#")
    ET.SubElement(
        parent,
        "COLOR",
        NAME=name,
        SPACE="RGB",
        R=str(int(digits[0:2], 16)),
        G=str(int(digits[2:4], 16)),
        B=str(int(digits[4:6], 16)),
    )


def _rect_path(width: float, height: float) -> str:
    w, h = fmt(width), fmt(height)
    return f"M0 0 L{w} 0 L{w} {h} L0 {h} L0 0 Z"


def card_document(
    title: str, card: CardLayout, background: str, pages: tuple[str, ...] = ("Front", "Back")
) -> str:
    """The ``.sla`` file's text.

    Parameters
    ----------
    title
        The document title.
    card
        The page size and margins.
    background
        The background image's path, relative to the ``.sla`` file.
    pages
        A name for each page; the background frames are named after them.
    """
    width, height, margin = card.page_width, card.page_height, card.margin
    root = ET.Element("SCRIBUSUTF8NEW", Version="1.6.6")
    doc = ET.SubElement(
        root,
        "DOCUMENT",
        ANZPAGES=str(len(pages)),
        PAGEWIDTH=fmt(width),
        PAGEHEIGHT=fmt(height),
        BORDERLEFT=fmt(margin),
        BORDERRIGHT=fmt(margin),
        BORDERTOP=fmt(margin),
        BORDERBOTTOM=fmt(margin),
        PRESET="0",
        BleedTop="0",
        BleedLeft="0",
        BleedRight="0",
        BleedBottom="0",
        ORIENTATION="0" if height >= width else "1",
        PAGESIZE="Custom",
        FIRSTNUM="1",
        BOOK="0",
        UNITS="2",
        DFONT="Arial Regular",
        DSIZE="12",
        TITLE=title,
        COMMENTS=(
            "Made by xmascards card init. The page includes the bleed; the cyan guides are "
            "the trim line and the margins are the safe area."
        ),
        ALAYER="1",
        LANGUAGE="en_US",
        SHOWGUIDES="1",
        SHOWMARGIN="1",
        SHOWBASE="0",
        SHOWPICT="1",
        SHOWFRAME="1",
        rulerMode="1",
        showrulers="1",
        ScratchBottom=fmt(SCRATCH_TOP),
        ScratchLeft=fmt(SCRATCH_LEFT),
        ScratchRight=fmt(SCRATCH_LEFT),
        ScratchTop=fmt(SCRATCH_TOP),
        GapHorizontal="0",
        GapVertical=fmt(PAGE_GAP),
        GuideC="#00a0c6",
        MARGC="#0000ff",
        PAGEC="#ffffff",
    )
    for name, value in (("Black", "#000000"), ("White", "#ffffff")):
        _color(doc, name, value)
    ET.SubElement(
        doc,
        "COLOR",
        NAME="Registration",
        SPACE="CMYK",
        C="100",
        M="100",
        Y="100",
        K="100",
        Register="1",
    )
    for swatch in PALETTE:
        _color(doc, swatch.name, swatch.hex)
    ET.SubElement(
        doc,
        "CHARSTYLE",
        CNAME="Default Character Style",
        DefaultStyle="1",
        FONT="Arial Regular",
        FONTSIZE="12",
        FCOLOR="Black",
        FSHADE="100",
        SCOLOR="Black",
        SSHADE="100",
        BGCOLOR="None",
        SCALEH="100",
        SCALEV="100",
        LANGUAGE="en_US",
    )
    ET.SubElement(
        doc,
        "STYLE",
        NAME="Default Paragraph Style",
        DefaultStyle="1",
        ALIGN="0",
        LINESPMode="0",
        LINESP="15",
    )
    # The Background layer is locked (EDIT="0"), so the background can't be moved by accident.
    for number, (name, editable, color) in enumerate(
        (("Background", "0", "#808080"), ("Artwork", "1", "#e61e1e"))
    ):
        ET.SubElement(
            doc,
            "LAYERS",
            {
                "NUMMER": str(number),
                "LEVEL": str(number),
                "NAME": name,
                "SICHTBAR": "1",
                "DRUCKEN": "1",
                "EDIT": editable,
                "SELECT": "0",
                "FLOW": "1",
                "TRANS": "1",
                "BLEND": "0",
                "OUTL": "0",
                "LAYERC": color,
            },
        )

    bleed = card.bleed
    page_attrs = {
        "PAGEWIDTH": fmt(width),
        "PAGEHEIGHT": fmt(height),
        "BORDERLEFT": fmt(margin),
        "BORDERRIGHT": fmt(margin),
        "BORDERTOP": fmt(margin),
        "BORDERBOTTOM": fmt(margin),
        "Size": "Custom",
        "Orientation": "0" if height >= width else "1",
        "LEFT": "0",
        "PRESET": "0",
        "VerticalGuides": " ".join(fmt(x) for x in (bleed, width / 2, width - bleed)),
        "HorizontalGuides": " ".join(fmt(y) for y in (bleed, height / 2, height - bleed)),
    }
    ET.SubElement(
        doc,
        "MASTERPAGE",
        {
            "PAGEXPOS": fmt(SCRATCH_LEFT),
            "PAGEYPOS": fmt(SCRATCH_TOP),
            "NUM": "0",
            "NAM": "Normal",
            "MNAM": "",
            **page_attrs,
        },
    )
    tops = [SCRATCH_TOP + number * (height + PAGE_GAP) for number in range(len(pages))]
    for number, top in enumerate(tops):
        ET.SubElement(
            doc,
            "PAGE",
            {
                "PAGEXPOS": fmt(SCRATCH_LEFT),
                "PAGEYPOS": fmt(top),
                "NUM": str(number),
                "NAM": "",
                "MNAM": "Normal",
                **page_attrs,
            },
        )
    for number, (name, top) in enumerate(zip(pages, tops, strict=True)):
        path = _rect_path(width, height)
        ET.SubElement(
            doc,
            "PAGEOBJECT",
            XPOS=fmt(SCRATCH_LEFT),
            YPOS=fmt(top),
            OwnPage=str(number),
            ItemID=str(1000 + number),
            PTYPE="2",
            WIDTH=fmt(width),
            HEIGHT=fmt(height),
            FRTYPE="0",
            CLIPEDIT="0",
            PWIDTH="0",
            PCOLOR="None",
            PCOLOR2="None",
            PLINEART="1",
            ANNAME=f"Background - {name}",
            LOCK="1",
            LOCALSCX="1",
            LOCALSCY="1",
            LOCALX="0",
            LOCALY="0",
            LOCALROT="0",
            PICART="1",
            SCALETYPE="0",
            RATIO="1",
            Pagenumber="0",
            PFILE=background,
            IRENDER="0",
            EMBEDDED="0",
            path=path,
            copath=path,
            gXpos=fmt(SCRATCH_LEFT),
            gYpos=fmt(top),
            gWidth="0",
            gHeight="0",
            LAYER="0",
            NEXTITEM="-1",
            BACKITEM="-1",
        )
    ET.indent(root, space="    ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, "unicode") + "\n"


BACKGROUND_FILE = "background.svg"


@dataclass(frozen=True)
class NewCard:
    """The files ``init_card`` wrote."""

    folder: Path
    document: Path
    background: Path


def init_card(
    folder: Path,
    year: int,
    *,
    landscape: bool = False,
    pixels_per_inch: float = 300,
    force: bool = False,
) -> NewCard:
    """Start a year's card: ``folder/card/`` with a background SVG and a two-page ``.sla``.

    Parameters
    ----------
    folder
        The year's folder, created if need be. The card goes in its ``card`` subfolder, as
        in the 2026 folder, leaving the year's folder for the address list and labels.
    year
        The year, for the document's name and title.
    landscape
        Make the card 7 by 5 inches instead of 5 by 7.
    pixels_per_inch
        The background SVG's declared resolution. Scribus turns an SVG in an image frame
        into a bitmap at its declared size, so this is the background's print resolution.
    force
        Overwrite the files if they already exist.

    Raises
    ------
    ChristmasCardsError
        If the files already exist and ``force`` isn't set.
    """
    card = layout(7, 5) if landscape else layout()
    card_folder = folder / "card"
    title = f"Christmas {year} Card"
    files = NewCard(card_folder, card_folder / f"{title}.sla", card_folder / BACKGROUND_FILE)
    existing = [path for path in (files.document, files.background) if path.exists()]
    if existing and not force:
        names = ", ".join(str(path) for path in existing)
        raise ChristmasCardsError(f"Already exists: {names}. Use --force to overwrite.")
    card_folder.mkdir(parents=True, exist_ok=True)
    background = background_document(
        width=card.trim_width,
        height=card.trim_height,
        bleed=card.bleed,
        pixels_per_inch=pixels_per_inch,
    )
    artwork.write(background, files.background)
    files.document.write_text(card_document(title, card, BACKGROUND_FILE), encoding="utf-8")
    return files
