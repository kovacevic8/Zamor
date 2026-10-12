"""Launch readiness: the deletion ledger (`account_deletions`) and re-applying deletions after a
backup restore (`app.jobs.reapply_deletions`; docs/DEPLOYMENT.md "Restore", docs/DATA_MODEL.md
"account_deletions"). The daily job's pruning of the ledger is in `test_daily_job.py`.

A restore is simulated by a database that still holds an account while the ledger (loaded from
the newest live database) lists it.
"""

import contextlib
import io
import logging
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.models import AccountDeletion, Athlete, Grant, PlannedSession, User
from app.jobs import reapply_deletions as reapply_job
from app.services.account_deletion import erase_account, reapply_deletions
from tests.account_seed import NOW, PASSWORD, Person, World, seed_world
from tests.conftest import make_client

DELETE = "/api/v1/account/delete"


@pytest.fixture()
def world(session_factory: sessionmaker[Session]) -> World:
    with session_factory() as db:
        return seed_world(db)


@pytest.fixture()
def login(fastapi_app: FastAPI) -> Iterator[Any]:
    fastapi_app.dependency_overrides[get_now] = lambda: NOW
    clients: list[TestClient] = []

    def _login(person: Person) -> TestClient:
        client = make_client(fastapi_app)
        client.__enter__()
        clients.append(client)
        token = create_access_token(person.user_id, 0, get_settings())
        client.cookies.set(get_settings().cookie_name, token, domain="testserver.local")
        return client

    yield _login
    for client in clients:
        client.__exit__(None, None, None)


def _ledger(db: Session) -> list[tuple[uuid.UUID, Any]]:
    return [(row.user_id, row.deleted_at) for row in db.scalars(select(AccountDeletion))]


def _run(session_factory: sessionmaker[Session], *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = reapply_job.main(list(argv), session_factory=session_factory)
    return code, out.getvalue().strip()


# --- the ledger is written with the deletion --------------------------------------------------


def test_deleting_an_account_writes_one_ledger_row_with_the_id_only(
    world: World, login: Any, session_factory: sessionmaker[Session]
) -> None:
    res = login(world.target).post(DELETE, json={"password": PASSWORD, "confirm": "DELETE"})
    assert res.status_code == 204
    with session_factory() as db:
        assert _ledger(db) == [(world.target.user_id, NOW)]
    # Only the random id and the time: no email, name or other data.
    assert set(AccountDeletion.__table__.c.keys()) == {"id", "user_id", "deleted_at"}


def test_a_refused_deletion_writes_no_ledger_row(
    world: World, login: Any, session_factory: sessionmaker[Session]
) -> None:
    res = login(world.target).post(DELETE, json={"password": "wrong pass", "confirm": "DELETE"})
    assert res.status_code == 401
    with session_factory() as db:
        assert _ledger(db) == []


def test_ledger_row_and_erasure_share_one_transaction(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as db:
        erase_account(db, world.target.user_id, NOW)
        db.rollback()  # the request failed before its commit
    with session_factory() as db:
        assert db.get(User, world.target.user_id) is not None
        assert _ledger(db) == []


# --- re-applying after a restore ---------------------------------------------------------------


def _restored_with_ledger(session_factory: sessionmaker[Session], *user_ids: uuid.UUID) -> None:
    """The ledger rows of deletions that happened after the restored dump was taken."""
    with session_factory() as db:
        for user_id in user_ids:
            db.add(AccountDeletion(user_id=user_id, deleted_at=NOW))
        db.commit()


def test_reapply_erases_listed_accounts_with_the_same_erasure(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    gone_user = uuid.uuid4()  # also listed, already absent from the restored database
    _restored_with_ledger(session_factory, world.target.user_id, gone_user)

    code, out = _run(session_factory)

    assert code == 0
    assert out == "status=success dry_run=False accounts_erased=1"
    with session_factory() as db:
        assert db.get(User, world.target.user_id) is None
        assert db.get(Athlete, world.target.athlete_id) is None
        # Same erasure as a user-initiated deletion: the guardian's approvals lapse ...
        approved = db.get(Grant, world.approved_grant_id)
        assert approved is not None
        assert approved.status == "pending_guardian"
        assert approved.guardian_approved_by_user_id is None
        # ... the coach's open proposals go, answered ones stay without the author.
        assert db.get(PlannedSession, world.open_proposal_id) is None
        accepted = db.get(PlannedSession, world.accepted_proposal_id)
        assert accepted is not None and accepted.created_by_user_id is None
        # Everyone else is untouched.
        for person in (world.coach, world.guardian, world.minor, world.other):
            assert db.get(User, person.user_id) is not None
        # No new ledger row: the existing ones already record these deletions.
        assert sorted(_ledger(db), key=str) == sorted(
            [(world.target.user_id, NOW), (gone_user, NOW)], key=str
        )


def test_reapply_is_idempotent(world: World, session_factory: sessionmaker[Session]) -> None:
    _restored_with_ledger(session_factory, world.target.user_id)
    assert _run(session_factory) == (0, "status=success dry_run=False accounts_erased=1")
    with session_factory() as db:
        users = db.scalar(select(func.count()).select_from(User))
    assert _run(session_factory) == (0, "status=success dry_run=False accounts_erased=0")
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == users


def test_reapply_dry_run_counts_and_changes_nothing(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    _restored_with_ledger(session_factory, world.target.user_id)
    assert _run(session_factory, "--dry-run") == (
        0,
        "status=success dry_run=True accounts_erased=1",
    )
    with session_factory() as db:
        assert db.get(User, world.target.user_id) is not None


def test_reapply_with_an_empty_ledger_erases_nobody(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as db:
        assert reapply_deletions(db, NOW) == 0
        assert db.get(User, world.target.user_id) is not None


def test_reapply_logs_counts_only(
    world: World, session_factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    _restored_with_ledger(session_factory, world.target.user_id)
    with caplog.at_level(logging.DEBUG):
        code, out = _run(session_factory)
    assert code == 0
    for text in (caplog.text, out):
        assert str(world.target.user_id) not in text
        assert str(world.target.athlete_id) not in text
        assert world.target.email not in text
    assert "reapply deletions erased=1" in caplog.text


def test_reapply_failure_exits_1_without_details(
    world: World, session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    _restored_with_ledger(session_factory, world.target.user_id)

    def boom(*_args: Any, **_kwargs: Any) -> int:
        raise RuntimeError(world.target.email)

    monkeypatch.setattr(reapply_job, "reapply_deletions", boom)
    code, out = _run(session_factory)
    assert code == 1
    assert out == "status=failed dry_run=False"


# --- the post-commit reservation release is best effort ---------------------------------------


def _release_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.rate_limit import DatabaseRateLimiter, RateLimitUnavailableError

    def unavailable(*_args: Any, **_kwargs: Any) -> None:
        raise RateLimitUnavailableError("no rate-limit connection available")

    monkeypatch.setattr(DatabaseRateLimiter, "reset", unavailable)
    monkeypatch.setattr(DatabaseRateLimiter, "release", unavailable)


def test_deletion_succeeds_when_the_reservation_release_is_unavailable(
    world: World,
    login: Any,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _release_unavailable(monkeypatch)
    client = login(world.target)
    with caplog.at_level(logging.WARNING):
        res = client.post(DELETE, json={"password": PASSWORD, "confirm": "DELETE"})
    assert res.status_code == 204
    set_cookie = res.headers["set-cookie"]
    assert set_cookie.startswith(f"{get_settings().cookie_name}=")
    assert "Max-Age=0" in set_cookie or "expires=" in set_cookie.lower()
    with session_factory() as db:
        assert db.get(User, world.target.user_id) is None
        assert _ledger(db) == [(world.target.user_id, NOW)]
    assert "login reservation not released" in caplog.text
    assert world.target.email not in caplog.text
