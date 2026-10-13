"""Launch final L3: accept vs revoke on Postgres (SQLite serialises writers and ignores FOR
UPDATE). Run with `make test-db`; like the other `postgres` tests these FAIL rather than skip
when DATABASE_URL is not Postgres.

Both `accept_invitation` and the owner's `revoke_grant` lock the grant row. Whatever the order,
a revoked invitation never ends up accepted: either the acceptance lands first and the revoke
then ends it, or the revoke lands first and the acceptance is refused (409).
"""

import threading
import uuid
from collections.abc import Callable
from datetime import date, timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Athlete, Grant, User
from app.schemas.sharing import InvitationAcceptRequest
from app.services import sharing as sharing_service
from tests.test_hardening_postgres import (  # noqa: F401 (fixture)
    NOW,
    _blocked_thread,
    _outcome,
    _pause_before_commit,
    _person,
    _race,
    _record,
    pg,
)
from tests.test_migrations import postgres_url  # noqa: F401 (fixture)

pytestmark = pytest.mark.postgres


def _invitation(engine: Engine) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """(grant_id, owner_athlete_id, coach_user_id): an adult's coach invitation attached to a
    verified adult coach, waiting for the answer."""
    owner_user, owner_id, _ = _person(engine, "Owner", date(1995, 1, 1))
    coach_id, _, _ = _person(engine, "Coach", date(1980, 1, 1))
    with Session(engine) as db:
        grant = Grant(
            owner_athlete_id=owner_id,
            grantee_user_id=coach_id,
            grantee_email_hash="d" * 64,
            role="coach",
            categories=["training"],
            purpose="Weekly load",
            starts_at=NOW - timedelta(hours=1),
            ends_at=NOW + timedelta(days=30),
            status="pending_acceptance",
            digest=False,
            created_by_user_id=owner_user,
            reviewed_at=NOW - timedelta(hours=1),
        )
        db.add(grant)
        db.commit()
        return grant.id, owner_id, coach_id


def seen_as_stored(db: Session, grant_id: uuid.UUID) -> InvitationAcceptRequest:
    """What the grantee's invitation list shows for the stored grant (the accept body)."""
    grant = db.get_one(Grant, grant_id)
    return InvitationAcceptRequest.model_validate(
        {
            "role": grant.role,
            "categories": grant.categories,
            "digest": grant.digest,
            "ends_at": grant.ends_at,
        }
    )


def _accept(db: Session, coach_id: uuid.UUID, grant_id: uuid.UUID) -> None:
    seen = seen_as_stored(db, grant_id)
    db.rollback()  # end the read; the service takes its own locks
    sharing_service.accept_invitation(
        db, db.get_one(User, coach_id), grant_id, seen, get_settings(), NOW
    )


def _revoke(db: Session, owner_id: uuid.UUID, grant_id: uuid.UUID) -> None:
    sharing_service.revoke_grant(db, db.get_one(Athlete, owner_id), grant_id, NOW)


def _stored(engine: Engine, grant_id: uuid.UUID) -> Grant:
    with Session(engine) as db:
        grant = db.get_one(Grant, grant_id)
        db.expunge(grant)
        return grant


def _first_then_second(
    engine: Engine, first: Callable[[Session], None], second: Callable[[], None]
) -> None:
    """Run `first` in a session paused before its commit while `second` starts (and must
    block on the grant row lock); then let both finish."""
    threads: list[threading.Thread] = []
    with Session(engine) as db:
        _pause_before_commit(db, lambda: threads.append(_blocked_thread(second)))
        first(db)
    threads[0].join(timeout=10)
    assert not threads[0].is_alive()


def test_a_revoke_during_an_acceptance_waits_and_ends_the_grant(pg: Engine) -> None:  # noqa: F811
    grant_id, owner_id, coach_id = _invitation(pg)
    outcome: dict[str, object] = {}

    def revoke_later() -> None:
        with Session(pg) as db:
            outcome["revoke"] = _outcome(lambda: _revoke(db, owner_id, grant_id))

    _first_then_second(pg, lambda db: _accept(db, coach_id, grant_id), revoke_later)
    assert outcome == {"revoke": "ok"}
    grant = _stored(pg, grant_id)
    assert grant.status == "revoked" and grant.accepted_at is not None


def test_an_acceptance_during_a_revoke_waits_and_is_refused(pg: Engine) -> None:  # noqa: F811
    grant_id, owner_id, coach_id = _invitation(pg)
    outcome: dict[str, object] = {}

    def accept_later() -> None:
        with Session(pg) as db:
            outcome["accept"] = _outcome(lambda: _accept(db, coach_id, grant_id))

    _first_then_second(pg, lambda db: _revoke(db, owner_id, grant_id), accept_later)
    assert outcome == {"accept": (409, "invalid_grant_state")}
    grant = _stored(pg, grant_id)
    assert grant.status == "revoked" and grant.accepted_at is None


def test_simultaneous_accept_and_revoke_always_end_revoked(pg: Engine) -> None:  # noqa: F811
    for _ in range(5):
        grant_id, owner_id, coach_id = _invitation(pg)
        results: list[object] = []

        def accept(
            gid: uuid.UUID = grant_id, cid: uuid.UUID = coach_id, out: list[object] = results
        ) -> None:
            with Session(pg) as db:
                _record(out, lambda: _accept(db, cid, gid))

        def revoke(
            gid: uuid.UUID = grant_id, oid: uuid.UUID = owner_id, out: list[object] = results
        ) -> None:
            with Session(pg) as db:
                _record(out, lambda: _revoke(db, oid, gid))

        _race(accept, revoke)
        assert "ok" in results
        assert set(map(str, results)) <= {"ok", str((409, "invalid_grant_state"))}
        assert _stored(pg, grant_id).status == "revoked"


def test_two_simultaneous_answers_record_exactly_one(pg: Engine) -> None:  # noqa: F811
    for _ in range(5):
        grant_id, _, coach_id = _invitation(pg)
        results: list[object] = []

        def accept(
            gid: uuid.UUID = grant_id, cid: uuid.UUID = coach_id, out: list[object] = results
        ) -> None:
            with Session(pg) as db:
                _record(out, lambda: _accept(db, cid, gid))

        def decline(
            gid: uuid.UUID = grant_id, cid: uuid.UUID = coach_id, out: list[object] = results
        ) -> None:
            with Session(pg) as db:
                _record(
                    out,
                    lambda: sharing_service.decline_invitation(
                        db, db.get_one(User, cid), gid, get_settings(), NOW
                    ),
                )

        _race(accept, decline)
        assert sorted(map(str, results)) == sorted(["ok", str((409, "invalid_grant_state"))])
        grant = _stored(pg, grant_id)
        assert (grant.status == "active") == (grant.accepted_at is not None)
        assert (grant.status == "declined") == (grant.declined_at is not None)
