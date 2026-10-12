"""Integrations J3 races that only Postgres can show. Run with `make test-db`; these FAIL rather
than skip without Postgres.

- Garmin may deliver the same push twice at once (retries): the summaries are stored once.
- A permission restore never reactivates a connection while another athlete's connection is
  active for the same Garmin user (the partial unique index would refuse it).
"""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ProviderConnection, RecoveryMetricRow, WearableWorkout
from app.integrations.fake_garmin import FAKE_WEBHOOK_PATH_SECRET, FakeGarmin
from app.integrations.registry import ProviderRegistry
from app.services import garmin_notifications as garmin_service
from tests.garmin_helpers import GARMIN_USER, garmin_registry, load
from tests.test_connections_postgres import _athlete, _in_threads, pg  # noqa: F401 (fixture)
from tests.test_migrations import postgres_url  # noqa: F401 (fixture)

pytestmark = pytest.mark.postgres

NOW = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)


@pytest.fixture()
def garmin() -> Iterator[ProviderRegistry]:
    registry = garmin_registry(FakeGarmin())
    yield registry
    registry.close()


def _connection(engine: Engine, athlete_id: uuid.UUID, external: str, status: str) -> uuid.UUID:
    with Session(engine) as db:
        conn = ProviderConnection(
            athlete_id=athlete_id,
            provider="garmin",
            external_user_id=external,
            status=status,
            connected_at=NOW,
            access_token_enc="x",
            last_error_code="permissions_missing" if status == "error" else None,
        )
        db.add(conn)
        db.commit()
        return conn.id


def _notify(engine: Engine, registry: ProviderRegistry, body: dict[str, object]) -> object:
    with Session(engine) as db:
        return garmin_service.handle_notification(
            db,
            path_secret=FAKE_WEBHOOK_PATH_SECRET,
            body=json.dumps(body).encode(),
            registry=registry,
            settings=get_settings(),
            now=NOW,
        )


def _with_user(kind: str, user_id: str) -> dict[str, object]:
    body = load(f"{kind}.json")
    for item in body[kind]:
        item["userId"] = user_id
    return body


def test_concurrent_identical_pushes_store_once(pg: Engine, garmin: ProviderRegistry) -> None:
    athlete_id = _athlete(pg)
    external = f"{GARMIN_USER[:20]}-{uuid.uuid4().hex[:8]}"
    _connection(pg, athlete_id, external, "active")
    body = {**_with_user("activities", external), **_with_user("dailies", external)}
    results = _in_threads(*(lambda: _notify(pg, garmin, body) for _ in range(4)))
    assert not any(isinstance(r, Exception) for r in results), results
    with Session(pg) as db:
        workouts = db.scalars(
            select(WearableWorkout.source_key).where(WearableWorkout.athlete_id == athlete_id)
        ).all()
        days = db.scalars(
            select(RecoveryMetricRow.date).where(RecoveryMetricRow.athlete_id == athlete_id)
        ).all()
    assert sorted(workouts) == sorted(["5001968355", "5001968356", "x153a9f3-5a9478d4-6"])
    assert len(days) == 3


def test_permission_restore_respects_the_one_active_account_rule(
    pg: Engine, garmin: ProviderRegistry
) -> None:
    first, second = _athlete(pg), _athlete(pg)
    external = f"ext-{uuid.uuid4().hex[:8]}"
    old = _connection(pg, first, external, "error")
    current = _connection(pg, second, external, "active")
    body = {
        "userPermissionsChange": [
            {"userId": external, "permissions": ["ACTIVITY_EXPORT", "HEALTH_EXPORT"]}
        ]
    }
    _notify(pg, garmin, body)
    with Session(pg) as db:
        assert db.get(ProviderConnection, old).status == "error"  # type: ignore[union-attr]
        assert db.get(ProviderConnection, current).status == "active"  # type: ignore[union-attr]
