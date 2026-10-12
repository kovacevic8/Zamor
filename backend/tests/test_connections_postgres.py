"""Integrations J2 races that only Postgres can show (SQLite serialises writers and ignores
FOR UPDATE). Run with `make test-db`; these FAIL rather than skip without Postgres.

- One OAuth state used by two concurrent callbacks connects exactly once.
- Two concurrent forced refreshes of one connection call WHOOP's token endpoint once (WHOOP
  rotates refresh tokens: a second refresh with the old one would be refused and could mark
  the connection broken); both callers get the new token.
- The partial unique index: one WHOOP account is `active` for one athlete only.
"""

import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, create_engine, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import get_settings
from app.db.models import Athlete, OAuthState, ProviderConnection, User
from app.integrations.fake_whoop import FakeWhoop
from app.integrations.registry import ProviderRegistry
from app.services import connections as service
from tests.test_migrations import alembic_config, postgres_url  # noqa: F401 (fixture)
from tests.whoop_helpers import WHOOP_USER, load_fixture_user, registry_for

pytestmark = pytest.mark.postgres

NOW = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
CREATED: list[uuid.UUID] = []


@pytest.fixture()
def pg(postgres_url: str) -> Iterator[Engine]:
    command.upgrade(alembic_config(postgres_url), "head")
    engine = create_engine(postgres_url)
    CREATED.clear()
    try:
        yield engine
    finally:
        with Session(engine) as db:
            db.execute(delete(User).where(User.id.in_(CREATED)))
            db.commit()
        engine.dispose()


@pytest.fixture()
def whoop() -> Iterator[tuple[FakeWhoop, ProviderRegistry]]:
    fake = FakeWhoop()
    load_fixture_user(fake)
    registry = registry_for(fake)
    yield fake, registry
    registry.close()


def _athlete(engine: Engine) -> uuid.UUID:
    with Session(engine) as db:
        user = User(email=f"pg-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
        athlete = Athlete(
            user=user,
            display_name="Pg",
            date_of_birth=date(1995, 1, 1),
            is_minor=False,
            primary_sport="tennis",
            timezone="UTC",
            units="metric",
        )
        db.add_all([user, athlete])
        db.commit()
        CREATED.append(user.id)
        return athlete.id


def _in_threads(*calls: Any) -> list[Any]:
    barrier = threading.Barrier(len(calls), timeout=10)
    results: list[Any] = [None] * len(calls)

    def run(index: int) -> None:
        barrier.wait()
        try:
            results[index] = calls[index]()
        except Exception as exc:  # surfaced through the result
            results[index] = exc

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(calls))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return results


def test_one_state_connects_once_under_concurrency(
    pg: Engine, whoop: tuple[FakeWhoop, ProviderRegistry]
) -> None:
    fake, registry = whoop
    athlete_id = _athlete(pg)
    state = "s" * 43
    with Session(pg) as db:
        db.add(
            OAuthState(
                state_hash=service.state_hash(state),
                athlete_id=athlete_id,
                provider="whoop",
                redirect_after="/you/connections",
                expires_at=NOW + timedelta(minutes=10),
            )
        )
        db.commit()
    codes = [fake.issue_code(WHOOP_USER), fake.issue_code(WHOOP_USER)]

    def attempt(code: str) -> str:
        with Session(pg) as db:
            athlete = db.get(Athlete, athlete_id)
            return service.callback(
                db,
                athlete,
                "whoop",
                code=code,
                state=state,
                error=None,
                registry=registry,
                settings=get_settings(),
                now=NOW,
            )

    connected = "/you/connections?connected=whoop"
    refused = "/you/connections?error=invalid_state&provider=whoop"
    for round_ in range(3):
        first_code, second_code = codes
        outcomes = _in_threads(
            lambda code=first_code: attempt(code), lambda code=second_code: attempt(code)
        )
        # Round 0: exactly one of the two connects. Later rounds: the state is used.
        expected = [connected, refused] if round_ == 0 else [refused, refused]
        assert sorted(outcomes) == sorted(expected), outcomes
        codes = [fake.issue_code(WHOOP_USER), fake.issue_code(WHOOP_USER)]
    with Session(pg) as db:
        rows = list(db.scalars(select(ProviderConnection)))
        assert len([r for r in rows if r.athlete_id == athlete_id]) == 1
    # Only the winning callback exchanged its code.
    assert fake.count("POST", "/oauth/oauth2/token") == 1


def test_concurrent_refreshes_call_the_provider_once(
    pg: Engine, whoop: tuple[FakeWhoop, ProviderRegistry]
) -> None:
    fake, registry = whoop
    athlete_id = _athlete(pg)
    tokens = registry.whoop.exchange_code(
        code=fake.issue_code(WHOOP_USER), redirect_uri="x", code_verifier=None, now=NOW
    )
    with Session(pg) as db:
        conn = ProviderConnection(
            athlete_id=athlete_id,
            provider="whoop",
            external_user_id=str(WHOOP_USER),
            status="active",
            connected_at=NOW,
        )
        service._store_tokens(conn, tokens, registry.cipher.encrypt, keep_refresh=False)
        db.add(conn)
        db.commit()
        connection_id = conn.id
    before = fake.count("POST", "/oauth/oauth2/token")

    # Both callers read the connection (the same old token) before either refreshes, as two
    # requests that both just got a 401 would.
    sessions = [Session(pg), Session(pg)]
    sources = []
    for db in sessions:
        row = db.get(ProviderConnection, connection_id)
        assert row is not None
        sources.append(service.ConnectionTokens(db, row, registry.whoop, registry, NOW))
    try:
        first, second = _in_threads(*(source.refreshed_access_token for source in sources))
    finally:
        for db in sessions:
            db.close()
    assert isinstance(first, str) and isinstance(second, str), (first, second)
    assert first == second != tokens.access_token
    assert fake.count("POST", "/oauth/oauth2/token") == before + 1


def test_one_provider_account_is_active_for_one_athlete_only(pg: Engine) -> None:
    first, second = _athlete(pg), _athlete(pg)
    external = f"ext-{uuid.uuid4().hex[:8]}"

    def row(athlete_id: uuid.UUID, status: str) -> ProviderConnection:
        return ProviderConnection(
            athlete_id=athlete_id,
            provider="whoop",
            external_user_id=external,
            status=status,
            connected_at=NOW,
        )

    with Session(pg) as db:
        db.add(row(first, "error"))
        db.add(row(second, "active"))  # an `error` row does not block a new active one
        db.commit()
    with pytest.raises(IntegrityError), Session(pg) as db:
        db.execute(
            ProviderConnection.__table__.update()  # type: ignore[attr-defined]
            .where(ProviderConnection.athlete_id == first)
            .values(status="active")
        )
        db.commit()
