"""The card palette: a short list of named colors shared by the artwork and the Scribus card.

Keeping every card to these few colors makes the artwork, the text and the Scribus color list
match, and keeps the Scribus color list short. Commands that take a color accept one of these
names (case and spaces don't matter, so ``ochre-gold`` works) or a hex color such as
``#bd9144``. Lighter and darker versions for highlights and shadows are mixed from them.
"""

import re
from dataclasses import dataclass

from christmas_cards.errors import ChristmasCardsError


@dataclass(frozen=True)
class Swatch:
    """A named palette color."""

    name: str
    hex: str

    @property
    def rgb(self) -> tuple[int, int, int]:
        """The color as 0-255 red, green and blue."""
        return hex_to_rgb(self.hex)


PALETTE: tuple[Swatch, ...] = (
    Swatch("Warm Cream", "#fbf7ed"),
    Swatch("Parchment", "#f1e8d8"),
    Swatch("Ochre Gold", "#bd9144"),
    Swatch("Antique Gold", "#b58b4a"),
    Swatch("Brick Red", "#9e3b2b"),
    Swatch("Olive Leaf", "#64732f"),
    Swatch("Pine Green", "#254b3a"),
    Swatch("Evergreen", "#183d30"),
)
"""The named colors, from the 2026 card."""

_HEX = re.compile(r"#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})")


def _key(name: str) -> str:
    return re.sub(r"[\s_-]+", "", name).casefold()


_BY_KEY = {_key(swatch.name): swatch for swatch in PALETTE}


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    """``#rrggbb`` as 0-255 red, green and blue."""
    digits = value.lstrip("#")
    return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)


def parse_color(value: str) -> str:
    """A palette name or hex color, as lowercase ``#rrggbb``.

    Raises
    ------
    ChristmasCardsError
        If ``value`` is neither a palette name nor a hex color.
    """
    swatch = _BY_KEY.get(_key(value))
    if swatch is not None:
        return swatch.hex
    match = _HEX.fullmatch(value.strip())
    if match is None:
        names = ", ".join(swatch.name for swatch in PALETTE)
        raise ChristmasCardsError(
            f"Unknown color {value!r}. Use a hex color such as #bd9144 or one of: {names}."
        )
    digits = match.group(1).lower()
    if len(digits) == 3:
        digits = "".join(digit * 2 for digit in digits)
    return f"#{digits}"


def mix(color: str, other: str, amount: float) -> str:
    """``color`` moved ``amount`` (0 to 1) of the way towards ``other``."""
    start, end = hex_to_rgb(parse_color(color)), hex_to_rgb(parse_color(other))
    channels = (round(a + (b - a) * amount) for a, b in zip(start, end, strict=True))
    return "#" + "".join(f"{channel:02x}" for channel in channels)


def lighten(color: str, amount: float) -> str:
    """``color`` mixed ``amount`` (0 to 1) of the way to white."""
    return mix(color, "#ffffff", amount)


def darken(color: str, amount: float) -> str:
    """``color`` mixed ``amount`` (0 to 1) of the way to black."""
    return mix(color, "#000000", amount)
