# 0022. Start each year's card with `card init`, sized for the printer

- **Status:** Proposed
- **Date:** 2026-12-20

## Context

Each year's card was started by hand in Scribus, and each year was different: 6 by 4 inches
in 2023, 7 by 5 in 2024, and 5 by 7 portrait, two-sided, in 2026. The 2026 card was set up
at exactly 5 by 7 inches and exported as 1500 by 2100 pixel PNGs for Walgreens. The prints
came back cut 0.09 to 0.14 inch inside the design on every side. Walgreens' 5 by 7 card
template is 5.25 by 7.25 inches: it expects 0.125 inch of bleed on each side, and the
safe area is 0.25 inch inside the trim. A 5 by 7 upload was enlarged to fill the bleed and
then trimmed.

The background art was an SVG in a Scribus image frame, and Scribus warned about its
resolution. Testing Scribus 1.6.6 showed it turns an SVG in an image frame into a bitmap
with one pixel per pixel of the SVG's declared size, even when exporting at 300 dpi. A
5.25-inch SVG declared as `378pt` became a 378-pixel bitmap (72 dpi): a 1.2-point border
exported at 300 dpi was a 13-pixel blur that never reached its color. Declared as `1575px`
the bitmap was 1575 pixels wide (300 dpi) and the border was sharp.

## Decision

- `xmascards card init [YEAR]` will make `<year>/card/` with `background.svg` (from
  `xmascards svg background`) and `Christmas <year> Card.sla`, refusing to overwrite them
  without `--force`. The card goes in a `card` subfolder, as in 2026, leaving the year's
  folder for the address list and labels.
- The `.sla` is written with `xml.etree.ElementTree`: two pages (front and back), units in
  inches, and a color list of only the card palette (plus Scribus's Black, White and
  Registration).
- **The page is the upload size**: the card plus 0.125 inch of bleed on every side (5.25 by
  7.25 inches, `--landscape` for 7.25 by 5.25). Guides mark the trim line and the center,
  and the margins mark the safe area, 0.25 inch inside the trim. Exporting a page with
  *Save as Image* at 300 dpi gives the 1575 by 2175 pixel file to upload. We don't use
  Scribus's own bleed setting, because *Save as Image* exports only the page.
- Each page has the background in a locked, page-sized image frame on a locked
  `Background` layer, referencing `background.svg` by a relative path, so regenerating the
  SVG updates the card. An `Artwork` layer on top is the active layer.
- Because Scribus rasterizes it, the background SVG is **declared in pixels at
  `--pixels-per-inch` (default 300)**, keeping its `viewBox` in points. `svg background`
  gets the same option; without it, SVGs stay sized in points for *Import Vector File*.

## Alternatives considered

- **Import the background as vector objects.** Sharp at any size, but it means running
  Scribus to import it, or writing Scribus's object format, and regenerating the SVG would
  no longer update the card.
- **Keep the page at exactly 5 by 7 inches with Scribus's bleed setting.** *Save as Image*
  doesn't include the bleed, so the upload would be 5 by 7 again.
- **A Scribus template file.** It can't take the year, orientation or resolution, and would
  drift from the generated background.

## Consequences

- A new year starts from a card that is the right size for the printer, with the safe area
  marked, and whose background prints sharp.
- The background is a 300 dpi bitmap in Scribus, not vectors. Higher `--pixels-per-inch`
  makes it sharper and Scribus slower.
- The generated `.sla` sets only what Scribus needs; Scribus fills in its defaults when it
  opens and saves the file. It was checked by opening it in Scribus 1.6.6 and exporting
  each page; CI only checks the XML.
