"""Tests for treating ``-`` as standard input or output."""

import csv
import io
import json
from pathlib import Path

import pytest

from christmas_cards import streams
from tests.conftest import FeedStdin, RunCli
from tests.test_labels import write_geocoded


def test_is_stdio() -> None:
    assert streams.is_stdio(Path("-"))
    assert not streams.is_stdio(Path("labels.csv"))


def test_describe() -> None:
    assert streams.describe(Path("-")) == "standard output"
    assert streams.describe(Path("labels.csv")) == "labels.csv"


def test_report_to_stdout_when_writing_a_file(capsys: pytest.CaptureFixture[str]) -> None:
    assert streams.report("done", Path("out.pdf")) == "done"
    assert capsys.readouterr().err == ""


def test_report_to_stderr_when_writing_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    assert streams.report("done", Path("-")) is None
    assert capsys.readouterr().err == "done\n"


@pytest.mark.parametrize(
    "argv",
    [
        ["labels", "template", "-"],
        ["labels", "return-address", "-", "--address", "Me\n1 Main St"],
    ],
)
def test_pdf_to_stdout(
    run_cli: RunCli, tmp_path: Path, capsysbinary: pytest.CaptureFixture[bytes], argv: list[str]
) -> None:
    assert run_cli(argv) is None
    captured = capsysbinary.readouterr()
    assert captured.out.startswith(b"%PDF")
    assert captured.out.rstrip().endswith(b"%%EOF")
    assert b"Wrote" in captured.err
    assert list(tmp_path.iterdir()) == []


def test_prepare_and_print_pipeline(
    run_cli: RunCli,
    tmp_path: Path,
    feed_stdin: FeedStdin,
    capsysbinary: pytest.CaptureFixture[bytes],
) -> None:
    write_geocoded(tmp_path / "geocoded.csv", 2)
    feed_stdin((tmp_path / "geocoded.csv").read_bytes())
    assert run_cli(["labels", "prepare", "-", "-"]) is None
    captured = capsysbinary.readouterr()
    assert captured.err == b"Wrote 2 addresses to standard output\n"
    rows = list(csv.DictReader(io.StringIO(captured.out.decode())))
    assert [row["First Name"] for row in rows] == ["Person0", "Person1"]

    feed_stdin(captured.out)
    assert run_cli(["labels", "print", "-", "-"]) is None
    captured = capsysbinary.readouterr()
    assert captured.out.startswith(b"%PDF")
    assert captured.err == b"Wrote 2 labels to standard output\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["geocoded.csv"]


def test_geocode_csv_stdin_to_stdout(
    run_cli: RunCli,
    feed_stdin: FeedStdin,
    capsysbinary: pytest.CaptureFixture[bytes],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DYNACONF_AZURE_MAP_KEY", "key")
    monkeypatch.setattr(
        "christmas_cards.commands.geocode.geocode_rows",
        lambda rows, key, osm_delay: ({**row, "Azure Address": json.dumps({})} for row in rows),
    )
    # A byte-order mark, as Excel writes, is dropped from the first column name.
    feed_stdin("\ufeffFirst Name,Last Name,Address\r\nA,B,1 Main St\r\n".encode())
    assert run_cli(["geocode", "csv", "-", "-"]) is None
    captured = capsysbinary.readouterr()
    rows = list(csv.DictReader(io.StringIO(captured.out.decode())))
    assert rows[0]["First Name"] == "A"
    assert captured.err == b"Geocoded addresses saved to standard output\n"


def test_geocode_csv_stdin_without_address(
    run_cli: RunCli, feed_stdin: FeedStdin, monkeypatch: pytest.MonkeyPatch
) -> None:
    from christmas_cards.errors import ChristmasCardsError

    monkeypatch.setenv("DYNACONF_AZURE_MAP_KEY", "key")
    feed_stdin(b"First Name\r\nA\r\n")
    with pytest.raises(ChristmasCardsError, match="Standard input has no 'Address' column"):
        run_cli(["geocode", "csv", "-", "-"])
