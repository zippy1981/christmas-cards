# 0020. Print over IPP to a printer URI, as Apple raster

- **Status:** Proposed
- **Date:** 2026-12-20

## Context

[ADR 0019](0019-print-directly-from-the-cli.md) prints on Windows by drawing each page
through the Windows printing API. On a Windows machine whose MFC-L2740DW queue uses the
generic **Microsoft IPP Class Driver** (what Windows installs on its own), test prints
came out at about **96%** size. 96% is 2448/2550: the printable width over the paper
width at 300 dpi, so the whole page was fitted inside the printer's 4.32 mm margins. The
driver offers only 300 dpi, and it sends `print-scaling=auto`, even though its own
"Scaling" setting defaults to "None".

Raw IPP jobs sent from the same Windows machine, with no driver, showed the printer
itself is fine. Apple raster (URF) at 300 and 600 dpi with `print-scaling=none` printed
at full size. URF at 200 dpi printed at about 97.5%, the firmware bug the Linux setup
already works around. URF at 300 dpi with `print-scaling=auto` also printed at full size,
so the shrink comes from the driver path, not from "auto" alone.

ADR 0019 turned down sending jobs over IPP because it meant writing a URF or PWG raster
encoder. URF's encoding is a few dozen lines of PackBits, and the test prints proved it
works.

## Decision

- A printer given as an `ipp://` or `ipps://` URI, in `--printer` or the `label_printer`
  setting, gets the job directly: `christmas_cards.ipp` renders each page with pypdfium2
  to 8-bit grayscale, encodes it as URF, and sends one IPP Print-Job with
  `document-format=image/urf`, `print-scaling=none` and, for Letter pages,
  `media=na_letter_8.5x11in`. This works the same on every OS, using only the standard
  library for HTTP and IPP.
- The resolution is read from the printer's `urf-supported` (`RS200-300-600`): 600 dpi
  if offered, else the highest. Never 200 dpi when anything higher is offered. A printer
  that doesn't accept `image/urf` is refused with a message to use its queue name instead.
- A busy printer (`server-error-busy`, which the MFC-L2740DW returns while it prints
  another job) is retried every 5 seconds, for up to 5 minutes.
- A queue name still goes through `lp` or the Windows printing API as before. When the
  Windows queue uses the Microsoft IPP Class Driver, the result says it prints about 4%
  small and suggests giving the printer's URI instead.
- pypdfium2 becomes a dependency on every OS, not just Windows.

## Alternatives considered

- **Force actual size through the Windows driver** with a print ticket or DEVMODE. The
  driver's Scaling setting is already "None" and the job still goes out as
  `print-scaling=auto`, so there's no known setting that works. Finding out would mean
  more test prints against an undocumented driver.
- **Enlarge the page by 2550/2448 before handing it to the driver.** It cancels the
  shrink only for this printer's margins and this driver's behavior, and breaks silently
  if either changes.
- **PWG raster instead of URF.** Equally standard, but its 1796-byte page header has many
  more fields to get right, and the MFC-L2740DW accepts PWG raster only at 300 dpi.
- **Install Brother's own Windows driver.** Works for one machine but has to be done by
  hand on every one, and isn't something the CLI can rely on.

## Consequences

- `--printer ipp://192.168.1.5/ipp/print` prints at actual size and 600 dpi from Windows,
  Linux or macOS, with no CUPS queue or driver to set up.
- The CLI now needs a network path to the printer (port 631), and its address. A Windows
  WSD port doesn't expose one.
- It only works with printers that accept URF (AirPrint printers). Others keep using a
  queue name.
- A Letter page at 600 dpi is a 33 MB bitmap before encoding; the label outlines compress
  to well under 1 MB.
