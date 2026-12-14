---
name: google-sheets-auth
description: Set up or fix Google credentials for `xmascards geocode sheet`. Use when the user hits "This app is blocked", a RefreshError / "Gaia id not found", "No Google credentials found", a 403/404 from the Sheets API, or asks how to give the CLI access to their Google Sheet.
---

# Google Sheets credentials for xmascards

How `load_credentials()` finds credentials, in order: `google_service_account_info`, then
`google_service_account_file`, then Application Default Credentials (ADC). See ADR 0015 and
ADR 0016.

## The recommended path: impersonate a service account (no key file)

Run `xmascards google setup PROJECT_ID [--create-project]`. It enables the Sheets and IAM
Credentials APIs, creates the `xmascards` service account, grants the user
`roles/iam.serviceAccountTokenCreator`, runs the impersonated ADC login, and saves
`google_project` / `google_service_account` to `settings.toml`. Every step is idempotent.
Then the user shares the sheet with the service account as an **Editor** ("Notify people"
off).

This user's current setup: project `xmascards-zippy`, service account
`xmascards@xmascards-zippy.iam.gserviceaccount.com`.

## Lessons learned (each one cost a round trip)

1. **Plain `gcloud auth application-default login --scopes=...spreadsheets` is blocked.**
   Google refuses the Sheets scope for gcloud's built-in OAuth client ("This app is
   blocked"). Never suggest it. Add `--impersonate-service-account=SA_EMAIL`: the user's own
   login then only asks for `cloud-platform`, and the Sheets scope is applied to the
   service account's token.
2. **Project ID, not project number.** If `gcloud config get-value project` is all digits,
   `gcloud iam service-accounts create` fails and nothing gets created. The later symptom is a
   confusing `RefreshError ... 404 ... Gaia id not found for email
   xmascards@<digits>.iam.gserviceaccount.com`. Check with `gcloud projects list` and fix with
   `gcloud config set project <ID>`, or pass `--project=<ID>` explicitly.
3. **Interactive gcloud logins cannot run through Claude Code's `!` prefix or the Bash tool.**
   They wait for a verification code on stdin and crash with `EOFError`. Tell the user to run
   the login in their own terminal (SSH session), and run `xmascards google setup` here with
   `--no-login` if needed.
4. **Token Creator takes a minute or two to propagate.** A 403 right after setup usually
   clears on retry.
5. **"Spreadsheet not found" with valid credentials means the sheet isn't shared** with the
   service account email.
6. When giving the user a command to paste, put it alone in its own code block. Extra lines
   (like the next numbered step) get pasted along with it and run as commands.

## Diagnosing

For anything unclear, use the `google-auth-doctor` agent, or check by hand:

```sh
gcloud config list                       # account and project (must be an ID)
gcloud projects list --format="table(projectId,projectNumber)"
gcloud iam service-accounts list --project=PROJECT_ID
python3 -c "import json,os;d=json.load(open(os.path.expanduser('~/.config/gcloud/application_default_credentials.json')));print(d['type'],d.get('service_account_impersonation_url'))"
```

The ADC `type` should be `impersonated_service_account`, and the URL should end in the
service account that `gcloud iam service-accounts list` shows.
