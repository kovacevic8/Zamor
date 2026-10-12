"""Shared fixtures for the Garmin suites (docs/INTEGRATIONS.md section 12): a fake Garmin server
loaded with the documented fixture payloads, the app's provider registry built on it and the
fake WHOOP (no network), and helpers to run the PKCE connect flow and post notifications to the
real webhook route."""

import copy
import json
from collections.abc import Iterator
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.integrations.fake_garmin import FAKE_WEBHOOK_PATH_SECRET, FakeGarmin, FakeGarminUser
from app.integrations.fake_whoop import FakeWhoop
from app.integrations.registry import ProviderRegistry, build_providers
from tests.conftest import BACKEND_DIR

FIXTURES = BACKEND_DIR / "tests" / "fixtures" / "garmin"
GARMIN_USER = "a4b3c2d1-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
CONNECTIONS = "/api/v1/connections"
WEBHOOK = f"/api/v1/webhooks/garmin/{FAKE_WEBHOOK_PATH_SECRET}"

SENTINEL_NUMBERS = (
    912.345,
    7012.5,
    2.468,
    411.111,
    4.987,
    33.321,
    12345.444,
    9876.5,
    777.111,
    1666.777,
    1201.5,
    601.5,
    31.333,
    88.999,
    4321.5,
    66.222,
    55.444,
    64.321,
    2222.666,
    81.234,
    14.567,
    97.888,
    56.789,
    58.765,
)
"""Values of fields that must never be stored (calories, steps, stress, Body Battery, intensity,
sleep score, respiration, HRV samples, ...): unique numbers in the fixtures."""
SENTINEL_STRINGS = ("SENTINEL",)

EXPECTED_RECOVERY = {
    ("resting_hr", "2026-10-09"): 55.0,
    ("resting_hr", "2026-10-10"): 52.0,
    ("resting_hr", "2026-10-11"): 50.0,
    ("sleep_min", "2026-10-10"): 360.0,  # deep 3600 + light 14400 + REM 3600 s
    ("sleep_min", "2026-10-11"): 400.0,  # deep 5400 + light 14400 + REM 4200 s
    ("hrv_rmssd", "2026-10-10"): 61.2,
    ("hrv_rmssd", "2026-10-11"): 65.0,
}


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data


def records(name: str) -> list[dict[str, Any]]:
    """The fixture's records without `userId` (as the fake stores them)."""
    kind = name.removesuffix(".json")
    out: list[dict[str, Any]] = []
    for item in copy.deepcopy(load(name)[kind]):
        item.pop("userId", None)
        out.append(item)
    return out


def load_fixture_user(fake: FakeGarmin, user_id: str = GARMIN_USER) -> FakeGarminUser:
    user = fake.add_user(user_id)
    for kind in ("dailies", "sleeps", "hrv", "activities"):
        setattr(user, kind, records(f"{kind}.json"))
    return user


@pytest.fixture()
def fake_garmin() -> FakeGarmin:
    fake = FakeGarmin()
    load_fixture_user(fake)
    return fake


def garmin_registry(fake: FakeGarmin, fake_whoop: FakeWhoop | None = None) -> ProviderRegistry:
    return build_providers(
        get_settings(), fake_whoop=fake_whoop, fake_garmin=fake, sleep=lambda _seconds: None
    )


@pytest.fixture()
def garmin_providers(fastapi_app: FastAPI, fake_garmin: FakeGarmin) -> Iterator[ProviderRegistry]:
    registry = garmin_registry(fake_garmin, FakeWhoop())
    fastapi_app.state.providers = registry
    yield registry
    registry.close()


def start(client: TestClient, **body: Any) -> Any:
    return client.post(f"{CONNECTIONS}/garmin/start", json=body or None)


def query_of(authorize_url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(authorize_url).query).items()}


def callback(client: TestClient, **params: str) -> Any:
    return client.get(f"{CONNECTIONS}/garmin/callback", params=params, follow_redirects=False)


def connect(
    client: TestClient, fake: FakeGarmin, user_id: str = GARMIN_USER, *, deliver: bool = True
) -> Any:
    """The whole PKCE connect flow for `client` as Garmin user `user_id` (the code is bound to
    the challenge of the authorize URL); with `deliver`, the backfill notifications the fake
    queued are posted to the real webhook route. Returns the callback response (a 303)."""
    res = start(client)
    assert res.status_code == 200, res.text
    query = query_of(res.json()["authorize_url"])
    code = fake.issue_code(user_id, query["code_challenge"])
    out = callback(client, code=code, state=query["state"])
    if deliver:
        deliver_all(client, fake)
    return out


def deliver_all(client: TestClient, fake: FakeGarmin) -> None:
    for body in fake.drain():
        res = post_notification(client, body)
        assert res.status_code == 200, res.text


def post_notification(client: TestClient, body: dict[str, Any] | bytes, **kwargs: Any) -> Any:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    path = kwargs.pop("path", WEBHOOK)
    return client.post(path, content=raw, headers={"Content-Type": "application/json"})


def garmin_connection(client: TestClient) -> dict[str, Any]:
    res = client.get(CONNECTIONS)
    assert res.status_code == 200, res.text
    found: dict[str, Any] = next(p for p in res.json()["providers"] if p["provider"] == "garmin")
    return found
