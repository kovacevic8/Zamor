"""Hardening H1 and H6: races that only Postgres can show (SQLite serialises writers and ignores
FOR UPDATE). Run with `make test-db`; like `test_concurrency_postgres.py` these FAIL rather than
skip when DATABASE_URL is not Postgres.

Deterministic interleavings: the first transaction is paused just before its commit (the
`before_commit` hook of `create_session`, or a Session `before_commit` event), the second
request is started in a thread and must block on a lock or the unique index; then the first
commits and the second must end in the documented refusal. A barrier variant also runs both
requests at the same moment several times.
"""

import threading
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from functools import partial
from typing import Any

import pytest
from sqlalchemy import Engine, create_engine, delete, event, select
from sqlalchemy.orm import Session

from alembic import command
from app.api.errors import ApiError
from app.core.config import get_settings
from app.core.rate_limit import build_rate_limiters
from app.core.sharing import DataCategory
from app.db.models import Athlete, Grant, GuardianLink, ParseRun, TrainingSession, User
from app.schemas.parsed_session import ParsedSession
from app.schemas.session import SessionCreateRequest
from app.schemas.sharing import GrantCreate, GrantPatch, GuardianApproveRequest
from app.services import guardian as guardian_service
from app.services import sessions as session_service
from app.services import sharing as sharing_service
from tests.test_migrations import alembic_config, postgres_url  # noqa: F401 (fixture)

pytestmark = pytest.mark.postgres

NOW = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
BLOCK_SECONDS = 1.0
CREATED_USERS: list[uuid.UUID] = []
"""Accounts a test created; the `pg` fixture deletes them (and their rows, by cascade)."""


@pytest.fixture()
def pg(postgres_url: str) -> Iterator[Engine]:  # noqa: F811
    command.upgrade(alembic_config(postgres_url), "head")
    engine = create_engine(postgres_url)
    CREATED_USERS.clear()
    try:
        yield engine
    finally:
        with Session(engine) as db:
            db.execute(delete(User).where(User.id.in_(CREATED_USERS)))
            db.commit()
        engine.dispose()


def _person(engine: Engine, name: str, dob: date) -> tuple[uuid.UUID, uuid.UUID, str]:
    """(user_id, athlete_id, email) of a new account."""
    email = f"{name.lower()}-{uuid.uuid4().hex[:8]}@example.com"
    with Session(engine) as db:
        # Verified (launch final): a grant is attached at creation only to a verified adult.
        user = User(
            email=email,
            password_hash="x",
            is_active=True,
            email_verified_at=NOW - timedelta(days=1),
        )
        athlete = Athlete(
            user=user,
            display_name=name,
            date_of_birth=dob,
            is_minor=(NOW.date() - dob).days // 365 < 18,
            primary_sport="tennis",
            handedness="right",
            timezone="UTC",
            units="metric",
        )
        db.add_all([user, athlete])
        db.commit()
        CREATED_USERS.append(user.id)
        return user.id, athlete.id, email


def _outcome(call: Callable[[], Any]) -> object:
    try:
        call()
    except ApiError as exc:
        return (exc.status_code, exc.code)
    return "ok"


def _record(results: list[object], call: Callable[[], Any]) -> None:
    results.append(_outcome(call))


def _in_session(engine: Engine, call: Callable[..., None], *args: Any) -> None:
    with Session(engine) as db:
        call(db, *args)


def _pause_before_commit(db: Session, during: Callable[[], None]) -> None:
    """Run `during` once, inside `db`'s next commit, before it is written."""
    fired = False

    def hook(_session: Session) -> None:
        nonlocal fired
        if not fired:
            fired = True
            during()

    event.listen(db, "before_commit", hook)


def _blocked_thread(target: Callable[[], None]) -> threading.Thread:
    thread = threading.Thread(target=target)
    thread.start()
    thread.join(timeout=BLOCK_SECONDS)
    assert thread.is_alive(), "the second request must wait for the first transaction"
    return thread


def _race(*targets: Callable[[], None]) -> None:
    barrier = threading.Barrier(len(targets))

    def run(target: Callable[[], None]) -> Callable[[], None]:
        def go() -> None:
            barrier.wait(timeout=10)
            target()

        return go

    threads = [threading.Thread(target=run(target)) for target in targets]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
        assert not thread.is_alive()


# --- H1: one parse run, at most one session -------------------------------------------------------


def _parse_run(engine: Engine, athlete_id: uuid.UUID) -> uuid.UUID:
    with Session(engine) as db:
        run = ParseRun(
            athlete_id=athlete_id,
            input_text="hit for an hour",
            model="fake",
            prompt_version="1.0.0",
            kb_version="0.1.0",
            raw_output={"sport": "tennis"},
            status="success",
            latency_ms=1,
            attempts=1,
        )
        db.add(run)
        db.commit()
        return run.id


def _save_request(run_id: uuid.UUID) -> SessionCreateRequest:
    draft = ParsedSession.model_validate(
        {
            "sport": "tennis",
            "session_date": "2026-10-10",
            "duration_min": 60,
            "session_rpe": 6,
            "activities": [
                {"name_raw": "rally", "canonical_id": "tennis_groundstroke_rally",
                 "kind": "sport_drill", "duration_min": 60, "confidence": 0.8}
            ],
            "overall_confidence": 0.8,
        }
    )  # fmt: skip
    return SessionCreateRequest(session=draft, original_text="hit for an hour", parse_run_id=run_id)


def _save(engine: Engine, athlete_id: uuid.UUID, run_id: uuid.UUID) -> None:
    with Session(engine) as db:
        athlete = db.get_one(Athlete, athlete_id)
        session_service.create_session(db, athlete, _save_request(run_id), now=NOW)


def _sessions_for(engine: Engine, run_id: uuid.UUID) -> int:
    with Session(engine) as db:
        return len(
            db.scalars(
                select(TrainingSession.id).where(TrainingSession.parse_run_id == run_id)
            ).all()
        )


def test_a_save_racing_the_same_parse_run_waits_on_the_index_and_is_409(pg: Engine) -> None:
    """Both saves pass the service check (neither sees the other's uncommitted row); the second
    insert waits on `uq_sessions_parse_run_id` and, once the first commits, is refused with
    409 `parse_run_already_used`. Exactly one session references the run."""
    _, athlete_id, _ = _person(pg, "Saver", date(1995, 1, 1))
    run_id = _parse_run(pg, athlete_id)
    outcome: dict[str, object] = {}

    def second() -> None:
        outcome["second"] = _outcome(lambda: _save(pg, athlete_id, run_id))

    threads: list[threading.Thread] = []
    with Session(pg) as db:
        athlete = db.get_one(Athlete, athlete_id)
        session_service.create_session(
            db,
            athlete,
            _save_request(run_id),
            now=NOW,
            before_commit=lambda _session: threads.append(_blocked_thread(second)),
        )
    threads[0].join(timeout=10)
    assert not threads[0].is_alive()
    assert outcome == {"second": (409, "parse_run_already_used")}
    assert _sessions_for(pg, run_id) == 1


def test_simultaneous_saves_of_one_parse_run_store_exactly_one_session(pg: Engine) -> None:
    _, athlete_id, _ = _person(pg, "Racer", date(1995, 1, 1))
    for _ in range(5):
        run_id = _parse_run(pg, athlete_id)
        results: list[object] = []
        save = partial(_save, pg, athlete_id, run_id)
        _race(*[partial(_record, results, save)] * 2)
        assert sorted(map(str, results)) == sorted(["ok", str((409, "parse_run_already_used"))])
        assert _sessions_for(pg, run_id) == 1


# --- H6: create_grant holds the owner's row ------------------------------------------------------


def _create(engine: Engine, owner_id: uuid.UUID, email: str) -> None:
    payload = GrantCreate(
        grantee_email=email,
        role="coach",
        categories=[DataCategory.TRAINING],
        purpose="Weekly load",
        ends_at=NOW + timedelta(days=30),
    )
    with Session(engine) as db:
        _create_grant(db, owner_id, payload)


def _create_grant(db: Session, owner_id: uuid.UUID, payload: GrantCreate) -> None:
    settings = get_settings()
    limiter = build_rate_limiters(settings).grant_create
    sharing_service.create_grant(db, db.get_one(Athlete, owner_id), payload, settings, limiter, NOW)


def _live_grants(engine: Engine, owner_id: uuid.UUID, grantee_id: uuid.UUID) -> list[Grant]:
    with Session(engine) as db:
        return list(
            db.scalars(
                select(Grant).where(
                    Grant.owner_athlete_id == owner_id,
                    Grant.grantee_user_id == grantee_id,
                    Grant.status != "revoked",
                )
            ).all()
        )


def test_a_second_create_to_the_same_grantee_waits_for_the_owner_lock_and_is_409(
    pg: Engine,
) -> None:
    _, owner_id, _ = _person(pg, "Owner", date(1995, 1, 1))
    coach_id, _, coach_email = _person(pg, "Coach", date(1980, 1, 1))
    outcome: dict[str, object] = {}

    def second() -> None:
        outcome["second"] = _outcome(lambda: _create(pg, owner_id, coach_email))

    threads: list[threading.Thread] = []
    payload = GrantCreate(
        grantee_email=coach_email,
        role="coach",
        categories=[DataCategory.TRAINING],
        purpose="Weekly load",
        ends_at=NOW + timedelta(days=30),
    )
    with Session(pg) as db:
        _pause_before_commit(db, lambda: threads.append(_blocked_thread(second)))
        _create_grant(db, owner_id, payload)
    threads[0].join(timeout=10)
    assert not threads[0].is_alive()
    assert outcome == {"second": (409, "grant_exists")}
    assert len(_live_grants(pg, owner_id, coach_id)) == 1


def test_simultaneous_creates_to_the_same_grantee_leave_one_live_grant(pg: Engine) -> None:
    for _ in range(5):
        _, owner_id, _ = _person(pg, "Owner", date(1995, 1, 1))
        coach_id, _, coach_email = _person(pg, "Coach", date(1980, 1, 1))
        results: list[object] = []
        create = partial(_create, pg, owner_id, coach_email)
        _race(*[partial(_record, results, create)] * 2)
        assert sorted(map(str, results)) == sorted(["ok", str((409, "grant_exists"))])
        assert len(_live_grants(pg, owner_id, coach_id)) == 1


# --- H6: approve_grant vs the minor widening the grant ----------------------------------------


SEEN_CATEGORIES = [DataCategory.TRAINING]
WIDER_CATEGORIES = [DataCategory.TRAINING, DataCategory.LOAD]
ENDS_AT = NOW + timedelta(days=30)


def _pending_minor_grant(engine: Engine) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """(grant_id, minor_athlete_id, guardian_user_id): a minor's coach grant pending guardian
    approval, with one active guardian."""
    _, minor_id, _ = _person(engine, "Minor", date(2011, 3, 1))
    guardian_id, _, _ = _person(engine, "Guardian", date(1980, 1, 1))
    coach_id, _, _ = _person(engine, "Coach", date(1979, 1, 1))
    with Session(engine) as db:
        db.add(
            GuardianLink(
                guardian_user_id=guardian_id,
                minor_athlete_id=minor_id,
                status="cooling_off",
                accepted_at=NOW - timedelta(days=4),
                active_from=NOW - timedelta(days=2),
            )
        )
        minor_user = db.get_one(Athlete, minor_id).user_id
        grant = Grant(
            owner_athlete_id=minor_id,
            grantee_user_id=coach_id,
            role="coach",
            categories=[c.value for c in SEEN_CATEGORIES],
            purpose="Weekly load",
            starts_at=NOW - timedelta(hours=1),
            ends_at=ENDS_AT,
            status="pending_guardian",
            digest=False,
            created_by_user_id=minor_user,
            reviewed_at=NOW - timedelta(hours=1),
        )
        db.add(grant)
        db.commit()
        return grant.id, minor_id, guardian_id


def _approve(db: Session, guardian_id: uuid.UUID, grant_id: uuid.UUID) -> None:
    seen = GuardianApproveRequest(categories=SEEN_CATEGORIES, digest=False, ends_at=ENDS_AT)
    guardian_service.approve_grant(db, db.get_one(User, guardian_id), grant_id, seen, NOW)


def _widen(db: Session, minor_id: uuid.UUID, grant_id: uuid.UUID) -> None:
    patch = GrantPatch(categories=WIDER_CATEGORIES)
    sharing_service.patch_grant(db, db.get_one(Athlete, minor_id), grant_id, patch, NOW)


def _stored(engine: Engine, grant_id: uuid.UUID) -> Grant:
    with Session(engine) as db:
        grant = db.get_one(Grant, grant_id)
        db.expunge(grant)
        return grant


def _assert_never_approved_wider(grant: Grant) -> None:
    """The widened grant is pending again with no approval on it: the guardian approved only
    what they saw (or nothing)."""
    assert set(grant.categories) == {c.value for c in WIDER_CATEGORIES}
    assert grant.status == "pending_guardian"
    assert grant.guardian_approved_by_user_id is None and grant.guardian_approved_at is None


def test_a_widening_patch_during_an_approval_waits_and_sends_the_grant_back_to_pending(
    pg: Engine,
) -> None:
    """Approval first: it holds the grant row; the minor's PATCH waits for it, then re-reads the
    approved grant and, because it widens it, clears the approval."""
    grant_id, minor_id, guardian_id = _pending_minor_grant(pg)
    outcome: dict[str, object] = {}

    def widen() -> None:
        with Session(pg) as other:
            outcome["patch"] = _outcome(lambda: _widen(other, minor_id, grant_id))

    threads: list[threading.Thread] = []
    with Session(pg) as db:
        _pause_before_commit(db, lambda: threads.append(_blocked_thread(widen)))
        _approve(db, guardian_id, grant_id)
    threads[0].join(timeout=10)
    assert not threads[0].is_alive()
    assert outcome == {"patch": "ok"}
    _assert_never_approved_wider(_stored(pg, grant_id))


def test_an_approval_during_a_widening_patch_waits_and_is_refused(pg: Engine) -> None:
    """PATCH first: it holds the grant row; the approval waits, re-reads the widened grant and
    is refused (409, the grant changed since the guardian looked)."""
    grant_id, minor_id, guardian_id = _pending_minor_grant(pg)
    outcome: dict[str, object] = {}

    def approve() -> None:
        with Session(pg) as other:
            outcome["approve"] = _outcome(lambda: _approve(other, guardian_id, grant_id))

    threads: list[threading.Thread] = []
    with Session(pg) as db:
        _pause_before_commit(db, lambda: threads.append(_blocked_thread(approve)))
        _widen(db, minor_id, grant_id)
    threads[0].join(timeout=10)
    assert not threads[0].is_alive()
    assert outcome == {"approve": (409, "invalid_grant_state")}
    _assert_never_approved_wider(_stored(pg, grant_id))


def test_simultaneous_approve_and_widen_never_approve_the_wider_grant(pg: Engine) -> None:
    for _ in range(8):
        grant_id, minor_id, guardian_id = _pending_minor_grant(pg)

        results: list[object] = []
        approve = partial(_in_session, pg, _approve, guardian_id, grant_id)
        widen = partial(_in_session, pg, _widen, minor_id, grant_id)
        _race(partial(_record, results, approve), partial(_record, results, widen))
        assert len(results) == 2
        _assert_never_approved_wider(_stored(pg, grant_id))


def test_a_patch_refused_for_its_end_date_releases_the_grant_lock_at_once(pg: Engine) -> None:
    """The 422 `invalid_grant_period` path rolls back like approve_grant does: with the first
    session still open, a second PATCH to the same grant does not wait on the row lock, and the
    refused PATCH's category edit was not kept."""
    grant_id, minor_id, _ = _pending_minor_grant(pg)
    outcome: dict[str, object] = {}

    def narrow_purpose() -> None:
        with Session(pg) as other:
            patch = GrantPatch(purpose="Match load only")
            outcome["second"] = _outcome(
                lambda: sharing_service.patch_grant(
                    other, other.get_one(Athlete, minor_id), grant_id, patch, NOW
                )
            )

    with Session(pg) as db:
        bad = GrantPatch(categories=WIDER_CATEGORIES, ends_at=NOW - timedelta(days=1))
        refused = _outcome(
            lambda: sharing_service.patch_grant(
                db, db.get_one(Athlete, minor_id), grant_id, bad, NOW
            )
        )
        assert refused == (422, "invalid_grant_period")
        assert not db.in_transaction()
        thread = threading.Thread(target=narrow_purpose)
        thread.start()
        thread.join(timeout=10)
        assert not thread.is_alive(), "the refused PATCH must not keep the grant row locked"
    assert outcome == {"second": "ok"}
    stored = _stored(pg, grant_id)
    assert set(stored.categories) == {c.value for c in SEEN_CATEGORIES}
    assert stored.purpose == "Match load only"
