---
name: geocode-sheet
description: Run `xmascards geocode sheet` against the user's Google Sheet and report the result. Use when the user asks to geocode, re-geocode or refresh the Christmas card address sheet.
---

# Geocoding the Google Sheet

```sh
uv run xmascards geocode sheet [SPREADSHEET] [--worksheet NAME] [--all]
```

`SPREADSHEET` defaults to the `google_sheet_id` setting. The user's sheet key is
`1CUfFtzSyHigOizifMeKo9btw3ZgtCg9G1qwnp5wHZGY`.

## Lessons learned

- **A full run takes minutes.** OpenStreetMap allows one request per second, so roughly 120
  addresses took more than two minutes and exceeded the Bash tool's 120 s timeout. Run it
  with `run_in_background: true` (or give it a long timeout), wait for the completion
  notification, then read the output file. Don't start a second copy while one is running.
- **Later runs are incremental.** Only rows with no or a changed **Address Hash** are geocoded.
  `--all` redoes every row; use it only when the user asks for it.
- **Progress is saved every 10 rows**, so an interrupted run can just be started again.
- Success looks like `Geocoded N addresses; M unchanged, K without an address.` Rows without
  an address are skipped and aren't errors.
- Needs `azure_map_key` (in `.secrets.toml` or `DYNACONF_AZURE_MAP_KEY`) and working Google
  credentials. For any credential error, use the `google-sheets-auth` skill.
- After a run, suggest that the user check rows with low Azure scores or empty OSM matches in
  the sheet.
