"""``xmascards google``: set up Google Cloud access for ``xmascards geocode sheet``."""

from pathlib import Path

from cyclopts import App

from christmas_cards.config import get_settings
from christmas_cards.errors import ChristmasCardsError

app = App(name="google", help="Set up Google Cloud access for geocoding a Google Sheet.")


@app.command
def setup(
    project: str | None = None,
    *,
    create_project: bool = False,
    service_account: str = "xmascards",
    user: str | None = None,
    login: bool = True,
    settings_file: Path = Path("settings.toml"),
) -> str:
    """Create a Google Cloud project and service account that can edit your sheet.

    Enables the Sheets and IAM Credentials APIs, creates the service account, lets you
    impersonate it, signs Application Default Credentials in as it, and saves
    ``google_project`` and ``google_service_account`` to the settings file. Every step is
    safe to repeat. Needs the Google Cloud SDK, signed in with ``gcloud auth login``.

    Parameters
    ----------
    project
        Project ID (not number). Defaults to the ``google_project`` setting.
    create_project
        Create the project if it doesn't exist.
    service_account
        Name of the service account (the part of its email before the ``@``).
    user
        Google account to grant impersonation to. Defaults to gcloud's active account.
    login
        Run ``gcloud auth application-default login`` as the service account (opens a browser).
    settings_file
        TOML file to save the project and service account in.
    """
    from christmas_cards import google_setup

    project = project or get_settings().get("google_project")
    if not project:
        raise ChristmasCardsError("No project given. Pass a project ID or set google_project.")
    email = google_setup.setup(
        project,
        create_project=create_project,
        account_id=service_account,
        user=user,
        login=login,
    )
    google_setup.set_toml_values(
        settings_file, {"google_project": project, "google_service_account": email}
    )
    return (
        f"Service account {email} is ready; saved to {settings_file}.\n"
        f"Share your sheet with {email} as an Editor, then run: xmascards geocode sheet"
    )
