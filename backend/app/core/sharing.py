"""Data-category registry for sharing (docs/SAFETY_AND_LANGUAGE.md "Privacy",
docs/DATA_MODEL.md "Data categories"; AC3.3).

Everything an athlete stores is private by default. Sharing, when it arrives in Phase 5, is
per data category, per grantee and revocable: a grantee sees a category only if the athlete
(or, for a minor, the guardian) granted exactly that category. This module is the single
list of categories and the one function Phase 5 must consult before showing anything to
anyone but the owner. Nothing here reads the database; it is pure so it can be imported from
any layer and tested without fixtures.

Rules this module encodes:
- `DEFAULT_SHARED_CATEGORIES` is empty and stays empty. There is no "visible by default"
  category, not even `training`.
- `SENSITIVE_CATEGORIES` (wellness, soreness/pain, journal, menstrual cycle) are never part of
  any default-visible set and never bundled into another category's grant; each needs its own
  explicit grant (docs/SAFETY_AND_LANGUAGE.md: "never included in coach views without an
  explicit grant for that category").
- Every table that stores athlete data maps to exactly one category in `CATEGORY_OF_TABLE`;
  a test asserts no athlete-owned table in `Base.metadata` is missing, so a new table cannot
  silently fall outside the sharing model.
- A derived artefact takes the most restrictive category among its inputs. `weekly_reports`
  (the weekly narrative) is built from load and wellness facts, so it is `wellness`: a future
  `load` grant must never expose wellness-derived text (docs/SAFETY_AND_LANGUAGE.md). Phase 5
  may later split out a load-only narrative with its own `load` mapping.
"""

from collections.abc import Iterable
from enum import StrEnum


class DataCategory(StrEnum):
    """The categories a sharing grant is scoped to (docs/DATA_MODEL.md)."""

    TRAINING = "training"
    LOAD = "load"
    WELLNESS = "wellness"
    SORENESS = "soreness"
    JOURNAL = "journal"
    MATCHES = "matches"
    CYCLE = "cycle"


DEFAULT_SHARED_CATEGORIES: frozenset[DataCategory] = frozenset()
"""What a new grantee sees before any grant: nothing. Must stay empty."""

SENSITIVE_CATEGORIES: frozenset[DataCategory] = frozenset(
    {
        DataCategory.WELLNESS,
        DataCategory.SORENESS,
        DataCategory.JOURNAL,
        DataCategory.CYCLE,
    }
)
"""Health-adjacent categories. Never in any default-visible set; Phase 5 must require an
explicit grant per category and must not derive access to one from a grant to another."""

CATEGORY_OF_TABLE: dict[str, DataCategory] = {
    "sessions": DataCategory.TRAINING,
    "activities": DataCategory.TRAINING,
    "corrections": DataCategory.TRAINING,
    "parse_runs": DataCategory.TRAINING,
    "vocabulary_entries": DataCategory.TRAINING,
    "load_estimates": DataCategory.LOAD,
    "weekly_reports": DataCategory.WELLNESS,  # derived from load + wellness: most restrictive
    "wellness_checkins": DataCategory.WELLNESS,
    "soreness_entries": DataCategory.SORENESS,
    # Phase 4 (decision 6): matches and tournaments are `matches`; equipment is `training`.
    # Session weather context lives on `sessions` (training).
    "matches": DataCategory.MATCHES,
    "tournaments": DataCategory.MATCHES,
    "equipment": DataCategory.TRAINING,
    "equipment_events": DataCategory.TRAINING,
}
"""Table name -> the category a grant must name before any row of it leaves its owner.
`users`, `athletes` and `waitlist_signups` are not data categories: the profile is shown only
through `/auth/me`, and the waitlist is never joined to athlete data."""


def is_shared(category: DataCategory, grants: Iterable[DataCategory]) -> bool:
    """True only when `category` was explicitly granted.

    `grants` is the set of categories one grantee was given by the owner (or guardian). No
    category is implied by another and none is shared without a grant, so this is a plain
    membership test; it exists so every future read path asks the same question the same way.
    """
    return category in set(grants)
