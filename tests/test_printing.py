"""Tests for sending label PDFs straight to a printer."""

import shutil
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from christmas_cards import labels, printing
from christmas_cards.errors import ChristmasCardsError
from tests.conftest import RunCli

# --- page lists ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pages", "expected"),
    [(None, [0, 1, 2, 3]), ("1", [0]), ("2-4", [1, 2, 3]), ("1, 3-9", [0, 2, 3])],
)
def test_page_indexes(pages: str | None, expected: list[int]) -> None:
    assert printing.page_indexes(pages, 4) == expected


def test_page_indexes_none_exist() -> None:
    with pytest.raises(ChristmasCardsError, match="has 4 pages"):
        printing.page_indexes("7-9", 4)


@pytest.mark.parametrize("pages", ["", "one", "1-", "-2", "1;2"])
def test_check_pages_rejects(pages: str) -> None:
    with pytest.raises(ChristmasCardsError, match="Pages must look like"):
        printing.check_pages(pages)


# --- lp ----------------------------------------------------------------------------------


class FakeRun:
    """Stands in for ``subprocess.run``, recording the command."""

    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.result = (returncode, stdout, stderr)
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.commands.append(command)
        code, out, err = self.result
        return subprocess.CompletedProcess(command, code, out, err)


@pytest.fixture
def fake_lp(monkeypatch: pytest.MonkeyPatch) -> FakeRun:
    run = FakeRun(stdout="request id is MFCL2740DW-20 (1 file(s))\n")
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(sys, "platform", "linux")
    return run


def test_lp_command(fake_lp: FakeRun) -> None:
    job = printing.print_pdf(Path("labels.pdf"), "MFCL2740DW", "1-2")
    assert job == "request id is MFCL2740DW-20 (1 file(s))"
    assert fake_lp.commands == [
        [
            "/usr/bin/lp",
            "-d",
            "MFCL2740DW",
            "-o",
            "print-scaling=none",
            "-o",
            "print-quality=5",
            "-P",
            "1-2",
            "-t",
            "xmascards labels",
            "--",
            "labels.pdf",
        ]
    ]


def test_lp_default_printer_all_pages(fake_lp: FakeRun) -> None:
    printing.print_pdf(Path("labels.pdf"))
    assert "-d" not in fake_lp.commands[0]
    assert "-P" not in fake_lp.commands[0]


def test_lp_failure(fake_lp: FakeRun) -> None:
    fake_lp.result = (1, "", "lp: The printer or class does not exist.\n")
    with pytest.raises(ChristmasCardsError, match="lp failed: lp: The printer or class"):
        printing.print_pdf(Path("labels.pdf"), "nope")


def test_lp_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(ChristmasCardsError, match="lp was not found"):
        printing.print_with_lp(Path("labels.pdf"), None, None)


# --- Windows -------------------------------------------------------------------------------


class FakeDC:
    """The parts of a pywin32 printer device context the printing code uses."""

    def __init__(self, log: list[Any]) -> None:
        self.log = log

    def CreatePrinterDC(self, name: str) -> None:
        self.log.append(("printer", name))

    def GetDeviceCaps(self, index: int) -> int:
        return {
            printing.LOGPIXELSX: 600,
            printing.LOGPIXELSY: 600,
            printing.PHYSICALOFFSETX: 100,
            printing.PHYSICALOFFSETY: 102,
        }[index]

    def StartDoc(self, name: str) -> None:
        self.log.append(("doc", name))

    def StartPage(self) -> None:
        self.log.append("page")

    def GetHandleOutput(self) -> int:
        return 1234

    def EndPage(self) -> None:
        self.log.append("end page")

    def EndDoc(self) -> None:
        self.log.append("end doc")

    def DeleteDC(self) -> None:
        self.log.append("deleted")


@pytest.fixture
def fake_win32(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Install fake win32print and win32ui modules; return the log of calls."""
    log: list[Any] = []
    win32print = types.ModuleType("win32print")
    win32print.GetDefaultPrinter = lambda: "Default Printer"  # type: ignore[attr-defined]
    win32print.OpenPrinter = lambda name: name  # type: ignore[attr-defined]
    win32print.GetPrinter = lambda handle, level: {  # type: ignore[attr-defined]
        "pDriverName": "Brother Laser Type1 Class Driver"
    }
    win32print.ClosePrinter = lambda handle: None  # type: ignore[attr-defined]
    win32ui = types.ModuleType("win32ui")
    win32ui.CreateDC = lambda: FakeDC(log)  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "win32print", win32print)
    monkeypatch.setitem(sys.modules, "win32ui", win32ui)
    return log


def test_windows_prints_each_page_at_paper_corner(fake_win32: list[Any], tmp_path: Path) -> None:
    pdf = tmp_path / "t.pdf"
    labels.create_return_address_labels("Me", pdf)
    drawn: list[tuple[int, tuple[int, int], tuple[int, int, int, int]]] = []

    def draw(hdc: int, image: Any, box: tuple[int, int, int, int]) -> None:
        drawn.append((hdc, image.size, box))

    result = printing.print_with_windows(pdf, None, None, draw=draw)
    assert result == "Sent 1 pages to Default Printer at 600 dpi"
    # A Letter page at 600 dpi (pdfium may round the bitmap up a pixel), shifted back by the
    # unprintable margin so it lands on the paper's corner instead of being shrunk to fit.
    [(hdc, (width, height), box)] = drawn
    assert (hdc, box) == (1234, (-100, -102, 5000, 6498))
    assert width == pytest.approx(5100, abs=1)
    assert height == pytest.approx(6600, abs=1)
    assert fake_win32 == [
        ("printer", "Default Printer"),
        ("doc", "xmascards labels"),
        "page",
        "end page",
        "end doc",
        "deleted",
    ]


def test_windows_named_printer_and_pages(fake_win32: list[Any], tmp_path: Path) -> None:
    pdf = tmp_path / "t.pdf"
    labels.create_template(pdf)
    result = printing.print_with_windows(pdf, "Brother", "1", draw=lambda *args: None)
    assert result == "Sent 1 pages to Brother at 600 dpi"
    assert fake_win32[0] == ("printer", "Brother")


def test_windows_warns_about_ipp_class_driver(
    fake_win32: list[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf = tmp_path / "t.pdf"
    labels.create_template(pdf)
    win32print = sys.modules["win32print"]
    monkeypatch.setattr(
        win32print, "GetPrinter", lambda handle, level: {"pDriverName": printing.IPP_CLASS_DRIVER}
    )
    result = printing.print_with_windows(pdf, "Brother", None, draw=lambda *args: None)
    assert result.startswith("Sent 1 pages to Brother at 600 dpi. Warning: the Microsoft IPP")
    assert "--printer ipp://" in result


def test_driver_name_unknown() -> None:
    win32print = types.ModuleType("win32print")  # no OpenPrinter at all
    assert printing.driver_name(win32print, "P") == ""


def test_windows_without_pywin32(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "win32print", None)
    with pytest.raises(ChristmasCardsError, match=r"needs pypdfium2 and pywin32 \(win32print"):
        printing.print_with_windows(Path("t.pdf"), None, None)


def test_print_pdf_uses_windows_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[Path, str | None, str | None]] = []

    def fake_windows(*args: Any) -> str:
        calls.append(args)
        return "sent"

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(printing, "print_with_windows", fake_windows)
    assert printing.print_pdf(Path("t.pdf"), "P", "2") == "sent"
    assert calls == [(Path("t.pdf"), "P", "2")]


# --- the commands ----------------------------------------------------------------------------


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[tuple[bytes, str | None, str | None]]:
    """Capture what the commands send to the printer, instead of printing."""
    jobs: list[tuple[bytes, str | None, str | None]] = []

    def fake_print(pdf: Path, printer: str | None = None, pages: str | None = None) -> str:
        jobs.append((pdf.read_bytes(), printer, pages))
        return "request id is P-1"

    monkeypatch.setattr(printing, "print_pdf", fake_print)
    return jobs


def test_template_send_writes_no_file(
    run_cli: RunCli, tmp_path: Path, sent: list[tuple[bytes, str | None, str | None]]
) -> None:
    result = run_cli(["labels", "template", "--send"])
    assert result == "Sent the label template to the default printer (request id is P-1)"
    assert sent[0][0].startswith(b"%PDF")
    assert sent[0][1:] == (None, None)
    assert list(tmp_path.iterdir()) == []


def test_print_to_named_printer_and_file(
    run_cli: RunCli, tmp_path: Path, sent: list[tuple[bytes, str | None, str | None]]
) -> None:
    from tests.test_labels import write_geocoded

    write_geocoded(tmp_path / "Geocoded_Addresses.csv", 31)
    run_cli(["labels", "prepare"])
    result = run_cli(
        ["labels", "print", "labels.csv", "copy.pdf", "--printer", "MFCL2740DW", "--pages", "2"]
    )
    assert result == ("Sent 31 labels to MFCL2740DW and wrote them to copy.pdf (request id is P-1)")
    assert sent[0][1:] == ("MFCL2740DW", "2")
    assert (tmp_path / "copy.pdf").read_bytes() == sent[0][0]


def test_return_address_send_uses_label_printer_setting(
    run_cli: RunCli, tmp_path: Path, sent: list[tuple[bytes, str | None, str | None]]
) -> None:
    (tmp_path / "settings.toml").write_text('label_printer = "Brother"\n')
    result = run_cli(["labels", "return-address", "--address", "Me", "--send"])
    assert result == "Sent return-address labels to Brother (request id is P-1)"
    assert sent[0][1] == "Brother"


def test_pages_needs_send(run_cli: RunCli) -> None:
    with pytest.raises(ChristmasCardsError, match="--pages only applies when printing"):
        run_cli(["labels", "template", "--pages", "1"])


def test_bad_pages_checked_before_rendering(run_cli: RunCli, tmp_path: Path) -> None:
    with pytest.raises(ChristmasCardsError, match="Pages must look like"):
        run_cli(["labels", "template", "--send", "--pages", "x"])
    assert list(tmp_path.iterdir()) == []
