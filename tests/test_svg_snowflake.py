"""Tests for ``xmascards svg snowflake``."""

from pathlib import Path

import pytest

from christmas_cards.artwork import SVG_NS
from christmas_cards.artwork.snowflake import STYLES, snowflake_document, snowflake_group
from christmas_cards.errors import ChristmasCardsError
from tests.conftest import RunCli
from tests.svg_checks import XLINK_HREF, by_id, check_svg, with_class

USE = f"{{{SVG_NS}}}use"


def arm_angles(root_text: str) -> list[str]:
    """The rotation of every arm copy, in document order."""
    root = check_svg(root_text)
    return [node.get("transform", "") for node in root.iter(USE)]


@pytest.mark.parametrize("style", sorted(STYLES))
def test_every_style(run_cli: RunCli, tmp_path: Path, style: str) -> None:
    message = run_cli(["svg", "snowflake", "flake.svg", "--style", style])
    assert message == f"Wrote a snowflake ({style}) to flake.svg"
    root = check_svg((tmp_path / "flake.svg").read_text(encoding="utf-8"))
    flake = by_id(root, "snowflake")
    assert flake.get("class") == f"snowflake snowflake-{style}"
    assert flake.get("stroke") == "#bd9144"
    expected = STYLES[style].arms
    # The drawn arm(s) plus the copies make one arm per position.
    assert len(with_class(root, "snowflake-arm")) + len(list(root.iter(USE))) == expected


def test_six_arms_are_sixty_degrees_apart(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["svg", "snowflake", "flake.svg", "--style", "arrow"])
    angles = arm_angles((tmp_path / "flake.svg").read_text(encoding="utf-8"))
    assert angles == [f"rotate({angle} 50 50)" for angle in (60, 120, 180, 240, 300)]


def test_arm_count_sets_the_rotation_step(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["svg", "snowflake", "flake.svg", "--style", "fern", "--arms", "5"])
    angles = arm_angles((tmp_path / "flake.svg").read_text(encoding="utf-8"))
    assert angles == [f"rotate({angle} 50 50)" for angle in (72, 144, 216, 288)]


def test_alternating_arms(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["svg", "snowflake", "flake.svg", "--style", "crossbar"])
    root = check_svg((tmp_path / "flake.svg").read_text(encoding="utf-8"))
    # The short arm is drawn already turned to the second position.
    assert by_id(root, "snowflake-arm-alternate").get("transform") == "rotate(45 50 50)"
    copies = [(node.get(XLINK_HREF), node.get("transform")) for node in root.iter(USE)]
    assert copies == [
        ("#snowflake-arm", "rotate(90 50 50)"),
        ("#snowflake-arm-alternate", "rotate(90 50 50)"),
        ("#snowflake-arm", "rotate(180 50 50)"),
        ("#snowflake-arm-alternate", "rotate(180 50 50)"),
        ("#snowflake-arm", "rotate(270 50 50)"),
        ("#snowflake-arm-alternate", "rotate(270 50 50)"),
    ]


def test_alternating_style_needs_even_arms(run_cli: RunCli) -> None:
    with pytest.raises(ChristmasCardsError, match="even number of arms"):
        run_cli(["svg", "snowflake", "flake.svg", "--style", "crossbar", "--arms", "5"])


def test_hexagon_center_has_a_corner_per_arm(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["svg", "snowflake", "flake.svg", "--style", "hexagon", "--arms", "8"])
    root = check_svg((tmp_path / "flake.svg").read_text(encoding="utf-8"))
    points = by_id(root, "snowflake-center").get("points", "").split()
    assert len(points) == 8
    assert points[0] == "50,34"


def test_hexagon_center_left_out_below_three_arms() -> None:
    group = snowflake_group(None, "s", style="hexagon", arms=2)
    assert group.find("polygon") is None


def test_color_and_stroke(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["svg", "snowflake", "flake.svg", "--color", "Brick Red", "--stroke-width", "4.25"])
    root = check_svg((tmp_path / "flake.svg").read_text(encoding="utf-8"))
    flake = by_id(root, "snowflake")
    assert flake.get("stroke") == "#9e3b2b"
    assert flake.get("stroke-width") == "4.25"
    # The diamond style's center dot is filled with the same color.
    assert by_id(root, "snowflake-center").get("fill") == "#9e3b2b"


def test_custom_arm(run_cli: RunCli, tmp_path: Path) -> None:
    arm = '<g class="mine"><line x1="50" y1="50" x2="50" y2="12"/><circle id="tip" r="3"/></g>'
    message = run_cli(
        ["svg", "snowflake", "flake.svg", "--style", "arrow", "--arms", "4", "--arm", arm]
    )
    assert message == "Wrote a snowflake (custom) to flake.svg"
    root = check_svg((tmp_path / "flake.svg").read_text(encoding="utf-8"))
    assert by_id(root, "snowflake").get("class") == "snowflake snowflake-custom"
    custom = by_id(root, "snowflake-arm")
    assert custom.get("class") == "snowflake-arm mine"
    # Parts without an id are given one; the user's own id is kept.
    assert [child.get("id") for child in custom] == ["snowflake-arm-part-1", "tip"]
    assert len(list(root.iter(USE))) == 3


def test_custom_arm_without_group_is_wrapped() -> None:
    group = snowflake_group(None, "s", arm='<line x1="50" y1="50" x2="50" y2="0"/>', arms=3)
    arm = group.find("g")
    assert arm is not None
    assert arm.get("id") == "s-arm"
    assert [child.tag for child in arm] == ["line"]


def test_custom_arm_replaces_alternating_arms() -> None:
    group = snowflake_group(None, "s", style="crossbar", arms=5, arm="<line/>")
    assert group.find("g[@id='s-arm-alternate']") is None


def test_custom_arm_must_be_valid(run_cli: RunCli) -> None:
    with pytest.raises(ChristmasCardsError, match="The arm is not valid SVG markup"):
        run_cli(["svg", "snowflake", "flake.svg", "--arm", "<g>"])


def test_size(run_cli: RunCli, tmp_path: Path) -> None:
    run_cli(["svg", "snowflake", "flake.svg", "--size", "36"])
    root = check_svg((tmp_path / "flake.svg").read_text(encoding="utf-8"))
    assert (root.get("width"), root.get("height"), root.get("viewBox")) == (
        "36pt",
        "36pt",
        "0 0 100 100",
    )


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"size": 0}, "size must be more than zero"),
        ({"arms": 0}, "at least one arm"),
        ({"stroke_width": 0}, "stroke width must be more than zero"),
        ({"style": "sparkly"}, "Unknown snowflake style"),
    ],
)
def test_invalid_options(options: dict[str, object], message: str) -> None:
    with pytest.raises(ChristmasCardsError, match=message):
        snowflake_document(**options)  # type: ignore[arg-type]


def test_unknown_color(run_cli: RunCli) -> None:
    with pytest.raises(ChristmasCardsError, match="Unknown color 'purple'"):
        run_cli(["svg", "snowflake", "flake.svg", "--color", "purple"])


def test_to_standard_output(
    run_cli: RunCli, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["svg", "snowflake", "-"]) is None
    captured = capsys.readouterr()
    check_svg(captured.out)
    assert captured.err == "Wrote a snowflake (diamond) to standard output\n"
    assert list(tmp_path.iterdir()) == []
