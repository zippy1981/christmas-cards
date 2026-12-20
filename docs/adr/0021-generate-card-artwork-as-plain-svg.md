# 0021. Generate card artwork as plain SVG that Scribus imports

- **Status:** Proposed
- **Date:** 2026-12-20

## Context

The 2026 card's artwork (background, wreath, snowflakes, divider) was drawn by chatbots and
tidied in Inkscape. Each piece had to be cut out of one big drawing by hand, the files were
full of `inkscape:` and `sodipodi:` markup, and positions were baked into absolute
coordinates, so changing the wreath's size or an ornament's color meant editing numbers by
hand. Next year's card should be able to regenerate them with different sizes and colors.

The artwork is laid out in Scribus. Testing Scribus 1.6.6's SVG importer (*File > Import >
Import Vector File*) showed:

- A `<use>` with only the SVG 2 `href` attribute is **dropped**. With `xlink:href` it is
  imported, including its `transform`.
- `<use>` of a `<symbol>` ignores the symbol's `viewBox`, so `width` and `height` don't resize
  the copy. A `<g>` in `<defs>` placed with `transform="translate(...) scale(...)"` works.
- Radial gradients on reused shapes, and rotations about a point, import correctly.
- Element `id`s become the Scribus object names.

## Decision

- We will add an `xmascards svg` command group that writes each piece of artwork as a
  standalone SVG file, built in Python with `xml.etree.ElementTree` (no new dependency).
- The files are plain SVG: no Inkscape or Sodipodi namespaces. **Every element has an `id`
  and a `class`**, so the pieces have readable names in Scribus and can be restyled.
- Repeated parts are drawn once and copied with `<use>` plus a `transform` (rotations for
  snowflake arms and wreath sprays, translations for ornaments and speckles). Each `<use>`
  carries **both `href` and `xlink:href`**, so it works in browsers and Inkscape as well as
  Scribus. Shapes reused at different sizes are `<g>` elements in `<defs>`, not `<symbol>`s.
- Lengths are points, Scribus's unit: a `viewBox` 360 wide is 5 inches.
- Colors come from a short named palette (`christmas_cards.palette`) shared by all commands,
  which also accept any hex color.
- Like the other commands, the output path accepts `-` for standard output (ADR 0018).

## Alternatives considered

- **Keep editing the chatbot SVGs in Inkscape.** Every change is manual, and the files fill
  up with editor markup.
- **An SVG library such as `svgwrite` or `drawsvg`.** The documents are small, and
  ElementTree gives full control over attribute names such as `xlink:href`.
- **Write Scribus objects into the `.sla` directly.** Ties the artwork to Scribus's file
  format; SVG can also be opened, checked and edited in any browser or editor.

## Consequences

- Artwork can be regenerated with different sizes and colors, and imported into Scribus as
  editable vectors.
- Tests can check the rules above (ids, classes, links) on every generated file.
- `href` without `xlink:href` must never be written. The tests check this.
- Placing an SVG in a Scribus *image frame* still rasterizes it at low resolution; the
  artwork should be imported with *Import Vector File*.
