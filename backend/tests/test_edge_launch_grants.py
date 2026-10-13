"""L6 adversarial tests: neutral grant creation and invitations (launch final F-2, L3; docs/API.md
"Sharing (Phase 5)", "Invitations"; PROGRESS.md decision 2026-10-13 L3).

Complements `test_launch_grant_acceptance.py`: what the owner can observe when an invitation is
attached later (enumeration through the owner's own list), every adult role, guardian-role
invitations to unverified or cooling-off guardians, attach through a password reset and through
a minor's email change, revoke-then-reinvite, the 18th birthday on either side, and owners who
delete their account while an invitation waits.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.core.sharing import DataCategory
from app.db.models import Grant, User
from app.services.account_deletion import erase_account
from tests.conftest import DEFAULT_PASSWORD, last_token, make_client, outbox, signup
from tests.test_permissions import (
    MINOR_DOB,
    NOT_FOUND,
    NOW,
    Clock,
    World,
    shared_get,
)

GRANTS = "/api/v1/sharing/grants"
INVITATIONS = "/api/v1/sharing/invitations"
SUMMARY = "/api/v1/sharing/summary"
RESET_REQUEST = "/api/v1/auth/password-reset/request"
RESET_CONFIRM = "/api/v1/auth/password-reset/confirm"
VERIFY = "/api/v1/auth/verify-email"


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


def owner_view(person: Any) -> tuple[Any, Any]:
    return person.client.get(GRANTS).json(), person.client.get(SUMMARY).json()


def invitation_ids(person: Any) -> list[str]:
    res = person.client.get(INVITATIONS)
    assert res.status_code == 200, res.text
    return [item["id"] for item in res.json()["items"]]


# --- enumeration through the owner's own view ------------------------------------------------


def test_a_later_attach_is_invisible_to_the_owner(
    world: World, fastapi_app: FastAPI, clock: Clock
) -> None:
    """An attach changes only `grantee_user_id` (fixed after L6): `attach_invitations` runs a
    Core UPDATE that keeps `updated_at`, so an owner polling `GET /sharing/grants` (or the
    export) cannot learn when the invited address signs up and verifies, verifies, or turns 18.
    The neutral-creation decision says the owner's list never tells that."""
    owner = world.person("Owner")
    owner.client.post(GRANTS, json=body("later-person@example.com"))
    before = owner_view(owner)
    clock.now = NOW + timedelta(hours=2)
    with make_client(fastapi_app) as later:
        signup(later, email="later-person@example.com", display_name="Later")  # verifies
        assert len(invitation_ids_of(later)) == 1  # attached
    assert owner_view(owner) == before


def invitation_ids_of(client: Any) -> list[str]:
    return [item["id"] for item in client.get(INVITATIONS).json()["items"]]


@pytest.mark.parametrize("role", ["coach", "s_and_c", "physio", "family"])
def test_every_adult_role_answers_the_same_for_known_and_unknown(world: World, role: str) -> None:
    owner = world.person("Owner")
    adult = world.person("Adult")
    volatile = {"id", "grantee_email_hint", "created_at", "updated_at", "starts_at"}
    shapes = []
    for email in ("nobody-at-all@example.com", adult.email):
        res = owner.client.post(GRANTS, json=body(email, role=role))
        assert res.status_code == 201, res.text
        shapes.append({k: v for k, v in res.json().items() if k not in volatile})
    assert shapes[0] == shapes[1]
    assert shapes[0]["status"] == "pending_acceptance" and shapes[0]["grantee_display_name"] is None


def test_an_invite_to_an_address_differing_only_in_case_is_the_same_person(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    grant_id = owner.client.post(GRANTS, json=body(coach.email.upper())).json()["id"]
    assert stored(world, grant_id).grantee_user_id == coach.user_id
    assert invitation_ids(coach) == [grant_id]
    res = owner.client.post(GRANTS, json=body(" " + coach.email.title() + " "))
    assert res.status_code in (409, 422)


# --- guardian-role invitations ----------------------------------------------------------------


def test_a_guardian_role_invite_to_an_unverified_guardian_sends_nothing_until_verified(
    world: World, fastapi_app: FastAPI
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent", verified=False)
    world.link(parent, teen)
    outbox(fastapi_app).clear()
    res = teen.client.post(GRANTS, json=body(parent.email, role="guardian"))
    assert res.status_code == 201
    grant_id = res.json()["id"]
    assert outbox(fastapi_app).outbox == []  # an unverified address is never emailed
    listed = parent.client.get(INVITATIONS)
    assert listed.status_code == 403 and listed.json()["detail"]["code"] == "email_not_verified"
    assert (
        parent.client.post(
            f"{INVITATIONS}/{grant_id}/accept", json=world.invitation_seen(grant_id)
        ).status_code
        == 403
    )
    assert stored(world, grant_id).status == "pending_acceptance"
    assert shared_get(parent, teen.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND
    with world.factory() as db:
        user = db.get(User, parent.user_id)
        assert user is not None
        user.email_verified_at = NOW
        db.commit()
    assert invitation_ids(parent) == [grant_id]


def test_a_guardian_role_invite_to_a_guardian_still_cooling_off_is_refused(
    world: World,
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    world.link(parent, teen, active=False)
    res = teen.client.post(GRANTS, json=body(parent.email, role="guardian"))
    assert res.status_code == 422 and res.json()["detail"]["code"] == "grantee_not_eligible"
    with world.factory() as db:
        assert db.scalars(select(Grant)).all() == []


def test_a_guardian_role_invite_cannot_be_answered_by_someone_else(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    stranger = world.person("Stranger")
    world.link(parent, teen)
    grant_id = teen.client.post(GRANTS, json=body(parent.email, role="guardian")).json()["id"]
    for action in ("accept", "decline"):
        res = stranger.client.post(
            f"{INVITATIONS}/{grant_id}/{action}", json=world.invitation_seen(grant_id)
        )
        assert res.status_code == 404 and res.json() == NOT_FOUND
    assert stored(world, grant_id).status == "pending_acceptance"


# --- attach paths ------------------------------------------------------------------------------


def test_a_password_reset_verifies_and_attaches_a_waiting_invitation(
    world: World, fastapi_app: FastAPI
) -> None:
    owner = world.person("Owner")
    with make_client(fastapi_app) as coach:
        signup(coach, verify=False, email="coach-reset@example.com", display_name="Coach")
        grant_id = owner.client.post(GRANTS, json=body("coach-reset@example.com")).json()["id"]
        assert stored(world, grant_id).grantee_user_id is None
        coach.post(RESET_REQUEST, json={"email": "coach-reset@example.com"})
        token = last_token(fastapi_app, "coach-reset@example.com", "reset_password")
        res = coach.post(RESET_CONFIRM, json={"token": token, "new_password": "a new passphrase"})
        assert res.status_code == 204
    assert stored(world, grant_id).grantee_user_id is not None


def test_a_minor_moving_to_an_invited_address_is_not_attached_until_18(
    world: World, fastapi_app: FastAPI, clock: Clock
) -> None:
    owner = world.person("Owner")
    grant_id = owner.client.post(GRANTS, json=body("invited@example.com")).json()["id"]
    teen = world.person("Teen", date(2008, 11, 1))  # 18 on 2026-11-01
    res = teen.client.post(
        "/api/v1/auth/change-email",
        json={"new_email": "invited@example.com", "password": DEFAULT_PASSWORD},
    )
    assert res.status_code == 202, res.text
    token = last_token(fastapi_app, "invited@example.com", "change_email_confirm")
    assert (
        teen.client.post("/api/v1/auth/confirm-email-change", json={"token": token}).status_code
        == 204
    )
    assert stored(world, grant_id).grantee_user_id is None
    assert invitation_ids(teen) == []
    assert (
        teen.client.post(
            f"{INVITATIONS}/{grant_id}/accept", json=world.invitation_seen(grant_id)
        ).json()
        == NOT_FOUND
    )
    clock.now = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    assert invitation_ids(teen) == [grant_id]


@pytest.mark.parametrize(
    ("timezone", "attached"),
    [("Pacific/Kiritimati", True), ("UTC", False), ("Pacific/Pago_Pago", False)],
)
def test_a_grantee_turns_18_at_their_own_local_midnight(
    world: World, clock: Clock, timezone: str, attached: bool
) -> None:
    """18 on 2026-11-01. At 2026-10-31 11:00 UTC it is already 01:00 on the 1st in Kiritimati
    (UTC+14) and still the 31st in UTC and Pago Pago (UTC-11)."""
    owner = world.person("Owner")
    teen = world.person("Nearly", date(2008, 11, 1), timezone=timezone)
    grant_id = owner.client.post(GRANTS, json=body(teen.email)).json()["id"]
    clock.now = datetime(2026, 10, 31, 11, 0, tzinfo=UTC)
    assert invitation_ids(teen) == ([grant_id] if attached else [])


def test_revoking_a_pending_invite_then_inviting_again(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    first = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    res = owner.client.post(f"{GRANTS}/{first}/revoke")
    assert res.status_code == 200 and res.json()["status"] == "revoked"
    assert res.json()["grantee_display_name"] is None
    assert invitation_ids(coach) == []
    for action in ("accept", "decline"):
        res = coach.client.post(
            f"{INVITATIONS}/{first}/{action}", json=world.invitation_seen(first)
        )
        assert res.status_code == 409 and res.json()["detail"]["code"] == "invalid_grant_state"
    second = owner.client.post(GRANTS, json=body(coach.email, categories=["training"]))
    assert second.status_code == 201
    assert invitation_ids(coach) == [second.json()["id"]]
    world.accept(coach, second.json()["id"])
    statuses = {g["id"]: g["status"] for g in owner.client.get(GRANTS).json()["items"]}
    assert statuses == {first: "revoked", second.json()["id"]: "active"}
    assert stored(world, first).accepted_at is None


def test_an_invitation_from_a_deleted_account_disappears(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    grant_id = owner.client.post(GRANTS, json=body(coach.email)).json()["id"]
    assert invitation_ids(coach) == [grant_id]
    with world.factory() as db:
        erase_account(db, owner.user_id, NOW)
        db.commit()
    assert invitation_ids(coach) == []
    assert (
        coach.client.post(
            f"{INVITATIONS}/{grant_id}/accept", json=world.invitation_seen(grant_id)
        ).json()
        == NOT_FOUND
    )


# --- the owner's 18th birthday -----------------------------------------------------------------


def test_an_invite_accepted_the_day_before_18_waits_for_the_now_adult_owner(
    world: World, clock: Clock
) -> None:
    """Accepted while the owner is 17: `pending_guardian` (the answer does not say so). At 18
    it stays pending and denied until the owner's own review (any PATCH), which activates it."""
    teen = world.person("Nearly", date(2008, 11, 1))
    coach = world.person("Coach")
    grant_id = teen.client.post(GRANTS, json=body(coach.email)).json()["id"]
    clock.now = datetime(2026, 10, 31, 23, 0, tzinfo=UTC)
    res = coach.client.post(
        f"{INVITATIONS}/{grant_id}/accept", json=world.invitation_seen(grant_id)
    )
    assert res.json() == {"id": grant_id, "decision": "accepted"}
    assert stored(world, grant_id).status == "pending_guardian"
    clock.now = datetime(2026, 11, 1, 0, 0, 1, tzinfo=UTC)
    (item,) = teen.client.get(GRANTS).json()["items"]
    assert item["status"] == "pending_guardian" and item["needs_review"] is True
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND
    res = teen.client.patch(f"{GRANTS}/{grant_id}", json={})
    assert res.status_code == 200 and res.json()["status"] == "active"
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 200


def test_an_invite_accepted_on_the_18th_birthday_is_active_at_once(
    world: World, clock: Clock
) -> None:
    teen = world.person("Nearly", date(2008, 11, 1))
    coach = world.person("Coach")
    grant_id = teen.client.post(GRANTS, json=body(coach.email)).json()["id"]
    clock.now = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    res = coach.client.post(
        f"{INVITATIONS}/{grant_id}/accept", json=world.invitation_seen(grant_id)
    )
    assert res.json() == {"id": grant_id, "decision": "accepted"}  # same answer as above
    assert stored(world, grant_id).status == "active"
