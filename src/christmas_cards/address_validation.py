"""Check label addresses offline against Google's per-country address rules.

Uses `google-i18n-address`_, which bundles the address metadata behind Google's
libaddressinput: the fields each country requires, its postal-code patterns (including which
ZIP codes belong to which US state) and its list of regions. This checks that an address is
complete and consistent. It cannot tell whether the address exists. See ADR 0017.

.. _google-i18n-address: https://github.com/mirumee/google-i18n-address
"""

from collections.abc import Iterable
from dataclasses import dataclass

from i18naddress import InvalidAddressError, normalize_address

from christmas_cards.labels import postal_town

type Row = dict[str, str]

FIELD_NAMES = {
    "country_code": "country",
    "country_area": "state/province",
    "city": "city",
    "city_area": "district",
    "postal_code": "postal code",
    "sorting_code": "sorting code",
    "street_address": "street",
}


@dataclass(frozen=True)
class AddressProblem:
    """A label whose address failed validation, with one message per bad field."""

    name: str
    problems: tuple[str, ...]

    def __str__(self) -> str:
        return f"{self.name}: {'; '.join(self.problems)}"


def _address(row: Row, country_area: str) -> dict[str, str]:
    """Map a prepared label row (Azure Maps fields) onto i18naddress's fields."""
    return {
        "country_code": row.get("countryCode", ""),
        "country_area": country_area,
        "city": postal_town(row),
        "postal_code": row.get("extendedPostalCode") or row.get("postalCode", ""),
        "street_address": f"{row.get('streetNumber', '')} {row.get('streetName', '')}".strip(),
    }


def validate_row(row: Row) -> dict[str, str]:
    """Return ``{field: "required" | "invalid"}`` for ``row``; empty when it is valid.

    Azure Maps puts the region in ``countrySubdivision``, but some countries address mail by
    a smaller unit (the Philippines uses provinces, which Azure calls
    ``countrySecondarySubdivision``), so that is tried when the first is rejected.
    """
    if not row.get("countryCode"):
        return {"country_code": "required"}
    errors: dict[str, str] = {}
    for area_field in ("countrySubdivision", "countrySecondarySubdivision"):
        try:
            normalize_address(_address(row, row.get(area_field, "")))
        except InvalidAddressError as exc:
            errors = dict(exc.errors)
            if errors.get("country_area") == "invalid" and row.get("countrySecondarySubdivision"):
                continue
            return errors
        return {}
    return errors


def validate_rows(rows: Iterable[Row]) -> list[AddressProblem]:
    """Validate each prepared label row; return the ones with problems."""
    problems = []
    for row in rows:
        errors = validate_row(row)
        if errors:
            name = f"{row.get('First Name', '')} {row.get('Last Name', '')}"
            messages = tuple(
                "not geocoded"
                if field == "country_code"
                else f"{FIELD_NAMES.get(field, field)} {error}"
                for field, error in sorted(errors.items())
            )
            problems.append(AddressProblem(" ".join(name.split()), messages))
    return problems
