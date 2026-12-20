"""Tests for the card palette."""

import pytest

from christmas_cards.errors import ChristmasCardsError
from christmas_cards.palette import PALETTE, darken, hex_to_rgb, lighten, mix, parse_color


def test_palette_is_short_and_unique() -> None:
    assert len(PALETTE) <= 10
    assert len({swatch.name for swatch in PALETTE}) == len(PALETTE)
    assert len({swatch.hex for swatch in PALETTE}) == len(PALETTE)
    assert all(swatch.hex == parse_color(swatch.hex) for swatch in PALETTE)


def test_swatch_rgb() -> None:
    gold = next(swatch for swatch in PALETTE if swatch.name == "Ochre Gold")
    assert gold.rgb == (189, 145, 68)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Ochre Gold", "#bd9144"),
        ("ochre-gold", "#bd9144"),
        ("OCHRE_GOLD", "#bd9144"),
        ("brickred", "#9e3b2b"),
        ("#BD9144", "#bd9144"),
        ("bd9144", "#bd9144"),
        ("#abc", "#aabbcc"),
        (" #123456 ", "#123456"),
    ],
)
def test_parse_color(value: str, expected: str) -> None:
    assert parse_color(value) == expected


@pytest.mark.parametrize("value", ["purple", "#12345", "#ggghhh", ""])
def test_parse_color_rejects_unknown(value: str) -> None:
    with pytest.raises(ChristmasCardsError, match="Ochre Gold"):
        parse_color(value)


def test_mixing() -> None:
    assert hex_to_rgb("#0a0b0c") == (10, 11, 12)
    assert mix("#000000", "#ffffff", 0.5) == "#808080"
    assert mix("Ochre Gold", "Ochre Gold", 0.7) == "#bd9144"
    assert lighten("#000000", 1) == "#ffffff"
    assert darken("#ffffff", 1) == "#000000"
    assert lighten("#bd9144", 0) == "#bd9144"
