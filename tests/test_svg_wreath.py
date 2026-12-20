"""Tests for ``xmascards svg wreath``."""

import math
import re
from pathlib import Path

import pytest

from christmas_cards.artwork import SVG_NS
from christmas_cards.artwork.wreath import wreath_document
from christmas_cards.errors import ChristmasCardsError
from tests.conftest import RunCli
from tests.svg_checks import XLINK_HREF, by_id, check_svg, with_class

USE = f"{{{SVG_NS}}}use"
TRANSLATE_SCALE = re.compile(r"translate\((\S+) (\S+)\) scale\((\S+)\)")


def generate(run_cli: RunCli, tmp_path: Path, *options: str) -> str:
    run_cli(["svg", "wreath", "wreath.svg", *options])
    return (tmp_path / "wreath.svg").read_text(encoding="utf-8")


def copies_of(root_text: str, href: str) -> list[str]:
    """The transforms of every ``<use>`` copy of ``href``."""
    root = check_svg(root_text)
    return [node.get("transform", "") for node in root.iter(USE) if node.get(XLINK_HREF) == href]


def test_default_wreath(run_cli: RunCli, tmp_path: Path) -> None:
    assert run_cli(["svg", "wreath"]) == "Wrote a wreath and frame to wreath.svg"
    root = check_svg((tmp_path / "wreath.svg").read_text(encoding="utf-8"))
    assert root.get("viewBox") == "-114 -114 228 228"
    ring = by_id(root, "wreath-ring")
    # 185 outside, 151 inside: the middle of the ring is 84 from the center, and it's 17 wide.
    assert (ring.get("r"), ring.get("stroke-width"), ring.get("stroke")) == ("84", "17", "#254b3a")


def test_ring_from_diameters(run_cli: RunCli, tmp_path: Path) -> None:
    text = generate(
        run_cli,
        tmp_path,
        "--outer-diameter",
        "300",
        "--inner-diameter",
        "240",
        "--frame-size",
        "300",
    )
    root = check_svg(text)
    ring = by_id(root, "wreath-ring")
    assert (ring.get("r"), ring.get("stroke-width")) == ("135", "30")
    assert by_id(root, "wreath-ring-highlight").get("r") == "135"


def test_frame_has_a_round_hole(run_cli: RunCli, tmp_path: Path) -> None:
    root = check_svg(generate(run_cli, tmp_path, "--frame-color", "Warm Cream"))
    frame = by_id(root, "wreath-frame")
    assert frame.get("fill") == "#fbf7ed"
    assert frame.get("fill-rule") == "evenodd"
    # A 226-point square, and a hole as wide as the middle of the ring (radius 84).
    assert frame.get("d") == (
        "M-113,-113 H113 V113 H-113 Z M-84,0 a84,84 0 1,0 168,0 a84,84 0 1,0 -168,0 Z"
    )
    # The frame is drawn first, under the wreath.
    assert list(root)[1] is frame


def test_frame_size_sets_the_drawing_size(run_cli: RunCli, tmp_path: Path) -> None:
    root = check_svg(generate(run_cli, tmp_path, "--frame-size", "400"))
    assert (root.get("width"), root.get("viewBox")) == ("400pt", "-200 -200 400 400")


def test_no_frame(run_cli: RunCli, tmp_path: Path) -> None:
    message = run_cli(["svg", "wreath", "wreath.svg", "--no-frame", "--frame-size", "1"])
    assert message == "Wrote a wreath to wreath.svg"
    root = check_svg((tmp_path / "wreath.svg").read_text(encoding="utf-8"))
    assert with_class(root, "wreath-frame") == []


def test_sprays_are_rotated_copies(run_cli: RunCli, tmp_path: Path) -> None:
    text = generate(run_cli, tmp_path, "--sprays", "6")
    assert copies_of(text, "#wreath-spray-dark") == [f"rotate({a})" for a in range(0, 360, 60)]
    assert copies_of(text, "#wreath-spray-light") == [f"rotate({a})" for a in range(30, 360, 60)]


def test_berries_sit_between_the_ornaments(run_cli: RunCli, tmp_path: Path) -> None:
    text = generate(run_cli, tmp_path)
    assert copies_of(text, "#wreath-berries") == [
        f"rotate({a}) translate(0 -84)" for a in (45, 135, 225, 315)
    ]
    root = check_svg(text)
    berries = by_id(root, "wreath-berries")
    assert (berries.get("fill"), len(with_class(berries, "wreath-berry"))) == ("#9e3b2b", 2)


def test_ornaments_are_moved_not_rotated(run_cli: RunCli, tmp_path: Path) -> None:
    text = generate(run_cli, tmp_path, "--ornaments", "3")
    transforms = copies_of(text, "#wreath-ornament")
    assert len(transforms) == 3
    distance = 84 + 17 * 0.3
    for index, transform in enumerate(transforms):
        match = TRANSLATE_SCALE.fullmatch(transform)
        assert match is not None, transform
        x, y, _ = (float(value) for value in match.groups())
        angle = math.radians(120 * index)
        assert x == pytest.approx(distance * math.sin(angle), abs=1e-3)
        assert y == pytest.approx(-distance * math.cos(angle), abs=1e-3)
    # The top ball is the biggest.
    scales = [float(TRANSLATE_SCALE.fullmatch(t).group(3)) for t in transforms]  # type: ignore[union-attr]
    assert scales[0] == max(scales)


def test_ornament_colors(run_cli: RunCli, tmp_path: Path) -> None:
    root = check_svg(
        generate(
            run_cli, tmp_path, "--ornament-color-1", "#c0c0c0", "--ornament-color-2", "Ochre Gold"
        )
    )
    assert by_id(root, "wreath-gold-dark").get("stop-color") == "#c0c0c0"
    assert by_id(root, "wreath-ornament").get("fill") == "url(#wreath-gold)"
    assert by_id(root, "wreath-berries").get("fill") == "#bd9144"


def test_green_colors(run_cli: RunCli, tmp_path: Path) -> None:
    root = check_svg(
        generate(run_cli, tmp_path, "--ring-color", "Olive Leaf", "--needle-color", "#000000")
    )
    assert by_id(root, "wreath-ring").get("stroke") == "#64732f"
    assert by_id(root, "wreath-spray-dark").get("stroke") == "#000000"


def test_counts_of_zero_leave_parts_out(run_cli: RunCli, tmp_path: Path) -> None:
    root = check_svg(
        generate(run_cli, tmp_path, "--sprays", "0", "--ornaments", "0", "--berry-clusters", "0")
    )
    assert list(root.iter(USE)) == []
    assert with_class(root, "wreath-spray") == []
    assert with_class(root, "wreath-berries") == []
    assert with_class(root, "wreath-ornament") == []


def test_needles_scale_with_the_ring(run_cli: RunCli, tmp_path: Path) -> None:
    thin = check_svg(
        generate(run_cli, tmp_path, "--outer-diameter", "185", "--inner-diameter", "168")
    )
    assert by_id(thin, "wreath-spray-dark").get("stroke-width") == "1.1"


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"inner_diameter": 200}, "less than the outer diameter"),
        ({"inner_diameter": 0}, "more than zero"),
        ({"sprays": -1}, "can't be negative"),
        ({"frame_size": 100}, "at least 168 points"),
    ],
)
def test_invalid_options(options: dict[str, float], message: str) -> None:
    with pytest.raises(ChristmasCardsError, match=message):
        wreath_document(**options)  # type: ignore[arg-type]


def test_to_standard_output(run_cli: RunCli, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_cli(["svg", "wreath", "-"]) is None
    captured = capsys.readouterr()
    check_svg(captured.out)
    assert captured.err == "Wrote a wreath and frame to standard output\n"
