"""J6 adversarial tests: disconnect, account deletion and privacy of the WHOOP and Garmin
integrations (docs/INTEGRATIONS.md sections 7, 9, 12.6, 12.7; AC I-1, I-4).

Disconnect with data deletion when workouts are linked / added / ignored / orphaned and other
sources hold data, a webhook in flight while the athlete disconnects, a provider account moving
to another athlete, account deletion when revocation fails in unexpected ways, and secrets
(tokens, codes, states, verifiers, the Garmin path secret, ping tokens, provider user ids) in
logs, responses and exports. No network.
"""

# ruff: noqa: F811  (shared fixtures are imported and requested by name, as in
# tests/test_connections_*.py, which pyproject.toml exempts the same way)

import csv
import io
import json
import logging
import uuid
import zipfile
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import (
    Athlete,
    ImportBatch,
    OAuthState,
    ProviderConnection,
    RecoveryMetricRow,
    WearableWorkout,
)
from app.integrations.crypto import TokenCipher
from app.integrations.fake_garmin import (
    FAKE_CLIENT_SECRET as GARMIN_CLIENT_SECRET,
)
from app.integrations.fake_garmin import (
    FAKE_WEBHOOK_PATH_SECRET,
    FakeGarmin,
)
from app.integrations.fake_whoop import FAKE_CLIENT_SECRET as WHOOP_CLIENT_SECRET
from app.integrations.fake_whoop import FakeWhoop, demo_workout
from app.integrations.http import ProviderHttpClient
from app.integrations.registry import ProviderRegistry
from app.services import connections as service
from tests import garmin_helpers as gh
from tests.conftest import DEFAULT_PASSWORD, api_create_session, signup
from tests.garmin_helpers import GARMIN_USER, fake_garmin, garmin_registry  # noqa: F401
from tests.whoop_helpers import (  # noqa: F401  (fixtures)
    CONNECTIONS,
    NOW,
    WHOOP_USER,
    MutableClock,
    callback,
    clock,
    connect,
    event,
    fake_whoop,
    post_webhook,
    providers,
    start,
    state_of,
    whoop_connection,
)

WORKOUTS = "/api/v1/imports/workouts"
DELETE_ACCOUNT = "/api/v1/account/delete"
TENNIS_ID = "ecfc6a15-4661-442f-a9a4-f160dd7afae8"
RUN_ID = "4f0a3c2e-9f3b-4d5e-8a1b-2c3d4e5f6a7b"


def _rows(db: Session, model: Any) -> list[Any]:
    db.expire_all()
    return list(db.scalars(select(model)))


@pytest.fixture()
def both(
    fastapi_app: FastAPI, fake_whoop: FakeWhoop, fake_garmin: FakeGarmin
) -> Iterator[ProviderRegistry]:
    registry = garmin_registry(fake_garmin, fake_whoop)
    fastapi_app.state.providers = registry
    yield registry
    registry.close()


@pytest.fixture()
def soft_client(fastapi_app: FastAPI) -> Iterator[TestClient]:
    """A signed-in athlete whose client returns 500s instead of raising them."""
    with TestClient(fastapi_app, base_url="https://testserver", raise_server_exceptions=False) as c:
        assert signup(c, email="cy@example.com", display_name="Cy").status_code == 201
        yield c


def _intercept_whoop(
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


# --- disconnect -------------------------------------------------------------------------------


def test_delete_data_keeps_linked_and_added_and_removes_ignored_unreviewed_and_orphaned(
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_whoop: FakeWhoop,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    user = fake_whoop.users[WHOOP_USER]
    extra = [
        demo_workout(
            start=NOW.replace(day=8, hour=h),
            minutes=60,
            sport_name="tennis",
            sport_id=34,
            avg_hr=130,
            max_hr=160,
        )
        for h in (8, 12, 16)
    ]
    user.workouts.extend(extra)
    connect(auth_client, fake_whoop)
    gh.connect(auth_client, fake_garmin)  # Garmin data must survive a WHOOP data deletion
    garmin_rows = (
        len([w for w in _rows(db_session, WearableWorkout) if w.source_app == "garmin"]),
        len([r for r in _rows(db_session, RecoveryMetricRow) if r.source_app == "garmin"]),
    )
    assert garmin_rows[0] > 0 and garmin_rows[1] > 0
    whoop_rows = {
        w.source_key: w for w in _rows(db_session, WearableWorkout) if w.source_app == "whoop"
    }
    linked_key, added_key, ignored_key, orphan_key = (
        TENNIS_ID,
        extra[0]["id"],
        extra[1]["id"],
        extra[2]["id"],
    )

    s1 = api_create_session(auth_client, session_date="2026-10-09", duration_min=90, session_rpe=6)
    s2 = api_create_session(auth_client, session_date="2026-10-08", duration_min=60, session_rpe=5)
    assert (
        auth_client.post(
            f"{WORKOUTS}/{whoop_rows[linked_key].id}/link", json={"session_id": s1["id"]}
        ).status_code
        == 200
    )
    assert (
        auth_client.post(
            f"{WORKOUTS}/{whoop_rows[added_key].id}/add", json={"session_rpe": 5}
        ).status_code
        == 200
    )
    assert auth_client.post(f"{WORKOUTS}/{whoop_rows[ignored_key].id}/ignore").status_code == 200
    assert (
        auth_client.post(
            f"{WORKOUTS}/{whoop_rows[orphan_key].id}/link", json={"session_id": s2["id"]}
        ).status_code
        == 200
    )
    assert auth_client.delete(f"/api/v1/sessions/{s2['id']}").status_code == 204  # orphaned

    res = auth_client.delete(f"{CONNECTIONS}/whoop", params={"delete_data": "true"})
    assert res.status_code == 204
    left = {
        (w.source_key, w.status)
        for w in _rows(db_session, WearableWorkout)
        if w.source_app == "whoop"
    }
    assert left == {(linked_key, "linked"), (added_key, "added")}
    assert [r for r in _rows(db_session, RecoveryMetricRow) if r.source_app == "whoop"] == []
    assert [b for b in _rows(db_session, ImportBatch) if b.source_app == "whoop"] == []
    assert garmin_rows == (
        len([w for w in _rows(db_session, WearableWorkout) if w.source_app == "garmin"]),
        len([r for r in _rows(db_session, RecoveryMetricRow) if r.source_app == "garmin"]),
    )
    assert gh.garmin_connection(auth_client)["status"] == "active"
    # Sessions the athlete logged are untouched by the provider's data deletion.
    assert auth_client.get(f"/api/v1/sessions/{s1['id']}").status_code == 200


def test_delete_data_never_touches_another_athletes_rows_of_the_same_source(
    auth_client: TestClient,
    other_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    other_user = fake_whoop.add_user(30303)
    other_user.workouts = [
        demo_workout(
            start=NOW.replace(day=9, hour=9),
            minutes=45,
            sport_name="running",
            sport_id=0,
            avg_hr=140,
            max_hr=170,
        )
    ]
    connect(auth_client, fake_whoop)
    connect(other_client, fake_whoop, user_id=30303)
    before = {w.athlete_id for w in _rows(db_session, WearableWorkout)}
    assert len(before) == 2
    assert (
        auth_client.delete(f"{CONNECTIONS}/whoop", params={"delete_data": "true"}).status_code
        == 204
    )
    owners = {w.athlete_id for w in _rows(db_session, WearableWorkout)}
    assert len(owners) == 1 and owners < before
    assert whoop_connection(other_client)["status"] == "active"


def test_a_webhook_in_flight_does_not_bring_back_data_the_athlete_just_deleted(
    fastapi_app: FastAPI,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    session_factory: sessionmaker[Session],
    db_session: Session,
) -> None:
    """Fixed in J6. A `workout.updated` webhook fetches the workout from WHOOP; while that
    call is in flight the athlete disconnects with `delete_data=true`. The store re-checks the
    connection under a row lock in its own transaction (`ProviderStoreOptions.connection_id`)
    and stores nothing when it is gone (`ConnectionGoneError` -> outcome `ignored`); the
    handler uses saved ids, never attributes of the deleted row, so the webhook answers 204."""
    connect(auth_client, fake_whoop)
    new = demo_workout(
        start=NOW.replace(day=10, hour=9),
        minutes=50,
        sport_name="tennis",
        sport_id=34,
        avg_hr=135,
        max_hr=165,
    )
    fake_whoop.users[WHOOP_USER].workouts.append(new)
    fired: list[bool] = []

    def disconnect_mid_flight(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path.endswith(f"/v2/activity/workout/{new['id']}") and not fired:
            fired.append(True)
            response = fake_whoop.handle(request)  # WHOOP has answered...
            with session_factory() as other:  # ...and the athlete's DELETE lands now
                athlete = other.scalar(select(Athlete))
                assert athlete is not None
                service.disconnect(
                    other, athlete, "whoop", delete_data=True, registry=providers, now=NOW
                )
            return response
        return None

    _intercept_whoop(providers, fake_whoop, disconnect_mid_flight)
    with TestClient(
        fastapi_app, base_url="https://testserver", raise_server_exceptions=False
    ) as webhook_client:
        res = post_webhook(webhook_client, event("workout.updated", new["id"]))
    assert fired == [True]
    assert _rows(db_session, ProviderConnection) == []
    assert [w.source_key for w in _rows(db_session, WearableWorkout)] == []
    assert res.status_code == 204


def test_a_garmin_ping_fetched_after_disconnect_stores_nothing(
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    body = fake_garmin.ping_body(GARMIN_USER, "dailies", gh.records("dailies.json"))
    result = service_handle(db_session, both, body)
    assert len(result.pings) == 1
    assert (
        auth_client.delete(f"{CONNECTIONS}/garmin", params={"delete_data": "true"}).status_code
        == 204
    )
    from app.core.config import get_settings
    from app.services import garmin_notifications

    stored = garmin_notifications.fetch_pings(
        db_session, result.pings, registry=both, settings=get_settings(), now=NOW
    )
    assert stored == 0
    assert _rows(db_session, RecoveryMetricRow) == []


def service_handle(db: Session, registry: ProviderRegistry, body: dict[str, Any]) -> Any:
    from app.core.config import get_settings
    from app.services import garmin_notifications

    return garmin_notifications.handle_notification(
        db,
        path_secret=FAKE_WEBHOOK_PATH_SECRET,
        body=json.dumps(body).encode(),
        registry=registry,
        settings=get_settings(),
        now=NOW,
    )


def test_an_account_that_moved_to_another_athlete_routes_webhooks_to_the_new_holder_only(
    client: TestClient,
    auth_client: TestClient,
    other_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    assert auth_client.delete(f"{CONNECTIONS}/whoop").status_code == 204  # keeps Ana's data
    assert connect(other_client, fake_whoop).headers["location"].endswith("connected=whoop")
    before = {(w.athlete_id, w.source_key) for w in _rows(db_session, WearableWorkout)}
    assert len(before) == 4  # Ana's kept copies and Bo's backfill
    [bo_conn] = _rows(db_session, ProviderConnection)
    bo_id = bo_conn.athlete_id
    assert post_webhook(client, event("workout.deleted", TENNIS_ID)).status_code == 204
    after = {(w.athlete_id, w.source_key) for w in _rows(db_session, WearableWorkout)}
    assert before - after == {(bo_id, TENNIS_ID)}


# --- account deletion -------------------------------------------------------------------------


def test_an_unexpected_error_during_revocation_does_not_block_account_deletion(
    soft_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    """Fixed in J6. Revocation is best effort: a revoke response the client cannot decode (a
    broken `Content-Encoding`) is a provider error (`ProviderHttpClient` maps every
    non-transport `httpx2.HTTPError` to `ProviderResponseError`), and `_revoke_quietly` catches
    any exception (logged by class name only). The account is deleted."""
    connect(soft_client, fake_whoop)

    def broken_revoke(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path.endswith("/v2/user/access"):
            return httpx2.Response(204, headers={"Content-Encoding": "gzip"}, content=b"junk")
        return None

    _intercept_whoop(providers, fake_whoop, broken_revoke)
    res = soft_client.post(DELETE_ACCOUNT, json={"password": DEFAULT_PASSWORD, "confirm": "DELETE"})
    assert res.status_code == 204
    assert _rows(db_session, ProviderConnection) == []


def test_account_deletion_with_unreadable_tokens_still_deletes_everything(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    start(auth_client)  # a pending OAuth state
    providers.cipher = TokenCipher([Fernet.generate_key()])
    res = auth_client.post(DELETE_ACCOUNT, json={"password": DEFAULT_PASSWORD, "confirm": "DELETE"})
    assert res.status_code == 204
    assert _rows(db_session, ProviderConnection) == []
    assert _rows(db_session, OAuthState) == []
    assert _rows(db_session, WearableWorkout) == []
    assert WHOOP_USER not in fake_whoop.revoked  # nothing could be sent


def test_account_deletion_revokes_live_connections_and_skips_revoked_ones(
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_whoop: FakeWhoop,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    gh.connect(auth_client, fake_garmin)
    deregister = {"deregistrations": [{"userId": GARMIN_USER}]}
    assert gh.post_notification(auth_client, deregister).status_code == 200
    calls = fake_garmin.count("DELETE", "/user/registration")
    res = auth_client.post(DELETE_ACCOUNT, json={"password": DEFAULT_PASSWORD, "confirm": "DELETE"})
    assert res.status_code == 204
    assert WHOOP_USER in fake_whoop.revoked
    assert fake_garmin.count("DELETE", "/user/registration") == calls  # Garmin had no tokens
    for model in (ProviderConnection, OAuthState, WearableWorkout, RecoveryMetricRow, ImportBatch):
        assert _rows(db_session, model) == [], model.__name__


def test_a_wrong_password_never_revokes_anything(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    res = auth_client.post(
        DELETE_ACCOUNT, json={"password": "wrong password!", "confirm": "DELETE"}
    )
    assert res.status_code == 401
    assert WHOOP_USER not in fake_whoop.revoked
    assert whoop_connection(auth_client)["status"] == "active"


# --- privacy ----------------------------------------------------------------------------------


def test_the_httpx2_logger_stays_at_warning_even_when_everything_else_logs_debug(
    fastapi_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    assert logging.getLogger("httpx2").getEffectiveLevel() >= logging.WARNING
    assert not logging.getLogger("httpx2").isEnabledFor(logging.INFO)


def test_no_secret_reaches_logs_responses_or_redirects_at_any_level(
    client: TestClient,
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_whoop: FakeWhoop,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    for name in ("app", "httpcore2"):
        logging.getLogger(name).setLevel(logging.DEBUG)
    try:
        responses: list[Any] = []
        # WHOOP connect with a known code and state.
        res = start(auth_client)
        whoop_state = state_of(res.json()["authorize_url"])
        whoop_code = fake_whoop.issue_code(WHOOP_USER)
        responses.append(callback(auth_client, code=whoop_code, state=whoop_state))
        # Garmin connect with a known code, state and verifier.
        res = gh.start(auth_client)
        query = gh.query_of(res.json()["authorize_url"])
        [pending] = [s for s in _rows(db_session, OAuthState) if s.provider == "garmin"]
        verifier = both.cipher.decrypt(pending.code_verifier_enc)
        garmin_code = fake_garmin.issue_code(GARMIN_USER, query["code_challenge"])
        responses.append(gh.callback(auth_client, code=garmin_code, state=query["state"]))
        for body in fake_garmin.drain():
            responses.append(gh.post_notification(client, body))
        # A ping with a pull token, a wrong secret path, refreshes, a sync and a webhook.
        ping = fake_garmin.ping_body(GARMIN_USER, "dailies", gh.records("dailies.json"))
        ping_token = ping["dailies"][0]["callbackURL"].rsplit("token=", 1)[1]
        responses.append(gh.post_notification(client, ping))
        responses.append(gh.post_notification(client, ping, path="/api/v1/webhooks/garmin/nope"))
        fake_whoop.expire_access_tokens()
        fake_garmin.expire_access_tokens()
        responses.append(auth_client.post(f"{CONNECTIONS}/whoop/sync"))
        responses.append(auth_client.post(f"{CONNECTIONS}/garmin/sync"))
        responses.append(post_webhook(client, event("workout.updated", TENNIS_ID)))
        responses.append(auth_client.get(CONNECTIONS))
        replay = callback(auth_client, code=whoop_code, state=whoop_state)
        responses.append(replay)

        conns = {c.provider: c for c in _rows(db_session, ProviderConnection)}
        secrets = {
            "whoop code": whoop_code,
            "whoop state": whoop_state,
            "garmin code": garmin_code,
            "garmin state": query["state"],
            "garmin verifier": verifier,
            "garmin path secret": FAKE_WEBHOOK_PATH_SECRET,
            "ping token": ping_token,
            "whoop client secret": WHOOP_CLIENT_SECRET,
            "garmin client secret": GARMIN_CLIENT_SECRET,
            "garmin user id": GARMIN_USER,
        }
        for provider, conn in conns.items():
            secrets[f"{provider} access"] = both.cipher.decrypt(conn.access_token_enc)
            secrets[f"{provider} refresh"] = both.cipher.decrypt(conn.refresh_token_enc)
            secrets[f"{provider} access ciphertext"] = conn.access_token_enc
        text = caplog.text
        for response in responses:
            text += response.text + json.dumps(dict(response.headers))
        for label, value in secrets.items():
            assert value not in text, label
        for token_prefix in (
            "fake-access-",
            "fake-refresh-",
            "fake-garmin-access-",
            "fake-garmin-refresh-",
        ):
            assert token_prefix not in text
    finally:
        for name in ("app", "httpcore2"):
            logging.getLogger(name).setLevel(logging.NOTSET)


def test_the_csv_export_holds_no_ciphertext_hashes_or_verifiers(
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_whoop: FakeWhoop,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    gh.connect(auth_client, fake_garmin)
    gh.start(auth_client)  # a pending Garmin state with an encrypted verifier
    res = auth_client.get("/api/v1/account/export", params={"format": "csv"})
    assert res.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(res.content))
    text = "".join(archive.read(name).decode("utf-8") for name in archive.namelist())
    forbidden = []
    for conn in _rows(db_session, ProviderConnection):
        forbidden += [conn.access_token_enc, conn.refresh_token_enc]
        forbidden += [both.cipher.decrypt(conn.access_token_enc)]
    for state in _rows(db_session, OAuthState):
        forbidden.append(state.state_hash)
        if state.code_verifier_enc is not None:
            forbidden += [state.code_verifier_enc, both.cipher.decrypt(state.code_verifier_enc)]
    for value in forbidden:
        assert value not in text
    headers = set()
    for name in archive.namelist():
        reader = csv.reader(io.StringIO(archive.read(name).decode("utf-8")))
        headers.update(next(reader, []))
    assert not headers & {
        "access_token_enc",
        "refresh_token_enc",
        "state_hash",
        "code_verifier_enc",
    }
    pdf = auth_client.get("/api/v1/account/export", params={"format": "pdf"})
    assert pdf.status_code == 200
    for value in forbidden:
        assert value.encode() not in pdf.content


def test_connection_listing_never_shows_external_ids_scopes_or_tokens(
    auth_client: TestClient,
    both: ProviderRegistry,
    fake_whoop: FakeWhoop,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_whoop)
    gh.connect(auth_client, fake_garmin)
    res = auth_client.get(CONNECTIONS)
    assert res.status_code == 200
    for item in res.json()["providers"]:
        assert set(item) == {
            "provider",
            "enabled",
            "status",
            "connected_at",
            "last_sync_at",
            "last_error_code",
        }
    assert str(WHOOP_USER) not in res.text and GARMIN_USER not in res.text
    assert "read:recovery" not in res.text and "PARTNER_READ" not in res.text


def test_a_stored_error_code_that_is_not_in_the_contract_is_never_shown(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    [conn] = _rows(db_session, ProviderConnection)
    conn.last_error_code = "Traceback: token=abc"
    db_session.commit()
    assert whoop_connection(auth_client)["last_error_code"] is None


def test_ids_are_uuid_shaped_in_log_lines_not_payload_values(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Log lines carry the connection id and the event type, never payload ids (docs section
    5): neither the WHOOP user id nor the record id appears."""
    connect(auth_client, fake_whoop)
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    assert post_webhook(client, event("workout.deleted", TENNIS_ID)).status_code == 204
    assert TENNIS_ID not in caplog.text
    assert f"user_id={WHOOP_USER}" not in caplog.text and f" {WHOOP_USER} " not in caplog.text
    lines = [r.getMessage() for r in caplog.records if "whoop webhook" in r.getMessage()]
    assert lines
    for line in lines:
        connection_id = line.split("connection_id=")[1].split()[0]
        uuid.UUID(connection_id)
