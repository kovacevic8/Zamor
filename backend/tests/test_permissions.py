"""Phase 5 T1: the permission core (AC5.1-AC5.6; docs/API.md "Sharing (Phase 5)",
"Guardian links", "Shared reads", "Access log"; docs/PROGRESS.md Decisions 2026-10-11 Phase 5
defaults items 1-8).

Default deny everywhere. The clock is injected through the `get_now` dependency override
(`Clock`), never the wall clock. Users are inserted directly with a precomputed password hash
and a minted cookie, so the matrix stays fast; the owner's data is written through the owner's
own API.
"""

import logging
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.core import permissions
from app.core.config import get_settings
from app.core.consent import DEFAULT_DIGITAL_CONSENT_AGE, digital_consent_age
from app.core.security import create_access_token, hash_password
from app.core.sharing import GRANTABLE_CATEGORIES, DataCategory
from app.db.models import (
    AccessLogEntry,
    Athlete,
    Grant,
    GuardianInvite,
    GuardianLink,
    User,
)
from app.knowledge.models import KnowledgeBase
from app.schemas.sharing import GuardianLinkStatus
from tests.conftest import collect_keys, make_activity, make_client, make_create_payload

NOW = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
WEEK = date(2026, 10, 5)
DAY = date(2026, 10, 6)
ADULT_DOB = date(1990, 1, 1)
MINOR_DOB = date(2010, 6, 1)  # 16 at NOW
PASSWORD_HASH = hash_password("correct horse battery")

SHARED = "/api/v1/shared/athletes"
GRANTS = "/api/v1/sharing/grants"
INVITES = "/api/v1/sharing/guardian-invites"
LINKS = "/api/v1/sharing/guardian-links"
ACCESS_LOG = "/api/v1/sharing/access-log"
SUMMARY = "/api/v1/sharing/summary"
REDEEM = "/api/v1/guardian/redeem"
MINORS = "/api/v1/guardian/minors"
GUARDIAN_GRANTS = "/api/v1/guardian/grants"
INVITATIONS = "/api/v1/sharing/invitations"
APPROVE_PLACEHOLDER: dict[str, Any] = {
    "categories": ["training"],
    "digest": False,
    "ends_at": "2026-11-10T12:00:00+00:00",
}
"""A well-formed approve body for ids that are not (visible) grants."""

NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}

SENTINELS = (
    "SENTINEL-NOTE",
    "SENTINEL-ORIGINAL",
    "SENTINEL-WNOTE",
    "SENTINEL-SNOTE",
    "SENTINEL-OPP",
)


# --- harness ----------------------------------------------------------------------------------


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture()
def clock(fastapi_app: FastAPI) -> Clock:
    instance = Clock(NOW)
    fastapi_app.dependency_overrides[get_now] = instance
    return instance


@dataclass
class Person:
    user_id: uuid.UUID
    athlete_id: uuid.UUID
    email: str
    name: str
    client: TestClient


def invitation_seen(factory: sessionmaker[Session], grant_id: uuid.UUID | str) -> dict[str, Any]:
    """`POST /sharing/invitations/{id}/accept` body for the stored grant (role, categories,
    digest, ends_at), or a well-formed placeholder for an unknown id."""
    try:
        key = uuid.UUID(str(grant_id))
    except ValueError:
        key = uuid.uuid4()
    with factory() as db:
        grant = db.get(Grant, key)
        if grant is None:
            return {"role": "coach", **APPROVE_PLACEHOLDER}
        known = {category.value for category in DataCategory}
        ends_at = grant.ends_at
        if ends_at.tzinfo is None:
            ends_at = ends_at.replace(tzinfo=UTC)
        return {
            "role": grant.role,
            "categories": [c for c in grant.categories if c in known] or ["training"],
            "digest": grant.digest,
            "ends_at": ends_at.isoformat(),
        }


class World:
    """Creates people and rows for one test."""

    def __init__(self, app: FastAPI, factory: sessionmaker[Session]) -> None:
        self.app = app
        self.factory = factory
        self._clients: list[TestClient] = []

    def person(
        self,
        name: str,
        dob: date = ADULT_DOB,
        timezone: str = "UTC",
        login: bool = True,
        verified: bool = True,
    ) -> Person:
        """`verified` (launch final): the email is confirmed, as sharing needs."""
        email = f"{name.lower()}-{uuid.uuid4().hex[:6]}@example.com"
        with self.factory() as db:
            user = User(
                email=email,
                password_hash=PASSWORD_HASH,
                is_active=True,
                email_verified_at=NOW - timedelta(days=30) if verified else None,
            )
            age = (NOW.date() - dob).days // 365
            athlete = Athlete(
                user=user,
                display_name=name,
                date_of_birth=dob,
                is_minor=age < 18,
                primary_sport="tennis",
                handedness="right",
                timezone=timezone,
                units="metric",
            )
            db.add_all([user, athlete])
            db.commit()
            user_id, athlete_id = user.id, athlete.id
        client = make_client(self.app)
        client.__enter__()
        self._clients.append(client)
        if login:
            settings = get_settings()
            client.cookies.set(
                settings.cookie_name,
                create_access_token(user_id, 0, settings),
                domain="testserver.local",
            )
        return Person(user_id, athlete_id, email, name, client)

    def close(self) -> None:
        for client in self._clients:
            client.__exit__(None, None, None)

    def link(
        self, guardian: Person, minor: Person, *, status: str = "cooling_off", active: bool = True
    ) -> uuid.UUID:
        """A guardian link; `active` puts `active_from` in the past (cooling-off over)."""
        with self.factory() as db:
            link = GuardianLink(
                guardian_user_id=guardian.user_id,
                minor_athlete_id=minor.athlete_id,
                status=status,
                accepted_at=NOW - timedelta(days=3),
                active_from=NOW - timedelta(days=1) if active else NOW + timedelta(days=1),
            )
            db.add(link)
            db.commit()
            return link.id

    def grant(
        self,
        owner: Person,
        grantee: Person,
        role: str,
        categories: list[str],
        *,
        status: str = "active",
        approver: Person | None = None,
        ends_at: datetime | None = None,
        created_at: datetime | None = None,
    ) -> uuid.UUID:
        with self.factory() as db:
            grant = Grant(
                owner_athlete_id=owner.athlete_id,
                grantee_user_id=grantee.user_id,
                role=role,
                categories=categories,
                purpose="Training block",
                starts_at=NOW - timedelta(days=10),
                ends_at=ends_at or NOW + timedelta(days=30),
                status=status,
                digest=False,
                created_by_user_id=owner.user_id,
                guardian_approved_by_user_id=approver.user_id if approver else None,
                guardian_approved_at=NOW - timedelta(days=1) if approver else None,
                revoked_by_user_id=owner.user_id if status == "revoked" else None,
                revoked_at=NOW - timedelta(days=1) if status == "revoked" else None,
                accepted_at=(
                    None
                    if status in {"pending_acceptance", "declined"}
                    else created_at or NOW - timedelta(days=10)
                ),
                declined_at=NOW - timedelta(days=1) if status == "declined" else None,
                created_at=created_at or NOW - timedelta(days=10),
                updated_at=created_at or NOW - timedelta(days=10),
            )
            db.add(grant)
            db.commit()
            return grant.id

    def seen(self, grant_id: uuid.UUID | str) -> dict[str, Any]:
        """The approve body (`GuardianApproveRequest`): the grant as the guardian's view shows it
        right now. An unknown id gets a well-formed placeholder (the answer is a 404 anyway)."""
        with self.factory() as db:
            grant = db.get(Grant, uuid.UUID(str(grant_id)))
            if grant is None:
                return dict(APPROVE_PLACEHOLDER)
            known = {category.value for category in DataCategory}
            ends_at = grant.ends_at
            if ends_at.tzinfo is None:
                ends_at = ends_at.replace(tzinfo=UTC)
            return {
                "categories": [c for c in grant.categories if c in known] or ["training"],
                "digest": grant.digest,
                "ends_at": ends_at.isoformat(),
            }

    def approve(self, guardian: Person, grant_id: uuid.UUID | str) -> Any:
        """`guardian` approves `grant_id` exactly as it is now (what their view showed)."""
        return guardian.client.post(
            f"{GUARDIAN_GRANTS}/{grant_id}/approve", json=self.seen(grant_id)
        )

    def invitation_seen(self, grant_id: uuid.UUID | str) -> dict[str, Any]:
        """The accept body (`InvitationAcceptRequest`): the invitation as the grantee's list
        shows it right now. An unknown id gets a well-formed placeholder."""
        return invitation_seen(self.factory, grant_id)

    def accept(self, grantee: Person, grant_id: uuid.UUID | str) -> None:
        """Launch final L3: the grantee accepts the invitation as it is now (a grant is not
        live before)."""
        res = grantee.client.post(
            f"{INVITATIONS}/{grant_id}/accept", json=self.invitation_seen(grant_id)
        )
        assert res.status_code == 200, res.text
        assert res.json() == {"id": str(grant_id), "decision": "accepted"}

    def log_count(self, owner: Person | None = None) -> int:
        with self.factory() as db:
            query = select(func.count()).select_from(AccessLogEntry)
            if owner is not None:
                query = query.where(AccessLogEntry.owner_athlete_id == owner.athlete_id)
            return db.scalar(query) or 0

    def logs(self, owner: Person) -> list[AccessLogEntry]:
        with self.factory() as db:
            return list(
                db.scalars(
                    select(AccessLogEntry)
                    .where(AccessLogEntry.owner_athlete_id == owner.athlete_id)
                    .order_by(AccessLogEntry.created_at)
                )
            )


@pytest.fixture()
def world(
    fastapi_app: FastAPI, session_factory: sessionmaker[Session], clock: Clock
) -> Iterator[World]:
    instance = World(fastapi_app, session_factory)
    try:
        yield instance
    finally:
        instance.close()


def seed_owner_data(owner: Person) -> str:
    """One session (with notes and a match), a check-in and a soreness entry, all carrying
    sentinel free text that must never leave through a grant."""
    payload = make_create_payload(
        original_text="SENTINEL-ORIGINAL 60 min hitting",
        session_date=DAY.isoformat(),
        duration_min=60,
        session_rpe=6,
        notes="SENTINEL-NOTE",
        activities=[make_activity(duration_min=30)],
    )
    res = owner.client.post("/api/v1/sessions", json=payload)
    assert res.status_code == 201, res.text
    session_id = str(res.json()["id"])
    res = owner.client.post(
        f"/api/v1/sessions/{session_id}/matches",
        json={"score": "6-4 6-3", "result": "won", "opponent_level": "SENTINEL-OPP"},
    )
    assert res.status_code == 201, res.text
    res = owner.client.put(
        f"/api/v1/wellness/{DAY}",
        json={
            "sleep_quality": 5,
            "fatigue": 3,
            "stress": 2,
            "soreness": 4,
            "note": "SENTINEL-WNOTE",
        },
    )
    assert res.status_code == 200, res.text
    res = owner.client.post(
        "/api/v1/soreness",
        json={
            "date": DAY.isoformat(),
            "region_id": "knee",
            "severity": 3,
            "kind": "soreness",
            "note": "SENTINEL-SNOTE",
        },
    )
    assert res.status_code == 201, res.text
    return session_id


ENDPOINTS: dict[DataCategory, tuple[str, dict[str, str]]] = {
    DataCategory.TRAINING: ("sessions", {}),
    DataCategory.LOAD: ("load/weekly", {"start": WEEK.isoformat()}),
    DataCategory.WELLNESS: ("wellness", {"start": WEEK.isoformat(), "end": "2026-10-11"}),
    DataCategory.SORENESS: ("soreness", {"start": WEEK.isoformat(), "end": "2026-10-11"}),
    DataCategory.MATCHES: ("matches", {}),
}
"""Every shared-read endpoint and the category it is gated on (journal has none in Phase 5)."""


def shared_get(viewer: Person, owner_id: uuid.UUID, category: DataCategory) -> Any:
    path, params = ENDPOINTS[category]
    return viewer.client.get(f"{SHARED}/{owner_id}/{path}", params=params)


def assert_has_data(category: DataCategory, body: dict[str, Any]) -> None:
    if category is DataCategory.TRAINING:
        assert body["total"] == 1 and body["items"][0]["activities"]
    elif category is DataCategory.LOAD:
        assert body["total_session_rpe_load"] == 360.0
    elif category is DataCategory.WELLNESS or category is DataCategory.SORENESS:
        assert len(body["items"]) == 1 and body["items"][0]["note"] is None
    elif category is DataCategory.MATCHES:
        assert body["total"] == 1 and body["items"][0]["opponent_level"] is None


# --- AC5.1: the matrix ------------------------------------------------------------------------

ROLES = ["coach", "s_and_c", "physio", "guardian", "stranger"]
CATEGORIES = [
    DataCategory.TRAINING,
    DataCategory.LOAD,
    DataCategory.WELLNESS,
    DataCategory.SORENESS,
    DataCategory.MATCHES,
    DataCategory.JOURNAL,
]
STATES = [
    "none",
    "active",
    "pending_guardian",
    "revoked",
    "expired",
    "other_category",
    # Launch final L3: not yet accepted, and declined by the grantee.
    "pending_acceptance",
    "declined",
]
MINOR_ONLY_STATES = ["unbacked"]
"""Minor owner only: a stored-active grant whose guardian backing is not an ACTIVE link (coach
roles: approved by a guardian still in cooling-off; guardian role: grantee still in
cooling-off)."""

MATRIX = [
    (role, owner_kind, state)
    for role in ROLES
    for owner_kind in ("adult", "minor")
    for state in STATES + (MINOR_ONLY_STATES if owner_kind == "minor" else [])
]


@pytest.mark.parametrize(("role", "owner_kind", "state"), MATRIX)
def test_permission_matrix(world: World, role: str, owner_kind: str, state: str) -> None:
    """AC5.1/AC5.2/AC5.3/AC5.5: for every role x owner x grant state x category, every
    shared-read endpoint is a 404 identical to an unknown athlete unless an effective grant
    names exactly that endpoint's category; every allowed read writes one access-log row with
    the viewer, grant and category, and a denial writes none."""
    owner = world.person("Owner", MINOR_DOB if owner_kind == "minor" else ADULT_DOB)
    seed_owner_data(owner)
    minor = owner_kind == "minor"
    guardian = world.person("Guardian") if minor else None
    if minor:
        assert guardian is not None
        world.link(guardian, owner, active=not (state == "unbacked" and role == "guardian"))
    if role == "stranger":
        grantee = world.person("Coach")
        viewer = world.person("Stranger")
        grant_role = "coach"
    elif role == "guardian" and minor:
        assert guardian is not None
        grantee = viewer = guardian
        grant_role = "guardian"
    else:
        grantee = viewer = world.person(role.title())
        grant_role = role

    approver = guardian if (minor and grant_role != "guardian") else None
    if state == "unbacked" and grant_role != "guardian":
        late = world.person("LateGuardian")
        world.link(late, owner, active=False)
        approver = late

    for category in CATEGORIES:
        if state == "none":
            categories: list[str] = []
            grant_id = None
        else:
            categories = (
                [c.value for c in GRANTABLE_CATEGORIES if c is not category]
                if state == "other_category"
                else [category.value]
            )
            stored = {
                "active": "active",
                "unbacked": "active",
                "other_category": "active",
                "pending_guardian": "pending_guardian",
                "revoked": "revoked",
                "expired": "active",
                "pending_acceptance": "pending_acceptance",
                "declined": "declined",
            }[state]
            unapproved = {"pending_guardian", "pending_acceptance", "declined"}
            grant_id = world.grant(
                owner,
                grantee,
                grant_role,
                categories,
                status=stored,
                approver=None if state in unapproved else approver,
                ends_at=NOW - timedelta(seconds=1) if state == "expired" else None,
            )
        effective = state in {"active", "other_category"} and role != "stranger"
        for endpoint_category in ENDPOINTS:
            before = world.log_count(owner)
            res = shared_get(viewer, owner.athlete_id, endpoint_category)
            allowed = effective and endpoint_category.value in categories
            label = (role, owner_kind, state, category.value, endpoint_category.value)
            if allowed:
                assert res.status_code == 200, (label, res.text)
                assert_has_data(endpoint_category, res.json())
                assert not any(s in res.text for s in SENTINELS), label
                logs = world.logs(owner)
                assert len(logs) == before + 1, label
                assert logs[-1].viewer_user_id == viewer.user_id
                assert logs[-1].grant_id == grant_id
                assert logs[-1].category == endpoint_category.value
            else:
                assert res.status_code == 404, (label, res.text)
                assert res.json() == NOT_FOUND, label
                assert world.log_count(owner) == before, label
        if grant_id is not None:  # next category starts from "no grant" again
            with world.factory() as db:
                row = db.get(Grant, grant_id)
                assert row is not None
                db.delete(row)
                db.commit()


def test_matrix_size() -> None:
    """5 roles x 6 categories x 2 owners x (8 states, 9 for minors) over 5 endpoints."""
    assert len(MATRIX) == 5 * (8 + 9)
    assert len(CATEGORIES) * len(ENDPOINTS) * len(MATRIX) == 2550


def test_unknown_athlete_is_the_same_404(world: World) -> None:
    viewer = world.person("Coach")
    for category in ENDPOINTS:
        res = shared_get(viewer, uuid.uuid4(), category)
        assert res.status_code == 404 and res.json() == NOT_FOUND


def test_owner_reading_their_own_shared_path_is_not_logged(world: World) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    for category in ENDPOINTS:
        res = shared_get(owner, owner.athlete_id, category)
        assert res.status_code == 200, res.text
        assert not any(s in res.text for s in SENTINELS)
    assert world.log_count() == 0


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", GRANTS),
        ("POST", GRANTS),
        ("PATCH", f"{GRANTS}/{uuid.uuid4()}"),
        ("POST", f"{GRANTS}/{uuid.uuid4()}/revoke"),
        ("GET", SUMMARY),
        ("GET", ACCESS_LOG),
        ("POST", INVITES),
        ("GET", LINKS),
        ("POST", f"{LINKS}/{uuid.uuid4()}/accept"),
        ("POST", f"{LINKS}/{uuid.uuid4()}/cancel"),
        ("POST", REDEEM),
        ("GET", MINORS),
        ("POST", f"/api/v1/guardian/grants/{uuid.uuid4()}/approve"),
        ("POST", f"/api/v1/guardian/grants/{uuid.uuid4()}/revoke"),
        ("POST", f"/api/v1/guardian/links/{uuid.uuid4()}/cancel"),
        ("GET", SHARED),
        *[("GET", f"{SHARED}/{uuid.uuid4()}/{p}") for p, _ in ENDPOINTS.values()],
    ],
)
def test_every_phase5_endpoint_is_401_without_a_cookie(
    client: TestClient, method: str, path: str
) -> None:
    res = client.request(method, path, json={})
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "not_authenticated"


# --- AC5.2: grants (owner side) ---------------------------------------------------------------


def _grant_body(grantee: Person, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "grantee_email": grantee.email,
        "role": "coach",
        "categories": ["training", "load"],
        "purpose": "Autumn block",
        "ends_at": (NOW + timedelta(days=90)).isoformat(),
    }
    body.update(overrides)
    return body


def test_adult_creates_lists_edits_and_revokes_a_grant(world: World, clock: Clock) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    res = owner.client.post(GRANTS, json=_grant_body(coach, grantee_email=coach.email.upper()))
    assert res.status_code == 201, res.text
    grant = res.json()
    # Launch final L3: nothing is shared, and no name shown, until the coach accepts.
    assert grant["status"] == "pending_acceptance" and grant["grantee_display_name"] is None
    assert grant["needs_review"] is False and grant["digest"] is False
    assert "grantee_email" not in grant and coach.email not in res.text
    assert grant["grantee_email_hint"] == coach.email[0] + "***@example.com"
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).status_code == 404
    assert owner.client.get(SUMMARY).json() == {
        "shared_with_count": 0,
        "pending_guardian_count": 0,
        "needs_review_count": 0,
        "pending_acceptance_count": 1,
    }
    world.accept(coach, grant["id"])
    (listed,) = owner.client.get(GRANTS).json()["items"]
    assert listed["status"] == "active" and listed["grantee_display_name"] == "Coach"
    assert listed["accepted_at"] is not None
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).status_code == 200
    assert shared_get(coach, owner.athlete_id, DataCategory.WELLNESS).status_code == 404
    assert owner.client.get(SUMMARY).json() == {
        "shared_with_count": 1,
        "pending_guardian_count": 0,
        "needs_review_count": 0,
        "pending_acceptance_count": 0,
    }

    # Health-adjacent categories are separate opt-ins: adding wellness exposes wellness only.
    res = owner.client.patch(f"{GRANTS}/{grant['id']}", json={"categories": ["wellness"]})
    assert res.status_code == 200 and res.json()["categories"] == ["wellness"]
    assert shared_get(coach, owner.athlete_id, DataCategory.WELLNESS).status_code == 200
    assert shared_get(coach, owner.athlete_id, DataCategory.SORENESS).status_code == 404
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).status_code == 404

    res = owner.client.post(f"{GRANTS}/{grant['id']}/revoke")
    assert res.status_code == 200
    assert res.json()["status"] == "revoked" and res.json()["revoked_by"] == "athlete"
    assert shared_get(coach, owner.athlete_id, DataCategory.WELLNESS).status_code == 404
    assert owner.client.post(f"{GRANTS}/{grant['id']}/revoke").status_code == 200  # idempotent
    assert owner.client.patch(f"{GRANTS}/{grant['id']}", json={}).status_code == 409
    assert owner.client.get(SUMMARY).json()["shared_with_count"] == 0
    listed = owner.client.get(GRANTS).json()["items"]
    assert [item["status"] for item in listed] == ["revoked"]


def test_grant_expires_on_the_next_request(world: World, clock: Clock) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    ends = NOW + timedelta(days=1)
    res = owner.client.post(GRANTS, json=_grant_body(coach, ends_at=ends.isoformat()))
    assert res.status_code == 201
    world.accept(coach, res.json()["id"])
    clock.now = ends
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).status_code == 200
    clock.now = ends + timedelta(seconds=1)
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).status_code == 404
    assert owner.client.get(GRANTS).json()["items"][0]["status"] == "expired"
    assert coach.client.get(SHARED).json() == {"items": []}
    # an expired grant no longer blocks a new one
    renewed = _grant_body(coach, ends_at=(clock.now + timedelta(days=5)).isoformat())
    assert owner.client.post(GRANTS, json=renewed).status_code == 201


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"ends_at": (NOW + timedelta(days=365, seconds=1)).isoformat()}, "invalid_grant_period"),
        ({"ends_at": (NOW - timedelta(seconds=1)).isoformat()}, "invalid_grant_period"),
        ({"ends_at": NOW.isoformat()}, "invalid_grant_period"),
        ({"categories": ["journal"]}, None),
        ({"categories": ["cycle"]}, None),
        ({"categories": ["training", "training"]}, None),
        ({"categories": []}, None),
        ({"categories": ["all"]}, None),
        ({"purpose": "   "}, None),
        ({"purpose": "x" * 121}, None),
        ({"role": "admin"}, None),
        ({"ends_at": "2026-12-01T00:00:00"}, None),  # naive datetime
        ({"owner_athlete_id": str(uuid.uuid4())}, None),  # no way to name another owner
    ],
)
def test_grant_validation_is_422(world: World, overrides: dict[str, Any], code: str | None) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    res = owner.client.post(GRANTS, json=_grant_body(coach, **overrides))
    assert res.status_code == 422, res.text
    if code is None:
        assert isinstance(res.json()["detail"], list)
    else:
        assert res.json()["detail"]["code"] == code
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Grant)) == 0


def test_365_days_exactly_is_accepted_and_patch_cannot_extend_beyond_it(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    res = owner.client.post(
        GRANTS, json=_grant_body(coach, ends_at=(NOW + timedelta(days=365)).isoformat())
    )
    assert res.status_code == 201, res.text
    res = owner.client.patch(
        f"{GRANTS}/{res.json()['id']}",
        json={"ends_at": (NOW + timedelta(days=366)).isoformat()},
    )
    assert res.status_code == 422 and res.json()["detail"]["code"] == "invalid_grant_period"


@pytest.mark.parametrize("field", ["categories", "ends_at", "purpose", "digest"])
def test_grant_patch_rejects_null(world: World, field: str) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    grant_id = owner.client.post(GRANTS, json=_grant_body(coach)).json()["id"]
    assert owner.client.patch(f"{GRANTS}/{grant_id}", json={field: None}).status_code == 422


def test_ineligible_grantees_get_the_same_answer_as_an_adult_account(
    world: World,
) -> None:
    """Launch final L3 (AC F-2) replaces the Phase 5 "one generic 422": an unknown email, a
    minor's account, a deactivated account and a verified adult all get the same `201
    pending_acceptance` (no account enumeration, also not by status code). Only the caller's
    own email is refused, which reveals nothing about other accounts. Deeper checks:
    `test_launch_grant_acceptance.py`."""
    owner = world.person("Owner")
    minor = world.person("Teen", MINOR_DOB)
    inactive = world.person("Gone")
    adult = world.person("Adult")
    with world.factory() as db:
        user = db.get(User, inactive.user_id)
        assert user is not None
        user.is_active = False
        db.commit()
    shapes = []
    for email in ("nobody@example.com", minor.email, inactive.email, adult.email):
        res = owner.client.post(GRANTS, json=_grant_body(owner, grantee_email=email))
        assert res.status_code == 201, res.text
        body = res.json()
        shapes.append({k: v for k, v in body.items() if k not in {"id", "grantee_email_hint"}})
    assert all(shape == shapes[0] for shape in shapes)
    assert shapes[0]["status"] == "pending_acceptance"
    assert shapes[0]["grantee_display_name"] is None
    res = owner.client.post(GRANTS, json=_grant_body(owner, grantee_email=owner.email))
    assert res.status_code == 422 and res.json()["detail"]["code"] == "grantee_not_eligible"


def test_one_live_grant_per_grantee(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    assert owner.client.post(GRANTS, json=_grant_body(coach)).status_code == 201
    res = owner.client.post(GRANTS, json=_grant_body(coach, role="physio"))
    assert res.status_code == 409 and res.json()["detail"]["code"] == "grant_exists"


def test_another_athletes_grant_is_404(world: World) -> None:
    owner = world.person("Owner")
    other = world.person("Other")
    coach = world.person("Coach")
    grant_id = owner.client.post(GRANTS, json=_grant_body(coach)).json()["id"]
    assert other.client.patch(f"{GRANTS}/{grant_id}", json={}).status_code == 404
    assert other.client.post(f"{GRANTS}/{grant_id}/revoke").status_code == 404
    assert coach.client.post(f"{GRANTS}/{grant_id}/revoke").status_code == 404
    assert other.client.get(GRANTS).json() == {"items": []}


def test_a_physio_grant_gives_a_coach_nothing(world: World) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    physio = world.person("Physio")
    coach = world.person("Coach")
    res = owner.client.post(
        GRANTS, json=_grant_body(physio, role="physio", categories=["soreness"])
    )
    world.accept(physio, res.json()["id"])
    assert shared_get(physio, owner.athlete_id, DataCategory.SORENESS).status_code == 200
    for category in ENDPOINTS:
        assert shared_get(coach, owner.athlete_id, category).status_code == 404


# --- shared payloads --------------------------------------------------------------------------


def test_shared_payloads_withhold_free_text_and_cross_category_data(world: World) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", [c.value for c in GRANTABLE_CATEGORIES])
    body = shared_get(coach, owner.athlete_id, DataCategory.TRAINING).json()
    keys: set[str] = set()
    collect_keys(body, keys)
    assert not keys & {"notes", "original_text", "parse_run_id", "corrections", "matches"}
    assert "match_count" not in keys
    for category in ENDPOINTS:
        res = shared_get(coach, owner.athlete_id, category)
        assert res.status_code == 200
        assert not any(s in res.text for s in SENTINELS), category
        assert "date_of_birth" not in res.text


def test_no_athlete_or_parser_text_leaves_through_any_shared_payload(
    world: World, kb: KnowledgeBase
) -> None:
    """T3 addition ("no free text through a grant"): activity `name_raw` (the athlete's words)
    and `assumptions` (parser text) never leave through a grant. A mapped activity shows its
    knowledge-base name, an unmapped one "Unrecognised activity"; assumptions are empty. Checked
    over every shared-read endpoint with every grantable category granted."""
    owner = world.person("Owner")
    seed_owner_data(owner)
    payload = make_create_payload(
        original_text="SENTINEL-ORIGINAL",
        session_date=DAY.isoformat(),
        duration_min=50,
        session_rpe=5,
        activities=[
            make_activity(name_raw="SENTINEL-NAME mapped", assumptions=["SENTINEL-ASSUME"]),
            make_activity(name_raw="SENTINEL-NAME unmapped", canonical_id=None),
        ],
    )
    created = owner.client.post("/api/v1/sessions", json=payload)
    assert created.status_code == 201
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", [c.value for c in GRANTABLE_CATEGORIES])
    texts = (*SENTINELS, "SENTINEL-NAME", "SENTINEL-ASSUME", "side to side hitting")
    for category in ENDPOINTS:
        res = shared_get(coach, owner.athlete_id, category)
        assert res.status_code == 200, res.text
        assert not any(t in res.text for t in texts), category
    body = shared_get(coach, owner.athlete_id, DataCategory.TRAINING).json()
    kb_name = kb.activities["tennis_side_to_side_drill"].name
    names = sorted(a["name_raw"] for item in body["items"] for a in item["activities"])
    assert names == sorted([kb_name, kb_name, "Unrecognised activity"])
    assert all(a["assumptions"] == [] for item in body["items"] for a in item["activities"])
    # The owner's own view is unchanged.
    own = owner.client.get(f"/api/v1/sessions/{created.json()['id']}").json()
    assert [a["name_raw"] for a in own["activities"]] == [
        "SENTINEL-NAME mapped",
        "SENTINEL-NAME unmapped",
    ]
    assert own["activities"][0]["assumptions"] == ["SENTINEL-ASSUME"]


def without_own_view_fields(own: dict[str, Any]) -> dict[str, Any]:
    """The owner's weekly payload without what only the owner's own view carries (2026-12-02):
    day states and `coverage` (they rest on `rest_days`, a `training` table) and `tennis` (sets
    come from `matches`). A `load` grant shows none of them. Engine 0.8.0 (2026-12-04): the
    same holds for the counts of what was logged (`by_session_type`, `hard_days`, `rest_days`,
    `strength`, `sites`): they are built from activities, rest days, matches and the profile,
    not from the load estimate. `muscle_view` and the rolling averages are in both views."""
    assert own["coverage"] is not None and own["tennis"] is not None
    assert all(day["state"] is not None for day in own["days"])
    assert len(own["by_session_type"]) == 5 and own["strength"] is not None
    assert own["hard_days"] is not None and own["rest_days"] is not None
    assert own["muscle_view"] is not None
    return {
        **own,
        "coverage": None,
        "tennis": None,
        "days": [{**day, "state": None} for day in own["days"]],
        "by_session_type": [],
        "hard_days": None,
        "rest_days": None,
        "strength": None,
        "sites": [],
    }


def assert_no_own_view_fields(shared: dict[str, Any]) -> None:
    assert shared["coverage"] is None
    assert shared["tennis"] is None
    assert all(day["state"] is None for day in shared["days"])
    assert shared["by_session_type"] == [] and shared["sites"] == []
    assert shared["hard_days"] is None and shared["rest_days"] is None
    assert shared["strength"] is None


def test_shared_weekly_load_equals_the_owners_own(world: World) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", ["load"])
    own = owner.client.get("/api/v1/load/weekly", params={"start": WEEK.isoformat()}).json()
    shared = shared_get(coach, owner.athlete_id, DataCategory.LOAD).json()
    # Launch final L4: which activities each session held is `training`, not `load` data.
    assert any(ref["canonical_ids"] for ref in own["sessions"])
    assert all(ref["canonical_ids"] == [] for ref in shared["sessions"])
    own["sessions"] = [{**ref, "canonical_ids": []} for ref in own["sessions"]]
    # 2026-12-02: day states, coverage and the tennis counts are in the owner's own view only.
    assert_no_own_view_fields(shared)
    assert shared == without_own_view_fields(own)


def test_shared_athletes_lists_exactly_the_athletes_who_granted_me(world: World) -> None:
    """The only athlete listing in the API: athletes with an effective grant to the caller."""
    coach = world.person("Coach")
    granted = world.person("Granted")
    pending_minor = world.person("PendingTeen", MINOR_DOB)
    revoked = world.person("Revoked")
    expired = world.person("Expired")
    world.person("Unrelated")
    world.grant(granted, coach, "coach", ["training", "load"])
    world.grant(pending_minor, coach, "coach", ["training"], status="pending_guardian")
    world.grant(revoked, coach, "coach", ["training"], status="revoked")
    world.grant(expired, coach, "coach", ["training"], ends_at=NOW - timedelta(seconds=1))
    world.grant(granted, world.person("OtherCoach"), "coach", ["wellness"])
    items = coach.client.get(SHARED).json()["items"]
    assert [(i["athlete_id"], i["display_name"]) for i in items] == [
        (str(granted.athlete_id), "Granted")
    ]
    assert items[0]["categories"] == ["training", "load"]
    assert items[0]["role"] == "coach"
    assert items[0]["is_minor"] is None
    assert set(items[0]) == {
        "athlete_id",
        "display_name",
        "grant_id",
        "role",
        "categories",
        "ends_at",
        "is_minor",
        "team_id",  # Phase 7b: the grant's team scope, null for a personal grant
    }
    assert world.log_count() == 0  # listing who shared is not a data read


# --- AC5.3: minors ----------------------------------------------------------------------------


def test_minor_grant_is_pending_until_an_active_guardian_approves(
    world: World, clock: Clock
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    coach = world.person("Coach")
    parent = world.person("Parent")
    waiting = world.person("WaitingParent")
    world.link(parent, teen)
    world.link(waiting, teen, active=False)

    res = teen.client.post(GRANTS, json=_grant_body(coach, digest=True))
    assert res.status_code == 201, res.text
    grant_id = res.json()["id"]
    assert res.json()["status"] == "pending_acceptance"
    # Not shown to the guardian, and not approvable, before the coach accepts.
    assert parent.client.get(MINORS).json()["items"][0]["grants"] == []
    assert world.approve(parent, grant_id).status_code == 409
    world.accept(coach, grant_id)
    assert teen.client.get(GRANTS).json()["items"][0]["status"] == "pending_guardian"
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 404
    assert coach.client.get(SHARED).json() == {"items": []}
    assert teen.client.get(SUMMARY).json()["pending_guardian_count"] == 1

    # A guardian still in cooling-off cannot approve, and does not see the grant.
    assert world.approve(waiting, grant_id).status_code == 404
    assert waiting.client.get(MINORS).json()["items"][0]["grants"] == []
    # Neither can the coach, the teen, or an unrelated adult.
    for person in (coach, teen, world.person("Random")):
        assert world.approve(person, grant_id).status_code == 404

    minors = parent.client.get(MINORS).json()["items"]
    assert len(minors) == 1 and minors[0]["minor_display_name"] == "Teen"
    assert minors[0]["status"] == "active"
    (view,) = minors[0]["grants"]
    assert view == {
        "id": grant_id,
        "role": "coach",
        "categories": ["training", "load"],
        "grantee_display_name": "Coach",
        "status": "pending_guardian",
        "digest": True,
        "ends_at": view["ends_at"],
        "is_you": False,
    }
    assert "Autumn block" not in parent.client.get(MINORS).text  # purpose not shown

    res = world.approve(parent, grant_id)
    assert res.status_code == 200 and res.json()["status"] == "active"
    assert world.approve(parent, grant_id).status_code == 409
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 200
    assert shared_get(coach, teen.athlete_id, DataCategory.WELLNESS).status_code == 404
    assert world.log_count(teen) == 1
    # The teen sees who viewed what.
    (entry,) = teen.client.get(ACCESS_LOG).json()["items"]
    assert entry["viewer_display_name"] == "Coach" and entry["role"] == "coach"
    assert entry["category"] == "training"
    # The coach never learns the athlete is a minor.
    assert coach.client.get(SHARED).json()["items"][0]["is_minor"] is None

    # Widening sends it back to the guardian; narrowing does not.
    res = teen.client.patch(f"{GRANTS}/{grant_id}", json={"categories": ["training"]})
    assert res.json()["status"] == "active"
    res = teen.client.patch(f"{GRANTS}/{grant_id}", json={"categories": ["training", "wellness"]})
    assert res.json()["status"] == "pending_guardian"
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 404
    world.approve(parent, grant_id)
    assert shared_get(coach, teen.athlete_id, DataCategory.WELLNESS).status_code == 200
    for widen in (
        {"ends_at": (NOW + timedelta(days=120)).isoformat()},
        {"digest": True},
    ):
        if widen == {"digest": True}:
            teen.client.patch(f"{GRANTS}/{grant_id}", json={"digest": False})
        res = teen.client.patch(f"{GRANTS}/{grant_id}", json=widen)
        assert res.json()["status"] == "pending_guardian", widen
        world.approve(parent, grant_id)

    # The guardian revokes; the coach is denied on the next request.
    res = parent.client.post(f"/api/v1/guardian/grants/{grant_id}/revoke")
    assert res.status_code == 200 and res.json()["status"] == "revoked"
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 404
    listed = teen.client.get(GRANTS).json()["items"][0]
    assert listed["status"] == "revoked" and listed["revoked_by"] == "guardian"


def test_approval_lapses_when_the_approving_guardians_link_is_cancelled(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    coach = world.person("Coach")
    parent = world.person("Parent")
    link_id = world.link(parent, teen)
    grant_id = world.grant(teen, coach, "coach", ["training"], approver=parent)
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 200
    assert teen.client.post(f"{LINKS}/{link_id}/cancel").status_code == 200
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 404
    assert teen.client.get(GRANTS).json()["items"][0]["status"] == "pending_guardian"
    # A second, active guardian can re-approve.
    other = world.person("OtherParent")
    world.link(other, teen)
    assert world.approve(other, grant_id).status_code == 200
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 200


def test_guardian_cannot_create_or_see_grants_beyond_coach_roles(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    other_parent = world.person("OtherParent")
    coach = world.person("Coach")
    world.link(parent, teen)
    world.link(other_parent, teen)
    # POST /sharing/grants always uses the caller as owner: the parent can only share their own.
    res = parent.client.post(GRANTS, json=_grant_body(coach, owner_athlete_id=str(teen.athlete_id)))
    assert res.status_code == 422
    res = parent.client.post(GRANTS, json=_grant_body(coach))
    assert res.status_code == 201
    with world.factory() as db:
        grant = db.get(Grant, uuid.UUID(res.json()["id"]))
        assert grant is not None and grant.owner_athlete_id == parent.athlete_id
    # A guardian-role grant to the other parent is not visible to, nor revocable by, this parent.
    private = world.grant(teen, other_parent, "guardian", ["wellness"])
    assert parent.client.get(MINORS).json()["items"][0]["grants"] == []
    assert parent.client.post(f"/api/v1/guardian/grants/{private}/revoke").status_code == 404
    assert world.approve(parent, private).status_code == 404
    # The guardian router has no route that creates a grant.
    spec = parent.client.get("/openapi.json").json()
    guardian_paths = {p for p in spec["paths"] if p.startswith("/api/v1/guardian")}
    assert not any(p.endswith("/grants") for p in guardian_paths)


def test_a_guardian_link_alone_exposes_nothing(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    parent = world.person("Parent")
    world.link(parent, teen)
    for category in ENDPOINTS:
        assert shared_get(parent, teen.athlete_id, category).status_code == 404
    assert parent.client.get(SHARED).json() == {"items": []}
    assert world.log_count() == 0
    # The minor opts in per category with a guardian-role grant (no co-approval needed).
    res = teen.client.post(
        GRANTS, json=_grant_body(parent, role="guardian", categories=["wellness"])
    )
    assert res.status_code == 201 and res.json()["status"] == "pending_acceptance"
    assert shared_get(parent, teen.athlete_id, DataCategory.WELLNESS).status_code == 404
    world.accept(parent, res.json()["id"])
    assert teen.client.get(GRANTS).json()["items"][0]["status"] == "active"
    assert shared_get(parent, teen.athlete_id, DataCategory.WELLNESS).status_code == 200
    assert shared_get(parent, teen.athlete_id, DataCategory.TRAINING).status_code == 404
    (item,) = parent.client.get(SHARED).json()["items"]
    assert item["is_minor"] is True and item["role"] == "guardian"


def test_guardian_role_grant_needs_an_active_link_and_a_minor_owner(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    adult = world.person("Adult")
    parent = world.person("Parent")
    waiting = world.person("Waiting")
    world.link(waiting, teen, active=False)
    res = teen.client.post(GRANTS, json=_grant_body(parent, role="guardian"))
    assert res.status_code == 422 and res.json()["detail"]["code"] == "grantee_not_eligible"
    res = teen.client.post(GRANTS, json=_grant_body(waiting, role="guardian"))
    assert res.status_code == 422
    res = adult.client.post(GRANTS, json=_grant_body(parent, role="guardian"))
    assert res.status_code == 422 and res.json()["detail"]["code"] == "guardian_not_applicable"


def test_cancelling_a_link_revokes_the_minors_guardian_role_grant(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    parent = world.person("Parent")
    link_id = world.link(parent, teen)
    world.grant(teen, parent, "guardian", ["training"])
    assert shared_get(parent, teen.athlete_id, DataCategory.TRAINING).status_code == 200
    res = parent.client.post(f"/api/v1/guardian/links/{link_id}/cancel")
    assert res.status_code == 200 and res.json()["status"] == "cancelled"
    assert shared_get(parent, teen.athlete_id, DataCategory.TRAINING).status_code == 404
    assert teen.client.get(GRANTS).json()["items"][0]["status"] == "revoked"
    assert parent.client.post(f"/api/v1/guardian/links/{link_id}/cancel").status_code == 409


# --- AC5.4: guardian link flow ----------------------------------------------------------------


def test_guardian_link_flow_with_cooling_off(world: World, clock: Clock) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    res = teen.client.post(INVITES)
    assert res.status_code == 201, res.text
    code = res.json()["code"]
    assert res.json()["expires_at"].startswith("2026-10-18T12:00:00")
    with world.factory() as db:
        invite = db.scalar(select(GuardianInvite))
        assert invite is not None
        stored = [str(getattr(invite, c.name)) for c in GuardianInvite.__table__.columns]
        assert not any(code in value or code.replace("-", "") in value for value in stored)
        assert len(invite.code_hash) == 64
    assert code not in teen.client.get(LINKS).text

    # Normalised: lower case and without dashes still redeems.
    res = parent.client.post(REDEEM, json={"code": code.replace("-", "").lower()})
    assert res.status_code == 201, res.text
    assert res.json()["status"] == "pending_acceptance"
    assert res.json()["minor_display_name"] == "Teen" and res.json()["grants"] == []
    assert parent.client.post(REDEEM, json={"code": code}).status_code == 404  # one-time
    (link,) = teen.client.get(LINKS).json()["items"]
    assert link["status"] == "pending_acceptance" and link["guardian_display_name"] == "Parent"
    assert parent.client.post(f"{LINKS}/{link['id']}/accept").status_code == 404  # minor only

    res = teen.client.post(f"{LINKS}/{link['id']}/accept")
    assert res.status_code == 200 and res.json()["status"] == "cooling_off"
    assert res.json()["active_from"].startswith("2026-10-13T12:00:00")
    assert teen.client.post(f"{LINKS}/{link['id']}/accept").status_code == 409

    coach = world.person("Coach")
    grant_id = teen.client.post(GRANTS, json=_grant_body(coach)).json()["id"]
    world.accept(coach, grant_id)
    clock.now = NOW + timedelta(hours=48) - timedelta(seconds=1)
    assert world.approve(parent, grant_id).status_code == 404
    assert parent.client.get(MINORS).json()["items"][0]["status"] == "cooling_off"
    clock.now = NOW + timedelta(hours=48)
    assert parent.client.get(MINORS).json()["items"][0]["status"] == "active"
    assert teen.client.get(LINKS).json()["items"][0]["status"] == "active"
    assert world.approve(parent, grant_id).status_code == 200


@pytest.mark.parametrize("canceller", ["minor", "guardian"])
@pytest.mark.parametrize("stage", ["pending_acceptance", "cooling_off"])
def test_either_side_can_cancel_before_activation(world: World, canceller: str, stage: str) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    code = teen.client.post(INVITES).json()["code"]
    link_id = parent.client.post(REDEEM, json={"code": code}).json()["link_id"]
    if stage == "cooling_off":
        teen.client.post(f"{LINKS}/{link_id}/accept")
    if canceller == "minor":
        res = teen.client.post(f"{LINKS}/{link_id}/cancel")
    else:
        res = parent.client.post(f"/api/v1/guardian/links/{link_id}/cancel")
    assert res.status_code == 200, res.text
    (link,) = teen.client.get(LINKS).json()["items"]
    assert link["status"] == "cancelled"
    assert link["ended_reason"] == f"cancelled_by_{canceller}"
    assert parent.client.get(MINORS).json() == {"items": []}
    assert teen.client.post(f"{LINKS}/{link_id}/accept").status_code == 409
    # Another account cannot cancel someone else's link.
    stranger = world.person("Stranger")
    assert stranger.client.post(f"/api/v1/guardian/links/{link_id}/cancel").status_code == 404
    assert stranger.client.post(f"{LINKS}/{link_id}/cancel").status_code == 404


def test_redeem_rules(world: World, clock: Clock) -> None:
    teen = world.person("Teen", MINOR_DOB)
    other_teen = world.person("OtherTeen", MINOR_DOB)
    adult = world.person("Adult")
    parent = world.person("Parent")
    # Only minors create invites.
    res = adult.client.post(INVITES)
    assert res.status_code == 422 and res.json()["detail"]["code"] == "guardian_not_applicable"
    code = teen.client.post(INVITES).json()["code"]
    # A minor (including the inviting minor) cannot redeem: age is checked before the code.
    for person in (teen, other_teen):
        res = person.client.post(REDEEM, json={"code": code})
        assert res.status_code == 422 and res.json()["detail"]["code"] == "guardian_must_be_adult"
        res = person.client.post(REDEEM, json={"code": "WRONG-CODE"})
        assert res.json()["detail"]["code"] == "guardian_must_be_adult"
    assert parent.client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"}).json() == NOT_FOUND
    assert parent.client.post(REDEEM, json={"code": ""}).status_code == 422
    # A new invite closes the previous one.
    newer = teen.client.post(INVITES).json()["code"]
    assert parent.client.post(REDEEM, json={"code": code}).status_code == 404
    # Expired after 7 days.
    clock.now = NOW + timedelta(days=7)
    assert parent.client.post(REDEEM, json={"code": newer}).status_code == 404
    clock.now = NOW
    fresh = teen.client.post(INVITES).json()["code"]
    assert parent.client.post(REDEEM, json={"code": fresh}).status_code == 201
    again = teen.client.post(INVITES).json()["code"]
    res = parent.client.post(REDEEM, json={"code": again})
    assert res.status_code == 409 and res.json()["detail"]["code"] == "guardian_link_exists"


# --- 18th birthday ----------------------------------------------------------------------------


def test_at_18_guardian_links_end_and_grants_are_flagged_for_review(
    world: World, clock: Clock
) -> None:
    dob = date(2008, 10, 20)  # 18 on 2026-10-20 (local midnight)
    teen = world.person("Teen", dob, timezone="Pacific/Auckland")
    seed_owner_data(teen)
    parent = world.person("Parent")
    coach = world.person("Coach")
    physio = world.person("Physio")
    world.link(parent, teen)
    approved = world.grant(teen, coach, "coach", ["training"], approver=parent)
    pending = world.grant(teen, physio, "physio", ["soreness"], status="pending_guardian")
    guardian_grant = world.grant(teen, parent, "guardian", ["wellness"])

    birthday_utc = datetime(2026, 10, 19, 11, 0, tzinfo=UTC)  # 00:00 NZDT on 20 October
    clock.now = birthday_utc - timedelta(seconds=1)
    assert teen.client.get(LINKS).json()["items"][0]["status"] == "active"
    assert all(not g["needs_review"] for g in teen.client.get(GRANTS).json()["items"])
    assert shared_get(physio, teen.athlete_id, DataCategory.SORENESS).status_code == 404

    clock.now = birthday_utc
    (link,) = teen.client.get(LINKS).json()["items"]
    assert link["status"] == "ended" and link["ended_reason"] == "turned_18"
    assert link["ended_at"].startswith("2026-10-19T11:00:00")
    assert parent.client.get(MINORS).json() == {"items": []}
    assert parent.client.post(f"/api/v1/guardian/grants/{approved}/revoke").status_code == 404
    grants = {g["id"]: g for g in teen.client.get(GRANTS).json()["items"]}
    # T3 follow-up (b): the guardian-role grant ENDS at 18 (expired, reason turned_18; an
    # adult's parent keeps no silent access); coach / S&C / physio grants are flagged.
    ended = grants.pop(str(guardian_grant))
    assert ended["status"] == "expired" and ended["ended_reason"] == "turned_18"
    assert ended["needs_review"] is False
    assert all(g["needs_review"] and g["ended_reason"] is None for g in grants.values())
    assert teen.client.get(SUMMARY).json()["needs_review_count"] == 2
    # The athlete's coach grants keep working; pending ones stay pending until reviewed.
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 200
    assert shared_get(parent, teen.athlete_id, DataCategory.WELLNESS).json() == NOT_FOUND
    assert shared_get(physio, teen.athlete_id, DataCategory.SORENESS).status_code == 404
    assert parent.client.get(SHARED).json() == {"items": []}
    res = teen.client.patch(f"{GRANTS}/{guardian_grant}", json={})
    assert res.status_code == 409 and res.json()["detail"]["code"] == "invalid_grant_state"
    # Reviewing (any PATCH) clears the flag and, now that they are an adult, activates it.
    res = teen.client.patch(f"{GRANTS}/{pending}", json={})
    assert res.json()["needs_review"] is False and res.json()["status"] == "active"
    assert shared_get(physio, teen.athlete_id, DataCategory.SORENESS).status_code == 200
    assert teen.client.get(SUMMARY).json()["needs_review_count"] == 1
    # New invites are no longer possible.
    assert teen.client.post(INVITES).json()["detail"]["code"] == "guardian_not_applicable"


def test_birthday_helpers() -> None:
    assert permissions.birthday_at_age(date(2008, 2, 29), 18) == date(2026, 3, 1)
    assert permissions.birthday_at_age(date(2008, 2, 29), 20) == date(2028, 2, 29)
    athlete = Athlete(date_of_birth=date(2008, 10, 20), timezone="America/Los_Angeles")
    edge = datetime(2026, 10, 20, 7, 0, tzinfo=UTC)  # 00:00 PDT
    assert permissions.adult_from(athlete) == edge
    assert permissions.is_minor_at(athlete, edge - timedelta(seconds=1))
    assert not permissions.is_minor_at(athlete, edge)


def test_effective_link_status_is_pure_and_fails_closed() -> None:
    minor = Athlete(date_of_birth=MINOR_DOB, timezone="UTC")
    link = GuardianLink(status="cooling_off", active_from=NOW)
    assert permissions.effective_link_status(link, minor, NOW - timedelta(seconds=1))[0] is (
        GuardianLinkStatus.COOLING_OFF
    )
    assert permissions.effective_link_status(link, minor, NOW)[0] is GuardianLinkStatus.ACTIVE
    link.active_from = None
    assert not permissions.link_is_active(link, minor, NOW)
    link.status = "something_else"
    assert permissions.effective_link_status(link, minor, NOW)[0] is GuardianLinkStatus.ENDED
    grant = Grant(status="weird", ends_at=NOW + timedelta(days=1), role="coach")
    assert permissions.effective_grant_status(grant, minor, NOW, set()).value == "revoked"


def test_consent_ages() -> None:
    assert DEFAULT_DIGITAL_CONSENT_AGE == 16
    assert digital_consent_age(None) == 16
    assert digital_consent_age("zz") == 16
    assert digital_consent_age("uk") == 13
    assert digital_consent_age(" FR ") == 15
    assert digital_consent_age("AT") == 14
    assert digital_consent_age("DE") == 16


# --- AC5.5: access log ------------------------------------------------------------------------


def test_access_log_is_owner_only_paginated_and_append_only(world: World, clock: Clock) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    other = world.person("Other")
    world.grant(owner, coach, "coach", ["training", "load"])
    shared_get(coach, owner.athlete_id, DataCategory.TRAINING)
    clock.now = NOW + timedelta(minutes=1)
    shared_get(coach, owner.athlete_id, DataCategory.LOAD)
    shared_get(coach, owner.athlete_id, DataCategory.WELLNESS)  # denied: not logged
    body = owner.client.get(ACCESS_LOG).json()
    assert body["total"] == 2
    assert [i["category"] for i in body["items"]] == ["load", "training"]  # newest first
    assert (
        owner.client.get(ACCESS_LOG, params={"limit": 1, "offset": 1}).json()["items"][0][
            "category"
        ]
        == "training"
    )
    assert other.client.get(ACCESS_LOG).json()["total"] == 0
    assert coach.client.get(ACCESS_LOG).json()["total"] == 0
    assert coach.email not in owner.client.get(ACCESS_LOG).text

    # Append-only: the ORM refuses updates and deletes.
    with world.factory() as db:
        row = db.scalar(select(AccessLogEntry))
        assert row is not None
        row.category = "wellness"
        with pytest.raises(RuntimeError, match="append-only"):
            db.commit()
        db.rollback()
        row = db.scalar(select(AccessLogEntry))
        assert row is not None
        db.delete(row)
        with pytest.raises(RuntimeError, match="append-only"):
            db.commit()


def test_no_update_or_delete_route_touches_the_access_log_and_no_messaging_exists(
    client: TestClient,
) -> None:
    """AC5.5 and AC5.6 route inventory: the access log is read-only over HTTP, and there is no
    messaging, comment or free-text channel between accounts."""
    spec = client.get("/openapi.json").json()
    for path, operations in spec["paths"].items():
        if "access-log" in path:
            assert set(operations) == {"get"}, path
        for word in ("message", "comment", "chat", "inbox", "conversation", "note"):
            assert word not in path.lower(), path
    for name in ("GrantCreate", "GrantPatch", "GuardianRedeemRequest"):
        properties = set(spec["components"]["schemas"][name]["properties"])
        assert not properties & {"message", "comment", "note", "notes", "text"}, name

    # Every request body that carries a free-text field between accounts is listed here.
    # The one exception (Phase 7b T3) is the shared record: a staff member's (coach, S&C,
    # physio, athletic trainer, clinician, nutritionist, sport psychologist) note about an
    # athlete, `POST /records` and `POST /records/{id}/revisions`. It is not messaging: it is
    # professional documentation owned by the athlete (P7-D1), adults only on both sides (403
    # `adults_only` for a minor caller, 404 about a minor subject, P7-D12), written only
    # through a live grant the athlete gave in the record's team scope (P7-D6), read by nobody
    # who has not been granted it (P7-D4, D27), never answered by the athlete inside Zamor, and
    # deletable by the athlete (P7-D15). The athlete's own notes are theirs alone (P7-D13).
    schemas = spec["components"]["schemas"]
    record_payloads = {
        "PracticeNotePayload",
        "ClinicalNotePayload",
        "NutritionNotePayload",
        "PsychNotePayload",
        "RestrictionSummaryPayload",
    }
    free_text = {"message", "comment", "note", "notes", "text", "body", "lines"}
    with_text: set[str] = set()
    for operations in spec["paths"].values():
        for operation in operations.values():
            refs: set[str] = set()
            _collect_refs(operation.get("requestBody", {}), refs)
            seen: set[str] = set()
            while refs - seen:
                name = (refs - seen).pop()
                seen.add(name)
                schema = schemas.get(name, {})
                if set(schema.get("properties", {})) & free_text:
                    with_text.add(name)
                _collect_refs(schema, refs)
    # The athlete's own words about their own training, stored for them alone and withheld from
    # every shared payload (docs/API.md "Shared reads"): not a channel to anyone.
    owner_only_text = {
        "ParseRequest",
        "ParsedSession",
        "SessionPatch",
        "WellnessIn",
        "SorenessIn",
        "EquipmentEventIn",
        # Health log (migration 0028): owner-only tables, no shared read path at all.
        "IllnessNoteIn",
        "HealthProblemIn",
        "MeasurementIn",
    }
    assert with_text <= record_payloads | owner_only_text, (
        with_text - record_payloads - owner_only_text
    )
    assert record_payloads <= with_text  # the exception is real and stays narrow


def test_failed_read_after_authorisation_commits_no_log_row(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", ["wellness"])
    res = coach.client.get(
        f"{SHARED}/{owner.athlete_id}/wellness", params={"start": "2026-10-11", "end": "2026-10-01"}
    )
    assert res.status_code == 422
    assert world.log_count() == 0


# --- logs -------------------------------------------------------------------------------------


def test_logs_carry_ids_only(world: World, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        teen = world.person("Teen", MINOR_DOB)
        seed_owner_data(teen)
        parent = world.person("Parent")
        coach = world.person("Coach")
        code = teen.client.post(INVITES).json()["code"]
        parent.client.post(REDEEM, json={"code": "XXXX-YYYY-ZZZZ"})
        link_id = parent.client.post(REDEEM, json={"code": code}).json()["link_id"]
        teen.client.post(f"{LINKS}/{link_id}/accept")
        grant = teen.client.post(GRANTS, json=_grant_body(coach)).json()
        teen.client.post(GRANTS, json=_grant_body(coach, grantee_email="nobody@example.com"))
        coach.client.get(INVITATIONS)
        world.accept(coach, grant["id"])
        with world.factory() as db:
            link = db.get(GuardianLink, uuid.UUID(link_id))
            assert link is not None
            link.active_from = NOW - timedelta(seconds=1)
            db.commit()
        world.approve(parent, grant["id"])
        for category in ENDPOINTS:
            shared_get(coach, teen.athlete_id, category)
        teen.client.get(ACCESS_LOG)
    text = caplog.text
    assert "shared read allowed" in text and "grant created" in text and "grant accepted" in text
    for secret in (
        code,
        code.replace("-", ""),
        teen.email,
        parent.email,
        coach.email,
        "nobody@example.com",
        "Autumn block",
        "Teen",
        "Parent",
        *SENTINELS,
    ):
        assert secret not in text, secret


# --- T0 follow-up: stored estimates expose session_rpe_confidence ----------------------------


def test_stored_estimate_exposes_session_rpe_confidence(world: World) -> None:
    owner = world.person("Owner")
    session_id = seed_owner_data(owner)
    body = owner.client.get(f"/api/v1/load/sessions/{session_id}").json()
    assert body["estimate"]["session_rpe_confidence"] == 0.8
    res = owner.client.post(
        "/api/v1/sessions", json=make_create_payload(session_date=DAY.isoformat())
    )
    other = res.json()["id"]
    body = owner.client.get(f"/api/v1/load/sessions/{other}").json()
    assert body["estimate"]["session_rpe_load"] is None
    assert body["estimate"]["session_rpe_confidence"] is None


def _collect_refs(node: Any, refs: set[str]) -> None:
    """Every `#/components/schemas/<name>` referenced anywhere under `node`."""
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            refs.add(ref.rsplit("/", 1)[1])
        for value in node.values():
            _collect_refs(value, refs)
    elif isinstance(node, list):
        for value in node:
            _collect_refs(value, refs)
