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
- Phase 7b (docs/DATA_MODEL.md "Phase 7b"): `clinical` (sensitive) and `restriction_summary` are
  record categories. Neither is ever default or implied by another; each is grantable only to
  the roles in `ROLES_FOR_CATEGORY`. A `records` row takes its category from its own
  `record_type` (`category_of_record_type`), so `records` sits in `ROW_CATEGORY_TABLES`, not in
  `CATEGORY_OF_TABLE`.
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
    CLINICAL = "clinical"
    """Phase 7b: clinical notes written by a physio or clinician. Sensitive."""
    RESTRICTION_SUMMARY = "restriction_summary"
    """Phase 7b: an approved restriction summary (a few fixed lines and dates) derived from
    clinical work and addressed to named staff. Never exposes the clinical note itself."""


class RecordType(StrEnum):
    """`records.record_type` (Phase 7b, docs/DATA_MODEL.md "Phase 7b"). Pure, so the category
    mapping below can live next to the categories without importing the API schemas."""

    PRACTICE_NOTE = "practice_note"
    CLINICAL_NOTE = "clinical_note"
    RESTRICTION_SUMMARY = "restriction_summary"


DEFAULT_SHARED_CATEGORIES: frozenset[DataCategory] = frozenset()
"""What a new grantee sees before any grant: nothing. Must stay empty."""

SENSITIVE_CATEGORIES: frozenset[DataCategory] = frozenset(
    {
        DataCategory.WELLNESS,
        DataCategory.SORENESS,
        DataCategory.JOURNAL,
        DataCategory.CYCLE,
        DataCategory.CLINICAL,
    }
)
"""Health-adjacent categories. Never in any default-visible set; Phase 5 must require an
explicit grant per category and must not derive access to one from a grant to another.
`restriction_summary` is deliberately not here: it is the shared derivative a clinician writes
so that coaches never need `clinical`; it is still never default and never implied."""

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
    # Phase 5 T3: an athlete's planned sessions (own plans and coaches' proposals) are their
    # training data; the coach sees a proposal's status only through a `training` grant.
    "planned_sessions": DataCategory.TRAINING,
}
"""Table name -> the category a grant must name before any row of it leaves its owner.
`users`, `athletes` and `waitlist_signups` are not data categories: the profile is shown only
through `/auth/me`, and the waitlist is never joined to athlete data."""

ACCOUNT_METADATA_TABLES: frozenset[str] = frozenset(
    {"grants", "guardian_invites", "guardian_links", "access_log"}
)
"""Phase 5 sharing metadata: who may see what (`grants`), guardian verification
(`guardian_invites`, `guardian_links`) and who viewed what (`access_log`). They reference an
athlete (`owner_athlete_id` / `minor_athlete_id`) but are not athlete data a grant can expose:
no `DataCategory` maps to them, so no grant can ever include them. They are shown only through
the owner's own sharing endpoints and the guardian's own guardian endpoints
(docs/API.md "Sharing (Phase 5)"), and must be covered by Phase 6 export and deletion. The
registry test treats every table with a column ending in `athlete_id` as athlete-referencing:
it must be in `CATEGORY_OF_TABLE` or here, never in both."""

GRANTEE_AUTHORED_TABLES: frozenset[str] = frozenset({"group_plans"})
"""Phase 5 T3: rows a grantee (a coach) authors about their own work, holding no athlete data
and no athlete reference: `group_plans` (the coach's title, date and plan). Each recipient's
copy is a `planned_sessions` row, which is the athlete's `training` data. Shown only to the
author (docs/API.md "Planning (Phase 5)"); no `DataCategory` maps to them, so no grant includes
them. Covered by Phase 6 export and deletion of the author's account."""

OWNER_ONLY_TABLES: frozenset[str] = frozenset(
    {
        "wearable_workouts",
        "recovery_metrics",
        "import_batches",
        "import_jobs",
        "coach_qa_audit",
        "provider_connections",
        "oauth_states",
    }
)
"""Phase 6: athlete data with no `DataCategory`, so no grant can ever include it: imported
wearable workouts, recovery metrics (resting heart rate, HRV, sleep), import records, the
background import jobs (launch final L4, migration 0019) and the Ask Zamor audit; and
(integrations, migration 0016) provider connections and OAuth states.
Shown only to the owner through their own endpoints (docs/API.md "Imports",
"Recovery", "Ask Zamor"); no shared read path exists. Covered by export and deletion. A table
with an `athlete_id` must be in `CATEGORY_OF_TABLE` or here, never in both (test-enforced)."""

GRANTABLE_CATEGORIES: frozenset[DataCategory] = frozenset(
    {
        DataCategory.TRAINING,
        DataCategory.LOAD,
        DataCategory.WELLNESS,
        DataCategory.SORENESS,
        DataCategory.MATCHES,
        DataCategory.CLINICAL,
        DataCategory.RESTRICTION_SUMMARY,
    }
)
"""Categories a grant may name: those with a shared read path. `journal` (no journal
sharing in Phase 5; free text such as session notes is withheld from every shared payload) and
`cycle` (out of scope; never visible to coaches of minors) are rejected with a 422. Phase 7b
adds `clinical` and `restriction_summary`, each limited to the roles in `ROLES_FOR_CATEGORY`."""

ROLES_FOR_CATEGORY: dict[DataCategory, frozenset[str]] = {
    DataCategory.CLINICAL: frozenset({"physio", "clinician"}),
    DataCategory.RESTRICTION_SUMMARY: frozenset({"coach", "s_and_c", "physio", "clinician"}),
}
"""Phase 7b (P7-D3): grant roles (`app.schemas.sharing.GrantRole` values; plain strings here to
keep this module free of schema imports) that may hold a grant naming the category. A category
not listed here is open to every role, exactly as before Phase 7b. Enforced on
`GrantCreate` (schema), on `PATCH /sharing/grants/{id}` (service, the role is stored) and, as
defence in depth, by `app.core.permissions.grant_allows`."""

CATEGORY_OF_RECORD_TYPE: dict[RecordType, DataCategory] = {
    RecordType.PRACTICE_NOTE: DataCategory.TRAINING,
    RecordType.CLINICAL_NOTE: DataCategory.CLINICAL,
    RecordType.RESTRICTION_SUMMARY: DataCategory.RESTRICTION_SUMMARY,
}
"""Phase 7b (P7-D3): the category a grant must name before a non-author reads a record of that
type. Total over `RecordType` (test-enforced)."""

ROW_CATEGORY_TABLES: dict[str, str] = {"records": "record_type"}
"""Phase 7b: athlete data whose category is chosen per row, by the named column, through
`category_of_record_type`. `records` has an `athlete_id`, so the registry test requires it here
and in no other registry; every read path asks `category_of_record_type(row.record_type)`
before `authorize`. A stored value that is not a `RecordType` has no category and is never
shown to anyone but the subject athlete and the author (fail closed)."""

ORGANIZATION_TABLES: frozenset[str] = frozenset(
    {"organizations", "teams", "seasons", "memberships"}
)
"""Phase 7b: team structure and membership (who belongs to which team, in which role). Keyed by
users, with no column ending in `athlete_id`: none is athlete data and no `DataCategory` maps to
them, so no grant includes them. Membership is not consent: it unlocks no athlete data
(docs/ROADMAP.md "Phases 7b-7e"). Shown only through the team endpoints (docs/API.md
"Organizations and teams (Phase 7b)"); covered by account export and deletion."""


def category_of_record_type(record_type: RecordType) -> DataCategory:
    """The category a non-author's grant must name to read a record of `record_type`. Pure."""
    return CATEGORY_OF_RECORD_TYPE[record_type]


def role_may_hold(role: str, category: DataCategory) -> bool:
    """True when a grant with `role` may name `category` (`ROLES_FOR_CATEGORY`). Pure."""
    allowed = ROLES_FOR_CATEGORY.get(category)
    return allowed is None or role in allowed


def is_shared(category: DataCategory, grants: Iterable[DataCategory]) -> bool:
    """True only when `category` was explicitly granted.

    `grants` is the set of categories one grantee was given by the owner (or guardian). No
    category is implied by another and none is shared without a grant, so this is a plain
    membership test; it exists so every future read path asks the same question the same way.
    """
    return category in set(grants)
