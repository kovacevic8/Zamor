"""Phase 7b T2b: the roles `nutritionist`, `sport_psychologist` and `athletic_trainer`, the
categories `nutrition` and `mental_health` and the record types `nutrition_note` / `psych_note`
(owner decision 2026-10-28; docs/PROGRESS.md P7-D25..D31; docs/API.md "Sharing (Phase 5)" role
table, "Team-scoped grants", "Records (Phase 7b)"; docs/DATA_MODEL.md "Phase 7b").

AC7b.11 at the contract level (records arrive with T3): a nutritionist never reads clinical or
psych notes; nobody but author and athlete reads a `psych_note`; the athletic trainer behaves
like the physio. Plus the role x category matrix on create, PATCH and accept, the minor rules,
and team invitations / team-scoped grants with the new roles.
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select

from app.core.permissions import DIGEST_ROLES, PROPOSER_ROLES, grant_allows
from app.core.sharing import (
    CATEGORY_OF_RECORD_TYPE,
    DEFAULT_SHARED_CATEGORIES,
    GRANTABLE_CATEGORIES,
    READER_ROLES_FOR_RECORD_TYPE,
    RECORD_TYPES_BEHIND_CLINICAL_NOTES_SETTING,
    ROLES_FOR_CATEGORY,
    SENSITIVE_CATEGORIES,
    WRITER_ROLES_FOR_RECORD_TYPE,
    DataCategory,
    RecordType,
    is_shared,
    role_may_hold,
    role_may_read_record,
)
from app.db.models import Athlete, Grant, Membership
from app.schemas.records import (
    MAX_NUTRITION_NOTE_CHARS,
    MAX_PSYCH_NOTE_CHARS,
    RecordCreate,
    RecordOut,
    RecordRevision,
)
from app.schemas.sharing import (
    ADULT_GRANTEE_ROLES,
    ADULTS_ONLY_GRANT_ROLES,
    RESTRICTED_FOR_MINOR_CATEGORIES,
    TEAM_GRANT_ROLES,
    GrantCreate,
    GrantPatch,
    GrantRole,
)
from app.schemas.teams import (
    GRANTEE_STAFF_ROLES,
    INVITABLE_BY,
    INVITABLE_ROLES,
    STAFF_ROLES,
    TeamRole,
)
from tests.test_permissions import ADULT_DOB, MINOR_DOB, NOW, Person, World
from tests.test_permissions import clock as clock
from tests.test_permissions import world as world
from tests.test_phase7b_teams import (
    ADULTS_ONLY,
    GRANTS,
    MEMBERSHIPS,
    MY_INVITES,
    NOT_FOUND,
    SHARED,
    TEAMS,
    accept_grant,
    club,
    invite,
    join,
    make_org,
    team_grant,
    team_of,
)

NEW_ROLES = ("nutritionist", "sport_psychologist", "athletic_trainer")
CATEGORIES = ("training", "load", "wellness", "soreness", "matches")
HEALTH = ("clinical", "restriction_summary", "nutrition")
ALL = (*CATEGORIES, *HEALTH)

# The owner-approved table (docs/API.md "Sharing (Phase 5)"), written out independently of
# `ROLES_FOR_CATEGORY` so a change to either one fails here.
EXPECTED: dict[str, set[str]] = {
    "coach": {*CATEGORIES, "restriction_summary"},
    "s_and_c": {*CATEGORIES, "restriction_summary"},
    "physio": set(ALL),
    "athletic_trainer": set(ALL),
    "clinician": set(ALL),
    "nutritionist": {"training", "load", "wellness", "matches", "nutrition"},
    "sport_psychologist": {"wellness"},
    "guardian": set(CATEGORIES),
    "family": set(CATEGORIES),
}
NEVER_GRANTABLE = ("journal", "cycle", "mental_health")


def _body(role: str, categories: list[str], **extra: Any) -> dict[str, Any]:
    return {
        "grantee_email": "pro@example.com",
        "role": role,
        "categories": categories,
        "purpose": "Season block",
        "ends_at": (NOW + dt.timedelta(days=30)).isoformat(),
        **extra,
    }


def _owner(dob: dt.date = ADULT_DOB) -> Athlete:
    return Athlete(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        display_name="Owner",
        date_of_birth=dob,
        is_minor=dob == MINOR_DOB,
        primary_sport="tennis",
        timezone="UTC",
        units="metric",
    )


def _stored(role: str, categories: list[str], status: str = "active") -> Grant:
    return Grant(
        id=uuid.uuid4(),
        owner_athlete_id=uuid.uuid4(),
        grantee_user_id=uuid.uuid4(),
        role=role,
        categories=categories,
        purpose="x",
        starts_at=NOW - dt.timedelta(days=1),
        ends_at=NOW + dt.timedelta(days=30),
        status=status,
        digest=False,
        created_at=NOW - dt.timedelta(days=1),
        updated_at=NOW - dt.timedelta(days=1),
    )


# --- vocabulary -----------------------------------------------------------------------------


def test_new_roles_and_categories_exist() -> None:
    for role in NEW_ROLES:
        assert GrantRole(role).value == role
        assert TeamRole(role).value == role
        assert len(role) <= 32  # grants.role / memberships.role are String 32 from 0022
    assert DataCategory.NUTRITION.value == "nutrition"
    assert DataCategory.MENTAL_HEALTH.value == "mental_health"
    assert RecordType.NUTRITION_NOTE.value == "nutrition_note"
    assert RecordType.PSYCH_NOTE.value == "psych_note"
    assert set(EXPECTED) == {role.value for role in GrantRole}


def test_new_categories_are_sensitive_never_default_never_implied() -> None:
    assert {DataCategory.NUTRITION, DataCategory.MENTAL_HEALTH} <= SENSITIVE_CATEGORIES
    assert DataCategory.NUTRITION in GRANTABLE_CATEGORIES
    assert DataCategory.MENTAL_HEALTH not in GRANTABLE_CATEGORIES
    for category in (DataCategory.NUTRITION, DataCategory.MENTAL_HEALTH):
        assert category not in DEFAULT_SHARED_CATEGORIES
        others = [c for c in DataCategory if c is not category]
        assert not is_shared(category, others)
    assert {DataCategory.NUTRITION, DataCategory.MENTAL_HEALTH} <= RESTRICTED_FOR_MINOR_CATEGORIES


# --- role x category matrix -----------------------------------------------------------------


def test_roles_for_category_is_total_and_matches_the_owner_table() -> None:
    assert set(ROLES_FOR_CATEGORY) == set(GRANTABLE_CATEGORIES)
    known = {role.value for role in GrantRole}
    for roles in ROLES_FOR_CATEGORY.values():
        assert roles <= known
    for role, allowed in EXPECTED.items():
        held = {c.value for c in GRANTABLE_CATEGORIES if role_may_hold(role, c)}
        assert held == allowed, role
        for category in NEVER_GRANTABLE:
            assert not role_may_hold(role, DataCategory(category))
    for not_a_grant_role in ("team_manager", "org_admin", "athlete", "unknown"):
        assert not any(role_may_hold(not_a_grant_role, c) for c in DataCategory)


@pytest.mark.parametrize("role", sorted(EXPECTED))
@pytest.mark.parametrize("category", [c.value for c in DataCategory])
def test_grant_create_role_x_category_matrix(role: str, category: str) -> None:
    body = _body(role, [category])
    if category in EXPECTED[role]:
        assert GrantCreate.model_validate(body).categories == [DataCategory(category)]
    else:
        with pytest.raises(ValidationError):
            GrantCreate.model_validate(body)


@pytest.mark.parametrize("role", sorted(EXPECTED))
def test_mental_health_can_never_be_granted(world: World, role: str) -> None:
    with pytest.raises(ValidationError, match="categories must be among"):
        GrantCreate.model_validate(_body(role, ["mental_health"]))
    with pytest.raises(ValidationError):
        GrantPatch.model_validate({"categories": ["wellness", "mental_health"]})
    owner = world.person("Owner")
    res = owner.client.post(GRANTS, json=_body(role, ["wellness", "mental_health"]))
    assert res.status_code == 422
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Grant)) == 0


def test_mental_health_patch_is_refused_on_the_route(world: World) -> None:
    owner = world.person("Owner")
    grant_id = team_grant(
        world, owner, world.person("Psych"), None, "sport_psychologist", ["wellness"]
    )
    res = owner.client.patch(f"{GRANTS}/{grant_id}", json={"categories": ["mental_health"]})
    assert res.status_code == 422
    with world.factory() as db:
        stored = db.get(Grant, uuid.UUID(grant_id))
        assert stored is not None and stored.categories == ["wellness"]


@pytest.mark.parametrize("role", ["coach", "s_and_c", "guardian", "family"])
def test_nutrition_is_refused_for_coach_s_and_c_guardian_and_family(
    world: World, role: str
) -> None:
    with pytest.raises(ValidationError, match="need another role"):
        GrantCreate.model_validate(_body(role, ["training", "nutrition"]))
    owner = world.person("Owner")
    res = owner.client.post(GRANTS, json=_body(role, ["training", "nutrition"]))
    assert res.status_code == 422
    assert not grant_allows(
        _stored(role, ["nutrition"]), _owner(), DataCategory.NUTRITION, NOW, set()
    )


def test_patch_enforces_the_new_rows_of_the_matrix(world: World) -> None:
    owner = world.person("Owner")
    coach = team_grant(world, owner, world.person("Coach"), None, "coach")
    nutri = team_grant(world, owner, world.person("Nutri"), None, "nutritionist", ["nutrition"])
    psych = team_grant(
        world, owner, world.person("Psych"), None, "sport_psychologist", ["wellness"]
    )
    trainer = team_grant(world, owner, world.person("Trainer"), None, "athletic_trainer")
    refused = (
        (coach, ["training", "nutrition"]),
        (nutri, ["nutrition", "soreness"]),
        (nutri, ["nutrition", "clinical"]),
        (nutri, ["nutrition", "restriction_summary"]),
        (psych, ["wellness", "training"]),
        (psych, ["wellness", "nutrition"]),
        (psych, ["wellness", "clinical"]),
    )
    for grant_id, categories in refused:
        res = owner.client.patch(f"{GRANTS}/{grant_id}", json={"categories": categories})
        assert res.status_code == 422, categories
        assert res.json()["detail"]["code"] == "category_not_allowed_for_role"
    allowed = (
        (nutri, ["nutrition", "training", "load", "wellness", "matches"]),
        (trainer, list(ALL)),
    )
    for grant_id, categories in allowed:
        res = owner.client.patch(f"{GRANTS}/{grant_id}", json={"categories": categories})
        assert res.status_code == 200, res.text
        assert set(res.json()["categories"]) == set(categories)


def test_new_role_grants_are_created_and_accepted_end_to_end(world: World) -> None:
    owner = world.person("Owner")
    for role in NEW_ROLES:
        grantee = world.person(role.title())
        grant_id = team_grant(world, owner, grantee, None, role, sorted(EXPECTED[role]))
        assert accept_grant(world, grantee, grant_id).status_code == 200
        shared = grantee.client.get(SHARED).json()["items"]
        assert [(s["role"], set(s["categories"])) for s in shared] == [(role, EXPECTED[role])]
        listed = {g["id"]: g for g in owner.client.get(GRANTS).json()["items"]}
        assert listed[grant_id]["role"] == role
        assert listed[grant_id]["status"] == "active"


def test_accepting_a_stored_grant_that_breaks_the_matrix_is_a_404(world: World) -> None:
    """P7-D30: such rows can only exist around the API; accepting them is refused and they
    allow nothing."""
    owner = world.person("Owner")
    cases = (
        ("coach", ["training", "nutrition"]),
        ("nutritionist", ["clinical"]),
        ("nutritionist", ["soreness"]),
        ("sport_psychologist", ["mental_health"]),
        ("sport_psychologist", ["training"]),
        ("physio", ["mental_health"]),
    )
    for role, categories in cases:
        grantee = world.person("Pro")
        grant_id = world.grant(owner, grantee, role, categories, status="pending_acceptance")
        seen = {**world.invitation_seen(grant_id), "categories": categories}
        res = grantee.client.post(f"/api/v1/sharing/invitations/{grant_id}/accept", json=seen)
        assert res.status_code == 404, (role, categories)
        assert res.json() == NOT_FOUND
        with world.factory() as db:
            stored = db.get(Grant, grant_id)
            assert stored is not None and stored.status == "pending_acceptance"


def test_stored_grants_never_unlock_a_category_their_role_may_not_hold() -> None:
    owner = _owner()
    nutri = _stored("nutritionist", ["training", "nutrition", "soreness", "clinical"])
    assert grant_allows(nutri, owner, DataCategory.TRAINING, NOW, set())
    assert grant_allows(nutri, owner, DataCategory.NUTRITION, NOW, set())
    assert not grant_allows(nutri, owner, DataCategory.SORENESS, NOW, set())
    assert not grant_allows(nutri, owner, DataCategory.CLINICAL, NOW, set())
    psych = _stored("sport_psychologist", ["wellness", "mental_health", "training", "clinical"])
    assert grant_allows(psych, owner, DataCategory.WELLNESS, NOW, set())
    for category in (DataCategory.MENTAL_HEALTH, DataCategory.TRAINING, DataCategory.CLINICAL):
        assert not grant_allows(psych, owner, category, NOW, set())
    for role in GrantRole:
        stored = _stored(role.value, ["mental_health"])
        assert not grant_allows(stored, owner, DataCategory.MENTAL_HEALTH, NOW, set())


# --- athletic trainer == physio -------------------------------------------------------------


def test_athletic_trainer_has_the_physio_rights_everywhere() -> None:
    for category in DataCategory:
        assert role_may_hold("athletic_trainer", category) == role_may_hold("physio", category)
    for record_type in RecordType:
        assert role_may_read_record("athletic_trainer", record_type) == role_may_read_record(
            "physio", record_type
        )
        writers, _ = WRITER_ROLES_FOR_RECORD_TYPE[record_type]
        assert ("athletic_trainer" in writers) == ("physio" in writers)
    assert GrantRole.ATHLETIC_TRAINER in TEAM_GRANT_ROLES and GrantRole.PHYSIO in TEAM_GRANT_ROLES
    assert TeamRole.ATHLETIC_TRAINER in GRANTEE_STAFF_ROLES
    assert TeamRole.ATHLETIC_TRAINER in STAFF_ROLES
    assert ("athletic_trainer" in DIGEST_ROLES) == ("physio" in DIGEST_ROLES)
    assert ("athletic_trainer" in PROPOSER_ROLES) == ("physio" in PROPOSER_ROLES)
    assert TeamRole.ATHLETIC_TRAINER not in INVITABLE_BY
    owner = _owner()
    for category in ALL:
        trainer = _stored("athletic_trainer", [category])
        physio = _stored("physio", [category])
        cat = DataCategory(category)
        assert grant_allows(trainer, owner, cat, NOW, set()) == grant_allows(
            physio, owner, cat, NOW, set()
        )


def test_athletic_trainer_team_grant_works_like_a_physio_one(world: World) -> None:
    c = club(world)
    trainer = world.person("Trainer")
    join(c["manager"], c["team_id"], trainer, "athletic_trainer")
    ana = c["ana"]
    for grantee, role in ((trainer, "athletic_trainer"), (c["physio"], "physio")):
        grant_id = team_grant(
            world,
            ana,
            grantee,
            c["team_id"],
            role,
            ["training", "clinical", "restriction_summary", "nutrition"],
        )
        assert accept_grant(world, grantee, grant_id).status_code == 200
        assert grantee.client.get(f"{SHARED}/{ana.athlete_id}/sessions").status_code == 200
    # Suspending the trainer pauses their team grant exactly as for a physio.
    assert (
        c["manager"].client.post(f"{MEMBERSHIPS}/{_mid(world, trainer)}/suspend").status_code == 200
    )
    assert trainer.client.get(f"{SHARED}/{ana.athlete_id}/sessions").json() == NOT_FOUND
    assert c["physio"].client.get(f"{SHARED}/{ana.athlete_id}/sessions").status_code == 200


def _mid(world: World, person: Person) -> str:
    with world.factory() as db:
        row = db.scalar(select(Membership).where(Membership.user_id == person.user_id))
        assert row is not None
        return str(row.id)


# --- team invitations and team-scoped grants with the new roles -----------------------------


def test_new_roles_are_staff_invited_by_admins_and_managers_only(world: World) -> None:
    c = club(world)
    t = c["team_id"]
    for role in NEW_ROLES:
        assert TeamRole(role) in INVITABLE_ROLES
        assert TeamRole(role) in STAFF_ROLES and TeamRole(role) in GRANTEE_STAFF_ROLES
        assert TeamRole(role) not in INVITABLE_BY
        assert invite(c["coach"], t, f"{role}-x@example.com", role).status_code == 404
    members: dict[str, Person] = {}
    for inviter, role in zip((c["admin"], c["manager"], c["manager"]), NEW_ROLES, strict=True):
        person = world.person(role.title())
        join(inviter, t, person, role)
        members[role] = person
    for role, person in members.items():
        # Staff see the whole roster, and invite nobody.
        roster = person.client.get(f"{TEAMS}/{t}/members").json()["items"]
        assert {"athlete", role} <= {row["role"] for row in roster}
        assert any(row["is_you"] and row["role"] == role for row in roster)
        res = invite(person, t, "someone-new@example.com", "athlete")
        assert res.status_code == 404 and res.json() == NOT_FOUND
        mine = person.client.get(MEMBERSHIPS).json()["items"]
        assert [(m["role"], m["status"]) for m in mine] == [(role, "active")]


def test_team_scoped_grants_for_the_new_roles(world: World) -> None:
    c = club(world)
    ana, t = c["ana"], c["team_id"]
    for role in NEW_ROLES:
        person = world.person(role.title())
        join(c["admin"], t, person, role)
        grant_id = team_grant(world, ana, person, t, role, sorted(EXPECTED[role]))
        assert accept_grant(world, person, grant_id).status_code == 200
        shared = person.client.get(SHARED).json()["items"]
        assert [(s["role"], s["team_id"]) for s in shared] == [(role, t)]
    # Membership alone still unlocks nothing: a nutritionist member without a grant.
    lone = world.person("LoneNutri")
    join(c["admin"], t, lone, "nutritionist")
    assert lone.client.get(f"{SHARED}/{ana.athlete_id}/sessions").json() == NOT_FOUND


def test_new_role_member_must_be_on_the_team_to_accept(world: World) -> None:
    c = club(world)
    outsider = world.person("OutsideNutri")
    grant_id = team_grant(world, c["ana"], outsider, c["team_id"], "nutritionist", ["nutrition"])
    res = accept_grant(world, outsider, grant_id)
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "team_membership_required"


# --- minors ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "categories"),
    [
        ("nutritionist", ["training"]),
        ("sport_psychologist", ["wellness"]),
        ("athletic_trainer", ["training"]),
        ("physio", ["nutrition"]),
        ("clinician", ["nutrition"]),
    ],
)
def test_minor_owner_cannot_grant_the_new_roles_or_nutrition(
    world: World, role: str, categories: list[str]
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    res = teen.client.post(GRANTS, json=_body(role, categories))
    assert res.status_code == 403
    assert res.json() == ADULTS_ONLY
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Grant)) == 0
    assert set(ADULTS_ONLY_GRANT_ROLES) >= {GrantRole(r) for r in NEW_ROLES}
    assert set(ADULTS_ONLY_GRANT_ROLES) <= set(ADULT_GRANTEE_ROLES)


def test_minor_cannot_widen_a_physio_grant_into_nutrition(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    res = teen.client.post(GRANTS, json=_body("physio", ["training"]))
    assert res.status_code == 201, res.text
    widen = teen.client.patch(
        f"{GRANTS}/{res.json()['id']}", json={"categories": ["training", "nutrition"]}
    )
    assert widen.status_code == 403
    assert widen.json() == ADULTS_ONLY


@pytest.mark.parametrize("role", NEW_ROLES)
def test_stored_new_role_grant_of_a_minor_is_a_404_and_allows_nothing(
    world: World, role: str
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    grantee = world.person("Pro")
    category = sorted(EXPECTED[role])[0]
    grant_id = world.grant(teen, grantee, role, [category], status="pending_acceptance")
    res = accept_grant(world, grantee, str(grant_id))
    assert res.status_code == 404
    assert res.json() == NOT_FOUND
    owner = _owner(MINOR_DOB)
    stored = _stored(role, [category])
    assert not grant_allows(stored, owner, DataCategory(category), NOW, set())
    # The physio's minor path (guardian co-approval) is not open to the athletic trainer.
    physio = _stored("physio", ["training"], status="active")
    physio.guardian_approved_by_user_id = uuid.uuid4()
    assert grant_allows(
        physio, owner, DataCategory.TRAINING, NOW, {physio.guardian_approved_by_user_id}
    )
    trainer = _stored("athletic_trainer", ["training"], status="active")
    trainer.guardian_approved_by_user_id = physio.guardian_approved_by_user_id
    assert not grant_allows(
        trainer, owner, DataCategory.TRAINING, NOW, {physio.guardian_approved_by_user_id}
    )


@pytest.mark.parametrize("role", NEW_ROLES)
def test_team_invitation_in_a_new_role_never_attaches_to_a_minor(world: World, role: str) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    teen = world.person("Teen", MINOR_DOB)
    sent = invite(admin, team_id, teen.email, role)
    assert sent.status_code == 201
    assert teen.client.get(MY_INVITES).json() == ADULTS_ONLY
    with world.factory() as db:
        row = db.get(Membership, uuid.UUID(sent.json()["id"]))
        assert row is not None and row.user_id is None and row.role == role


# --- record-type contracts (enforced by T3) -------------------------------------------------


def test_record_categories_for_the_new_types() -> None:
    assert set(CATEGORY_OF_RECORD_TYPE) == set(RecordType)
    assert CATEGORY_OF_RECORD_TYPE[RecordType.NUTRITION_NOTE] is DataCategory.NUTRITION
    assert CATEGORY_OF_RECORD_TYPE[RecordType.PSYCH_NOTE] is DataCategory.MENTAL_HEALTH
    assert CATEGORY_OF_RECORD_TYPE[RecordType.PSYCH_NOTE] not in GRANTABLE_CATEGORIES
    assert {
        RecordType.CLINICAL_NOTE,
        RecordType.PSYCH_NOTE,
    } == RECORD_TYPES_BEHIND_CLINICAL_NOTES_SETTING


def test_reader_roles_per_record_type_ac7b_11() -> None:
    assert set(READER_ROLES_FOR_RECORD_TYPE) == set(RecordType)
    for record_type, readers in READER_ROLES_FOR_RECORD_TYPE.items():
        category = CATEGORY_OF_RECORD_TYPE[record_type]
        # Reading also needs a grant naming the category, so a reader must be able to hold it.
        assert readers <= ROLES_FOR_CATEGORY.get(category, frozenset()), record_type
        assert not readers & {"guardian", "family"}  # P7-D13
    # Nobody but author and athlete reads a psych note.
    assert READER_ROLES_FOR_RECORD_TYPE[RecordType.PSYCH_NOTE] == frozenset()
    for role in GrantRole:
        assert not role_may_read_record(role.value, RecordType.PSYCH_NOTE)
        assert not grant_allows(
            _stored(role.value, ["mental_health"]), _owner(), DataCategory.MENTAL_HEALTH, NOW, set()
        )
    # A nutritionist never reads clinical or psych notes, nor another discipline's notes.
    for record_type in RecordType:
        expected = record_type is RecordType.NUTRITION_NOTE
        assert role_may_read_record("nutritionist", record_type) is expected
        assert role_may_read_record("sport_psychologist", record_type) is False
    assert READER_ROLES_FOR_RECORD_TYPE[RecordType.NUTRITION_NOTE] == {
        "nutritionist",
        "physio",
        "athletic_trainer",
        "clinician",
    }
    assert READER_ROLES_FOR_RECORD_TYPE[RecordType.CLINICAL_NOTE] == {
        "physio",
        "athletic_trainer",
        "clinician",
    }
    for role in ("coach", "s_and_c"):
        assert not role_may_read_record(role, RecordType.NUTRITION_NOTE)
        assert not role_may_read_record(role, RecordType.CLINICAL_NOTE)


def test_writer_roles_per_record_type() -> None:
    assert set(WRITER_ROLES_FOR_RECORD_TYPE) == set(RecordType)
    for record_type, (writers, category) in WRITER_ROLES_FOR_RECORD_TYPE.items():
        assert category in GRANTABLE_CATEGORIES
        for role in writers:
            assert role_may_hold(role, category), (record_type, role)
    assert WRITER_ROLES_FOR_RECORD_TYPE[RecordType.NUTRITION_NOTE] == (
        {"nutritionist"},
        DataCategory.NUTRITION,
    )
    assert WRITER_ROLES_FOR_RECORD_TYPE[RecordType.PSYCH_NOTE] == (
        {"sport_psychologist"},
        DataCategory.WELLNESS,
    )
    for record_type in (RecordType.CLINICAL_NOTE, RecordType.RESTRICTION_SUMMARY):
        writers, category = WRITER_ROLES_FOR_RECORD_TYPE[record_type]
        assert writers == {"physio", "athletic_trainer", "clinician"}
        assert category is DataCategory.CLINICAL
    for record_type in RecordType:
        writers, _ = WRITER_ROLES_FOR_RECORD_TYPE[record_type]
        if record_type is not RecordType.NUTRITION_NOTE:
            assert "nutritionist" not in writers
        if record_type is not RecordType.PSYCH_NOTE:
            assert "sport_psychologist" not in writers


CREATE = TypeAdapter(RecordCreate)
REVISE = TypeAdapter(RecordRevision)
OUT = TypeAdapter(RecordOut)


@pytest.mark.parametrize(
    ("record_type", "limit"),
    [("nutrition_note", MAX_NUTRITION_NOTE_CHARS), ("psych_note", MAX_PSYCH_NOTE_CHARS)],
)
def test_new_record_payloads(record_type: str, limit: int) -> None:
    assert limit == 8000
    body: dict[str, Any] = {
        "record_type": record_type,
        "athlete_id": str(uuid.uuid4()),
        "event_at": "2026-10-20T09:00:00Z",
        "payload": {"text": "a" * limit},
    }
    assert CREATE.validate_python(body).record_type.value == record_type
    for bad in ("a" * (limit + 1), "   ", "hidden​mark"):
        with pytest.raises(ValidationError):
            CREATE.validate_python({**body, "payload": {"text": bad}})
    without_subject = {k: v for k, v in body.items() if k != "athlete_id"}
    with pytest.raises(ValidationError):
        CREATE.validate_python(without_subject)
    for field in ("author_user_id", "status", "category", "sensitivity", "source", "confidence"):
        with pytest.raises(ValidationError):
            CREATE.validate_python({**body, field: "x"})
        with pytest.raises(ValidationError):
            CREATE.validate_python({**body, "payload": {"text": "ok", field: "x"}})
    revision = {
        "record_type": record_type,
        "base_version": 1,
        "event_at": "2026-10-20T09:00:00Z",
        "payload": {"text": "next"},
    }
    REVISE.validate_python(revision)
    with pytest.raises(ValidationError):
        REVISE.validate_python({**revision, "athlete_id": str(uuid.uuid4())})


def test_record_out_union_covers_every_type() -> None:
    schema = OUT.json_schema()
    mapping = schema["discriminator"]["mapping"]
    assert set(mapping) == {t.value for t in RecordType}


def test_migration_0022_follows_0021_and_widens_role_columns() -> None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from app.db.models import Grant as GrantModel
    from app.db.models import Membership as MembershipModel
    from tests.conftest import BACKEND_DIR

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    scripts = ScriptDirectory.from_config(cfg)
    revision = scripts.get_revision("0022")
    assert revision is not None and revision.down_revision == "0021"
    assert len(scripts.get_heads()) == 1
    assert "0022" in {r.revision for r in scripts.walk_revisions()}
    source = Path(revision.path).read_text()
    downgrade = source[source.index("def downgrade") :]
    # Revoke before anything else, and narrow the columns last.
    assert downgrade.index("SET status = 'revoked'") < downgrade.index("DELETE FROM memberships")
    assert downgrade.index("DELETE FROM memberships") < downgrade.index("alter_column")
    assert GrantModel.__table__.c.role.type.length == 32  # type: ignore[attr-defined]
    assert MembershipModel.__table__.c.role.type.length == 32  # type: ignore[attr-defined]
