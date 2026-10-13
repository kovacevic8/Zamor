"""Provider connections, provider webhooks and the fake provider's consent page
(docs/API.md "Connections", docs/INTEGRATIONS.md).

Handlers validate, call `app.services.connections` and return. Connection routes act on the
signed-in athlete's own connections only (`CurrentAthlete`, 401 first; the callback answers
with a redirect instead). The webhook route has no cookie: its signature is its authentication.
"""

import html
from datetime import datetime
from typing import Annotated
from urllib.parse import urlencode, urlsplit

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Body,
    FastAPI,
    HTTPException,
    Path,
    Query,
    Request,
    Response,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse

from app.api import errors
from app.api.deps import (
    CurrentAthlete,
    DbDep,
    NowDep,
    OptionalAthlete,
    ProvidersDep,
    RateLimitersDep,
    SettingsDep,
    VerifiedAthlete,
    background_db,
)
from app.api.errors import error_responses
from app.core.config import Settings
from app.integrations.fake_garmin import seed_demo_garmin_user
from app.integrations.fake_whoop import seed_demo_user
from app.integrations.registry import ProviderRegistry
from app.schemas.connections import (
    ConnectionsResponse,
    ConnectionStartRequest,
    ConnectionStartResponse,
    ConnectionSyncResponse,
    ProviderName,
)
from app.services import connections as connections_service
from app.services import garmin_notifications as garmin_service

router = APIRouter(prefix="/api/v1", tags=["connections"])


@router.get("/connections", response_model=ConnectionsResponse, responses=error_responses(401))
def list_connections(
    athlete: CurrentAthlete, db: DbDep, providers: ProvidersDep, settings: SettingsDep
) -> ConnectionsResponse:
    """Every known provider with its availability and this athlete's connection status, and
    how many days of history a new connection imports."""
    return connections_service.list_connections(db, athlete, providers, settings)


@router.post(
    "/connections/{provider}/start",
    response_model=ConnectionStartResponse,
    responses=error_responses(401, 403, 409, 429),
)
def start_connection(
    provider: ProviderName,
    athlete: VerifiedAthlete,
    db: DbDep,
    settings: SettingsDep,
    providers: ProvidersDep,
    limiters: RateLimitersDep,
    now: NowDep,
    payload: Annotated[ConnectionStartRequest | None, Body()] = None,
) -> ConnectionStartResponse:
    """Start the provider's consent flow: returns the URL to send the browser to. Needs a
    confirmed email (`403 email_not_verified`)."""
    return connections_service.start(
        db,
        athlete,
        provider,
        payload or ConnectionStartRequest(),
        providers,
        settings,
        limiters.connection_start,
        now,
    )


@router.get(
    "/connections/{provider}/callback",
    status_code=303,
    response_class=RedirectResponse,
    responses={303: {"description": "Back to the app with `connected=` or `error=`."}},
)
def connection_callback(
    provider: ProviderName,
    athlete: OptionalAthlete,
    db: DbDep,
    settings: SettingsDep,
    providers: ProvidersDep,
    now: NowDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Where the provider sends the browser back after consent (docs/INTEGRATIONS.md
    section 3). Always a 303 to an app path."""
    location = connections_service.callback(
        db,
        athlete,
        provider,
        code=code,
        state=state,
        error=error,
        registry=providers,
        settings=settings,
        now=now,
    )
    if provider == "garmin":  # fake mode only: Garmin's asynchronous delivery, in-process
        garmin_service.deliver_fake_garmin(db, providers, settings, now)
    return RedirectResponse(location, status_code=303, headers={"Cache-Control": "no-store"})


@router.post(
    "/connections/{provider}/sync",
    response_model=ConnectionSyncResponse,
    responses=error_responses(401, 409, 429, 503),
)
def sync_connection(
    provider: ProviderName,
    athlete: CurrentAthlete,
    db: DbDep,
    settings: SettingsDep,
    providers: ProvidersDep,
    limiters: RateLimitersDep,
    now: NowDep,
) -> ConnectionSyncResponse:
    """Pull new data now (from two days before the last sync), within the request time budget
    (`complete: false` when it ran out; the rest follows). Garmin: request a backfill of that
    window; the data arrives as notifications shortly after (counts are zero)."""
    result = connections_service.sync(
        db, athlete, provider, providers, settings, limiters.connection_sync, now
    )
    if provider == "garmin":  # fake mode only: Garmin's asynchronous delivery, in-process
        garmin_service.deliver_fake_garmin(db, providers, settings, now)
    return result


@router.delete(
    "/connections/{provider}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401),
)
def delete_connection(
    provider: ProviderName,
    athlete: CurrentAthlete,
    db: DbDep,
    providers: ProvidersDep,
    now: NowDep,
    delete_data: bool = False,
) -> None:
    """Disconnect: revoke at the provider (best effort) and delete the tokens; with
    `delete_data=true` also this source's unreviewed and ignored workouts and its recovery
    values (workouts linked to or added as sessions stay)."""
    connections_service.disconnect(
        db, athlete, provider, delete_data=delete_data, registry=providers, now=now
    )


@router.post(
    "/webhooks/whoop",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 413, 422),
)
async def whoop_webhook(
    request: Request,
    background: BackgroundTasks,
    db: DbDep,
    settings: SettingsDep,
    providers: ProvidersDep,
    now: NowDep,
) -> None:
    """WHOOP webhook (v2 model). Signed with the app's client secret; no cookie. Workout events
    are applied before the `204`; sleep and recovery events re-fetch the last 7 days of
    recovery values after it."""
    declared = request.headers.get("content-length")
    if (
        declared is not None
        and declared.isdigit()
        and (int(declared) > connections_service.WEBHOOK_MAX_BYTES)
    ):
        raise errors.payload_too_large()
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > connections_service.WEBHOOK_MAX_BYTES:
            break
    signature, timestamp = connections_service.webhook_headers(request.headers)
    result = await run_in_threadpool(
        connections_service.handle_whoop_webhook,
        db,
        body=bytes(body),
        signature=signature,
        timestamp=timestamp,
        registry=providers,
        settings=settings,
        now=now,
    )
    if result.resync is not None:
        background.add_task(_whoop_resync, request.app, result.resync, providers, settings, now)


def _whoop_resync(
    app: FastAPI,
    job: connections_service.WhoopResync,
    providers: ProviderRegistry,
    settings: Settings,
    now: datetime,
) -> None:
    with background_db(app) as db:
        connections_service.run_whoop_resync(
            db, job, registry=providers, settings=settings, now=now
        )


@router.post(
    "/webhooks/garmin/{secret}",
    status_code=200,
    response_class=Response,
    responses=error_responses(404, 413, 422),
)
async def garmin_webhook(
    secret: Annotated[str, Path(max_length=256)],
    request: Request,
    background: BackgroundTasks,
    db: DbDep,
    settings: SettingsDep,
    providers: ProvidersDep,
    now: NowDep,
) -> Response:
    """Garmin push / ping notifications. No cookie, no signature: the secret path
    (`GARMIN_WEBHOOK_PATH_SECRET`) authenticates Garmin; anything else is a 404. Answers 200
    once pushed summaries are stored; ping callback URLs are fetched after the response."""
    if not garmin_service.webhook_allowed(providers, secret):
        raise errors.not_found()
    declared = request.headers.get("content-length")
    if (
        declared is not None
        and declared.isdigit()
        and int(declared) > garmin_service.WEBHOOK_MAX_BYTES
    ):
        raise errors.payload_too_large()
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > garmin_service.WEBHOOK_MAX_BYTES:
            break
    result = await run_in_threadpool(
        garmin_service.handle_notification,
        db,
        path_secret=secret,
        body=bytes(body),
        registry=providers,
        settings=settings,
        now=now,
    )
    if result.pings:
        background.add_task(_fetch_pings, request.app, result.pings, providers, settings, now)
    return Response(status_code=200)


def _fetch_pings(
    app: FastAPI,
    pings: tuple[garmin_service.Ping, ...],
    providers: ProviderRegistry,
    settings: Settings,
    now: datetime,
) -> None:
    with background_db(app) as db:
        garmin_service.fetch_pings(db, pings, registry=providers, settings=settings, now=now)


# --- fake provider (INTEGRATIONS_FAKE, development and test only) -----------------------------

fake_router = APIRouter(prefix="/api/v1/fake-providers", tags=["fake-providers"])


@fake_router.get("/whoop/authorize", response_class=HTMLResponse, include_in_schema=False)
def fake_whoop_authorize(
    providers: ProvidersDep,
    settings: SettingsDep,
    now: NowDep,
    redirect_uri: Annotated[str, Query(max_length=512)],
    state: Annotated[str, Query(max_length=256)],
    client_id: Annotated[str, Query(max_length=128)] = "",
) -> HTMLResponse:
    """A plain consent page standing in for WHOOP's. Each visit creates a new fake WHOOP user
    with a week of generated data and offers Allow / Deny links back to this app's callback."""
    fake = providers.fake_whoop
    expected = connections_service.redirect_uri(settings, "whoop")
    if fake is None or not settings.integrations_fake or redirect_uri != expected:
        raise HTTPException(404)
    if client_id != fake.client_id:
        raise HTTPException(400)
    user = fake.add_user()
    seed_demo_user(fake, user, now)
    code = fake.issue_code(user.user_id)
    path = urlsplit(expected).path
    allow = html.escape(f"{path}?{urlencode({'code': code, 'state': state})}")
    deny = html.escape(f"{path}?{urlencode({'error': 'access_denied', 'state': state})}")
    page = (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        "<title>Fake WHOOP</title></head><body>"
        "<h1>Fake WHOOP (development)</h1>"
        "<p>Allow Zamor to read workouts, sleep and recovery?</p>"
        f"<p><a id=allow href='{allow}'>Allow</a> <a id=deny href='{deny}'>Deny</a></p>"
        "</body></html>"
    )
    return HTMLResponse(page, headers={"Cache-Control": "no-store"})


@fake_router.get("/garmin/authorize", response_class=HTMLResponse, include_in_schema=False)
def fake_garmin_authorize(
    providers: ProvidersDep,
    settings: SettingsDep,
    now: NowDep,
    redirect_uri: Annotated[str, Query(max_length=512)],
    state: Annotated[str, Query(max_length=256)],
    code_challenge: Annotated[str, Query(min_length=43, max_length=128)],
    code_challenge_method: Annotated[str, Query(max_length=16)] = "",
    client_id: Annotated[str, Query(max_length=128)] = "",
    response_type: Annotated[str, Query(max_length=16)] = "",
) -> HTMLResponse:
    """A plain consent page standing in for Garmin's. Each visit creates a new fake Garmin user
    with a week of generated data; the code is bound to the PKCE challenge."""
    fake = providers.fake_garmin
    expected = connections_service.redirect_uri(settings, "garmin")
    if fake is None or not settings.integrations_fake or redirect_uri != expected:
        raise HTTPException(404)
    if client_id != fake.client_id or code_challenge_method != "S256" or response_type != "code":
        raise HTTPException(400)
    user = fake.add_user()
    seed_demo_garmin_user(fake, user, now)
    code = fake.issue_code(user.user_id, code_challenge)
    path = urlsplit(expected).path
    allow = html.escape(f"{path}?{urlencode({'code': code, 'state': state})}")
    deny = html.escape(f"{path}?{urlencode({'error': 'access_denied', 'state': state})}")
    page = (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        "<title>Fake Garmin</title></head><body>"
        "<h1>Fake Garmin Connect (development)</h1>"
        "<p>Allow Zamor to read activities, sleep, heart rate variability and daily summaries?</p>"
        f"<p><a id=allow href='{allow}'>Allow</a> <a id=deny href='{deny}'>Deny</a></p>"
        "</body></html>"
    )
    return HTMLResponse(page, headers={"Cache-Control": "no-store"})
