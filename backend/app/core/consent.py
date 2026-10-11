"""Digital age of consent per country (GDPR Art. 8), as static configuration.

COUNSEL-PENDING: the values come from a secondary source and are UNVERIFIED
(docs/research/phase5-privacy-safeguarding.md, finding 3; docs/PROGRESS.md Decisions
2026-10-11 Phase 5 defaults item 4). Counsel must confirm them before launch (pre-launch
checklist). A static module rather than a table: the values change only by a reviewed code
change, and there is no admin surface to edit them. The default when the country is unknown
is 16, the GDPR default and the most protective value in the table.

Nothing in Phase 5 T1 gates on this yet (athletes have no country field): it is the single
source the UI and a later re-confirmation rule ("re-confirm when crossing the country's Art. 8
age") read. Keys are ISO 3166-1 alpha-2 codes (`UK` is accepted as an alias of `GB`).
"""

DEFAULT_DIGITAL_CONSENT_AGE = 16

DIGITAL_CONSENT_AGE: dict[str, int] = {
    # 13
    "BE": 13,
    "DK": 13,
    "EE": 13,
    "FI": 13,
    "LV": 13,
    "PT": 13,
    "SE": 13,
    "GB": 13,
    # 14
    "AT": 14,
    "BG": 14,
    "CY": 14,
    "IT": 14,
    "LT": 14,
    "ES": 14,
    # 15
    "CZ": 15,
    "FR": 15,
    "GR": 15,
    "SI": 15,
    # 16
    "DE": 16,
    "HU": 16,
    "IE": 16,
    "LU": 16,
    "NL": 16,
    "PL": 16,
    "RO": 16,
    "SK": 16,
}
"""Country code -> digital age of consent. UNVERIFIED, counsel to confirm."""

_ALIASES = {"UK": "GB"}


def digital_consent_age(country: str | None) -> int:
    """The digital age of consent for `country` (ISO alpha-2, any case), 16 when unknown."""
    if country is None:
        return DEFAULT_DIGITAL_CONSENT_AGE
    code = country.strip().upper()
    code = _ALIASES.get(code, code)
    return DIGITAL_CONSENT_AGE.get(code, DEFAULT_DIGITAL_CONSENT_AGE)
