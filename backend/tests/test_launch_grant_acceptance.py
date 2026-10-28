"""Launch final L3 (AC F-2): neutral grant creation and grant acceptance (docs/API.md "Sharing
(Phase 5)", "Invitations"; docs/DATA_MODEL.md "Grant acceptance"; launch-final default 4).

- Creation answers the same way, stores the same row (apart from `grantee_user_id`) and sends
  the owner nothing that differs, whether or not the email has an account.
- A grant is `pending_acceptance` until the grantee, with a verified matching email, accepts.
  Unknown emails wait under a keyed hash and are attached when that person signs up and
  verifies. Minors' grants still need a guardian after acceptance.
- `pending_acceptance` and `declined` deny every shared read (the AC5.1 matrix in
  `test_permissions.py` covers every role x owner x category; here: proposals and the digest).

The Postgres race (accept vs revoke) is in `test_grant_acceptance_postgres.py`.
"""

import logging
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.core.config import get_settings
from app.core.permissions import effective_grant_status, is_live, needs_review
from app.core.rate_limit import build_rate_limiters
from app.core.sharing import DataCategory
from app.db.models import Athlete, Grant, User
from app.schemas.sharing import GrantCreate, GrantStatus
from app.services import sharing as sharing_service
from tests.conftest import make_client, outbox, signup, verify_email_of
from tests.test_permissions import (
    ENDPOINTS,
    MINOR_DOB,
    NOT_FOUND,
    NOW,
    Clock,
    Person,
    World,
    seed_owner_data,
    shared_get,
)
from tests.test_planning_api import DIGEST, propose

GRANTS = "/api/v1/sharing/grants"
INVITATIONS = "/api/v1/sharing/invitations"
SUMMARY = "/api/v1/sharing/summary"
MINORS = "/api/v1/guardian/minors"
EXPORT = "/api/v1/account/export"
NOT_VERIFIED_CODE = "email_not_verified"
VOLATILE = {"id", "grantee_email_hint", "created_at", "updated_at", "starts_at", "reviewed_at"}


@pytest.fixture()
def clock(fastapi_app: FastAPI) -> Clock:
    instance = Clock(NOW)
    fastapi_app.dependency_overrides[get_now] = instance
    return instance


@pytest.fixture()
def world(
    fastapi_app: FastAPI, session_factory: sessionmaker[Session], clock: Clock
) -> Iterator[World]:
    instance = World(fastapi_app, session_factory)
    try:
        yield instance
    finally:
        instance.close()


def body(email: str, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "grantee_email": email,
        "role": "coach",
        "categories": ["training", "load"],
        "purpose": "Autumn block",
        "ends_at": (NOW + timedelta(days=90)).isoformat(),
    }
    payload.update(overrides)
    return payload


def stored(world: World, grant_id: str | uuid.UUID) -> Grant:
    with world.factory() as db:
        grant = db.get(Grant, uuid.UUID(str(grant_id)))
        assert grant is not None
        db.expunge(grant)
        return grant


def row_shape(grant: Grant) -> dict[str, Any]:
    """Every stored column except the ones that differ by nature (ids, times, the masked hint,
    the email hash) and `grantee_user_id` (the attach, never returned to the owner)."""
    skip = VOLATILE | {"grantee_user_id", "grantee_email_hash"}
    return {c.name: getattr(grant, c.name) for c in Grant.__table__.columns if c.name not in skip}


# --- enumeration ---------------------------------------------------------------------------------


def test_creation_is_identical_for_known_and_unknown_emails(
    world: World, fastapi_app: FastAPI
) -> None:
    """Unknown, unverified, under-18, deactivated and verified adult: same status code, same
    response (apart from ids, times and the masked email), same stored row (apart from the
    attach), same owner list, same summary. Only the verified adult is emailed."""
    owner = world.person("Owner")
    targets = {
        "unknown": "nobody-at-all@example.com",
        "unverified": world.person("Unverified", verified=False).email,
        "minor": world.person("Teen", MINOR_DOB).email,
        "inactive": world.person("Gone").email,
        "adult": world.person("Adult").email,
    }
    with world.factory() as db:
        user = db.scalar(select(User).where(User.email == targets["inactive"]))
        assert user is not None
        user.is_active = False
        db.commit()
    outbox(fastapi_app).clear()

    responses: dict[str, dict[str, Any]] = {}
    for kind, email in targets.items():
        res = owner.client.post(GRANTS, json=body(email))
        assert res.status_code == 201, (kind, res.text)
        responses[kind] = res.json()

    shapes = {
        kind: {k: v for k, v in r.items() if k not in VOLATILE} for kind, r in responses.items()
    }
    assert all(shape == shapes["unknown"] for shape in shapes.values()), shapes
    assert shapes["unknown"]["status"] == "pending_acceptance"
    assert shapes["unknown"]["grantee_display_name"] is None
    assert shapes["unknown"]["accepted_at"] is None
    for kind, email in targets.items():
        assert responses[kind]["grantee_email_hint"] == email[0] + "***@example.com"
        assert email not in str(responses[kind])

    rows = {kind: stored(world, r["id"]) for kind, r in responses.items()}
    assert all(row_shape(row) == row_shape(rows["unknown"]) for row in rows.values())
    for kind, email in targets.items():
        row = rows[kind]
        assert row.grantee_email_hash == sharing_service.grantee_email_hash(email, get_settings())
        assert email not in str([getattr(row, c.name) for c in Grant.__table__.columns])
        # Attached at once only to the verified adult.
        assert (row.grantee_user_id is not None) == (kind == "adult"), kind

    listed = owner.client.get(GRANTS).json()["items"]
    assert {item["status"] for item in listed} == {"pending_acceptance"}
    assert {item["grantee_display_name"] for item in listed} == {None}
    assert owner.client.get(SUMMARY).json() == {
        "shared_with_count": 0,
        "pending_guardian_count": 0,
        "needs_review_count": 0,
        "pending_acceptance_count": 5,
    }
    # One email, to the verified adult only; it names no one and carries no data.
    sent = outbox(fastapi_app).outbox
    assert [m.to for m in sent] == [targets["adult"]]
    (message,) = sent
    assert message.template == "grant_invitation"
    # (The fixed copy says "training information"; no category, purpose or name is in it.)
    for leak in ("Owner", "Autumn block", "load", "coach", owner.email):
        assert leak not in message.text and leak not in message.html


def test_a_second_invite_to_the_same_email_is_409_known_or_unknown(world: World) -> None:
    owner = world.person("Owner")
    adult = world.person("Adult")
    for email in ("nobody@example.com", adult.email):
        assert owner.client.post(GRANTS, json=body(email)).status_code == 201
        res = owner.client.post(GRANTS, json=body(email.upper(), role="physio"))
        assert res.status_code == 409 and res.json()["detail"]["code"] == "grant_exists"


def test_own_email_is_refused_without_reference_to_other_accounts(world: World) -> None:
    owner = world.person("Owner")
    res = owner.client.post(GRANTS, json=body(owner.email.upper()))
    assert res.status_code == 422
    assert res.json()["detail"] == {
        "code": "grantee_not_eligible",
        "message": "That's your own email. Enter the email of the person you want to share with.",
    }
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Grant)) == 0


def test_the_answer_waits_for_the_same_minimum_time_known_or_unknown(world: World) -> None:
    """The timing floor (`GRANT_CREATE_MIN_RESPONSE_SECONDS`) applies to both branches."""
    owner = world.person("Owner")
    adult = world.person("Adult")
    settings = get_settings().model_copy(update={"grant_create_min_response_seconds": 0.3})
    limiter = build_rate_limiters(settings).grant_create
    for email in ("nobody@example.com", adult.email):
        slept: list[float] = []
        ticks = iter([100.0, 100.05])
        payload = GrantCreate.model_validate(body(email))
        with world.factory() as db:
            athlete = db.get(Athlete, owner.athlete_id)
            assert athlete is not None
            sharing_service.create_grant(
                db,
                athlete,
                payload,
                settings,
                limiter,
                NOW,
                clock=ticks.__next__,
                sleep=slept.append,
            )
        assert slept == [pytest.approx(0.25)], email


def test_creation_logs_carry_no_email(world: World, caplog: pytest.LogCaptureFixture) -> None:
    owner = world.person("Owner")
    adult = world.person("Adult")
    with caplog.at_level(logging.DEBUG):
        owner.client.post(GRANTS, json=body("nobody@example.com"))
        grant_id = owner.client.post(GRANTS, json=body(adult.email)).json()["id"]
        adult.client.get(INVITATIONS)
        world.accept(adult, grant_id)
    assert "grant created" in caplog.text and "grant accepted" in caplog.text
    for secret in ("nobody@example.com", adult.email, owner.email, "Autumn block", "Owner"):
        assert secret not in caplog.text


def test_grant_creation_is_rate_limited_per_owner(world: World) -> None:
    owner = world.person("Owner")
    other = world.person("Other")
    for n in range(20):
        res = owner.client.post(GRANTS, json=body(f"person{n}@example.com"))
        assert res.status_code == 201, (n, res.text)
    res = owner.client.post(GRANTS, json=body("person21@example.com"))
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "rate_limited"
    assert int(res.headers["Retry-After"]) > 0
    # Every attempt counts, also refused ones; another owner has their own bucket.
    assert other.client.post(GRANTS, json=body("person0@example.com")).status_code == 201


# --- invitations: list, accept, decline ----------------------------------------------------------


def test_accept_makes_an_adults_grant_active_and_shows_the_name(world: World) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    grant_id = owner.client.post(GRANTS, json=body(coach.email, digest=True)).json()["id"]
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND
    assert coach.client.get("/api/v1/shared/athletes").json() == {"items": []}

    (invitation,) = coach.client.get(INVITATIONS).json()["items"]
    assert invitation == {
        "id": grant_id,
        "owner_display_name": "Owner",
        "role": "coach",
        "categories": ["training", "load"],
        "digest": True,
        "ends_at": invitation["ends_at"],
        "team_id": None,  # Phase 7b: a personal grant
        "created_at": invitation["created_at"],
    }
    assert "Autumn block" not in coach.client.get(INVITATIONS).text  # no purpose text

    res = coach.client.post(
        f"{INVITATIONS}/{grant_id}/accept", json=world.invitation_seen(grant_id)
    )
    assert res.status_code == 200 and res.json() == {"id": grant_id, "decision": "accepted"}
    assert coach.client.get(INVITATIONS).json() == {"items": []}
    (grant,) = owner.client.get(GRANTS).json()["items"]
    assert grant["status"] == "active" and grant["grantee_display_name"] == "Coach"
    assert grant["accepted_at"] is not None
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).status_code == 200
    # Answered: neither answer is possible again.
    for action in ("accept", "decline"):
        res = coach.client.post(
            f"{INVITATIONS}/{grant_id}/{action}", json=world.invitation_seen(grant_id)
        )
        assert res.status_code == 409 and res.json()["detail"]["code"] == "invalid_grant_state"


def test_decline_is_terminal_and_the_owner_may_invite_again(world: World) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    grant_id = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    res = coach.client.post(f"{INVITATIONS}/{grant_id}/decline")
    assert res.status_code == 200 and res.json() == {"id": grant_id, "decision": "declined"}
    (grant,) = owner.client.get(GRANTS).json()["items"]
    assert grant["status"] == "declined" and grant["grantee_display_name"] is None
    assert grant["declined_at"] is not None and grant["needs_review"] is False
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND
    assert (
        coach.client.post(
            f"{INVITATIONS}/{grant_id}/accept", json=world.invitation_seen(grant_id)
        ).status_code
        == 409
    )
    # Declined is final: not editable, revoke keeps it declined.
    assert owner.client.patch(f"{GRANTS}/{grant_id}", json={}).status_code == 409
    assert owner.client.post(f"{GRANTS}/{grant_id}/revoke").json()["status"] == "declined"
    # A new invitation to the same person is allowed.
    again = owner.client.post(GRANTS, json=body(coach.email))
    assert again.status_code == 201
    world.accept(coach, again.json()["id"])
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).status_code == 200


def test_invitations_are_only_for_the_addressee(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    other = world.person("Other")
    grant_id = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    waiting = owner.client.post(GRANTS, json=body("nobody@example.com")).json()["id"]
    for person in (other, owner):
        assert person.client.get(INVITATIONS).json() == {"items": []}
        for gid in (grant_id, waiting, str(uuid.uuid4())):
            for action in ("accept", "decline"):
                res = person.client.post(
                    f"{INVITATIONS}/{gid}/{action}", json=world.invitation_seen(gid)
                )
                assert res.status_code == 404 and res.json() == NOT_FOUND
    assert stored(world, grant_id).status == "pending_acceptance"


def test_unverified_accounts_cannot_list_or_answer_invitations(
    world: World, fastapi_app: FastAPI
) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach", verified=False)
    grant_id = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    assert stored(world, grant_id).grantee_user_id is None  # not attached while unverified
    assert outbox(fastapi_app).to(coach.email) == []  # and never emailed
    for method, path in (
        ("GET", INVITATIONS),
        ("POST", f"{INVITATIONS}/{grant_id}/accept"),
        ("POST", f"{INVITATIONS}/{grant_id}/decline"),
    ):
        res = coach.client.request(method, path)
        assert res.status_code == 403 and res.json()["detail"]["code"] == NOT_VERIFIED_CODE
    assert stored(world, grant_id).status == "pending_acceptance"


def test_invitation_endpoints_need_a_cookie(client: Any) -> None:
    for method, path in (
        ("GET", INVITATIONS),
        ("POST", f"{INVITATIONS}/{uuid.uuid4()}/accept"),
        ("POST", f"{INVITATIONS}/{uuid.uuid4()}/decline"),
    ):
        assert client.request(method, path).status_code == 401


def test_revoked_or_expired_invitations_disappear_and_cannot_be_accepted(
    world: World, clock: Clock
) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    physio = world.person("Physio")
    revoked = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    assert owner.client.post(f"{GRANTS}/{revoked}/revoke").json()["status"] == "revoked"
    assert coach.client.get(INVITATIONS).json() == {"items": []}
    assert (
        coach.client.post(
            f"{INVITATIONS}/{revoked}/accept", json=world.invitation_seen(revoked)
        ).status_code
        == 409
    )

    ends = NOW + timedelta(days=1)
    expiring = owner.client.post(
        GRANTS, json=body(physio.email, role="physio", ends_at=ends.isoformat())
    ).json()["id"]
    clock.now = ends + timedelta(seconds=1)
    assert physio.client.get(INVITATIONS).json() == {"items": []}
    assert (
        physio.client.post(
            f"{INVITATIONS}/{expiring}/accept", json=world.invitation_seen(expiring)
        ).status_code
        == 409
    )
    statuses = {g["id"]: g["status"] for g in owner.client.get(GRANTS).json()["items"]}
    assert statuses == {revoked: "revoked", expiring: "expired"}


def test_patch_keeps_a_pending_grant_pending(world: World) -> None:
    """Even a minor's widening edit does not jump the acceptance step."""
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    coach = world.person("Coach")
    world.link(parent, teen)
    grant_id = teen.client.post(GRANTS, json=body(coach.email)).json()["id"]
    res = teen.client.patch(
        f"{GRANTS}/{grant_id}", json={"categories": ["training", "wellness"], "digest": True}
    )
    assert res.status_code == 200 and res.json()["status"] == "pending_acceptance"
    (invitation,) = coach.client.get(INVITATIONS).json()["items"]
    assert invitation["categories"] == ["training", "wellness"] and invitation["digest"] is True


def test_a_second_accepted_grant_from_the_same_athlete_is_refused(world: World) -> None:
    """One person invited under two addresses (the check at creation is by typed email)."""
    owner = world.person("Owner")
    coach = world.person("Coach")
    first = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    world.accept(coach, first)
    second = world.grant(owner, coach, "physio", ["soreness"], status="pending_acceptance")
    res = coach.client.post(f"{INVITATIONS}/{second}/accept", json=world.invitation_seen(second))
    assert res.status_code == 409 and res.json()["detail"]["code"] == "grant_exists"
    assert coach.client.post(f"{INVITATIONS}/{second}/decline").status_code == 200


# --- unknown emails: attach on signup + verification ---------------------------------------------


def test_an_invite_to_an_unknown_email_waits_for_signup_and_verification(
    world: World, fastapi_app: FastAPI
) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    email = "new-coach@example.com"
    grant_id = owner.client.post(GRANTS, json=body(email.upper())).json()["id"]
    assert outbox(fastapi_app).to(email) == []  # an unknown address is never emailed

    with make_client(fastapi_app) as newcomer:
        res = signup(newcomer, verify=False, email=email, display_name="New Coach")
        assert res.status_code == 201, res.text
        assert stored(world, grant_id).grantee_user_id is None
        assert newcomer.get(INVITATIONS).status_code == 403
        verify_email_of(newcomer, email)
        user_id = uuid.UUID(res.json()["user"]["id"])
        assert stored(world, grant_id).grantee_user_id == user_id
        assert stored(world, grant_id).status == "pending_acceptance"
        (invitation,) = newcomer.get(INVITATIONS).json()["items"]
        assert invitation["id"] == grant_id and invitation["owner_display_name"] == "Owner"
        # Still nothing shared, and the owner still sees no name, until acceptance.
        res = newcomer.get(f"/api/v1/shared/athletes/{owner.athlete_id}/sessions")
        assert res.json() == NOT_FOUND
        assert owner.client.get(GRANTS).json()["items"][0]["grantee_display_name"] is None
        assert (
            newcomer.post(
                f"{INVITATIONS}/{grant_id}/accept", json=world.invitation_seen(grant_id)
            ).status_code
            == 200
        )
        assert (
            newcomer.get(f"/api/v1/shared/athletes/{owner.athlete_id}/sessions").status_code == 200
        )
    (grant,) = owner.client.get(GRANTS).json()["items"]
    assert grant["status"] == "active" and grant["grantee_display_name"] == "New Coach"


def test_an_existing_unverified_account_gets_the_invite_when_it_verifies(
    world: World, fastapi_app: FastAPI
) -> None:
    owner = world.person("Owner")
    with make_client(fastapi_app) as coach:
        signup(coach, verify=False, email="late@example.com", display_name="Late")
        grant_id = owner.client.post(GRANTS, json=body("late@example.com")).json()["id"]
        assert stored(world, grant_id).grantee_user_id is None
        verify_email_of(coach, "late@example.com")
        assert [i["id"] for i in coach.get(INVITATIONS).json()["items"]] == [grant_id]


def test_an_email_change_to_the_invited_address_attaches_it(
    world: World, fastapi_app: FastAPI
) -> None:
    from tests.conftest import DEFAULT_PASSWORD, last_token

    owner = world.person("Owner")
    grant_id = owner.client.post(GRANTS, json=body("moved@example.com")).json()["id"]
    with make_client(fastapi_app) as coach:
        signup(coach, email="before@example.com", display_name="Mover")
        assert coach.get(INVITATIONS).json() == {"items": []}
        res = coach.post(
            "/api/v1/auth/change-email",
            json={"new_email": "moved@example.com", "password": DEFAULT_PASSWORD},
        )
        assert res.status_code == 202, res.text
        token = last_token(fastapi_app, "moved@example.com", "change_email_confirm")
        assert (
            coach.post("/api/v1/auth/confirm-email-change", json={"token": token}).status_code
            == 204
        )
        assert [i["id"] for i in coach.get(INVITATIONS).json()["items"]] == [grant_id]


def test_a_minor_account_gets_the_invite_only_once_18(world: World, clock: Clock) -> None:
    owner = world.person("Owner")
    soon = date(2008, 11, 1)  # 18 on 2026-11-01, three weeks after NOW
    teen = world.person("Nearly", soon)
    grant_id = owner.client.post(GRANTS, json=body(teen.email)).json()["id"]
    assert teen.client.get(INVITATIONS).json() == {"items": []}
    assert (
        teen.client.post(
            f"{INVITATIONS}/{grant_id}/accept", json=world.invitation_seen(grant_id)
        ).json()
        == NOT_FOUND
    )
    clock.now = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    assert [i["id"] for i in teen.client.get(INVITATIONS).json()["items"]] == [grant_id]
    world.accept(teen, grant_id)


def test_an_owner_who_takes_the_invited_address_is_never_attached(
    world: World, fastapi_app: FastAPI
) -> None:
    owner = world.person("Owner")
    grant_id = owner.client.post(GRANTS, json=body("future@example.com")).json()["id"]
    with world.factory() as db:
        user = db.get(User, owner.user_id)
        assert user is not None
        user.email = "future@example.com"
        db.commit()
    assert owner.client.get(INVITATIONS).json() == {"items": []}
    assert stored(world, grant_id).grantee_user_id is None


# --- minors: guardian approval after acceptance --------------------------------------------------


def test_a_minors_grant_goes_through_the_guardian_after_acceptance(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    parent = world.person("Parent")
    coach = world.person("Coach")
    world.link(parent, teen)
    grant_id = teen.client.post(GRANTS, json=body(coach.email, categories=["training"])).json()[
        "id"
    ]
    # Before acceptance the guardian neither sees nor can approve it.
    assert parent.client.get(MINORS).json()["items"][0]["grants"] == []
    assert world.approve(parent, grant_id).status_code == 409
    assert stored(world, grant_id).guardian_approved_by_user_id is None

    res = coach.client.post(
        f"{INVITATIONS}/{grant_id}/accept", json=world.invitation_seen(grant_id)
    )
    # The response does not reveal that the athlete is a minor.
    assert res.json() == {"id": grant_id, "decision": "accepted"}
    assert teen.client.get(GRANTS).json()["items"][0]["status"] == "pending_guardian"
    assert teen.client.get(GRANTS).json()["items"][0]["grantee_display_name"] == "Coach"
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND
    (view,) = parent.client.get(MINORS).json()["items"][0]["grants"]
    assert view["status"] == "pending_guardian" and view["grantee_display_name"] == "Coach"
    assert world.approve(parent, grant_id).status_code == 200
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 200
    assert coach.client.get("/api/v1/shared/athletes").json()["items"][0]["is_minor"] is None


def test_a_guardian_role_grant_needs_the_guardians_acceptance_only(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    parent = world.person("Parent")
    world.link(parent, teen)
    res = teen.client.post(GRANTS, json=body(parent.email, role="guardian"))
    assert res.status_code == 201 and res.json()["status"] == "pending_acceptance"
    assert stored(world, res.json()["id"]).grantee_user_id == parent.user_id
    assert shared_get(parent, teen.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND
    world.accept(parent, res.json()["id"])
    assert teen.client.get(GRANTS).json()["items"][0]["status"] == "active"
    assert shared_get(parent, teen.athlete_id, DataCategory.TRAINING).status_code == 200


def test_a_pending_invite_made_by_a_minor_who_turns_18(world: World, clock: Clock) -> None:
    """Coach invite: still live, flagged needs_review, and active (no guardian) when accepted
    after the birthday. Guardian-role invite: ends at 18 like an accepted one."""
    dob = date(2008, 11, 1)
    teen = world.person("Nearly", dob)
    parent = world.person("Parent")
    coach = world.person("Coach")
    world.link(parent, teen)
    coach_grant = teen.client.post(GRANTS, json=body(coach.email)).json()["id"]
    guardian_grant = teen.client.post(GRANTS, json=body(parent.email, role="guardian")).json()["id"]
    clock.now = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    grants = {g["id"]: g for g in teen.client.get(GRANTS).json()["items"]}
    assert grants[coach_grant]["status"] == "pending_acceptance"
    assert grants[coach_grant]["needs_review"] is True
    assert grants[guardian_grant]["status"] == "expired"
    assert grants[guardian_grant]["ended_reason"] == "turned_18"
    assert (
        parent.client.post(
            f"{INVITATIONS}/{guardian_grant}/accept", json=world.invitation_seen(guardian_grant)
        ).status_code
        == 409
    )
    world.accept(coach, coach_grant)
    assert {g["id"]: g["status"] for g in teen.client.get(GRANTS).json()["items"]}[
        coach_grant
    ] == "active"


def test_cancelling_a_link_revokes_a_pending_guardian_role_invite(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    link_id = world.link(parent, teen)
    grant_id = teen.client.post(GRANTS, json=body(parent.email, role="guardian")).json()["id"]
    assert teen.client.post(f"/api/v1/sharing/guardian-links/{link_id}/cancel").status_code == 200
    assert stored(world, grant_id).status == "revoked"
    assert parent.client.get(INVITATIONS).json() == {"items": []}


# --- other grantee paths deny unaccepted grants -------------------------------------------------


@pytest.mark.parametrize("status", ["pending_acceptance", "declined"])
def test_unaccepted_grants_allow_no_proposal_and_no_digest(world: World, status: str) -> None:
    athlete = world.person("Athlete")
    seed_owner_data(athlete)
    coach = world.person("Coach")
    grant_id = world.grant(athlete, coach, "coach", ["training", "load"], status=status)
    with world.factory() as db:
        grant = db.get(Grant, grant_id)
        assert grant is not None
        grant.digest = True
        db.commit()
    assert propose(coach, [athlete]).status_code == 404
    assert coach.client.get(DIGEST, params={"start": "2026-10-05"}).json()["items"] == []
    assert coach.client.get("/api/v1/shared/athletes").json() == {"items": []}
    for category in ENDPOINTS:
        assert shared_get(coach, athlete.athlete_id, category).json() == NOT_FOUND


def test_status_helpers_for_the_new_states() -> None:
    adult = Athlete(date_of_birth=date(1990, 1, 1), timezone="UTC")

    def grant(status: str, **kw: Any) -> Grant:
        values: dict[str, Any] = {
            "role": "coach",
            "status": status,
            "categories": ["training"],
            "starts_at": NOW - timedelta(days=1),
            "ends_at": NOW + timedelta(days=30),
            "created_at": NOW - timedelta(days=1),
        }
        values.update(kw)
        return Grant(**values)

    pending, declined = grant("pending_acceptance"), grant("declined")
    assert effective_grant_status(pending, adult, NOW, ()) is GrantStatus.PENDING_ACCEPTANCE
    assert effective_grant_status(declined, adult, NOW, ()) is GrantStatus.DECLINED
    assert is_live(pending, adult, NOW) and not is_live(declined, adult, NOW)
    assert not needs_review(declined, adult, NOW)
    late = grant("pending_acceptance", ends_at=NOW - timedelta(seconds=1))
    assert effective_grant_status(late, adult, NOW, ()) is GrantStatus.EXPIRED
    late_declined = grant("declined", ends_at=NOW - timedelta(seconds=1))
    assert effective_grant_status(late_declined, adult, NOW, ()) is GrantStatus.DECLINED


# --- export ------------------------------------------------------------------------------------


def test_export_hides_unaccepted_grantees_and_includes_waiting_invitations(
    world: World,
) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    teen = world.person("Teen", MINOR_DOB)  # verified, never attached (under 18)
    pending = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    accepted = owner.client.post(GRANTS, json=body(coach.email.replace("@", "+x@"))).json()["id"]
    waiting = owner.client.post(GRANTS, json=body(teen.email)).json()["id"]
    world.grant(owner, coach, "physio", ["soreness"], status="active")  # pre-0018 shaped
    with world.factory() as db:
        row = db.get(Grant, uuid.UUID(accepted))
        assert row is not None
        row.grantee_user_id, row.status, row.accepted_at = coach.user_id, "active", NOW
        db.commit()

    made = {g["id"]: g for g in owner.client.get(EXPORT).json()["tables"]["grants"]}
    assert made[pending]["grantee_display_name"] is None
    assert made[pending]["grantee_email_hint"] == coach.email[0] + "***@example.com"
    assert made[accepted]["grantee_display_name"] == "Coach"
    assert made[waiting]["grantee_display_name"] is None
    for grant in made.values():
        assert "grantee_email_hash" not in grant
    export_text = owner.client.get(EXPORT).text
    for email in (coach.email, teen.email):
        assert email not in export_text
        assert sharing_service.grantee_email_hash(email, get_settings()) not in export_text

    # A minor's export never lists invitations waiting for their email (L6 decision c).
    assert teen.client.get(EXPORT).json()["tables"]["grants"] == []


def test_an_adults_export_lists_invitations_waiting_for_their_verified_email(
    world: World,
) -> None:
    owner = world.person("Owner")
    adult = world.person("Late", verified=False)
    waiting = owner.client.post(GRANTS, json=body(adult.email)).json()["id"]
    assert adult.client.get(EXPORT).json()["tables"]["grants"] == []  # unverified: not theirs
    with world.factory() as db:  # verified without the attach hook (e.g. a restored backup)
        user = db.get(User, adult.user_id)
        assert user is not None
        user.email_verified_at = NOW
        db.commit()
    assert stored(world, waiting).grantee_user_id is None
    received = adult.client.get(EXPORT).json()["tables"]["grants"]
    assert [(g["id"], g["direction"]) for g in received] == [(waiting, "received")]


# --- accept "as seen" (L6 decision b) -----------------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        {"categories": ["training", "load", "wellness"]},  # wider
        {"categories": ["training"]},  # narrower changes it too
        {"digest": True},
        {"ends_at": (NOW + timedelta(days=30)).isoformat()},
    ],
)
def test_accepting_an_invitation_changed_since_it_was_shown_is_409(
    world: World, change: dict[str, Any]
) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    grant_id = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    shown = world.invitation_seen(grant_id)
    assert owner.client.patch(f"{GRANTS}/{grant_id}", json=change).status_code == 200
    res = coach.client.post(f"{INVITATIONS}/{grant_id}/accept", json=shown)
    assert res.status_code == 409
    assert res.json()["detail"] == {
        "code": "invitation_changed",
        "message": "This invitation has changed since you opened it. Please review it again.",
    }
    assert stored(world, grant_id).status == "pending_acceptance"
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND
    # Looking again and accepting what is there now works.
    world.accept(coach, grant_id)


def test_the_accept_body_must_name_the_shown_role_and_every_field(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    grant_id = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    shown = world.invitation_seen(grant_id)
    url = f"{INVITATIONS}/{grant_id}/accept"
    res = coach.client.post(url, json={**shown, "role": "physio"})
    assert res.status_code == 409 and res.json()["detail"]["code"] == "invitation_changed"
    for missing in ("role", "categories", "digest", "ends_at"):
        partial = {k: v for k, v in shown.items() if k != missing}
        assert coach.client.post(url, json=partial).status_code == 422, missing
    assert coach.client.post(url).status_code == 422
    assert coach.client.post(url, json={**shown, "extra": 1}).status_code == 422
    reordered = {**shown, "categories": list(reversed(shown["categories"]))}
    assert coach.client.post(url, json=reordered).status_code == 200


# --- verification gates on widening (L6 decision a) ---------------------------------------------


def _unverify(world: World, person: Person) -> None:
    with world.factory() as db:
        user = db.get(User, person.user_id)
        assert user is not None
        user.email_verified_at = None
        db.commit()


@pytest.mark.parametrize(
    "widen",
    [
        {"categories": ["training", "load", "wellness"]},
        {"digest": True},
        {"ends_at": (NOW + timedelta(days=120)).isoformat()},
        {"categories": ["soreness"], "ends_at": (NOW + timedelta(days=30)).isoformat()},
    ],
)
def test_an_unverified_owner_cannot_widen_a_grant(world: World, widen: dict[str, Any]) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    grant_id = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    world.accept(coach, grant_id)
    before = stored(world, grant_id)
    _unverify(world, owner)
    res = owner.client.patch(f"{GRANTS}/{grant_id}", json=widen)
    assert res.status_code == 403 and res.json()["detail"]["code"] == "email_not_verified"
    after = stored(world, grant_id)
    assert (after.categories, after.digest, after.ends_at, after.updated_at) == (
        before.categories,
        before.digest,
        before.ends_at,
        before.updated_at,
    )
    # Narrowing, the purpose and an empty review stay open.
    for narrow in ({"categories": ["training"]}, {"purpose": "Shorter"}, {}):
        assert owner.client.patch(f"{GRANTS}/{grant_id}", json=narrow).status_code == 200


def test_unverified_guardians_cannot_approve_and_minors_cannot_accept_links(
    world: World,
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    coach = world.person("Coach")
    world.link(parent, teen)
    grant_id = teen.client.post(GRANTS, json=body(coach.email)).json()["id"]
    world.accept(coach, grant_id)
    _unverify(world, parent)
    res = world.approve(parent, grant_id)
    assert res.status_code == 403 and res.json()["detail"]["code"] == "email_not_verified"
    assert stored(world, grant_id).status == "pending_guardian"
    # Revoking stays open.
    assert parent.client.post(f"/api/v1/guardian/grants/{grant_id}/revoke").status_code == 200

    other_teen = world.person("Other", MINOR_DOB)
    other_parent = world.person("OtherParent")
    code = other_teen.client.post("/api/v1/sharing/guardian-invites").json()["code"]
    link_id = other_parent.client.post("/api/v1/guardian/redeem", json={"code": code}).json()[
        "link_id"
    ]
    _unverify(world, other_teen)
    res = other_teen.client.post(f"/api/v1/sharing/guardian-links/{link_id}/accept")
    assert res.status_code == 403 and res.json()["detail"]["code"] == "email_not_verified"
    res = other_teen.client.post(f"/api/v1/sharing/guardian-links/{link_id}/cancel")
    assert res.status_code == 200


def test_an_unverified_coach_cannot_send_group_proposals(world: World) -> None:
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training"])
    _unverify(world, coach)
    res = propose(coach, [athlete])
    assert res.status_code == 403 and res.json()["detail"]["code"] == "email_not_verified"


def test_a_coachs_export_of_a_minors_grant_shows_only_what_the_coach_sees(
    world: World,
) -> None:
    """Final review: a received grant carries only the grantee-side fields. After accepting a
    minor's invitation (stored `pending_guardian`, then approved by a guardian) the coach's
    export says `accepted`, with no purpose, no guardian and nothing that dates the approval."""
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("ParentGuardian")
    coach = world.person("Coach")
    world.link(parent, teen)
    grant_id = teen.client.post(
        GRANTS, json=body(coach.email, purpose="Secret Purpose Text")
    ).json()["id"]
    world.accept(coach, grant_id)
    assert stored(world, grant_id).status == "pending_guardian"

    def received() -> dict[str, Any]:
        res = coach.client.get(EXPORT)
        assert res.status_code == 200
        assert "pending_guardian" not in res.text
        assert "Secret Purpose Text" not in res.text and "ParentGuardian" not in res.text
        (row,) = res.json()["tables"]["grants"]
        return dict(row)

    row = received()
    assert row["direction"] == "received" and row["status"] == "accepted"
    assert row["owner_athlete_display_name"] == "Teen" and row["role"] == "coach"
    for withheld in (
        "purpose",
        "guardian_approved_by_display_name",
        "guardian_approved_at",
        "revoked_by_display_name",
        "revoked_at",
        "reviewed_at",
        "updated_at",
        "grantee_email_hint",
    ):
        assert row[withheld] is None, withheld
    assert world.approve(parent, grant_id).status_code == 200
    after = received()
    assert after["status"] == "accepted" and after["guardian_approved_at"] is None
    assert after == row  # the approval changes nothing the coach can see


def test_at_most_one_invitation_email_per_owner_and_address_per_week(
    world: World, fastapi_app: FastAPI, clock: Clock
) -> None:
    """Final review: revoking and inviting again creates the grant every time, but the same
    address hears from the same owner at most once in 7 days."""
    owner = world.person("Owner")
    other = world.person("Other")
    coach = world.person("Coach")
    outbox(fastapi_app).clear()
    for _ in range(3):
        grant_id = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
        assert owner.client.post(f"{GRANTS}/{grant_id}/revoke").status_code == 200
    assert len(outbox(fastapi_app).to(coach.email)) == 1
    assert other.client.post(GRANTS, json=body(coach.email)).status_code == 201
    assert len(outbox(fastapi_app).to(coach.email)) == 2  # another owner is another sender
    clock.now = NOW + timedelta(days=7, seconds=1)
    new_body = body(coach.email, ends_at=(clock.now + timedelta(days=30)).isoformat())
    assert owner.client.post(GRANTS, json=new_body).status_code == 201
    assert len(outbox(fastapi_app).to(coach.email)) == 3
