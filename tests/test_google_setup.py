"""Tests for ``xmascards google setup``."""

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from christmas_cards import google_setup
from christmas_cards.errors import ChristmasCardsError
from tests.conftest import RunCli

SA = "xmascards@xmas-proj.iam.gserviceaccount.com"


class FakeGcloud:
    """Records gcloud invocations; ``missing`` lists describe targets that don't exist."""

    def __init__(
        self,
        *,
        missing: tuple[str, ...] = (),
        account: str = "me@example.com",
        fail: str | None = None,
    ) -> None:
        self.calls: list[list[str]] = []
        self.interactive: list[list[str]] = []
        self.missing = missing
        self.account = account
        self.fail = fail

    def __call__(self, argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        args = argv[1:]
        self.calls.append(args)
        if not kwargs["capture_output"]:
            self.interactive.append(args)
        code, out = 0, ""
        if args[:2] == ["config", "get-value"]:
            out = self.account + "\n"
        elif "describe" in args and any(m in args for m in self.missing):
            code = 1
        if self.fail and self.fail in args:
            code = 1
        return subprocess.CompletedProcess(argv, code, out, "boom" if code else "")

    def ran(self, *prefix: str) -> bool:
        return any(c[: len(prefix)] == list(prefix) for c in self.calls)


@pytest.fixture
def gcloud(monkeypatch: pytest.MonkeyPatch) -> FakeGcloud:
    fake = FakeGcloud()
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/gcloud")
    monkeypatch.setattr(subprocess, "run", fake)
    return fake


def test_setup_existing_project(run_cli: RunCli, gcloud: FakeGcloud, tmp_path: Path) -> None:
    gcloud.missing = (SA,)
    (tmp_path / "settings.toml").write_text('# keep me\nreturn_address = "x"\n')

    result = run_cli(["google", "setup", "xmas-proj"])

    assert SA in result
    assert not gcloud.ran("projects", "create")
    assert gcloud.ran("services", "enable", *google_setup.SERVICES)
    assert gcloud.ran("iam", "service-accounts", "create", "xmascards")
    binding = next(c for c in gcloud.calls if "add-iam-policy-binding" in c)
    assert "--member=user:me@example.com" in binding
    assert f"--role={google_setup.TOKEN_CREATOR_ROLE}" in binding
    assert gcloud.interactive == [
        [
            "auth",
            "application-default",
            "login",
            f"--impersonate-service-account={SA}",
            "--scopes=" + ",".join(google_setup.ADC_SCOPES),
        ]
    ]
    assert (tmp_path / "settings.toml").read_text() == (
        '# keep me\nreturn_address = "x"\n'
        f'google_project = "xmas-proj"\ngoogle_service_account = "{SA}"\n'
    )


def test_setup_is_idempotent_and_uses_settings(
    run_cli: RunCli, gcloud: FakeGcloud, tmp_path: Path
) -> None:
    settings = tmp_path / "settings.toml"
    settings.write_text('google_project = "xmas-proj"\ngoogle_service_account = "old"\n')

    run_cli(["google", "setup", "--no-login", "--user", "you@example.com"])

    assert not gcloud.ran("iam", "service-accounts", "create")
    assert not gcloud.ran("config", "get-value")
    assert gcloud.interactive == []
    assert settings.read_text() == (
        f'google_project = "xmas-proj"\ngoogle_service_account = "{SA}"\n'
    )


def test_setup_creates_missing_project(gcloud: FakeGcloud) -> None:
    gcloud.missing = ("xmas-proj",)
    google_setup.setup("xmas-proj", create_project=True, login=False)
    assert gcloud.ran("projects", "create", "xmas-proj")


def test_setup_missing_project_without_create(gcloud: FakeGcloud) -> None:
    gcloud.missing = ("xmas-proj",)
    with pytest.raises(ChristmasCardsError, match="--create-project"):
        google_setup.setup("xmas-proj", login=False)


@pytest.mark.parametrize(
    ("project", "message"),
    [("3632290250667448741", "is a project number"), ("Bad_ID", "not a valid project ID")],
)
def test_setup_rejects_bad_project(gcloud: FakeGcloud, project: str, message: str) -> None:
    with pytest.raises(ChristmasCardsError, match=message):
        google_setup.setup(project)
    assert gcloud.calls == []


def test_setup_rejects_bad_account_name(gcloud: FakeGcloud) -> None:
    with pytest.raises(ChristmasCardsError, match="not a valid service account name"):
        google_setup.setup("xmas-proj", account_id="X")


def test_setup_needs_signed_in_gcloud(gcloud: FakeGcloud) -> None:
    gcloud.account = ""
    with pytest.raises(ChristmasCardsError, match="gcloud auth login"):
        google_setup.setup("xmas-proj")


def test_setup_reports_gcloud_failure(gcloud: FakeGcloud) -> None:
    gcloud.fail = "enable"
    with pytest.raises(ChristmasCardsError, match=r"gcloud services enable .* failed: boom"):
        google_setup.setup("xmas-proj", login=False)


def test_setup_needs_project(run_cli: RunCli) -> None:
    with pytest.raises(ChristmasCardsError, match="No project given"):
        run_cli(["google", "setup"])


def test_gcloud_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(ChristmasCardsError, match="gcloud was not found"):
        google_setup.Gcloud()("version")


def test_set_toml_values_creates_file(tmp_path: Path) -> None:
    path = tmp_path / "new.toml"
    google_setup.set_toml_values(path, {"a": 'q"uote'})
    assert path.read_text() == 'a = "q\\"uote"\n'
