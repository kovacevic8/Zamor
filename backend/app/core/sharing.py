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
- Phase 7b T2b (owner 2026-10-28): `nutrition` (sensitive; nutrition notes) and `mental_health`
  (highly sensitive; sport-psychology notes). `nutrition` is grantable only to the roles in
  `ROLES_FOR_CATEGORY`; `mental_health` is never grantable to anyone: a `psych_note` is read only
  by its author and its subject athlete (`READER_ROLES_FOR_RECORD_TYPE` is empty for it).
- `ROLES_FOR_CATEGORY` is total over `GRANTABLE_CATEGORIES` (test-enforced): every grantable
  category names exactly the grant roles that may hold it, and `role_may_hold` is false for any
  category it does not list (fail closed).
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
    NUTRITION = "nutrition"
    """Phase 7b T2b: nutrition notes written by a nutritionist. Sensitive; grantable only to
    nutritionist, clinician, physio and athletic trainer."""
    MENTAL_HEALTH = "mental_health"
    """Phase 7b T2b: sport-psychology notes. Highly sensitive and never grantable: only the
    author and the subject athlete read them."""


class RecordType(StrEnum):
    """`records.record_type` (Phase 7b, docs/DATA_MODEL.md "Phase 7b"). Pure, so the category
    mapping below can live next to the categories without importing the API schemas."""

    PRACTICE_NOTE = "practice_note"
    CLINICAL_NOTE = "clinical_note"
    RESTRICTION_SUMMARY = "restriction_summary"
    NUTRITION_NOTE = "nutrition_note"
    """Phase 7b T2b: written by a nutritionist (category `nutrition`)."""
    PSYCH_NOTE = "psych_note"
    """Phase 7b T2b: written by a sport psychologist (category `mental_health`). Author and
    subject athlete only; behind `CLINICAL_NOTES_ENABLED`."""


DEFAULT_SHARED_CATEGORIES: frozenset[DataCategory] = frozenset()
"""What a new grantee sees before any grant: nothing. Must stay empty."""

SENSITIVE_CATEGORIES: frozenset[DataCategory] = frozenset(
    {
        DataCategory.WELLNESS,
        DataCategory.SORENESS,
        DataCategory.JOURNAL,
        DataCategory.CYCLE,
        DataCategory.CLINICAL,
        DataCategory.NUTRITION,
        DataCategory.MENTAL_HEALTH,
    }
)
"""Health-adjacent categories. Never in any default-visible set; Phase 5 must require an
explicit grant per category and must not derive access to one from a grant to another.
`restriction_summary` is deliberately not here: it is the shared derivative a clinician writes
so that coaches never need `clinical`; it is still never default and never implied. Phase 7b
T2b adds `nutrition` and `mental_health` (the latter also never grantable)."""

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
    # 2026-12-02: a rest-day mark says the athlete did not train that day; it belongs with the
    # sessions and is never shared more widely than they are.
    "rest_days": DataCategory.TRAINING,
    # Phase 7b T3: every row is one named recipient of one restriction summary about the
    # athlete (`athlete_id`); it is part of the summary and shares its category.
    "restriction_summary_recipients": DataCategory.RESTRICTION_SUMMARY,
}
"""Table name -> the category a grant must name before any row of it leaves its owner.
`users`, `athletes` and `waitlist_signups` are not data categories: the profile is shown only
through `/auth/me`, and the waitlist is never joined to athlete data."""

ACCOUNT_METADATA_TABLES: frozenset[str] = frozenset(
    {"grants", "guardian_invites", "guardian_links", "access_log", "audit_events"}
)
"""Phase 5 sharing metadata: who may see what (`grants`), guardian verification
(`guardian_invites`, `guardian_links`) and who viewed what (`access_log`). They reference an
athlete (`owner_athlete_id` / `minor_athlete_id`) but are not athlete data a grant can expose:
no `DataCategory` maps to them, so no grant can ever include them. They are shown only through
the owner's own sharing endpoints and the guardian's own guardian endpoints
(docs/API.md "Sharing (Phase 5)"), and must be covered by Phase 6 export and deletion. The
registry test treats every table with a column ending in `athlete_id` as athlete-referencing:
it must be in `CATEGORY_OF_TABLE` or here, never in both. Phase 7b T3: `audit_events`
(append-only, references an athlete through `subject_athlete_id`, like `access_log`)."""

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
        "ai_activity_profiles",
        "illness_notes",
        "health_problems",
        "measurements",
    }
)
"""Phase 6: athlete data with no `DataCategory`, so no grant can ever include it: imported
wearable workouts, recovery metrics (resting heart rate, HRV, sleep), import records, the
background import jobs (launch final L4, migration 0019) and the Ask Zamor audit; and
(integrations, migration 0016) provider connections and OAuth states; and (ADR 0003, migration
0027) the stored AI activity profiles with their raw model answers: a grantee sees only the
engine's checked values, through `load_estimates` under the `load` category; and (medical and
biomechanics review, migration 0028) the athlete's own illness notes, health-problem records
and professional measurements, which are private to the athlete: for a minor too, no adult
reads them under any grant.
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
        DataCategory.NUTRITION,
    }
)
"""Categories a grant may name: those with a shared read path. `journal` (no journal
sharing in Phase 5; free text such as session notes is withheld from every shared payload) and
`cycle` (out of scope; never visible to coaches of minors) are rejected with a 422. Phase 7b
adds `clinical` and `restriction_summary`, and T2b `nutrition`, each limited to the roles in
`ROLES_FOR_CATEGORY`. `mental_health` is never grantable (a 422 like `journal`)."""

_PRE_7B_ROLES = frozenset({"coach", "s_and_c", "physio", "guardian", "family", "clinician"})
"""Every grant role that existed before T2b: each keeps every pre-7b category, as before."""
_HEALTH_STAFF = frozenset({"physio", "athletic_trainer", "clinician"})
"""Physio-equivalent health staff (owner 2026-10-28: an athletic trainer has the physio's
rights everywhere)."""

ROLES_FOR_CATEGORY: dict[DataCategory, frozenset[str]] = {
    DataCategory.TRAINING: _PRE_7B_ROLES | {"athletic_trainer", "nutritionist"},
    DataCategory.LOAD: _PRE_7B_ROLES | {"athletic_trainer", "nutritionist"},
    DataCategory.WELLNESS: _PRE_7B_ROLES
    | {"athletic_trainer", "nutritionist", "sport_psychologist"},
    DataCategory.SORENESS: _PRE_7B_ROLES | {"athletic_trainer"},
    DataCategory.MATCHES: _PRE_7B_ROLES | {"athletic_trainer", "nutritionist"},
    DataCategory.CLINICAL: _HEALTH_STAFF,
    DataCategory.RESTRICTION_SUMMARY: _HEALTH_STAFF | {"coach", "s_and_c"},
    DataCategory.NUTRITION: _HEALTH_STAFF | {"nutritionist"},
}
"""Phase 7b (P7-D3, T2b): the grant roles (`app.schemas.sharing.GrantRole` values; plain strings
here to keep this module free of schema imports) that may hold a grant naming the category.
Total over `GRANTABLE_CATEGORIES` (test-enforced); a category not listed (`journal`, `cycle`,
`mental_health`) is held by no role. Least privilege for the T2b roles (docs/PROGRESS.md
P7-D25): a nutritionist holds `training`, `load`, `wellness`, `matches` and `nutrition` (not
`soreness`, `clinical` or `restriction_summary`); a sport psychologist holds `wellness` only; an
athletic trainer holds exactly what a physio holds. Enforced on `GrantCreate` (schema), on
`PATCH /sharing/grants/{id}` (service, the role is stored), on accepting an invitation (a stored
row breaking it is a 404) and, as defence in depth, by `app.core.permissions.grant_allows`."""

CATEGORY_OF_RECORD_TYPE: dict[RecordType, DataCategory] = {
    RecordType.PRACTICE_NOTE: DataCategory.TRAINING,
    RecordType.CLINICAL_NOTE: DataCategory.CLINICAL,
    RecordType.RESTRICTION_SUMMARY: DataCategory.RESTRICTION_SUMMARY,
    RecordType.NUTRITION_NOTE: DataCategory.NUTRITION,
    RecordType.PSYCH_NOTE: DataCategory.MENTAL_HEALTH,
}
"""Phase 7b (P7-D3): the category a grant must name before a non-author reads a record of that
type. Total over `RecordType` (test-enforced). `psych_note` maps to `mental_health`, which no
grant can name, so no grant ever reads one."""

READER_ROLES_FOR_RECORD_TYPE: dict[RecordType, frozenset[str]] = {
    RecordType.PRACTICE_NOTE: _HEALTH_STAFF | {"coach", "s_and_c"},
    RecordType.CLINICAL_NOTE: _HEALTH_STAFF,
    RecordType.RESTRICTION_SUMMARY: _HEALTH_STAFF | {"coach", "s_and_c"},
    RecordType.NUTRITION_NOTE: _HEALTH_STAFF | {"nutritionist"},
    RecordType.PSYCH_NOTE: frozenset(),
}
"""Phase 7b T2b (owner 2026-10-28: "no role reads another discipline's notes by default";
P7-D13: guardian and family never read records): the grant roles whose grantee may read
someone else's record of that type, in addition to holding a live grant naming
`category_of_record_type` in the record's team scope. The subject athlete and the author are
not roles and are handled by the read rules (P7-D1, D2). Total over `RecordType`
(test-enforced); each set is a subset of the roles that may hold the type's category. A
nutritionist or sport psychologist never reads practice, clinical or restriction-summary
records, even with a `training` grant; nobody but author and athlete reads a `psych_note`.
Enforced by the T3 records service."""

WRITER_ROLES_FOR_RECORD_TYPE: dict[RecordType, tuple[frozenset[str], DataCategory]] = {
    RecordType.PRACTICE_NOTE: (frozenset({"coach", "s_and_c"}), DataCategory.TRAINING),
    RecordType.CLINICAL_NOTE: (_HEALTH_STAFF, DataCategory.CLINICAL),
    RecordType.RESTRICTION_SUMMARY: (_HEALTH_STAFF, DataCategory.CLINICAL),
    RecordType.NUTRITION_NOTE: (frozenset({"nutritionist"}), DataCategory.NUTRITION),
    RecordType.PSYCH_NOTE: (frozenset({"sport_psychologist"}), DataCategory.WELLNESS),
}
"""Phase 7b (P7-D6, T2b): a grantee writes a record of the type about another athlete only with
one of these grant roles and a live grant naming the category, in the record's team scope. The
athlete's own practice notes are separate (P7-D6). `psych_note` names `wellness` because
`mental_health` is never grantable and `wellness` is the only category a sport psychologist may
hold: their live grant is the athlete's consent to be documented. Total over `RecordType`
(test-enforced). Enforced by the T3 records service."""

RECORD_TYPES_BEHIND_CLINICAL_NOTES_SETTING: frozenset[RecordType] = frozenset(
    {RecordType.CLINICAL_NOTE, RecordType.PSYCH_NOTE}
)
"""Creating, revising or approving these is `404 not_found` while `CLINICAL_NOTES_ENABLED` is
false (AC7b.8; T2b adds `psych_note`). Enforced by the T3 records service."""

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
    """True when a grant with `role` may name `category` (`ROLES_FOR_CATEGORY`); false for a
    category no role may hold (fail closed). Pure."""
    return role in ROLES_FOR_CATEGORY.get(category, frozenset())


def role_may_read_record(role: str, record_type: RecordType) -> bool:
    """True when a grantee in `role` may read another person's `record_type` record, given the
    matching live grant (`READER_ROLES_FOR_RECORD_TYPE`). Pure."""
    return role in READER_ROLES_FOR_RECORD_TYPE.get(record_type, frozenset())


def is_shared(category: DataCategory, grants: Iterable[DataCategory]) -> bool:
    """True only when `category` was explicitly granted.

    `grants` is the set of categories one grantee was given by the owner (or guardian). No
    category is implied by another and none is shared without a grant, so this is a plain
    membership test; it exists so every future read path asks the same question the same way.
    """
    return category in set(grants)
