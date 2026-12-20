"""Tests for ``xmascards svg background``."""

import re
from pathlib import Path

import pytest

from christmas_cards.artwork import SVG_NS
from christmas_cards.artwork.background import SPECKLES, background_document
from christmas_cards.errors import ChristmasCardsError
from tests.conftest import RunCli
from tests.svg_checks import XLINK_HREF, by_id, check_svg, with_class

TRANSLATE_SCALE = re.compile(r"translate\((\S+) (\S+)\) scale\((\S+)\)")


def generate(run_cli: RunCli, tmp_path: Path, *options: str) -> str:
    run_cli(["svg", "background", "bg.svg", *options])
    return (tmp_path / "bg.svg").read_text(encoding="utf-8")


def test_default_is_a_5x7_card_with_bleed(run_cli: RunCli, tmp_path: Path) -> None:
    assert run_cli(["svg", "background"]) == "Wrote a 360 by 504 pt background to background.svg"
    root = check_svg((tmp_path / "background.svg").read_text(encoding="utf-8"))
    assert (root.get("width"), root.get("height")) == ("378pt", "522pt")
    # (0, 0) is the trimmed card's corner; the drawing starts the bleed before it.
    assert root.get("viewBox") == "-9 -9 378 522"
    fill = by_id(root, "background-fill")
    assert (fill.get("x"), fill.get("y"), fill.get("width"), fill.get("height")) == (
        "-9",
        "-9",
        "378",
        "522",
    )
    assert fill.get("fill") == "url(#background-gradient)"
    stops = [stop.get("stop-color") for stop in with_class(root, "gradient-stop")]
    assert stops == ["#fbf7ed", "#f1e8d8"]


def test_borders(run_cli: RunCli, tmp_path: Path) -> None:
    root = check_svg(generate(run_cli, tmp_path))
    outer = by_id(root, "background-outer-border")
    inner = by_id(root, "background-inner-border")
    assert (outer.get("x"), outer.get("width"), outer.get("stroke-width")) == ("27", "306", "1.2")
    assert (inner.get("x"), inner.get("width"), inner.get("stroke-width")) == ("33", "294", "0.6")
    assert outer.get("stroke") == "#b58b4a"
    # The inner border defaults to a lighter version of the outer border's color.
    assert inner.get("stroke") not in {None, "#b58b4a"}


def test_border_options(run_cli: RunCli, tmp_path: Path) -> None:
    text = generate(
        run_cli,
        tmp_path,
        "--border-color",
        "Brick Red",
        "--inner-border-color",
        "#123456",
        "--outer-border-width",
        "2",
        "--inner-border-width",
        "1",
        "--border-inset",
        "36",
        "--border-gap",
        "4",
    )
    root = check_svg(text)
    outer = by_id(root, "background-outer-border")
    inner = by_id(root, "background-inner-border")
    assert (outer.get("stroke"), outer.get("stroke-width"), outer.get("x")) == (
        "#9e3b2b",
        "2",
        "36",
    )
    assert (inner.get("stroke"), inner.get("stroke-width"), inner.get("x")) == (
        "#123456",
        "1",
        "40",
    )


def test_zero_width_leaves_a_border_out(run_cli: RunCli, tmp_path: Path) -> None:
    root = check_svg(
        generate(run_cli, tmp_path, "--outer-border-width", "0", "--inner-border-width", "0")
    )
    assert with_class(root, "border") == []


def test_speckles_are_snowflake_copies(run_cli: RunCli, tmp_path: Path) -> None:
    root = check_svg(generate(run_cli, tmp_path))
    # One snowflake, in <defs>, so it isn't drawn on its own.
    defs = by_id(root, "background-defs")
    assert by_id(defs, "speckle").get("class") == "snowflake snowflake-diamond"
    speckles = by_id(root, "background-speckles")
    assert speckles.get("opacity") == "0.62"
    uses = list(speckles.iter(f"{{{SVG_NS}}}use"))
    assert len(uses) == len(SPECKLES)
    assert {node.get(XLINK_HREF) for node in uses} == {"#speckle"}
    # Each copy is centered on the 2026 card's speckle position, at its relative size.
    for node, (x, y, relative) in zip(uses, SPECKLES, strict=True):
        match = TRANSLATE_SCALE.fullmatch(node.get("transform", ""))
        assert match is not None
        offset_x, offset_y, scale = (float(value) for value in match.groups())
        assert scale == pytest.approx(8 * relative / 100, abs=1e-3)
        assert offset_x + 50 * scale == pytest.approx(x, abs=1e-2)
        assert offset_y + 50 * scale == pytest.approx(y, abs=1e-2)


def test_speckle_options(run_cli: RunCli, tmp_path: Path) -> None:
    text = generate(
        run_cli,
        tmp_path,
        "--speckle-style",
        "fern",
        "--speckle-color",
        "Pine Green",
        "--speckle-opacity",
        "1",
        "--speckle-size",
        "20",
    )
    root = check_svg(text)
    speckle = by_id(root, "speckle")
    assert (speckle.get("class"), speckle.get("stroke")) == ("snowflake snowflake-fern", "#254b3a")
    assert by_id(root, "background-speckles").get("opacity") == "1"
    first = TRANSLATE_SCALE.fullmatch(by_id(root, "background-speckle-1").get("transform", ""))
    assert first is not None
    assert first.group(3) == "0.24"


def test_no_speckles(run_cli: RunCli, tmp_path: Path) -> None:
    root = check_svg(generate(run_cli, tmp_path, "--no-speckles"))
    assert with_class(root, "speckles") == []
    assert with_class(root, "snowflake") == []


def test_flat_colors_and_custom_size(run_cli: RunCli, tmp_path: Path) -> None:
    text = generate(
        run_cli,
        tmp_path,
        "--width",
        "504",
        "--height",
        "360",
        "--bleed",
        "0",
        "--top-color",
        "Olive Leaf",
        "--bottom-color",
        "olive leaf",
    )
    root = check_svg(text)
    assert root.get("viewBox") == "0 0 504 360"
    assert [stop.get("stop-color") for stop in with_class(root, "gradient-stop")] == [
        "#64732f",
        "#64732f",
    ]
    # Speckles move with the page: the first is 48/360 of the way across.
    first = TRANSLATE_SCALE.fullmatch(by_id(root, "background-speckle-1").get("transform", ""))
    assert first is not None
    assert float(first.group(1)) + 50 * float(first.group(3)) == pytest.approx(48 / 360 * 504)


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"width": 0}, "width and height must be more than zero"),
        ({"bleed": -1}, "bleed can't be negative"),
        ({"outer_border_width": -1}, "outer border width can't be negative"),
        ({"border_gap": -1}, "border gap can't be negative"),
        ({"speckle_opacity": 1.5}, "opacity must be between 0 and 1"),
        ({"speckle_size": 0}, "speckle size must be more than zero"),
        ({"border_inset": 180}, "borders don't fit"),
    ],
)
def test_invalid_options(options: dict[str, float], message: str) -> None:
    with pytest.raises(ChristmasCardsError, match=message):
        background_document(**options)  # type: ignore[arg-type]


def test_speckle_size_ignored_without_speckles() -> None:
    background_document(speckles=False, speckle_size=0)


def test_to_standard_output(run_cli: RunCli, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_cli(["svg", "background", "-"]) is None
    captured = capsys.readouterr()
    check_svg(captured.out)
    assert captured.err == "Wrote a 360 by 504 pt background to standard output\n"
