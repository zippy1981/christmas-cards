# Justin Dearing's Christmas card Python scripts

[![CI](https://github.com/zippy1981/christmas-cards/actions/workflows/ci.yml/badge.svg)](https://github.com/zippy1981/christmas-cards/actions/workflows/ci.yml)
[![CodeQL](https://github.com/zippy1981/christmas-cards/actions/workflows/codeql.yml/badge.svg)](https://github.com/zippy1981/christmas-cards/actions/workflows/codeql.yml)
[![Lint Markdown](https://github.com/zippy1981/christmas-cards/actions/workflows/markdown-lint.yml/badge.svg)](https://github.com/zippy1981/christmas-cards/actions/workflows/markdown-lint.yml)

These are the scripts I use to cleanse my address book, print Avery 5160 mailing labels,
and generate artwork for the card itself. They are packaged as subcommands of one executable,
**`xmascards`**, built with [Cyclopts](https://cyclopts.readthedocs.io/), in the same way as
`git` or `terraform`.

```console
$ xmascards --help
Usage: xmascards COMMAND

Christmas card artwork, address geocoding and Avery 5160 label printing.

╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ card         Start a new year's card in Scribus.                             │
│ geocode      Geocode the address list with OpenStreetMap and Azure Maps.     │
│ google       Set up Google Cloud access for geocoding a Google Sheet.        │
│ labels       Prepare and print Avery 5160 mailing and return-address labels. │
│ svg          Generate card artwork (snowflakes, backgrounds, wreaths,        │
│              dividers) as SVG.                                               │
│ --help (-h)  Display this message and exit.                                  │
│ --version    Display application version.                                    │
╰──────────────────────────────────────────────────────────────────────────────╯
```

## History

In 2010 I got married. This lead to the creation of a Google spreadsheet of wedding
invitation mailing addresses which became a Christmas card list. I used the MapQuest API
to geocode them, and this lasted until 2024 when my API key failed.

So then I geocoded them in Python. Then I could not correctly print Avery 5160 labels
because Windows kept scaling them. In previous years I borrowed my parents' printer. In
2023 it just worked. In 2025 the scaling issue reappeared. After much wailing and gnashing
of teeth I realized it worked in 2023 because I printed from Linux.

## How to use

1. Set up a virtual environment (see [Development setup](#development-setup)), or open the
   repository in the dev container.

2. Make a file called `Christmas Card List - Addresses.csv` with at least **First Name**,
   **Last Name** and **Address** columns:

   ```csv
   First Name,Last Name,Address
   George,Washington,1600 Pennsylvania Ave NW Washington DC
   ```

3. Create an Azure Maps account and put the key in `.secrets.toml` (git-ignored), or set
   the `DYNACONF_AZURE_MAP_KEY` environment variable
   ([ADR 0013](docs/adr/0013-configuration-and-secrets-with-dynaconf.md)):

   ```toml
   azure_map_key = "KEY_GOES_HERE"
   ```

4. Run `xmascards geocode csv` to create `Geocoded_Addresses.csv`.

5. Run `xmascards labels prepare` to make `labels.csv`.

6. Run `xmascards labels print` to make `avery_5160_labels.pdf`.

   To check the alignment first, run `xmascards labels template` to make
   `avery_5160_template.pdf`: a solid box the exact size of each label, with a dashed box
   inside marking the padding the text stays within. Print it on plain paper at 100% scale
   and hold it against a label sheet up to the light.

7. Optionally, run `xmascards labels return-address` to make a page of return-address
   labels. The address comes from `return_address` in `settings.toml`, or `--address`.

8. Print the PDF at 100% scale. See [Printing from Linux](PrintingFromLinux.md).

Every command takes its input and output paths as optional arguments; run any command with
`--help` for details. Give `-` for a path to read standard input or write standard output
([ADR 0018](docs/adr/0018-dash-for-standard-input-and-output.md)), so commands can be chained
and PDFs sent straight to the printer:

```sh
xmascards labels template - | lp -o print-scaling=none -o print-quality=5
xmascards labels prepare - - < Geocoded_Addresses.csv | xmascards labels print - - | lp
```

When a command writes to standard output, its status message goes to standard error.

Or skip the PDF file and print directly, on Linux, macOS or Windows
([ADR 0019](docs/adr/0019-print-directly-from-the-cli.md)). On Linux and macOS this prints
at actual size and 600 dpi:

```sh
xmascards labels print --send                     # label_printer, else the default printer
xmascards labels template --printer MFCL2740DW    # a test page on a named printer
xmascards labels print --send --pages 1           # just the first sheet
```

## Geocoding the Google Sheet directly

`xmascards geocode sheet` reads the address list straight from Google Sheets and writes the
geocoding columns back into the same sheet
([ADR 0015](docs/adr/0015-google-sheets-source-and-credentials.md)). Each geocoded row gets
an **Address Hash** column, so later runs only geocode new rows and rows whose address
changed. Pass `--all` to re-geocode everything.

**Quick setup.** With the [Google Cloud SDK](https://cloud.google.com/sdk/docs/install)
installed and signed in (`gcloud auth login`), one command creates everything, with no key
file:

```sh
xmascards google setup my-xmascards-project --create-project
```

It enables the Sheets and IAM Credentials APIs, creates a `xmascards` service account, lets
you impersonate it, signs Application Default Credentials in as it (a browser opens), and
saves `google_project` and `google_service_account` to `settings.toml`. Every step is safe
to repeat; drop `--create-project` to use an existing project (give its **ID**, not its
number). Then share the sheet with the service account as an **Editor** and go to step 4.

To set things up by hand instead:

1. In the [Google Cloud console](https://console.cloud.google.com/), enable the
   **Google Sheets API**, create a **service account**, and create a JSON key for it.

2. Share the spreadsheet with the service account's `client_email` as an **Editor**.

3. Store the key **outside the repository**, readable only by you:

   ```sh
   mkdir -p ~/.config/christmas-cards
   mv ~/Downloads/my-project-123abc.json ~/.config/christmas-cards/service-account.json
   chmod 600 ~/.config/christmas-cards/service-account.json
   ```

   and point `.secrets.toml` at it, together with the sheet:

   ```toml
   google_service_account_file = "~/.config/christmas-cards/service-account.json"
   google_sheet_id = "https://docs.google.com/spreadsheets/d/1AbC.../edit"
   # google_worksheet = "Addresses"   # default: the first tab
   ```

   The command refuses a key file that other users can read. Alternatively, keep the key in a
   secret store and export its JSON as `DYNACONF_GOOGLE_SERVICE_ACCOUNT_INFO` (for example a
   GitHub Codespaces secret).

   **Keyless alternative: service account impersonation.** Skip creating a key, grant
   yourself permission to mint short-lived tokens for the service account, and sign in through
   Application Default Credentials:

   ```sh
   gcloud services enable iamcredentials.googleapis.com
   gcloud iam service-accounts add-iam-policy-binding SERVICE_ACCOUNT_EMAIL \
     --member=user:YOUR_GOOGLE_EMAIL --role=roles/iam.serviceAccountTokenCreator
   gcloud auth application-default login \
     --impersonate-service-account=SERVICE_ACCOUNT_EMAIL \
     --scopes=https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/spreadsheets
   ```

   Leave `google_service_account_file` unset. A plain `gcloud auth application-default login`
   without `--impersonate-service-account` does **not** work: Google shows "This app is
   blocked" because gcloud's own client ID may not request the Sheets scope.

4. Run it:

   ```sh
   xmascards geocode sheet          # new and changed addresses only
   xmascards geocode sheet --all    # re-geocode every address
   ```

5. Make and print the labels straight from the sheet:

   ```sh
   xmascards labels prepare         # reads google_sheet_id, writes labels.csv
   xmascards labels print
   ```

   With `google_sheet_id` set, `labels prepare` reads the sheet instead of
   `Geocoded_Addresses.csv`. Pass `--spreadsheet` to use a different sheet, or a CSV path
   to use a CSV anyway. Rows without an address are skipped. Rows whose address changed
   since they were geocoded are still labelled, with a warning to run `geocode sheet` first.

   `labels prepare` also checks every address offline against Google's per-country address
   rules ([google-i18n-address](https://github.com/mirumee/google-i18n-address)). It lists
   any label with a missing or malformed field, a ZIP code that doesn't match its state, or
   an unknown state or province. Those labels are still written, so check them by hand. This
   catches incomplete addresses, not addresses that don't exist.

## Starting a new card

```sh
xmascards card init              # this year: <year>/card/Christmas <year> Card.sla
xmascards card init 2027 --landscape
xmascards card init 2027 --folder "G:/My Drive/Christmas Cards/2027"
```

`card init` makes the year's folder with a `card` subfolder holding a two-page Scribus card
(front and back) and its `background.svg` from `xmascards svg background`
([ADR 0022](docs/adr/0022-start-each-card-with-card-init.md)). Each page shows the
background in a locked frame on a locked **Background** layer; design on the **Artwork**
layer above it. The color list is just the card palette.

Each page is the size of the file to upload to the printer: the 5 by 7 inch card plus
0.125 inch of bleed on every side, 5.25 by 7.25 inches. The cyan guides mark where the card
is cut, and the blue margins mark the safe area 0.25 inch inside that: keep text and faces
inside the margins, and run backgrounds to the page edge. Export each page with
**File > Export > Save as Image** at 300 dpi, giving 1575 by 2175 pixels, and upload those.

The background SVG is declared at 300 pixels per inch (`--pixels-per-inch`), because Scribus
turns an SVG in an image frame into a bitmap at its declared size; declared in points, it
would print at 72 dpi. It won't overwrite an existing card without `--force`.

## Card artwork

`xmascards svg` draws the card's artwork as SVG files to import into Scribus with
**File > Import > Import Vector File** ([ADR 0021](docs/adr/0021-generate-card-artwork-as-plain-svg.md)).
Don't put them in an image frame: Scribus turns an SVG in an image frame into a
low-resolution bitmap.

The files are plain SVG with no Inkscape markup. Every element has an `id` (which becomes
its object name in Scribus) and a `class`, and repeated parts are drawn once and copied with
`<use>` and a `transform`. Sizes are in points (72 to the inch).

Colors are a palette name or a hex color such as `#bd9144`. The palette is Warm Cream,
Parchment, Ochre Gold, Antique Gold, Brick Red, Olive Leaf, Pine Green and Evergreen.

### Snowflakes

```sh
xmascards svg snowflake                                   # snowflake.svg: diamond style, gold
xmascards svg snowflake fern.svg --style fern --color "Pine Green"
xmascards svg snowflake star.svg --style arrow --arms 8   # arms 45 degrees apart
```

A snowflake is one arm, drawn pointing up from the center of a 100 by 100 box, then copied
around the center at equal angles. `--arms` sets how many. The styles are `arrow`,
`crossbar` (long arms alternating with short dotted ones; needs an even number of arms),
`diamond`, `fern` and `hexagon`. To draw your own arm, pass its markup with `--arm`:

```sh
xmascards svg snowflake mine.svg --style fern --arms 5 \
  --arm '<g><line x1="50" y1="50" x2="50" y2="12"/><circle cx="50" cy="12" r="4"/></g>'
```

### Background

```sh
xmascards svg background                     # background.svg: 5x7 in, cream, gold borders
xmascards svg background --no-speckles --outer-border-width 2 --inner-border-width 0
xmascards svg background --width 504 --height 360 --top-color "Warm Cream" \
  --bottom-color "Warm Cream" --speckle-style crossbar --speckle-color "Pine Green"
```

A paper gradient (`--top-color` to `--bottom-color`), two thin borders, and small snowflakes
scattered where the 2026 card had gold speckles. The speckles are one snowflake from
`svg snowflake`, placed by `<use>` (`--speckle-style`, `--speckle-color`, `--speckle-size`,
`--speckle-opacity`, or `--no-speckles`). `--outer-border-width` and `--inner-border-width`
set the line widths; 0 leaves a border out.

The drawing is the trimmed card plus `--bleed` (default 9 pt, 0.125 in) on every side, and
its coordinates start at the trim line. For a Scribus image frame rather than *Import Vector
File*, add `--pixels-per-inch 300` (see [Starting a new card](#starting-a-new-card)). The borders sit `--border-inset` (default 27 pt,
0.375 in) inside the trim, because the 2026 prints were cut up to about 0.14 in off center,
and a border closer to the edge shows it.

### Wreath

```sh
xmascards svg wreath                                     # wreath.svg: the 2026 wreath
xmascards svg wreath --outer-diameter 260 --inner-diameter 210 --frame-size 300
xmascards svg wreath --no-frame --ornament-color-1 "#c0c0c0" --ornament-color-2 "Ochre Gold"
```

An evergreen ring (`--outer-diameter`, `--inner-diameter`) with sprays of needles, gold
ornaments (`--ornament-color-1`) and pairs of berries (`--ornament-color-2`). Each part is
drawn once and placed with a transform: `--sprays`, `--ornaments` and `--berry-clusters` set
how many, spaced equally. The needles and berries scale with the ring's width.

Under the wreath is a square frame with a round hole (`--frame-size`, `--frame-color`, or
`--no-frame`). Put a square photo under it in Scribus: the frame hides the photo's corners
and the wreath covers the edge of the hole, as with the family photo on the 2026 card. Make
the frame color match what's around it.

### Divider

```sh
xmascards svg vertical-break                 # vertical-break.svg: the 2026 divider
xmascards svg vertical-break --width 240 --gap 30 --color "Brick Red" --diamond-width 0
```

Two short rules either side of a small diamond, to separate parts of the card. `--width`
is the whole divider, `--gap` the space between the rules, and `--diamond-width` and
`--diamond-height` the diamond's size (0 for no diamond). The right rule is the left one,
mirrored with a transform.

## Development setup

You need Python 3.12 or newer (3.13 is the default; see `.python-version`). Always
work inside a virtual environment ([ADR 0005](docs/adr/0005-virtual-environments-for-development.md)).

```sh
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt -e .
```

`requirements.txt` pins every runtime and dev dependency and is generated from
`pyproject.toml`, so don't edit it by hand. After changing dependencies in `pyproject.toml`,
regenerate it (CI fails if it is out of date;
[ADR 0012](docs/adr/0012-pinned-requirements-txt.md)):

```sh
pip install uv
uv pip compile pyproject.toml --group dev --universal --python-version 3.12 -o requirements.txt
```

The dev container (`.devcontainer/`) has Python 3.13 and PowerShell, and runs the venv
setup above automatically ([ADR 0014](docs/adr/0014-dev-container-with-powershell.md)).

Common tasks (the same commands CI runs):

```sh
pytest                  # tests + coverage (terminal, coverage.xml, htmlcov/)
ruff check .            # lint
ruff format .           # format
mypy                    # strict type-check
xmascards --help        # try the CLI
```

## Project layout

```text
src/christmas_cards/
├── cli.py              # root `xmascards` app; registers subcommand groups
├── config.py           # Dynaconf settings (settings.toml, .secrets.toml, DYNACONF_*)
├── geocoding.py        # OpenStreetMap and Azure Maps lookups, address hashing
├── google_sheets.py    # Google credentials and in-place sheet geocoding
├── labels.py           # Avery 5160 layout and PDF rendering
├── palette.py          # the card's named colors
├── scribus.py          # the Scribus card written by `card init`
├── artwork/            # SVG artwork: shared helpers, one module per shape
│   ├── snowflake.py
│   ├── background.py
│   ├── wreath.py
│   └── vertical_break.py
└── commands/
    ├── card.py         # `xmascards card ...`
    ├── geocode.py      # `xmascards geocode ...`
    ├── labels.py       # `xmascards labels ...`
    └── svg.py          # `xmascards svg ...`
tests/                  # pytest suite (coverage gate: 90%)
docs/adr/               # architecture decision records
```

## Adding a subcommand group

1. Create `src/christmas_cards/commands/<name>.py` with an `app = App(name="<name>", help=...)`
   and `@app.command` functions that **return** their result.
2. Register it in `cli.py`:
   `app.command("christmas_cards.commands.<name>:app", name="<name>", help="...")`.
3. Add tests in `tests/test_<name>.py` using the `run_cli` fixture.

See [ADR 0003](docs/adr/0003-single-entry-point-with-subcommands.md) for the reasoning.

## Architecture decisions

Significant decisions are recorded as ADRs in [`docs/adr/`](docs/adr/README.md).
