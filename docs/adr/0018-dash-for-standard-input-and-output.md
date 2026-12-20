# 0018. Accept `-` for standard input and output on file arguments

- **Status:** Proposed
- **Date:** 2026-12-19

## Context

Every command reads and writes named files. Printing meant two steps, writing a PDF and
then passing it to `lp`, and piping a command into `lp` printed its status message instead
of the PDF. Most Unix tools read standard input or write standard output when given `-`
as a file name, so commands can be chained without leaving files behind.

## Decision

- We will type every CSV and PDF path argument as cyclopts'
  [`StdioPath`](https://cyclopts.readthedocs.io/), a `Path` subclass whose `open()` returns
  standard input or standard output for `-`. That covers `geocode csv`, `labels prepare`,
  `labels print`, `labels template` and `labels return-address`. The library code in
  `labels.py` keeps calling `path.open()` and doesn't need to know about `-`.
- When a command writes to standard output, its status message, including warnings such as
  the address checks from `labels prepare`, goes to standard error instead, so it stays out
  of the data (`christmas_cards.streams.report`).
- `StdioPath` is added to ruff's `extend-immutable-calls`, since as a `Path` subclass it is
  as safe a default argument as `Path`.

So this works:

```sh
xmascards labels prepare - - < Geocoded_Addresses.csv | xmascards labels print - - | lp
```

## Alternatives considered

- **Our own `-` handling around `Path`.** It worked, but cyclopts already provides it,
  including telling apart `-` (a value) from an option.
- **A `--stdout` flag.** Less familiar than `-`, and it doesn't cover input.
- **Write to standard output when it isn't a terminal.** Too surprising: a redirected
  command would stop writing the file it names.

## Consequences

- Commands can be chained, and a PDF can go straight to `lp`.
- A file literally named `-` needs a path such as `/full/path/-`. `./-` doesn't work,
  because `Path` normalizes it to `-`.
- `geocode sheet` and `google setup` have no file arguments, so this doesn't apply to them.
