"""J6 adversarial races for the integrations that only Postgres shows faithfully (two real
connections, row locks). Run with `make test-db`; these FAIL rather than skip without Postgres.

- A WHOOP webhook whose provider call is in flight while the athlete disconnects with
  `delete_data=true` (separate connections and threads, ordered with events).
- A forced refresh racing a disconnect: the refresh must not resurrect the deleted connection.
"""

# ruff: noqa: F811  (shared fixtures are imported and requested by name, as in
# tests/test_connections_*.py, which pyproject.toml exempts the same way)

import threading
import uuid
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Athlete, ProviderConnection, WearableWorkout
from app.integrations.fake_whoop import FAKE_CLIENT_SECRET, FakeWhoop, demo_workout
from app.integrations.http import ProviderAuthError, ProviderHttpClient
from app.integrations.registry import ProviderRegistry
from app.integrations.whoop import webhook_signature
from app.services import connections as service
from tests.test_connections_postgres import NOW, _athlete, pg, whoop  # noqa: F401 (fixtures)
from tests.test_migrations import postgres_url  # noqa: F401 (fixture)
from tests.whoop_helpers import WHOOP_USER

pytestmark = pytest.mark.postgres


def _connect(pg: Engine, fake: FakeWhoop, registry: ProviderRegistry) -> uuid.UUID:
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
    return athlete_id


def _intercept(
    registry: ProviderRegistry,
    fake: FakeWhoop,
    hook: Callable[[httpx2.Request], httpx2.Response | None],
) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        out = hook(request)
        return out if out is not None else fake.handle(request)

    registry.whoop.http = ProviderHttpClient(
        timeout_seconds=5, transport=httpx2.MockTransport(handler), sleep=lambda _s: None
    )


def _run(target: Callable[[], Any]) -> tuple[threading.Thread, list[Any]]:
    out: list[Any] = []

    def wrapped() -> None:
        try:
            out.append(target())
        except Exception as exc:  # surfaced through the result
            out.append(exc)

    thread = threading.Thread(target=wrapped)
    thread.start()
    return thread, out


def test_disconnect_with_data_deletion_wins_over_a_webhook_in_flight(
    pg: Engine, whoop: tuple[FakeWhoop, ProviderRegistry]
) -> None:
    """Fixed in J6 (Postgres race). A webhook whose provider call is in flight while the
    athlete disconnects with `delete_data=true` stores nothing afterwards: the store locks the
    connection row (`ProviderStoreOptions.connection_id`, `SELECT ... FOR UPDATE`) and finds it
    gone; `disconnect` takes the same lock before deleting. The webhook ends normally."""
    fake, registry = whoop
    athlete_id = _connect(pg, fake, registry)
    new = demo_workout(
        start=NOW.replace(day=10, hour=9),
        minutes=50,
        sport_name="tennis",
        sport_id=34,
        avg_hr=135,
        max_hr=165,
    )
    fake.users[WHOOP_USER].workouts.append(new)
    answered, disconnected = threading.Event(), threading.Event()

    def hold_the_answer(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path.endswith(f"/v2/activity/workout/{new['id']}"):
            response = fake.handle(request)
            answered.set()
            assert disconnected.wait(timeout=10)
            return response
        return None

    _intercept(registry, fake, hold_the_answer)
    body = (f'{{"user_id": {WHOOP_USER}, "id": "{new["id"]}", "type": "workout.updated"}}').encode()
    timestamp = str(int(NOW.timestamp() * 1000))

    def webhook() -> str:
        with Session(pg) as db:
            return service.handle_whoop_webhook(
                db,
                body=body,
                signature=webhook_signature(FAKE_CLIENT_SECRET, timestamp, body),
                timestamp=timestamp,
                registry=registry,
                settings=get_settings(),
                now=NOW,
            )

    thread, outcome = _run(webhook)
    assert answered.wait(timeout=10)
    with Session(pg) as db:
        athlete = db.get(Athlete, athlete_id)
        assert athlete is not None
        service.disconnect(db, athlete, "whoop", delete_data=True, registry=registry, now=NOW)
    disconnected.set()
    thread.join(timeout=30)
    assert outcome, "the webhook thread did not finish"

    with Session(pg) as db:
        assert (
            db.scalars(
                select(ProviderConnection).where(ProviderConnection.athlete_id == athlete_id)
            ).all()
            == []
        )
        keys = db.scalars(
            select(WearableWorkout.source_key).where(WearableWorkout.athlete_id == athlete_id)
        ).all()
    assert keys == []
    assert not isinstance(outcome[0], Exception), repr(outcome[0])


def test_a_refresh_racing_a_disconnect_never_resurrects_the_connection(
    pg: Engine, whoop: tuple[FakeWhoop, ProviderRegistry]
) -> None:
    fake, registry = whoop
    athlete_id = _connect(pg, fake, registry)
    in_refresh, deleted = threading.Event(), threading.Event()

    def slow_token_endpoint(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path.endswith("/oauth/oauth2/token"):
            in_refresh.set()
            deleted.wait(timeout=3)  # the disconnect blocks on our row lock meanwhile
            return fake.handle(request)
        return None

    _intercept(registry, fake, slow_token_endpoint)

    def refresh() -> str:
        with Session(pg) as db:
            row = db.scalar(
                select(ProviderConnection).where(ProviderConnection.athlete_id == athlete_id)
            )
            assert row is not None
            return service.ConnectionTokens(db, row, registry.whoop, registry, NOW)._refresh(
                seen=row.access_token_enc, force=True
            )

    def disconnect() -> None:
        with Session(pg) as db:
            athlete = db.get(Athlete, athlete_id)
            assert athlete is not None
            service.disconnect(db, athlete, "whoop", delete_data=False, registry=registry, now=NOW)

    refresher, refreshed = _run(refresh)
    assert in_refresh.wait(timeout=10)
    remover, removed = _run(disconnect)
    deleted.set()
    refresher.join(timeout=30)
    remover.join(timeout=30)
    assert refreshed and removed
    assert not isinstance(removed[0], Exception), repr(removed[0])
    assert isinstance(refreshed[0], str | ProviderAuthError), repr(refreshed[0])
    with Session(pg) as db:
        rows = db.scalars(
            select(ProviderConnection).where(ProviderConnection.athlete_id == athlete_id)
        ).all()
    assert rows == []
