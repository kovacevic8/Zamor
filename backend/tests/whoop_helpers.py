"""Shared fixtures for the integrations suites (docs/INTEGRATIONS.md): a fixed clock, a fake
WHOOP server loaded with the documented fixture payloads, the app's provider registry built on
it (no network), and helpers to run the OAuth flow and sign webhooks."""

import copy
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_now
from app.core.config import get_settings
from app.integrations.fake_whoop import FAKE_CLIENT_SECRET, FakeWhoop
from app.integrations.registry import ProviderRegistry, build_providers
from app.integrations.whoop import webhook_signature
from tests.conftest import BACKEND_DIR

NOW = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
FIXTURES = BACKEND_DIR / "tests" / "fixtures" / "whoop"
WHOOP_USER = 10129
CONNECTIONS = "/api/v1/connections"
WEBHOOK = "/api/v1/webhooks/whoop"

SENTINEL_NUMBERS = (91.234, 97.345, 33.456, 15.678, 4567.891, 1789.123, 9.876, 16.543, 88.765)
"""Values of fields that must never be stored: Recovery score, SpO2, skin temperature, Strain,
kilojoules, respiratory rate, sleep performance (fixture values chosen to be unique)."""
SENTINEL_STRINGS = ("jsmith123@whoop.com", "John", "Smith")


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data


class MutableClock:
    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture()
def clock(fastapi_app: FastAPI) -> MutableClock:
    instance = MutableClock()
    fastapi_app.dependency_overrides[get_now] = instance
    return instance


def load_fixture_user(fake: FakeWhoop, user_id: int = WHOOP_USER) -> None:
    user = fake.add_user(user_id)
    user.workouts = copy.deepcopy(load("workouts.json")["records"])
    user.sleeps = copy.deepcopy(load("sleeps.json")["records"])
    user.recoveries = copy.deepcopy(load("recoveries.json")["records"])
    user.profile = load("profile.json")


@pytest.fixture()
def fake_whoop() -> FakeWhoop:
    fake = FakeWhoop()
    load_fixture_user(fake)
    return fake


def registry_for(fake: FakeWhoop | None) -> ProviderRegistry:
    return build_providers(get_settings(), fake_whoop=fake, sleep=lambda _seconds: None)


@pytest.fixture()
def providers(fastapi_app: FastAPI, fake_whoop: FakeWhoop) -> Iterator[ProviderRegistry]:
    registry = registry_for(fake_whoop)
    fastapi_app.state.providers = registry
    yield registry
    registry.close()


def start(client: TestClient, provider: str = "whoop", **body: Any) -> Any:
    return client.post(f"{CONNECTIONS}/{provider}/start", json=body or None)


def state_of(authorize_url: str) -> str:
    return parse_qs(urlsplit(authorize_url).query)["state"][0]


def callback(client: TestClient, provider: str = "whoop", **params: str) -> Any:
    return client.get(f"{CONNECTIONS}/{provider}/callback", params=params, follow_redirects=False)


def connect(client: TestClient, fake: FakeWhoop, user_id: int = WHOOP_USER) -> Any:
    """Run the whole connect flow for `client` as WHOOP user `user_id`; returns the callback
    response (a 303)."""
    res = start(client)
    assert res.status_code == 200, res.text
    code = fake.issue_code(user_id)
    return callback(client, code=code, state=state_of(res.json()["authorize_url"]))


def whoop_connection(client: TestClient) -> dict[str, Any]:
    res = client.get(CONNECTIONS)
    assert res.status_code == 200, res.text
    found: dict[str, Any] = next(p for p in res.json()["providers"] if p["provider"] == "whoop")
    return found


def signed(
    body: dict[str, Any] | bytes,
    *,
    at: datetime = NOW,
    secret: str = FAKE_CLIENT_SECRET,
) -> tuple[bytes, dict[str, str]]:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    timestamp = str(int(at.timestamp() * 1000))
    return raw, {
        "X-WHOOP-Signature": webhook_signature(secret, timestamp, raw),
        "X-WHOOP-Signature-Timestamp": timestamp,
        "Content-Type": "application/json",
    }


def post_webhook(client: TestClient, body: dict[str, Any] | bytes, **kwargs: Any) -> Any:
    raw, headers = signed(body, **kwargs)
    return client.post(WEBHOOK, content=raw, headers=headers)


def event(kind: str, record_id: str, user_id: int = WHOOP_USER) -> dict[str, Any]:
    return {"user_id": user_id, "id": record_id, "type": kind, "trace_id": "trace-1"}
