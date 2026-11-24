"""AC3.3: wellness and soreness data are private by default and excluded from any future
sharing unless explicitly granted (docs/SAFETY_AND_LANGUAGE.md "Privacy", docs/DATA_MODEL.md
"Data categories", `app/core/sharing.py`).

The registry is pure, so these tests need no fixtures beyond `Base.metadata`.
"""

import pytest

from app.core.sharing import (
    ACCOUNT_METADATA_TABLES,
    CATEGORY_OF_TABLE,
    DEFAULT_SHARED_CATEGORIES,
    GRANTABLE_CATEGORIES,
    GRANTEE_AUTHORED_TABLES,
    ORGANIZATION_TABLES,
    OWNER_ONLY_TABLES,
    ROW_CATEGORY_TABLES,
    SENSITIVE_CATEGORIES,
    DataCategory,
    is_shared,
)
from app.db import models as _models  # noqa: F401  (registers every table on Base.metadata)
from app.db.base import Base

DOCUMENTED_CATEGORIES = {
    "training",
    "load",
    "wellness",
    "soreness",
    "journal",
    "matches",
    "cycle",
    # Phase 7b (docs/DATA_MODEL.md "Phase 7b"): record categories.
    "clinical",
    "restriction_summary",
    # Phase 7b T2b: nutrition notes and sport-psychology notes.
    "nutrition",
    "mental_health",
}


def test_registry_lists_exactly_the_documented_categories() -> None:
    assert {category.value for category in DataCategory} == DOCUMENTED_CATEGORIES
    assert all(isinstance(category, str) for category in DataCategory)


def test_default_grant_set_is_empty() -> None:
    """Nothing is shared by default, not even training data."""
    assert frozenset() == DEFAULT_SHARED_CATEGORIES
    assert isinstance(DEFAULT_SHARED_CATEGORIES, frozenset)
    for category in DataCategory:
        assert not is_shared(category, DEFAULT_SHARED_CATEGORIES)


def test_sensitive_categories_include_wellness_and_soreness_and_are_never_default_visible() -> None:
    assert {DataCategory.WELLNESS, DataCategory.SORENESS} <= SENSITIVE_CATEGORIES
    assert {
        DataCategory.WELLNESS,
        DataCategory.SORENESS,
        DataCategory.JOURNAL,
        DataCategory.CYCLE,
        DataCategory.CLINICAL,  # Phase 7b
        DataCategory.NUTRITION,  # Phase 7b T2b
        DataCategory.MENTAL_HEALTH,  # Phase 7b T2b
    } == SENSITIVE_CATEGORIES
    assert SENSITIVE_CATEGORIES.isdisjoint(DEFAULT_SHARED_CATEGORIES)
    assert isinstance(SENSITIVE_CATEGORIES, frozenset)


@pytest.mark.parametrize("category", list(DataCategory))
def test_is_shared_is_false_without_a_grant_and_true_only_with_one(
    category: DataCategory,
) -> None:
    assert is_shared(category, []) is False
    assert is_shared(category, DEFAULT_SHARED_CATEGORIES) is False
    assert is_shared(category, [category]) is True
    assert is_shared(category, {category, DataCategory.TRAINING}) is True
    others = [other for other in DataCategory if other is not category]
    assert is_shared(category, others) is False  # no category implies another


def test_a_training_grant_never_reveals_a_sensitive_category() -> None:
    """A coach with a `training` (or `load`) grant sees no wellness, soreness, journal or
    cycle data: each sensitive category needs its own grant."""
    coach_grants = {DataCategory.TRAINING, DataCategory.LOAD}
    for category in SENSITIVE_CATEGORIES:
        assert is_shared(category, coach_grants) is False
    assert is_shared(DataCategory.TRAINING, coach_grants) is True
    assert is_shared(DataCategory.WELLNESS, coach_grants | {DataCategory.WELLNESS}) is True
    assert is_shared(DataCategory.SORENESS, coach_grants | {DataCategory.WELLNESS}) is False


def test_every_athlete_owned_table_maps_to_exactly_one_category() -> None:
    """A table that stores athlete data (it has an `athlete_id`, or a `session_id` through
    which it is owned) must be in `CATEGORY_OF_TABLE`, so a future table cannot fall outside
    the sharing model unnoticed; and the registry must not name tables that do not exist."""
    tables = {table.name: table for table in Base.metadata.sorted_tables}
    owned = {
        name for name, table in tables.items() if "athlete_id" in table.c or "session_id" in table.c
    }
    # Phase 6: owner-only athlete data (wearable imports, recovery, Ask Zamor audit) has no
    # category at all, so no grant can include it; it must be registered explicitly.
    assert OWNER_ONLY_TABLES.isdisjoint(CATEGORY_OF_TABLE)
    # Phase 7b T3: `records` takes its category per row (`ROW_CATEGORY_TABLES`, through
    # `category_of_record_type`); the named column must exist on the table.
    assert owned == set(CATEGORY_OF_TABLE) | OWNER_ONLY_TABLES | set(ROW_CATEGORY_TABLES)
    for name, column in ROW_CATEGORY_TABLES.items():
        assert name in tables and column in tables[name].c, (name, column)
    assert "records" in ROW_CATEGORY_TABLES
    assert CATEGORY_OF_TABLE["restriction_summary_recipients"] is DataCategory.RESTRICTION_SUMMARY
    assert "audit_events" in ACCOUNT_METADATA_TABLES
    assert set(tables) >= OWNER_ONLY_TABLES
    assert set(CATEGORY_OF_TABLE) <= set(tables)
    assert all(isinstance(category, DataCategory) for category in CATEGORY_OF_TABLE.values())
    # Phase 5 sharing metadata references an athlete through a differently named column
    # (`owner_athlete_id`, `minor_athlete_id`): it must be registered as account metadata,
    # never as a data category, so no grant can ever include it.
    referencing = {
        name
        for name, table in tables.items()
        if any(column.name.endswith("athlete_id") for column in table.columns)
    }
    assert referencing - owned == ACCOUNT_METADATA_TABLES
    assert set(tables) >= ACCOUNT_METADATA_TABLES
    assert ACCOUNT_METADATA_TABLES.isdisjoint(CATEGORY_OF_TABLE)
    # The non-category tables: identity, profile, the pre-launch waitlist, the metadata and
    # (Phase 5 T3) rows a grantee authors about their own work, with no athlete reference, and
    # the rate-limit counters (keyed hashes, no reference to anyone) and the daily job's run
    # markers (times, status, counts) and the deletion ledger (ids of erased accounts).
    # Launch final: `auth_tokens` (emailed link token hashes) belong to the account
    # (`user_id`), not to athlete data.
    operational = {"rate_limit_events", "job_runs", "account_deletions", "auth_tokens"}
    # Phase 7b (T2): organizations, teams, seasons and memberships are team structure keyed by
    # users, with no athlete reference: they must exist, carry no column ending in
    # `athlete_id`, and sit in `ORGANIZATION_TABLES` and no other registry.
    assert set(tables) >= ORGANIZATION_TABLES
    assert ORGANIZATION_TABLES.isdisjoint(referencing)
    assert ORGANIZATION_TABLES.isdisjoint(owned)
    for name in ORGANIZATION_TABLES:
        assert not any(c.name.endswith("athlete_id") for c in tables[name].columns), name
    assert set(tables) - owned == {"users", "athletes", "waitlist_signups"} | operational | (
        ACCOUNT_METADATA_TABLES | GRANTEE_AUTHORED_TABLES | ORGANIZATION_TABLES
    )
    assert set(tables) >= GRANTEE_AUTHORED_TABLES
    assert GRANTEE_AUTHORED_TABLES.isdisjoint(CATEGORY_OF_TABLE)
    assert GRANTEE_AUTHORED_TABLES.isdisjoint(ACCOUNT_METADATA_TABLES)
    assert GRANTEE_AUTHORED_TABLES.isdisjoint(referencing)
    # Every registry is pairwise disjoint, so every table is in exactly one.
    registries = {
        "category": set(CATEGORY_OF_TABLE),
        "owner_only": set(OWNER_ONLY_TABLES),
        "account_metadata": set(ACCOUNT_METADATA_TABLES),
        "grantee_authored": set(GRANTEE_AUTHORED_TABLES),
        "row_category": set(ROW_CATEGORY_TABLES),
        "organization": set(ORGANIZATION_TABLES),
    }
    names = list(registries)
    for i, first in enumerate(names):
        for second in names[i + 1 :]:
            assert registries[first].isdisjoint(registries[second]), (first, second)


def test_grantable_categories_exclude_journal_and_cycle() -> None:
    """Phase 5: a grant may name only categories with a shared read path; journal and cycle
    are never grantable yet, and nothing is grantable by default. Phase 7b adds the two record
    categories (role-restricted, `ROLES_FOR_CATEGORY`)."""
    assert {
        DataCategory.TRAINING,
        DataCategory.LOAD,
        DataCategory.WELLNESS,
        DataCategory.SORENESS,
        DataCategory.MATCHES,
        DataCategory.CLINICAL,
        DataCategory.RESTRICTION_SUMMARY,
        DataCategory.NUTRITION,  # Phase 7b T2b
    } == GRANTABLE_CATEGORIES
    assert DataCategory.JOURNAL not in GRANTABLE_CATEGORIES
    assert DataCategory.CYCLE not in GRANTABLE_CATEGORIES
    assert DataCategory.MENTAL_HEALTH not in GRANTABLE_CATEGORIES  # T2b: never grantable


def test_phase3_tables_are_in_the_expected_categories() -> None:
    assert CATEGORY_OF_TABLE["wellness_checkins"] is DataCategory.WELLNESS
    assert CATEGORY_OF_TABLE["soreness_entries"] is DataCategory.SORENESS
    assert CATEGORY_OF_TABLE["vocabulary_entries"] is DataCategory.TRAINING
    # The narrative is built partly from wellness facts: it takes the most restrictive
    # category of its inputs, so a `load` grant alone never reveals wellness-derived text.
    assert CATEGORY_OF_TABLE["weekly_reports"] is DataCategory.WELLNESS
    assert CATEGORY_OF_TABLE["weekly_reports"] in SENSITIVE_CATEGORIES
    assert not is_shared(CATEGORY_OF_TABLE["weekly_reports"], {DataCategory.LOAD})
    for table in ("sessions", "activities", "corrections", "parse_runs"):
        assert CATEGORY_OF_TABLE[table] is DataCategory.TRAINING
    assert CATEGORY_OF_TABLE["load_estimates"] is DataCategory.LOAD
    # Both Phase 3 self-report tables are sensitive and therefore never in the default set.
    for table in ("wellness_checkins", "soreness_entries"):
        assert CATEGORY_OF_TABLE[table] in SENSITIVE_CATEGORIES
        assert not is_shared(CATEGORY_OF_TABLE[table], DEFAULT_SHARED_CATEGORIES)


def test_phase4_tables_are_in_the_expected_categories() -> None:
    """Phase 4 decision 6: matches and tournaments are `matches`, equipment and its events are
    `training`; weather context lives on `sessions` (training). None is sensitive, and none is
    shared by default."""
    assert CATEGORY_OF_TABLE["matches"] is DataCategory.MATCHES
    assert CATEGORY_OF_TABLE["tournaments"] is DataCategory.MATCHES
    assert CATEGORY_OF_TABLE["equipment"] is DataCategory.TRAINING
    assert CATEGORY_OF_TABLE["equipment_events"] is DataCategory.TRAINING
    for table in ("matches", "tournaments", "equipment", "equipment_events"):
        assert CATEGORY_OF_TABLE[table] not in SENSITIVE_CATEGORIES
        assert not is_shared(CATEGORY_OF_TABLE[table], DEFAULT_SHARED_CATEGORIES)
    # A `training` grant alone never reveals matches or tournaments.
    assert not is_shared(CATEGORY_OF_TABLE["matches"], {DataCategory.TRAINING})


def test_phase5_planning_tables_are_in_the_expected_registries() -> None:
    """Phase 5 T3: an athlete's planned sessions (own plans and coach proposals) are their
    `training` data; a coach's `group_plans` row holds only the coach's own title and plan (no
    athlete reference) and is registered as grantee-authored, never shareable."""
    assert CATEGORY_OF_TABLE["planned_sessions"] is DataCategory.TRAINING
    assert not is_shared(CATEGORY_OF_TABLE["planned_sessions"], DEFAULT_SHARED_CATEGORIES)
    assert not is_shared(CATEGORY_OF_TABLE["planned_sessions"], {DataCategory.LOAD})
    assert frozenset({"group_plans"}) == GRANTEE_AUTHORED_TABLES
    group_plans = Base.metadata.tables["group_plans"]
    assert not any(column.name.endswith("athlete_id") for column in group_plans.columns)
    assert {fk.column.table.name for fk in group_plans.foreign_keys} == {"users"}
