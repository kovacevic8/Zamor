"""J6 adversarial tests: provider webhooks (docs/INTEGRATIONS.md sections 5, 12.3, 12.5, 12.7;
AC I-2, I-4).

WHOOP: the signature over other encodings of the body, timestamp skew and malformed timestamps,
huge and non-JSON bodies, routing (connections that are not `active`, another athlete's record
ids). Garmin: the secret path (case, trailing slash, prefixes), notifications for revoked or
errored connections, mixed batches, malformed bodies, the ping cap, and the SSRF guard
(IP literals, IDN / punycode look-alikes, user info, ports, redirects, path traversal, query
smuggling, fragments). No network.
"""

# ruff: noqa: F811  (shared fixtures are imported and requested by name, as in
# tests/test_connections_*.py, which pyproject.toml exempts the same way)

import datetime as dt
import json
from collections.abc import Iterator
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ProviderConnection, RecoveryMetricRow, WearableWorkout
from app.integrations.fake_garmin import FAKE_WEBHOOK_PATH_SECRET, FakeGarmin
from app.integrations.fake_whoop import FAKE_CLIENT_SECRET, FakeWhoop
from app.integrations.garmin import GarminEndpoints, GarminProvider, safe_callback_url
from app.integrations.http import ProviderHttpClient, ProviderResponseError
from app.integrations.registry import ProviderRegistry
from app.integrations.whoop import webhook_signature
from app.services import connections as service
from tests import garmin_helpers as gh
from tests.garmin_helpers import (  # noqa: F401  (fixtures)
    GARMIN_USER,
    fake_garmin,
    garmin_providers,
)
from tests.whoop_helpers import (  # noqa: F401  (fixtures)
    NOW,
    WEBHOOK,
    WHOOP_USER,
    MutableClock,
    clock,
    connect,
    event,
    fake_whoop,
    load_fixture_user,
    post_webhook,
    providers,
    signed,
)

TENNIS_ID = "ecfc6a15-4661-442f-a9a4-f160dd7afae8"
API = "https://apis.garmin.com"


def _rows(db: Session, model: Any) -> list[Any]:
    db.expire_all()
    return list(db.scalars(select(model)))


@pytest.fixture()
def soft(fastapi_app: FastAPI) -> Iterator[TestClient]:
    """An anonymous client that returns 500s instead of raising them."""
    with TestClient(fastapi_app, base_url="https://testserver", raise_server_exceptions=False) as c:
        yield c


def _ts(at: dt.datetime) -> str:
    return str(int(at.timestamp() * 1000))


def _post_raw(
    client: TestClient, body: bytes, timestamp: str | bytes, signature: str | None = None
) -> Any:
    ts_text = timestamp.decode("latin-1") if isinstance(timestamp, bytes) else timestamp
    sig = signature or webhook_signature(FAKE_CLIENT_SECRET, ts_text, body)
    headers: list[tuple[bytes, bytes]] = [
        (b"x-whoop-signature", sig.encode("latin-1")),
        (
            b"x-whoop-signature-timestamp",
            timestamp if isinstance(timestamp, bytes) else timestamp.encode("latin-1"),
        ),
        (b"content-type", b"application/json"),
    ]
    return client.post(WEBHOOK, content=body, headers=headers)  # type: ignore[arg-type]


# === WHOOP ====================================================================================


def test_the_signature_binds_the_exact_bytes_not_the_json_value(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    payload = event("workout.deleted", TENNIS_ID)
    compact = json.dumps(payload, separators=(",", ":")).encode()
    _raw, headers = signed(compact)
    variants = [
        json.dumps(payload).encode(),  # other whitespace
        json.dumps(payload, indent=2).encode(),
        compact + b"\n",
        b"\xef\xbb\xbf" + compact,  # a BOM
        json.dumps(payload).encode("utf-16"),
        json.dumps(dict(reversed(list(payload.items())))).encode(),  # other key order
        compact.replace(b'"workout.deleted"', b'"workout\\u002edeleted"'),  # escaped char
    ]
    for body in variants:
        res = client.post(WEBHOOK, content=body, headers=headers)
        assert res.status_code == 401, body
    assert len(_rows(db_session, WearableWorkout)) == 2  # nothing was deleted


@pytest.mark.parametrize(
    "body",
    ids=lambda b: f"{len(b)}b:{b[:16]!r}",
    argvalues=[
        b"\xef\xbb\xbf" + json.dumps(event("workout.deleted", TENNIS_ID)).encode(),
        json.dumps(event("workout.deleted", TENNIS_ID)).encode("utf-16"),
        b"\xff\xfe\x00garbage",
        b"[" * 30_000 + b"]" * 30_000,
        b'{"user_id": 10129, "id": "' + b"a" * 65 + b'", "type": "workout.deleted"}',
        b'{"user_id": -1, "id": "x", "type": "workout.deleted"}',
        b'{"user_id": 10129, "id": "../../v2/user/access", "type": "workout.updated"}',
        b'{"user_id": 10129, "id": "x", "type": "' + b"t" * 65 + b'"}',
        b'{"user_id": 10129, "id": "x", "type": "workout.deleted", "trace_id": "'
        + b"t" * 129
        + b'"}',
        b'{"user_id": NaN, "id": "x", "type": "workout.deleted"}',
        b"null",
        b"",
    ],
)
def test_signed_but_unreadable_bodies_are_422_not_500(
    soft: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    body: bytes,
) -> None:
    res = _post_raw(soft, body, _ts(NOW))
    assert res.status_code == 422, (res.status_code, body[:40])
    assert fake_whoop.calls == []


@pytest.mark.parametrize(
    ("offset", "accepted"),
    [
        (dt.timedelta(minutes=5), True),
        (dt.timedelta(minutes=-5), True),
        (dt.timedelta(minutes=5, milliseconds=1), False),
        (dt.timedelta(minutes=-5, milliseconds=-1), False),
        (dt.timedelta(days=-365), False),
        (dt.timedelta(days=365), False),
    ],
)
def test_timestamp_skew_is_five_minutes_either_way(
    client: TestClient,
    providers: ProviderRegistry,
    clock: MutableClock,
    offset: dt.timedelta,
    accepted: bool,
) -> None:
    res = post_webhook(client, event("workout.updated", TENNIS_ID), at=NOW + offset)
    assert res.status_code == (204 if accepted else 401)


@pytest.mark.parametrize(
    "timestamp",
    [
        str(int(NOW.timestamp())),  # seconds, not milliseconds
        "-" + _ts(NOW),
        "+" + _ts(NOW),
        " " + _ts(NOW),
        _ts(NOW) + ".0",
        "0x" + format(int(NOW.timestamp() * 1000), "x"),
        "1" * 16,
        "",
    ],
)
def test_malformed_timestamps_are_refused(
    soft: TestClient, providers: ProviderRegistry, clock: MutableClock, timestamp: str
) -> None:
    body = json.dumps(event("workout.updated", TENNIS_ID)).encode()
    res = _post_raw(soft, body, timestamp)
    assert res.status_code == 401


def test_a_fifteen_digit_timestamp_is_401_not_500(
    soft: TestClient, providers: ProviderRegistry, clock: MutableClock
) -> None:
    """Fixed in J6. `verify_webhook` accepts only ASCII digits, at most 13 characters, and
    treats any conversion error as a bad signature: a 15-digit timestamp is
    `401 invalid_signature`."""
    body = json.dumps(event("workout.updated", TENNIS_ID)).encode()
    res = _post_raw(soft, body, "999999999999999")
    assert res.status_code == 401


@pytest.mark.parametrize("timestamp", ["\u00b2", "\u00b9\u00b2\u00b3", "\u0661\u0662\u0663"])
def test_non_ascii_digit_timestamps_are_a_bad_signature_not_a_crash(
    providers: ProviderRegistry, db_session: Session, timestamp: str
) -> None:
    """Fixed in J6, same check. Starlette decodes header bytes as latin-1, so the raw byte
    0xB2 arrives as "\u00b2" (superscript two), for which `str.isdigit()` is True; the
    `isascii()` requirement refuses it as a bad signature. The TestClient re-encodes header
    values as UTF-8, so this is driven at the service level."""
    body = json.dumps(event("workout.updated", TENNIS_ID)).encode()
    signature = webhook_signature(FAKE_CLIENT_SECRET, timestamp, body)
    with pytest.raises(HTTPException) as refused:
        service.handle_whoop_webhook(
            db_session,
            body=body,
            signature=signature,
            timestamp=timestamp,
            registry=providers,
            settings=get_settings(),
            now=NOW,
        )
    assert refused.value.status_code == 401


@pytest.mark.parametrize(
    "signature",
    [
        "{hex}",
        "{urlsafe}",
        "{b64}=",
        "sha256={b64}",
        "{b64} {b64}",
        "",
    ],
)
def test_signature_encodings_other_than_standard_base64_are_refused(
    client: TestClient, providers: ProviderRegistry, clock: MutableClock, signature: str
) -> None:
    import base64
    import hashlib
    import hmac

    body = b'{"user_id":10129,"id":"ab+/cd","type":"x"}'
    ts = _ts(NOW)
    digest = hmac.new(FAKE_CLIENT_SECRET.encode(), ts.encode() + body, hashlib.sha256).digest()
    b64 = base64.b64encode(digest).decode()
    value = signature.format(
        hex=digest.hex(), urlsafe=base64.urlsafe_b64encode(digest).decode(), b64=b64
    )
    if value == b64:  # pragma: no cover - only when the variants coincide
        return
    res = client.post(
        WEBHOOK,
        content=body,
        headers={"X-WHOOP-Signature": value, "X-WHOOP-Signature-Timestamp": ts},
    )
    assert res.status_code == 401


def test_a_chunked_body_over_64_kib_is_413_even_without_a_content_length(
    client: TestClient, providers: ProviderRegistry, clock: MutableClock
) -> None:
    big = b'{"user_id": 10129, "id": "x", "type": "x", "pad": "' + b"a" * 70_000 + b'"}'
    _raw, headers = signed(big)

    def chunks() -> Iterator[bytes]:
        for i in range(0, len(big), 4096):
            yield big[i : i + 4096]

    res = client.post(WEBHOOK, content=chunks(), headers=headers)
    assert res.status_code == 413


def test_a_body_of_exactly_64_kib_is_read(
    client: TestClient, providers: ProviderRegistry, clock: MutableClock
) -> None:
    head = b'{"user_id": 1, "id": "x", "type": "x", "pad": "'
    body = head + b"a" * (64 * 1024 - len(head) - 2) + b'"}'
    assert len(body) == 64 * 1024
    assert post_webhook(client, body).status_code == 204


@pytest.mark.parametrize("status", ["error", "revoked"])
def test_events_for_a_connection_that_is_not_active_are_ignored(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
    status: str,
) -> None:
    connect(auth_client, fake_whoop)
    [conn] = _rows(db_session, ProviderConnection)
    conn.status = status
    db_session.commit()
    calls = len(fake_whoop.calls)
    for kind in ("workout.updated", "workout.deleted", "recovery.updated", "sleep.deleted"):
        assert post_webhook(client, event(kind, TENNIS_ID)).status_code == 204
    assert len(fake_whoop.calls) == calls
    assert len(_rows(db_session, WearableWorkout)) == 2


@pytest.mark.parametrize("user_id", ["010129", "10129a", "1012", "-10129"])
def test_user_ids_that_only_look_like_the_connected_one_route_nowhere(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
    user_id: str,
) -> None:
    connect(auth_client, fake_whoop)
    calls = len(fake_whoop.calls)
    body = {"user_id": user_id, "id": TENNIS_ID, "type": "workout.deleted"}
    assert post_webhook(client, body).status_code in (204, 422)
    assert len(_rows(db_session, WearableWorkout)) == 2
    assert len(fake_whoop.calls) == calls


def test_a_users_events_never_touch_another_athletes_records(
    client: TestClient,
    auth_client: TestClient,
    other_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    """Ana (WHOOP user 10129) and Bo (WHOOP user 20202) both hold the fixture workouts with the
    same WHOOP ids. Events signed for Ana's user act on Ana's rows only."""
    load_fixture_user(fake_whoop, 20202)
    fake_whoop.users[20202].profile = None  # a generated profile with user_id 20202
    bo_only = dict(fake_whoop.users[20202].workouts[0])
    bo_only["id"] = "b0b0b0b0-0000-4000-8000-000000000001"
    fake_whoop.users[20202].workouts.append(bo_only)
    connect(auth_client, fake_whoop)
    connect(other_client, fake_whoop, user_id=20202)
    rows = _rows(db_session, WearableWorkout)
    assert len(rows) == 5
    by_owner = {(w.athlete_id, w.source_key) for w in rows}

    # Ana's user deletes Bo's own record id: Ana has no such row; Bo's row stays.
    assert post_webhook(client, event("workout.deleted", bo_only["id"])).status_code == 204
    # Ana's user "updates" Bo's record id: fetched with Ana's token, WHOOP answers 404.
    assert post_webhook(client, event("workout.updated", bo_only["id"])).status_code == 204
    # Ana's user deletes the shared id: only Ana's copy goes.
    assert post_webhook(client, event("workout.deleted", TENNIS_ID)).status_code == 204
    after = {(w.athlete_id, w.source_key) for w in _rows(db_session, WearableWorkout)}
    gone = by_owner - after
    assert len(gone) == 1
    [(owner, key)] = gone
    [ana_conn] = [
        c for c in _rows(db_session, ProviderConnection) if c.external_user_id == str(WHOOP_USER)
    ]
    assert (owner, key) == (ana_conn.athlete_id, TENNIS_ID)
    assert after >= {(w[0], w[1]) for w in by_owner if w[1] == bo_only["id"]}


def test_record_ids_are_matched_case_insensitively(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    assert post_webhook(client, event("workout.deleted", TENNIS_ID.upper())).status_code == 204
    assert TENNIS_ID not in {w.source_key for w in _rows(db_session, WearableWorkout)}


def test_replayed_events_are_idempotent(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    raw, headers = signed(event("recovery.updated", "aa11bb22-cc33-4d44-8e55-ff6677889900"))
    for _ in range(3):
        assert client.post(WEBHOOK, content=raw, headers=headers).status_code == 204
    values = {(r.metric, r.date) for r in _rows(db_session, RecoveryMetricRow)}
    assert len(values) == len(_rows(db_session, RecoveryMetricRow))


# === Garmin ===================================================================================


@pytest.mark.parametrize(
    "path_secret",
    [
        FAKE_WEBHOOK_PATH_SECRET.upper(),
        FAKE_WEBHOOK_PATH_SECRET[:-1],
        FAKE_WEBHOOK_PATH_SECRET + "0",
        "x" + FAKE_WEBHOOK_PATH_SECRET,
        FAKE_WEBHOOK_PATH_SECRET[:-1] + "é",
        "%20" + FAKE_WEBHOOK_PATH_SECRET,
        FAKE_WEBHOOK_PATH_SECRET + "%00",
        "s" * 256,
    ],
)
def test_only_the_exact_secret_path_is_accepted(
    soft: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
    path_secret: str,
) -> None:
    body = {"deregistrations": [{"userId": GARMIN_USER}]}
    res = gh.post_notification(soft, body, path=f"/api/v1/webhooks/garmin/{path_secret}")
    assert res.status_code == 404
    assert FAKE_WEBHOOK_PATH_SECRET not in res.text


def test_a_trailing_slash_or_extra_segment_never_reaches_the_handler(
    soft: TestClient,
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    body = {"deregistrations": [{"userId": GARMIN_USER}]}
    for path in (
        f"/api/v1/webhooks/garmin/{FAKE_WEBHOOK_PATH_SECRET}/",
        f"/api/v1/webhooks/garmin/{FAKE_WEBHOOK_PATH_SECRET}/x",
        f"/api/v1/webhooks/garmin/x/../{FAKE_WEBHOOK_PATH_SECRET}x",
    ):
        res = soft.post(path, content=json.dumps(body), follow_redirects=False)
        assert res.status_code in (307, 404, 405), (path, res.status_code)
    assert gh.garmin_connection(auth_client)["status"] == "active"


def test_a_wrong_secret_answers_404_without_reading_or_echoing_anything(
    soft: TestClient, garmin_providers: ProviderRegistry
) -> None:
    wrong = soft.post("/api/v1/webhooks/garmin/" + "w" * 40, content=b"[" * 10_000)
    assert wrong.status_code == 404  # refused before the (malformed) body is parsed
    assert "w" * 40 not in wrong.text and FAKE_WEBHOOK_PATH_SECRET not in wrong.text


@pytest.mark.parametrize("status", ["revoked", "error"])
def test_pushes_and_pings_for_a_connection_that_is_not_active_store_nothing(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
    status: str,
) -> None:
    gh.connect(auth_client, fake_garmin, deliver=False)
    bodies = fake_garmin.drain()
    [conn] = _rows(db_session, ProviderConnection)
    conn.status = status
    db_session.commit()
    calls = len(fake_garmin.calls)
    for body in bodies:
        assert gh.post_notification(auth_client, body).status_code == 200
    ping = fake_garmin.ping_body(GARMIN_USER, "dailies", gh.records("dailies.json"))
    assert gh.post_notification(auth_client, ping).status_code == 200
    assert len(fake_garmin.calls) == calls  # the ping was not fetched
    assert _rows(db_session, WearableWorkout) == []
    assert _rows(db_session, RecoveryMetricRow) == []


def test_a_batch_with_valid_unknown_and_malformed_users_stores_only_the_valid_ones(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    [daily] = [d for d in gh.records("dailies.json") if d["calendarDate"] == "2026-10-11"]
    items = [
        {**daily, "userId": GARMIN_USER},
        {**daily, "userId": "someone-else", "restingHeartRateInBeatsPerMinute": 99},
        {**daily, "userId": "../" + GARMIN_USER, "restingHeartRateInBeatsPerMinute": 98},
        {**daily, "userId": GARMIN_USER + "x" * 64, "restingHeartRateInBeatsPerMinute": 97},
        {**daily, "userId": 12345, "restingHeartRateInBeatsPerMinute": 96},
        {**daily, "userId": [GARMIN_USER], "restingHeartRateInBeatsPerMinute": 95},
        {**daily, "userId": None, "restingHeartRateInBeatsPerMinute": 94},
        "not an object",
        None,
    ]
    assert gh.post_notification(auth_client, {"dailies": items}).status_code == 200
    stored = [(r.metric, r.value) for r in _rows(db_session, RecoveryMetricRow)]
    assert stored == [("resting_hr", daily["restingHeartRateInBeatsPerMinute"])]


@pytest.mark.parametrize(
    "body",
    ids=lambda b: f"{len(b)}b:{b[:16]!r}",
    argvalues=[
        b"[" * 100_000 + b"]" * 100_000,
        b'{"dailies": ' + b"[" * 100_000 + b"]" * 100_000 + b"}",
    ],
)
def test_a_deeply_nested_notification_is_422_not_500(
    soft: TestClient, garmin_providers: ProviderRegistry, body: bytes
) -> None:
    """Fixed in J6. `handle_notification` treats a `RecursionError` from `json.loads` (deeply
    nested arrays, well under the 2 MiB limit) like any other unreadable body:
    `422 invalid_webhook`."""
    res = gh.post_notification(soft, body)
    assert res.status_code == 422


@pytest.mark.parametrize(
    "body",
    ids=lambda b: f"{len(b)}b:{b[:16]!r}",
    argvalues=[b"", b"null", b"[]", b'"x"', b"\xff\xfe", b'{"dailies": [1, 2', b"NaN"],
)
def test_unreadable_notifications_are_422(
    soft: TestClient, garmin_providers: ProviderRegistry, body: bytes
) -> None:
    assert gh.post_notification(soft, body).status_code == 422


def test_nan_and_infinity_in_a_push_are_dropped_not_stored(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    raw = (
        '{"dailies": [{"userId": "USER", "summaryId": "d1", "calendarDate": "2026-10-11", '
        '"restingHeartRateInBeatsPerMinute": NaN}], '
        '"hrv": [{"userId": "USER", "summaryId": "h1", "calendarDate": "2026-10-11", '
        '"lastNightAvg": Infinity}], '
        '"activities": [{"userId": "USER", "summaryId": "a1", "activityType": "TENNIS", '
        '"startTimeInSeconds": -Infinity, "durationInSeconds": 3600}]}'
    ).replace("USER", GARMIN_USER)
    assert gh.post_notification(auth_client, raw.encode()).status_code == 200
    assert _rows(db_session, RecoveryMetricRow) == []
    assert _rows(db_session, WearableWorkout) == []


def test_duplicate_summary_ids_in_one_push_store_one_workout(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    [first, *_] = gh.records("activities.json")
    copies = [
        {**first, "userId": GARMIN_USER, "averageHeartRateInBeatsPerMinute": 120 + i}
        for i in range(5)
    ]
    assert gh.post_notification(auth_client, {"activities": copies}).status_code == 200
    assert gh.post_notification(auth_client, {"activities": copies}).status_code == 200
    rows = _rows(db_session, WearableWorkout)
    assert [w.source_key for w in rows] == [first["summaryId"]]


def test_at_most_fifty_pings_are_fetched_per_notification(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    items = []
    for _ in range(60):
        items.extend(fake_garmin.ping_body(GARMIN_USER, "dailies", [])["dailies"])
    before = fake_garmin.count("GET", "/wellness-api/rest/dailies")
    assert gh.post_notification(auth_client, {"dailies": items}).status_code == 200
    assert fake_garmin.count("GET", "/wellness-api/rest/dailies") - before == 50


def test_a_ping_url_for_another_summary_type_is_refused(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    url = fake_garmin.ping_body(GARMIN_USER, "sleeps", [])["sleeps"][0]["callbackURL"]
    calls = len(fake_garmin.calls)
    body = {"dailies": [{"userId": GARMIN_USER, "callbackURL": url}]}
    assert gh.post_notification(auth_client, body).status_code == 200
    assert len(fake_garmin.calls) == calls


# --- the SSRF guard ---------------------------------------------------------------------------

DAILIES = "/wellness-api/rest/dailies"


@pytest.mark.parametrize(
    "url",
    [
        # IP literals and numeric hosts
        f"https://23.45.67.89{DAILIES}",
        f"https://127.0.0.1{DAILIES}",
        f"https://2130706433{DAILIES}",
        f"https://0x7f000001{DAILIES}",
        f"https://[::ffff:127.0.0.1]{DAILIES}",
        f"https://169.254.169.254{DAILIES}",
        # look-alike hosts: IDN homographs, punycode, suffixes, trailing dot
        f"https://apis.garmіn.com{DAILIES}",  # noqa: RUF001 (intentional look-alike) Cyrillic i
        f"https://xn--apis-garmn-xyz.com{DAILIES}",
        f"https://apis.xn--garmn-0ve.com{DAILIES}",
        f"https://apis.garmin.com.evil.example{DAILIES}",
        f"https://evilapis.garmin.com{DAILIES}",
        f"https://apis.garmin.com.{DAILIES}",
        f"https://apis。garmin.com{DAILIES}",  # ideographic full stop
        f"https://apis．garmin．com{DAILIES}",  # noqa: RUF001 (intentional look-alike) fullwidth dots
        f"https://Ⓐpis.garmin.com{DAILIES}",
        # user info and @ tricks
        f"https://apis.garmin.com@evil.example{DAILIES}",
        f"https://apis.garmin.com:443@evil.example{DAILIES}",
        f"https://user:pass@apis.garmin.com{DAILIES}",
        f"https://evil.example#@apis.garmin.com{DAILIES}",
        f"https://evil.example?@apis.garmin.com{DAILIES}",
        f"https://apis.garmin.com%40evil.example{DAILIES}",
        # ports
        f"https://apis.garmin.com:8443{DAILIES}",
        f"https://apis.garmin.com:0443{DAILIES}",
        f"https://apis.garmin.com:443:443{DAILIES}",
        f"https://apis.garmin.com:{DAILIES}",
        f"https://apis.garmin.com:65979{DAILIES}",
        # schemes
        f"http://apis.garmin.com{DAILIES}",
        f"//apis.garmin.com{DAILIES}",
        f"https:apis.garmin.com{DAILIES}",
        f"https:/apis.garmin.com{DAILIES}",
        f"file://apis.garmin.com{DAILIES}",
        f"gopher://apis.garmin.com{DAILIES}",
        # paths: traversal, encodings, trailing parts
        f"https://apis.garmin.com{DAILIES}/",
        f"https://apis.garmin.com{DAILIES}/..",
        f"https://apis.garmin.com{DAILIES}/../../rest/user/registration",
        "https://apis.garmin.com/wellness-api/rest/%64ailies",
        "https://apis.garmin.com/wellness-api/rest/dailies%2f..%2fuser",
        "https://apis.garmin.com/wellness-api/rest/./dailies",
        "https://apis.garmin.com//wellness-api/rest/dailies",
        f"https://apis.garmin.com{DAILIES};jsessionid=1",
        "https://apis.garmin.com/WELLNESS-API/rest/dailies",
        # query smuggling and fragments
        f"https://apis.garmin.com{DAILIES}?a=1#frag",
        f"https://apis.garmin.com{DAILIES}?a=1&b=<x>",
        f"https://apis.garmin.com{DAILIES}?a=1\r\nHost: evil.example",
        f"https://apis.garmin.com{DAILIES}?a=1 b",
        f"https://apis.garmin.com{DAILIES}?a=é",
        f"https://apis.garmin.com{DAILIES}?a=1\\b",
        f"https://apis.garmin.com{DAILIES}?a=1;b=2",
        f"https://apis.garmin.com{DAILIES}?a=1@evil.example",
        f"https://apis.garmin.com{DAILIES}?url=https://evil.example",
        f"https://apis.garmin.com{DAILIES}?a=1\x7f",
        # whitespace and control characters anywhere
        f" https://apis.garmin.com{DAILIES}",
        f"https://apis.garmin.com{DAILIES}\t",
        f"https://apis.garmin.com\x00.evil.example{DAILIES}",
        f"https://apis.garmin.com\\@evil.example{DAILIES}",
        "",
    ],
)
def test_the_ssrf_guard_refuses(url: str) -> None:
    assert safe_callback_url(url, API, "dailies") is None


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (f"HTTPS://APIS.GARMIN.COM{DAILIES}?token=a", f"{API}{DAILIES}?token=a"),
        (f"https://apis.garmin.com{DAILIES}#", f"{API}{DAILIES}"),
        (f"https://apis.garmin.com{DAILIES}?", f"{API}{DAILIES}"),
        (
            f"https://apis.garmin.com{DAILIES}?a=%0d%0aHost:x",
            None,
        ),
    ],
)
def test_the_ssrf_guard_rebuilds_harmless_variants(url: str, expected: str | None) -> None:
    """The request goes to the URL rebuilt on the configured host (an empty fragment or query
    is dropped); a query with characters outside the plain set is refused."""
    assert safe_callback_url(url, API, "dailies") == expected


def test_a_ping_that_redirects_is_not_followed() -> None:
    seen: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(str(request.url.host))
        if request.url.host == "apis.garmin.com":
            return httpx2.Response(
                302, headers={"Location": "http://169.254.169.254/latest/meta-data/"}
            )
        return httpx2.Response(200, json=[{"calendarDate": "2026-10-11"}])

    adapter = GarminProvider(
        enabled=True,
        client_id="c",
        client_secret=SecretStr("s"),
        webhook_path_secret=SecretStr("p" * 40),
        required_permissions=frozenset(),
        endpoints=GarminEndpoints(
            authorize_url="https://connect.garmin.com/oauth2Confirm",
            token_url="https://diauth.garmin.com/token",
            api_base_url=API,
        ),
        http=ProviderHttpClient(
            timeout_seconds=1, transport=httpx2.MockTransport(handler), sleep=lambda _s: None
        ),
    )

    class Tokens:
        def access_token(self) -> str:
            return "t"

        def refreshed_access_token(self) -> str:
            return "t"

    with pytest.raises(ProviderResponseError):
        adapter.fetch_ping(Tokens(), "dailies", f"{API}{DAILIES}?token=a")
    assert seen == ["apis.garmin.com"]
    with pytest.raises(ProviderResponseError):
        adapter.fetch_ping(Tokens(), "dailies", f"https://evil.example{DAILIES}")
    assert seen == ["apis.garmin.com"]  # the guard runs again inside the adapter


@pytest.mark.parametrize(
    "url",
    [
        f"https://apis.garmin.com@evil.example{DAILIES}",
        f"https://apis.garmіn.com{DAILIES}",  # noqa: RUF001 (intentional look-alike)
        f"https://23.45.67.89{DAILIES}",
        f"https://apis.garmin.com:8443{DAILIES}",
        f"https://apis.garmin.com{DAILIES}/../user/registration",
        f"https://apis.garmin.com{DAILIES}?a=1#x",
    ],
)
def test_refused_ping_urls_cause_no_outbound_request_through_the_route(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
    url: str,
) -> None:
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    calls = len(fake_garmin.calls)
    body = {"dailies": [{"userId": GARMIN_USER, "callbackURL": url}]}
    assert gh.post_notification(auth_client, body).status_code == 200
    assert len(fake_garmin.calls) == calls
    assert _rows(db_session, RecoveryMetricRow) == []
