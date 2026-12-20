"""Tests for ``xmascards svg vertical-break``."""

from pathlib import Path

import pytest

from christmas_cards.artwork.vertical_break import vertical_break_document
from christmas_cards.errors import ChristmasCardsError
from tests.conftest import RunCli
from tests.svg_checks import XLINK_HREF, by_id, check_svg, with_class


def test_default_matches_the_2026_divider(run_cli: RunCli, tmp_path: Path) -> None:
    assert run_cli(["svg", "vertical-break"]) == "Wrote a 170 pt divider to vertical-break.svg"
    root = check_svg((tmp_path / "vertical-break.svg").read_text(encoding="utf-8"))
    assert (root.get("width"), root.get("height"), root.get("viewBox")) == (
        "170pt",
        "10pt",
        "-85 -5 170 10",
    )
    rule = by_id(root, "vertical-break-rule")
    assert (rule.get("d"), rule.get("stroke"), rule.get("stroke-width")) == (
        "M-85,0 H-25",
        "#b58b4a",
        "1",
    )
    # The right rule is the left one, mirrored.
    right = by_id(root, "vertical-break-rule-right")
    assert (right.get(XLINK_HREF), right.get("transform")) == (
        "#vertical-break-rule",
        "scale(-1 1)",
    )
    diamond = by_id(root, "vertical-break-diamond")
    assert (diamond.get("d"), diamond.get("fill")) == ("M0,-5 L4,0 L0,5 L-4,0 Z", "#b58b4a")


def test_options(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(
        [
            "svg",
            "vertical-break",
            "break.svg",
            "--width",
            "300",
            "--gap",
            "30",
            "--diamond-width",
            "14",
            "--diamond-height",
            "16",
            "--color",
            "Brick Red",
            "--stroke-width",
            "2",
        ]
    )
    root = check_svg((tmp_path / "break.svg").read_text(encoding="utf-8"))
    assert root.get("viewBox") == "-150 -8 300 16"
    rule = by_id(root, "vertical-break-rule")
    assert (rule.get("d"), rule.get("stroke"), rule.get("stroke-width")) == (
        "M-150,0 H-15",
        "#9e3b2b",
        "2",
    )
    assert by_id(root, "vertical-break-diamond").get("d") == "M0,-8 L7,0 L0,8 L-7,0 Z"


def test_no_diamond(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["svg", "vertical-break", "break.svg", "--diamond-width", "0", "--stroke-width", "3"])
    root = check_svg((tmp_path / "break.svg").read_text(encoding="utf-8"))
    assert with_class(root, "vertical-break-diamond") == []
    # The diamond's height still sets the drawing's height.
    assert root.get("height") == "10pt"


def test_height_follows_the_line_without_a_diamond() -> None:
    root = vertical_break_document(diamond_width=0, diamond_height=0, stroke_width=3)
    assert root.get("height") == "3pt"


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"gap": -1}, "can't be negative"),
        ({"stroke_width": 0}, "line width must be over zero"),
        ({"gap": 170}, "gap must be narrower"),
    ],
)
def test_invalid_options(options: dict[str, float], message: str) -> None:
    with pytest.raises(ChristmasCardsError, match=message):
        vertical_break_document(**options)  # type: ignore[arg-type]


def test_to_standard_output(run_cli: RunCli, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_cli(["svg", "vertical-break", "-"]) is None
    captured = capsys.readouterr()
    check_svg(captured.out)
    assert captured.err == "Wrote a 170 pt divider to standard output\n"
