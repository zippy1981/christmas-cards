"""Tests for ``xmascards card init`` and the Scribus document it writes."""

import datetime
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest

from christmas_cards import artwork
from christmas_cards.commands import card as card_command
from christmas_cards.errors import ChristmasCardsError
from christmas_cards.palette import PALETTE
from christmas_cards.scribus import card_document, init_card, layout
from tests.conftest import RunCli
from tests.svg_checks import check_svg


def read_sla(path: Path) -> ET.Element:
    root = ET.fromstring(path.read_bytes())
    assert root.tag == "SCRIBUSUTF8NEW"
    doc = root.find("DOCUMENT")
    assert doc is not None
    return doc


def test_layout_in_points() -> None:
    card = layout()
    assert (card.trim_width, card.trim_height, card.bleed, card.safe) == (360, 504, 9, 18)
    assert (card.page_width, card.page_height, card.margin) == (378, 522, 27)


def test_init_writes_the_card(run_cli: RunCli, tmp_path: Path) -> None:
    message = run_cli(["card", "init", "2027"])
    sla = Path("2027", "card", "Christmas 2027 Card.sla")
    svg = Path("2027", "card", "background.svg")
    assert message == f"Wrote {sla} and {svg}"
    assert sorted(p.name for p in (tmp_path / "2027" / "card").iterdir()) == [
        "Christmas 2027 Card.sla",
        "background.svg",
    ]

    doc = read_sla(tmp_path / sla)
    # The page is the upload size: 5 by 7 inches plus 0.125 inch of bleed on every side.
    assert (doc.get("PAGEWIDTH"), doc.get("PAGEHEIGHT")) == ("378", "522")
    assert doc.get("UNITS") == "2"  # inches
    assert doc.get("TITLE") == "Christmas 2027 Card"
    # The margins are the safe area: the bleed plus 0.25 inch.
    assert {doc.get(f"BORDER{side}") for side in ("LEFT", "RIGHT", "TOP", "BOTTOM")} == {"27"}

    pages = doc.findall("PAGE")
    assert len(pages) == 2
    for page in pages:
        assert page.get("VerticalGuides") == "9 189 369"  # trim lines and the center
        assert page.get("HorizontalGuides") == "9 261 513"
        assert page.get("BORDERLEFT") == "27"
    # Stacked on the pasteboard without overlapping.
    first, second = (float(page.get("PAGEYPOS", "")) for page in pages)
    assert second - first == pytest.approx(522 + 40)


def test_background_frames(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["card", "init", "2027"])
    doc = read_sla(tmp_path / "2027" / "card" / "Christmas 2027 Card.sla")
    frames = doc.findall("PAGEOBJECT")
    assert [frame.get("ANNAME") for frame in frames] == [
        "Background - Front",
        "Background - Back",
    ]
    pages = doc.findall("PAGE")
    for number, (frame, page) in enumerate(zip(frames, pages, strict=True)):
        assert frame.get("PTYPE") == "2"  # image frame
        assert frame.get("PFILE") == "background.svg"  # relative to the .sla
        assert frame.get("OwnPage") == str(number)
        assert (frame.get("XPOS"), frame.get("YPOS")) == (
            page.get("PAGEXPOS"),
            page.get("PAGEYPOS"),
        )
        assert (frame.get("WIDTH"), frame.get("HEIGHT")) == ("378", "522")
        assert frame.get("SCALETYPE") == "0"  # scaled to the frame
        assert frame.get("LOCK") == "1"
        assert frame.get("LAYER") == "0"


def test_layers(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["card", "init", "2027"])
    doc = read_sla(tmp_path / "2027" / "card" / "Christmas 2027 Card.sla")
    layers = [
        (layer.get("NAME"), layer.get("EDIT"), layer.get("DRUCKEN"))
        for layer in doc.findall("LAYERS")
    ]
    assert layers == [("Background", "0", "1"), ("Artwork", "1", "1")]
    assert doc.get("ALAYER") == "1"  # new objects go on the Artwork layer


def test_colors_are_the_palette(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["card", "init", "2027"])
    doc = read_sla(tmp_path / "2027" / "card" / "Christmas 2027 Card.sla")
    colors = {color.get("NAME"): color for color in doc.findall("COLOR")}
    assert set(colors) == {"Black", "White", "Registration"} | {s.name for s in PALETTE}
    gold = colors["Ochre Gold"]
    assert (gold.get("SPACE"), gold.get("R"), gold.get("G"), gold.get("B")) == (
        "RGB",
        "189",
        "145",
        "68",
    )
    assert colors["Registration"].get("Register") == "1"


def test_background_is_sized_for_an_image_frame(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["card", "init", "2027"])
    root = check_svg((tmp_path / "2027" / "card" / "background.svg").read_text(encoding="utf-8"))
    # Declared at 300 pixels per inch, so Scribus makes a 300 dpi bitmap of it.
    assert (root.get("width"), root.get("height")) == ("1575px", "2175px")
    assert root.get("viewBox") == "-9 -9 378 522"


def test_pixels_per_inch(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["card", "init", "2027", "--pixels-per-inch", "600"])
    root = check_svg((tmp_path / "2027" / "card" / "background.svg").read_text(encoding="utf-8"))
    assert root.get("width") == "3150px"


def test_landscape(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["card", "init", "2027", "--landscape"])
    doc = read_sla(tmp_path / "2027" / "card" / "Christmas 2027 Card.sla")
    assert (doc.get("PAGEWIDTH"), doc.get("PAGEHEIGHT"), doc.get("ORIENTATION")) == (
        "522",
        "378",
        "1",
    )
    root = check_svg((tmp_path / "2027" / "card" / "background.svg").read_text(encoding="utf-8"))
    assert root.get("viewBox") == "-9 -9 522 378"


def test_folder(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["card", "init", "2030", "--folder", "cards/next"])
    assert (tmp_path / "cards" / "next" / "card" / "Christmas 2030 Card.sla").is_file()


def test_year_defaults_to_this_year(
    run_cli: RunCli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = SimpleNamespace(today=lambda: datetime.date(2031, 3, 1))
    monkeypatch.setattr(card_command, "datetime", SimpleNamespace(date=today))
    run_cli(["card", "init"])
    assert (tmp_path / "2031" / "card" / "Christmas 2031 Card.sla").is_file()


def test_refuses_to_overwrite(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["card", "init", "2027"])
    sla = tmp_path / "2027" / "card" / "Christmas 2027 Card.sla"
    sla.write_text("my design", encoding="utf-8")
    with pytest.raises(ChristmasCardsError, match=r"Already exists: .*Use --force"):
        run_cli(["card", "init", "2027"])
    assert sla.read_text(encoding="utf-8") == "my design"
    run_cli(["card", "init", "2027", "--force"])
    assert sla.read_text(encoding="utf-8").startswith("<?xml")


def test_refuses_if_only_the_background_exists(tmp_path: Path) -> None:
    (tmp_path / "card").mkdir()
    (tmp_path / "card" / "background.svg").write_text("mine", encoding="utf-8")
    with pytest.raises(ChristmasCardsError, match=r"background.svg"):
        init_card(tmp_path, 2027)


@pytest.mark.parametrize("year", ["0", "10000"])
def test_rejects_impossible_years(run_cli: RunCli, year: str) -> None:
    with pytest.raises(ChristmasCardsError, match="is not a year"):
        run_cli(["card", "init", year])


def test_rejects_bad_resolution(run_cli: RunCli) -> None:
    with pytest.raises(ChristmasCardsError, match="pixels per inch must be more than zero"):
        run_cli(["card", "init", "2027", "--pixels-per-inch", "0"])


def test_card_document_page_names() -> None:
    doc = ET.fromstring(card_document("T", layout(), "bg.svg", pages=("Only",)))
    frames = doc.findall("DOCUMENT/PAGEOBJECT")
    assert [frame.get("ANNAME") for frame in frames] == ["Background - Only"]
    assert doc.find("DOCUMENT").get("ANZPAGES") == "1"  # type: ignore[union-attr]


def test_size_in_pixels() -> None:
    root = artwork.document(360, 504, (0, 0, 360, 504), "x", "x")
    artwork.size_in_pixels(root, 150)
    assert (root.get("width"), root.get("height")) == ("750px", "1050px")


def test_svg_background_pixels_per_inch(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["svg", "background", "bg.svg", "--pixels-per-inch", "300"])
    root = check_svg((tmp_path / "bg.svg").read_text(encoding="utf-8"))
    assert root.get("width") == "1575px"
