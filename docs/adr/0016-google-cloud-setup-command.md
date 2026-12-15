# 0016. Set up Google Cloud access with an `xmascards google setup` command that drives gcloud

- **Status:** Proposed
- **Date:** 2026-12-14

## Context

[ADR 0015](0015-google-sheets-source-and-credentials.md) needs a Google Cloud project, the
Sheets API, a service account and a sheet shared with it. Google now blocks the Sheets scope
for gcloud's default OAuth client, so the keyless route is to impersonate the service account,
which adds the IAM Credentials API and the Token Creator role. Doing this by hand took several
commands and was easy to get wrong: setting `core/project` to a project *number* made
`gcloud iam service-accounts create` fail, and the next run failed with an opaque
"Gaia id not found" refresh error.

## Decision

- We will add `xmascards google setup [PROJECT_ID] [--create-project] [--service-account NAME]
  [--user EMAIL] [--no-login] [--settings-file PATH]`, which runs `gcloud` to:
  1. create the project if asked and it doesn't exist;
  2. enable `sheets.googleapis.com` and `iamcredentials.googleapis.com`;
  3. create the service account if it doesn't exist;
  4. grant the user (default: gcloud's active account) `roles/iam.serviceAccountTokenCreator`
     on it;
  5. run `gcloud auth application-default login --impersonate-service-account=...` with the
     cloud-platform and Sheets scopes, interactively.
- Every step is idempotent, and every gcloud call names `--project` explicitly instead of
  changing gcloud's configuration.
- A project number or malformed project ID is rejected before calling gcloud.
- The project ID and service account email are not secrets, so they are saved as
  `google_project` and `google_service_account` in `settings.toml`, replacing existing
  top-level lines and keeping comments. `google_project` is the default for the next run, and
  `google_service_account` is named in the "share the sheet" error.
- `geocode sheet` turns a credential `RefreshError` into a short message pointing at
  `xmascards google setup`.

## Alternatives considered

- **Google Cloud client libraries (Resource Manager, Service Usage, IAM).** No dependency on
  the gcloud CLI, but four more libraries, long-running operations to poll, and the ADC login
  still needs gcloud.
- **Creating a service-account key.** Simpler, but leaves a long-lived secret on disk;
  impersonation needs none.
- **Writing settings with a TOML library such as tomlkit.** Round-trips any TOML, but adds a
  dependency for two flat string keys.

## Consequences

- Setting up needs the Google Cloud SDK installed and signed in.
- Sharing the sheet is still manual: the Drive API would need yet another scope.
- The settings writer handles only top-level single-line keys, which is all it writes.
