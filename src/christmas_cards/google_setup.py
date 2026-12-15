"""Set up a Google Cloud project and service account for ``xmascards geocode sheet``.

This drives the ``gcloud`` CLI, so it needs the Google Cloud SDK installed and signed in
(``gcloud auth login``). See ADR 0016.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

from christmas_cards.errors import ChristmasCardsError

#: APIs the project needs: Sheets for the data, IAM Credentials to impersonate the account.
SERVICES = ("sheets.googleapis.com", "iamcredentials.googleapis.com")
TOKEN_CREATOR_ROLE = "roles/iam.serviceAccountTokenCreator"
# cloud-platform to call the IAM Credentials API, plus the Sheets scope of google_sheets.SCOPES
# (not imported, so this command doesn't load gspread).
ADC_SCOPES = [
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/spreadsheets",
]

# Project IDs: 6-30 characters, lower-case letters, digits and hyphens, starting with a letter.
_PROJECT_ID = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
_ACCOUNT_ID = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")


class Gcloud:
    """Runs ``gcloud`` commands."""

    def __call__(
        self, *args: str, check: bool = True, interactive: bool = False
    ) -> subprocess.CompletedProcess[str]:
        """Run ``gcloud *args``, capturing output unless ``interactive``."""
        exe = shutil.which("gcloud")
        if exe is None:
            raise ChristmasCardsError(
                "gcloud was not found. Install the Google Cloud SDK and run: gcloud auth login"
            )
        result = subprocess.run(
            [exe, *args], text=True, check=False, capture_output=not interactive
        )
        if check and result.returncode != 0:
            detail = (result.stderr or "").strip()
            raise ChristmasCardsError(f"gcloud {' '.join(args)} failed: {detail}")
        return result


def validate_project_id(project: str) -> None:
    """Reject a project number or a malformed project ID before calling gcloud."""
    if project.isdigit():
        raise ChristmasCardsError(
            f"{project} is a project number; give the project ID instead "
            "(see: gcloud projects list)."
        )
    if not _PROJECT_ID.match(project):
        raise ChristmasCardsError(
            f"{project!r} is not a valid project ID: use 6-30 lower-case letters, digits and "
            "hyphens, starting with a letter."
        )


def setup(
    project: str,
    *,
    create_project: bool = False,
    account_id: str = "xmascards",
    user: str | None = None,
    login: bool = True,
    gcloud: Gcloud | None = None,
) -> str:
    """Create (if needed) and configure the project and service account.

    Every step is idempotent, so it is safe to run again. Returns the service account email.
    """
    gcloud = gcloud or Gcloud()
    validate_project_id(project)
    if not _ACCOUNT_ID.match(account_id):
        raise ChristmasCardsError(
            f"{account_id!r} is not a valid service account name: use 6-30 lower-case "
            "letters, digits and hyphens, starting with a letter."
        )

    if user is None:
        user = gcloud("config", "get-value", "account").stdout.strip()
        if not user:
            raise ChristmasCardsError("gcloud is not signed in. Run: gcloud auth login")

    exists = gcloud("projects", "describe", project, "--format=value(projectId)", check=False)
    if exists.returncode != 0:
        if not create_project:
            raise ChristmasCardsError(
                f"Project {project} was not found or you can't access it "
                f"({(exists.stderr or '').strip() or 'no details'}). "
                "Pass --create-project to create it."
            )
        gcloud("projects", "create", project, "--name=Christmas cards")

    gcloud("services", "enable", *SERVICES, f"--project={project}")

    email = f"{account_id}@{project}.iam.gserviceaccount.com"
    found = gcloud(
        "iam", "service-accounts", "describe", email, f"--project={project}", check=False
    )
    if found.returncode != 0:
        gcloud(
            "iam",
            "service-accounts",
            "create",
            account_id,
            "--display-name=Christmas cards",
            f"--project={project}",
        )

    gcloud(
        "iam",
        "service-accounts",
        "add-iam-policy-binding",
        email,
        f"--member=user:{user}",
        f"--role={TOKEN_CREATOR_ROLE}",
        f"--project={project}",
        "--format=none",
    )

    if login:
        gcloud(
            "auth",
            "application-default",
            "login",
            f"--impersonate-service-account={email}",
            f"--scopes={','.join(ADC_SCOPES)}",
            interactive=True,
        )
    return email


def set_toml_values(path: Path, values: dict[str, str]) -> None:
    """Set top-level string ``values`` in the TOML file at ``path``, keeping everything else.

    An existing ``key = ...`` line is replaced in place; other keys are appended. Values are
    written as TOML basic strings.
    """
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    for key, value in values.items():
        line = f"{key} = {json.dumps(value)}"
        pattern = re.compile(rf"^{re.escape(key)}\s*=")
        for i, existing in enumerate(lines):
            if pattern.match(existing):
                lines[i] = line
                break
        else:
            lines.append(line)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
