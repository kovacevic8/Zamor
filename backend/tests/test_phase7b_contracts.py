"""Phase 7b T1 contracts: record categories and registries (`app.core.sharing`), the grant
role/category rule, the team and record DTOs and the `CLINICAL_NOTES_ENABLED` setting
(docs/DATA_MODEL.md "Phase 7b", docs/API.md "Organizations and teams (Phase 7b)", "Records
(Phase 7b)").

Pure tests apart from the two `POST /sharing/grants` checks, which prove the role/category
rule is enforced on the live route and that grants naming only pre-7b categories behave as
before.
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from app.core.config import Settings
from app.core.permissions import grant_allows
from app.core.sharing import (
    ACCOUNT_METADATA_TABLES,
    CATEGORY_OF_RECORD_TYPE,
    CATEGORY_OF_TABLE,
    DEFAULT_SHARED_CATEGORIES,
    GRANTABLE_CATEGORIES,
    GRANTEE_AUTHORED_TABLES,
    ORGANIZATION_TABLES,
    OWNER_ONLY_TABLES,
    ROLES_FOR_CATEGORY,
    ROW_CATEGORY_TABLES,
    SENSITIVE_CATEGORIES,
    DataCategory,
    RecordType,
    category_of_record_type,
    is_shared,
    role_may_hold,
)
from app.db.models import Athlete, Grant
from app.schemas.records import (
    MAX_CLINICAL_NOTE_CHARS,
    MAX_PRACTICE_NOTE_CHARS,
    MAX_RESTRICTION_LINE_CHARS,
    MAX_RESTRICTION_LINES,
    MAX_SUMMARY_DAYS,
    SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS,
    RecordApproveRequest,
    RecordCreate,
    RecordRevision,
    RestrictionShareConfirmation,
)
from app.schemas.sharing import ADULT_GRANTEE_ROLES, GrantCreate, GrantPatch, GrantRole
from app.schemas.teams import (
    INVITABLE_BY,
    INVITABLE_ROLES,
    MembershipInvitationCreate,
    OrganizationCreate,
    SeasonCreate,
    TeamCreate,
    TeamRole,
)
from tests.test_permissions import (  # noqa: F401  (fixtures)
    ADULT_DOB,
    NOW,
    World,
    clock,
    world,
)

REPO = Path(__file__).resolve().parents[2]
CREATE = TypeAdapter(RecordCreate)
REVISE = TypeAdapter(RecordRevision)
ATHLETE_ID = str(uuid.uuid4())
RECIPIENT_ID = str(uuid.uuid4())
EVENT_AT = "2026-10-20T09:00:00Z"
NEW_CATEGORIES = (DataCategory.CLINICAL, DataCategory.RESTRICTION_SUMMARY)


# --- categories and registries --------------------------------------------------------------


def test_new_categories_are_never_default_and_never_implied() -> None:
    assert frozenset() == DEFAULT_SHARED_CATEGORIES
    for category in NEW_CATEGORIES:
        assert category not in DEFAULT_SHARED_CATEGORIES
        assert category in GRANTABLE_CATEGORIES
        assert not is_shared(category, DEFAULT_SHARED_CATEGORIES)
        everything_else = [other for other in DataCategory if other is not category]
        assert not is_shared(category, everything_else)
    # A clinical grant never reveals the summary category and vice versa.
    assert not is_shared(DataCategory.RESTRICTION_SUMMARY, {DataCategory.CLINICAL})
    assert not is_shared(DataCategory.CLINICAL, {DataCategory.RESTRICTION_SUMMARY})


def test_clinical_is_sensitive_and_the_summary_is_its_shared_derivative() -> None:
    assert DataCategory.CLINICAL in SENSITIVE_CATEGORIES
    assert DataCategory.RESTRICTION_SUMMARY not in SENSITIVE_CATEGORIES
    assert DataCategory.CLINICAL.value == "clinical"
    assert DataCategory.RESTRICTION_SUMMARY.value == "restriction_summary"


def test_record_type_mapping_is_total_and_matches_p7_d3() -> None:
    assert set(CATEGORY_OF_RECORD_TYPE) == set(RecordType)
    assert {t.value for t in RecordType} == {
        "practice_note",
        "clinical_note",
        "restriction_summary",
        "nutrition_note",  # T2b
        "psych_note",  # T2b
    }
    assert category_of_record_type(RecordType.PRACTICE_NOTE) is DataCategory.TRAINING
    assert category_of_record_type(RecordType.CLINICAL_NOTE) is DataCategory.CLINICAL
    assert (
        category_of_record_type(RecordType.RESTRICTION_SUMMARY) is DataCategory.RESTRICTION_SUMMARY
    )
    assert category_of_record_type(RecordType.NUTRITION_NOTE) is DataCategory.NUTRITION
    assert category_of_record_type(RecordType.PSYCH_NOTE) is DataCategory.MENTAL_HEALTH
    for record_type in RecordType:
        if record_type is RecordType.PSYCH_NOTE:
            # T2b: `mental_health` is never grantable; author and athlete only.
            assert category_of_record_type(record_type) not in GRANTABLE_CATEGORIES
        else:
            assert category_of_record_type(record_type) in GRANTABLE_CATEGORIES


def test_role_restrictions_follow_p7_d3() -> None:
    # T2b: the map is total over the grantable categories (tests/test_phase7b_roles.py has
    # the full role x category table); `athletic_trainer` has the physio's rights.
    assert set(ROLES_FOR_CATEGORY) == set(GRANTABLE_CATEGORIES)
    known = {role.value for role in GrantRole}
    for roles in ROLES_FOR_CATEGORY.values():
        assert roles <= known
    assert ROLES_FOR_CATEGORY[DataCategory.CLINICAL] == {"physio", "clinician", "athletic_trainer"}
    assert ROLES_FOR_CATEGORY[DataCategory.RESTRICTION_SUMMARY] == {
        "coach",
        "s_and_c",
        "physio",
        "clinician",
        "athletic_trainer",
    }
    for role in ("coach", "s_and_c", "guardian", "family", "team_manager", "org_admin"):
        assert not role_may_hold(role, DataCategory.CLINICAL)
    for role in ("guardian", "family", "team_manager", "org_admin"):
        assert not role_may_hold(role, DataCategory.RESTRICTION_SUMMARY)
    # Categories that existed before Phase 7b stay open to every role that existed before
    # T2b (the T2b roles hold them by least privilege, P7-D25).
    old = GRANTABLE_CATEGORIES - set(NEW_CATEGORIES) - {DataCategory.NUTRITION}
    t2b = {"nutritionist", "sport_psychologist", "athletic_trainer"}
    for category in old:
        for role in GrantRole:
            if role.value not in t2b:
                assert role_may_hold(role.value, category)


def test_phase7b_registries_are_disjoint_from_every_other_registry() -> None:
    """The tables themselves arrive with migrations 0021 / 0022 (T2 / T3), which extend
    `test_sharing.test_every_athlete_owned_table_maps_to_exactly_one_category` to these
    registries; until then the names must not collide with any existing registration."""
    registries: dict[str, set[str]] = {
        "category": set(CATEGORY_OF_TABLE),
        "account_metadata": set(ACCOUNT_METADATA_TABLES),
        "grantee_authored": set(GRANTEE_AUTHORED_TABLES),
        "owner_only": set(OWNER_ONLY_TABLES),
        "row_category": set(ROW_CATEGORY_TABLES),
        "organization": set(ORGANIZATION_TABLES),
    }
    names = list(registries)
    for i, first in enumerate(names):
        for second in names[i + 1 :]:
            assert registries[first].isdisjoint(registries[second]), (first, second)
    assert ROW_CATEGORY_TABLES == {"records": "record_type"}
    assert {"organizations", "teams", "seasons", "memberships"} == ORGANIZATION_TABLES
    assert not any(name.endswith("athlete_id") for name in ORGANIZATION_TABLES)


# --- grant roles ----------------------------------------------------------------------------


def _grant_body(role: str, categories: list[str]) -> dict[str, Any]:
    return {
        "grantee_email": "someone@example.com",
        "role": role,
        "categories": categories,
        "purpose": "Return to play",
        "ends_at": (NOW + dt.timedelta(days=30)).isoformat(),
    }


def test_clinician_is_a_grant_role_needing_guardian_approval_by_default() -> None:
    assert GrantRole.CLINICIAN.value == "clinician"
    assert GrantRole.CLINICIAN in ADULT_GRANTEE_ROLES
    GrantCreate.model_validate(_grant_body("clinician", ["clinical", "training"]))


@pytest.mark.parametrize(
    ("role", "categories", "ok"),
    [
        ("physio", ["clinical"], True),
        ("clinician", ["clinical", "restriction_summary"], True),
        ("coach", ["restriction_summary", "training"], True),
        ("s_and_c", ["restriction_summary"], True),
        ("coach", ["clinical"], False),
        ("s_and_c", ["clinical", "training"], False),
        ("guardian", ["restriction_summary"], False),
        ("family", ["clinical"], False),
        ("family", ["restriction_summary"], False),
    ],
)
def test_grant_create_enforces_the_role_category_rule(
    role: str, categories: list[str], ok: bool
) -> None:
    body = _grant_body(role, categories)
    if ok:
        assert GrantCreate.model_validate(body).categories
    else:
        with pytest.raises(ValidationError, match="need another role"):
            GrantCreate.model_validate(body)


def test_grant_create_accepts_every_grantable_category_once() -> None:
    every = sorted(c.value for c in GRANTABLE_CATEGORIES)
    assert len(every) == 8  # T2b adds `nutrition`
    GrantCreate.model_validate(_grant_body("clinician", every))
    with pytest.raises(ValidationError):
        GrantCreate.model_validate(_grant_body("clinician", [*every, "training"]))
    for not_grantable in ("journal", "cycle", "mental_health"):
        with pytest.raises(ValidationError):
            GrantCreate.model_validate(_grant_body("physio", [not_grantable]))


def test_grant_create_has_team_id_but_no_sensitivity_field() -> None:
    """`team_id` arrived with T2 together with its service rules (docs/API.md "Team-scoped
    grants"); every other server-side field is still refused."""
    for field in ("sensitivity", "owner_athlete_id", "status"):
        with pytest.raises(ValidationError):
            GrantCreate.model_validate({**_grant_body("coach", ["training"]), field: None})
    assert GrantCreate.model_validate(_grant_body("coach", ["training"])).team_id is None
    team_id = str(uuid.uuid4())
    scoped = GrantCreate.model_validate({**_grant_body("physio", ["training"]), "team_id": team_id})
    assert str(scoped.team_id) == team_id
    for role in ("family", "guardian"):
        with pytest.raises(ValidationError, match="team-scoped"):
            GrantCreate.model_validate({**_grant_body(role, ["training"]), "team_id": team_id})


def test_grant_patch_still_accepts_the_new_categories_for_the_service_to_check() -> None:
    """PATCH carries no role; the service refuses a category the stored role may not hold."""
    assert GrantPatch.model_validate({"categories": ["clinical"]}).categories == [
        DataCategory.CLINICAL
    ]


def _owner() -> Athlete:
    return Athlete(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        display_name="Owner",
        date_of_birth=ADULT_DOB,
        is_minor=False,
        primary_sport="tennis",
        timezone="UTC",
        units="metric",
    )


def _stored_grant(role: str, categories: list[str]) -> Grant:
    return Grant(
        id=uuid.uuid4(),
        owner_athlete_id=uuid.uuid4(),
        grantee_user_id=uuid.uuid4(),
        role=role,
        categories=categories,
        purpose="x",
        starts_at=NOW - dt.timedelta(days=1),
        ends_at=NOW + dt.timedelta(days=30),
        status="active",
        digest=False,
        created_at=NOW - dt.timedelta(days=1),
        updated_at=NOW - dt.timedelta(days=1),
    )


def test_grant_allows_refuses_a_stored_category_the_role_may_not_hold() -> None:
    """Defence in depth: a stored coach grant naming `clinical` (written around the API)
    unlocks nothing clinical; its other categories behave exactly as before."""
    owner = _owner()
    coach = _stored_grant("coach", ["training", "clinical", "restriction_summary"])
    assert grant_allows(coach, owner, DataCategory.TRAINING, NOW, set())
    assert not grant_allows(coach, owner, DataCategory.CLINICAL, NOW, set())
    assert grant_allows(coach, owner, DataCategory.RESTRICTION_SUMMARY, NOW, set())
    family = _stored_grant("family", ["restriction_summary", "load"])
    assert not grant_allows(family, owner, DataCategory.RESTRICTION_SUMMARY, NOW, set())
    assert grant_allows(family, owner, DataCategory.LOAD, NOW, set())
    physio = _stored_grant("physio", ["clinical"])
    assert grant_allows(physio, owner, DataCategory.CLINICAL, NOW, set())
    clinician = _stored_grant("clinician", ["clinical"])
    assert grant_allows(clinician, owner, DataCategory.CLINICAL, NOW, set())


def test_post_grant_refuses_clinical_for_a_coach_and_keeps_old_grants_working(
    world: World,  # noqa: F811
) -> None:
    owner = world.person("Owner")
    refused = owner.client.post(
        "/api/v1/sharing/grants", json=_grant_body("coach", ["training", "clinical"])
    )
    assert refused.status_code == 422
    assert "someone@example.com" not in refused.text
    created = owner.client.post(
        "/api/v1/sharing/grants", json=_grant_body("coach", ["training", "load"])
    )
    assert created.status_code == 201, created.text
    assert created.json()["categories"] == ["training", "load"]
    assert created.json()["status"] == "pending_acceptance"


# --- team DTOs ------------------------------------------------------------------------------


def test_organization_create_has_no_owner_or_role_fields() -> None:
    assert OrganizationCreate.model_validate({"name": " Club "}).name == "Club"
    for field, value in (
        ("created_by_user_id", str(uuid.uuid4())),
        ("role", "org_admin"),
        ("admin_user_id", str(uuid.uuid4())),
    ):
        with pytest.raises(ValidationError):
            OrganizationCreate.model_validate({"name": "Club", field: value})
    with pytest.raises(ValidationError):
        OrganizationCreate.model_validate({"name": "x" * 121})
    with pytest.raises(ValidationError):
        TeamCreate.model_validate({"name": "   "})
    with pytest.raises(ValidationError):
        TeamCreate.model_validate({"name": "U18", "organization_id": str(uuid.uuid4())})


def test_membership_invitation_roles() -> None:
    assert TeamRole.ORG_ADMIN not in INVITABLE_ROLES
    assert INVITABLE_BY[TeamRole.COACH] == {TeamRole.ATHLETE}
    for role in INVITABLE_ROLES:
        body = {"email": "Kim@Club.Example", "role": role.value}
        assert MembershipInvitationCreate.model_validate(body).email == "kim@club.example"
    with pytest.raises(ValidationError, match="cannot be invited"):
        MembershipInvitationCreate.model_validate({"email": "a@b.example", "role": "org_admin"})
    for field in ("status", "invited_by_user_id", "team_id", "valid_from"):
        with pytest.raises(ValidationError):
            MembershipInvitationCreate.model_validate(
                {"email": "a@b.example", "role": "coach", field: None}
            )


def test_season_dates() -> None:
    SeasonCreate.model_validate(
        {"name": "Autumn", "starts_on": "2026-09-01", "ends_on": "2027-09-02"}
    )
    with pytest.raises(ValidationError, match="at most 366"):
        SeasonCreate.model_validate(
            {"name": "Autumn", "starts_on": "2026-09-01", "ends_on": "2027-09-03"}
        )
    with pytest.raises(ValidationError, match="on or after"):
        SeasonCreate.model_validate(
            {"name": "Autumn", "starts_on": "2026-09-02", "ends_on": "2026-09-01"}
        )


# --- record DTOs ----------------------------------------------------------------------------


def practice(**payload: Any) -> dict[str, Any]:
    return {
        "record_type": "practice_note",
        "event_at": EVENT_AT,
        "payload": {"text": "Footwork block went well.", **payload},
    }


def clinical(text: str = "Seen today.") -> dict[str, Any]:
    return {
        "record_type": "clinical_note",
        "athlete_id": ATHLETE_ID,
        "event_at": EVENT_AT,
        "payload": {"text": text},
    }


def summary(**payload: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "lines": ["No overhead serving", "Lower-body work as planned"],
        "effective_from": "2026-10-20",
        "ends_at": "2026-11-20",
        "recipient_user_ids": [RECIPIENT_ID],
    }
    return {
        "record_type": "restriction_summary",
        "athlete_id": ATHLETE_ID,
        "team_id": str(uuid.uuid4()),
        "event_at": EVENT_AT,
        "payload": {**base, **payload},
    }


def test_practice_note_text_limit_and_own_note_default() -> None:
    note = CREATE.validate_python(practice(text="a" * MAX_PRACTICE_NOTE_CHARS))
    assert note.athlete_id is None  # type: ignore[union-attr]
    assert note.team_id is None
    with pytest.raises(ValidationError):
        CREATE.validate_python(practice(text="a" * (MAX_PRACTICE_NOTE_CHARS + 1)))
    with pytest.raises(ValidationError):
        CREATE.validate_python(practice(text="   "))
    with pytest.raises(ValidationError):
        CREATE.validate_python(practice(text="hidden​mark"))
    CREATE.validate_python(
        practice(text="line one\nline two", related_session_id=str(uuid.uuid4()))
    )


def test_clinical_note_text_limit_and_subject_required() -> None:
    CREATE.validate_python(clinical("a" * MAX_CLINICAL_NOTE_CHARS))
    with pytest.raises(ValidationError):
        CREATE.validate_python(clinical("a" * (MAX_CLINICAL_NOTE_CHARS + 1)))
    body = clinical()
    del body["athlete_id"]
    with pytest.raises(ValidationError):
        CREATE.validate_python(body)


def test_restriction_summary_lines() -> None:
    CREATE.validate_python(
        summary(lines=["a" * MAX_RESTRICTION_LINE_CHARS] * MAX_RESTRICTION_LINES)
    )
    for lines in (
        [],
        ["ok"] * (MAX_RESTRICTION_LINES + 1),
        ["a" * (MAX_RESTRICTION_LINE_CHARS + 1)],
        ["two\nlines"],
        ["tab\there"],
        ["  "],
    ):
        with pytest.raises(ValidationError):
            CREATE.validate_python(summary(lines=lines))


def test_restriction_summary_end_date_is_at_most_90_days_after_start() -> None:
    start = dt.date(2026, 10, 20)
    edge = (start + dt.timedelta(days=MAX_SUMMARY_DAYS)).isoformat()
    CREATE.validate_python(summary(effective_from=start.isoformat(), ends_at=edge))
    CREATE.validate_python(summary(effective_from=start.isoformat(), ends_at=start.isoformat()))
    with pytest.raises(ValidationError, match="at most 90 days"):
        CREATE.validate_python(
            summary(
                effective_from=start.isoformat(),
                ends_at=(start + dt.timedelta(days=MAX_SUMMARY_DAYS + 1)).isoformat(),
            )
        )
    with pytest.raises(ValidationError, match="on or after"):
        CREATE.validate_python(summary(effective_from="2026-10-20", ends_at="2026-10-19"))


def test_restriction_summary_recipients() -> None:
    with pytest.raises(ValidationError):
        CREATE.validate_python(summary(recipient_user_ids=[]))
    with pytest.raises(ValidationError, match="only once"):
        CREATE.validate_python(summary(recipient_user_ids=[RECIPIENT_ID, RECIPIENT_ID]))
    with pytest.raises(ValidationError):
        CREATE.validate_python(summary(recipient_user_ids=[str(uuid.uuid4()) for _ in range(21)]))
    for field in ("attachments", "clinical_note_id", "notes"):
        with pytest.raises(ValidationError):
            CREATE.validate_python(summary(**{field: None}))


SERVER_SET_FIELDS = (
    "author_user_id",
    "created_by",
    "created_by_user_id",
    "approved_by",
    "approved_by_user_id",
    "approved_at",
    "status",
    "version",
    "lineage_id",
    "sensitivity",
    "category",
    "source",
    "confidence",
    "created_at",
)


@pytest.mark.parametrize("field", SERVER_SET_FIELDS)
@pytest.mark.parametrize("make", [practice, clinical, summary])
def test_client_cannot_set_server_fields_on_create(field: str, make: Any) -> None:
    with pytest.raises(ValidationError):
        CREATE.validate_python({**make(), field: "approved"})
    body = make()
    body["payload"] = {**body["payload"], field: "approved"}
    with pytest.raises(ValidationError):
        CREATE.validate_python(body)


@pytest.mark.parametrize("field", SERVER_SET_FIELDS)
def test_client_cannot_set_server_fields_on_revision_or_approval(field: str) -> None:
    revision = {"base_version": 1, **practice()}
    REVISE.validate_python(revision)
    with pytest.raises(ValidationError):
        REVISE.validate_python({**revision, field: "approved"})
    for moving in ("athlete_id", "team_id"):
        with pytest.raises(ValidationError):
            REVISE.validate_python({**revision, moving: str(uuid.uuid4())})
    RecordApproveRequest.model_validate({"version": 1})
    with pytest.raises(ValidationError):
        RecordApproveRequest.model_validate({"version": 1, field: "approved"})


def test_payload_must_match_its_record_type() -> None:
    body = practice()
    body["record_type"] = "clinical_note"
    body["athlete_id"] = ATHLETE_ID
    body["payload"]["related_session_id"] = None
    with pytest.raises(ValidationError):
        CREATE.validate_python(body)
    with pytest.raises(ValidationError):
        CREATE.validate_python({**practice(), "record_type": "journal_entry"})
    with pytest.raises(ValidationError):
        REVISE.validate_python({**practice(), "base_version": 0})
    with pytest.raises(ValidationError):
        CREATE.validate_python({**practice(), "event_at": "2026-10-20T09:00:00"})  # naive


def test_share_confirmation_and_recipient_fields() -> None:
    confirmation = {
        "recipient_user_ids": [RECIPIENT_ID],
        "effective_from": "2026-10-20",
        "ends_at": "2026-11-20",
    }
    RecordApproveRequest.model_validate({"version": 2, "share": confirmation})
    with pytest.raises(ValidationError):
        RestrictionShareConfirmation.model_validate(
            {**confirmation, "recipient_user_ids": [RECIPIENT_ID, RECIPIENT_ID]}
        )
    assert "lines" in SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS
    assert not {"text", "clinical_note_id", "recipients"} & set(SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS)


# --- setting --------------------------------------------------------------------------------


def test_clinical_notes_are_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLINICAL_NOTES_ENABLED", raising=False)
    assert Settings(_env_file=None).clinical_notes_enabled is False  # type: ignore[call-arg]
    monkeypatch.setenv("CLINICAL_NOTES_ENABLED", "true")
    assert Settings(_env_file=None).clinical_notes_enabled is True  # type: ignore[call-arg]


def test_production_template_keeps_clinical_notes_off() -> None:
    lines = (REPO / "deploy" / "env.production.example").read_text().splitlines()
    assert "CLINICAL_NOTES_ENABLED=false" in lines
