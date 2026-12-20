# 0019. Print label PDFs directly, through lp or the Windows printing API

- **Status:** Proposed
- **Date:** 2026-12-19

## Context

Printing meant writing a PDF and passing it to `lp`, and remembering two options: actual
size (`print-scaling=none`), and 600 dpi (`print-quality=5`), because the MFC-L2740DW
prints CUPS's default 200 dpi raster about 2.5% small. Windows has no `lp`, and the printer
accepts only raster formats (URF and PWG raster), not PDF, so there's no simple way to
send it the PDF from Windows.

## Decision

- `labels print`, `labels template` and `labels return-address` take `--send` (print on
  `label_printer` from the settings, else the system default), `--printer NAME` (implies
  `--send`) and `--pages` (such as `1`, `2-4` or `1,3-5`). With `--send` no file is
  written unless an output path is given, in which case the PDF is also written there.
- On Linux and macOS, `christmas_cards.printing` runs
  `lp [-d NAME] -o print-scaling=none -o print-quality=5 [-P PAGES] -- FILE`, using only
  the standard library.
- On Windows, each page is rendered to a grayscale bitmap at the printer's resolution with
  [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) and drawn through the Windows
  printing API with [pywin32](https://github.com/mhammond/pywin32), shifted by the printer's
  unprintable margins so the page lands on the paper at actual size. Both packages are
  dependencies on Windows only (`sys_platform == 'win32'`). pypdfium2 is also a test
  dependency on every OS, so CI tests the rendering everywhere; the Windows API is faked in
  tests.

## Alternatives considered

- **Hand the PDF to the default PDF app with `ShellExecute("print")`.** No new
  dependencies, but it depends on whatever app is installed, can't choose actual size, and
  may open a window or scale the page to fit.
- **Send the PDF over IPP from Python.** It would work on every OS, but the printer doesn't
  accept PDF, so it would mean writing our own URF or PWG raster encoder.
- **Ghostscript or SumatraPDF on Windows.** Both work, but they're large external programs
  that users would have to install separately.

## Consequences

- One command prints labels at the right size on Linux and macOS.
- The Windows path can only be tested against fakes here; it needs a check on a real
  Windows machine. Every page is a full-resolution bitmap, which is large (about 34 MB per
  page at 600 dpi, grayscale) but fine for a few pages of labels.
- `print-quality=5` is sent to every queue. Queues that don't support it (such as one
  using Brother's own driver) ignore it.
