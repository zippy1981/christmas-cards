# 0017. Validate label addresses offline with google-i18n-address

- **Status:** Proposed
- **Date:** 2026-12-14

## Context

Geocoding fills in each address's parts from Azure Maps, but nothing checked that the
result is good enough to mail: labels went out without postal codes, and a geocoder can
return a postal code from the wrong state. Address checks should run offline, without sending
the list to another service, and stay cheap for a list of about 120 addresses.

## Decision

- We will check every prepared label in `xmascards labels prepare` with
  [google-i18n-address](https://github.com/mirumee/google-i18n-address), which bundles the
  address metadata behind Google's libaddressinput: each country's required fields,
  postal-code patterns (including US ZIP prefixes by state) and list of regions.
- Azure Maps fields are mapped onto it: `countryCode`, `countrySubdivision` (or
  `countrySecondarySubdivision` when the first is rejected, because the Philippines, for
  example, addresses mail by province), `localName` (else `municipality`), `extendedPostalCode` or `postalCode`,
  and `streetNumber` plus `streetName`.
- Problems are reported as a warning that lists each label and its bad fields. The labels
  are still written: the warning is a checklist, not a gate.
- The validator lives in `christmas_cards.address_validation` and is imported only by
  `labels prepare`.

## Alternatives considered

- **libpostal.** Parses and standardises addresses for every country, but needs a C library
  and a model of about 2 GB, and it doesn't validate.
- **Self-hosted geocoders (Nominatim, Photon, Pelias) or the PostGIS TIGER geocoder.** These
  check that an address exists, but each needs a database and a data load. That's heavy
  for this list.
- **CASS-certified USPS software (Melissa, Smarty on-premises, Loqate).** The only way to
  confirm US deliverability, but it is licensed and paid.

## Consequences

- One small, pure-Python runtime dependency.
- It catches missing or malformed fields and region and postal-code mismatches. It doesn't
  catch a well-formed address that doesn't exist; the geocoders' disagreement is still the
  signal for that.
