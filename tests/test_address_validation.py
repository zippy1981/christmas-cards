"""Tests for offline address validation in ``xmascards labels prepare``."""

import csv
import json
from pathlib import Path

import pytest

from christmas_cards.address_validation import AddressProblem, validate_row, validate_rows
from tests.conftest import RunCli

CRANFORD = {
    "countryCode": "US",
    "countrySubdivision": "NJ",
    "municipality": "Cranford",
    "extendedPostalCode": "07016-3314",
    "postalCode": "07016",
    "streetNumber": "219",
    "streetName": "Scherrer Street",
}
DUMAGUETE = {
    "countryCode": "PH",
    "countrySubdivision": "Central Visayas",
    "countrySecondarySubdivision": "Negros Oriental",
    "municipality": "Dumaguete City",
    "postalCode": "6200",
    "streetName": "Silliman Street",
}


@pytest.mark.parametrize(
    ("row", "errors"),
    [
        (CRANFORD, {}),
        (CRANFORD | {"extendedPostalCode": "", "postalCode": "07016"}, {}),
        (CRANFORD | {"extendedPostalCode": "", "postalCode": ""}, {"postal_code": "required"}),
        (CRANFORD | {"extendedPostalCode": "90210"}, {"postal_code": "invalid"}),
        (CRANFORD | {"countrySubdivision": "ZZ"}, {"country_area": "invalid"}),
        (CRANFORD | {"municipality": ""}, {"city": "required"}),
        (CRANFORD | {"municipality": "", "localName": "Cranford"}, {}),
        # The region is rejected, so the province is tried and accepted.
        (DUMAGUETE, {}),
        (DUMAGUETE | {"countrySecondarySubdivision": "Atlantis"}, {"country_area": "invalid"}),
        ({"First Name": "A"}, {"country_code": "required"}),
    ],
)
def test_validate_row(row: dict[str, str], errors: dict[str, str]) -> None:
    assert validate_row(row) == errors


def test_validate_rows_names_the_problems() -> None:
    rows = [
        {"First Name": "Ann", "Last Name": "Lee", **CRANFORD},
        {"First Name": "Bob", "Last Name": "Ray", **CRANFORD, "extendedPostalCode": "90210"},
        {"First Name": "Cy", "Last Name": "  Dee\nc/o X"},
    ]
    problems = validate_rows(rows)
    assert problems == [
        AddressProblem("Bob Ray", ("postal code invalid",)),
        AddressProblem("Cy Dee c/o X", ("not geocoded",)),
    ]
    assert str(problems[0]) == "Bob Ray: postal code invalid"


def test_prepare_warns_about_invalid_addresses(run_cli: RunCli, tmp_path: Path) -> None:
    with (tmp_path / "Geocoded_Addresses.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, ["First Name", "Last Name", "Azure Address"])
        writer.writeheader()
        writer.writerow(
            {"First Name": "Ann", "Last Name": "Lee", "Azure Address": json.dumps(CRANFORD)}
        )
        bad = CRANFORD | {"extendedPostalCode": "", "postalCode": ""}
        writer.writerow({"First Name": "Bob", "Last Name": "Ray", "Azure Address": json.dumps(bad)})

    result = run_cli(["labels", "prepare"])

    assert result == (
        "Wrote 2 addresses to labels.csv\n"
        "Warning: 1 addresses look incomplete or inconsistent (still written; check them in "
        "the sheet):\n  Bob Ray: postal code required"
    )
    assert len((tmp_path / "labels.csv").read_text(encoding="utf-8").splitlines()) == 3
