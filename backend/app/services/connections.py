"""Provider connections: OAuth, tokens, sync, webhooks, disconnect (docs/INTEGRATIONS.md).

Business rules live here; adapters (`app.integrations`) only speak HTTP and normalize, and route
handlers only validate and call in. Every read and write is filtered by the signed-in athlete,
except the webhook, which is routed by the provider's user id to an `active` connection and
then acts on that connection's athlete only. Provider data is stored through the shared import
path (`app.services.imports.store_import`) with `source_app` = the provider, so idempotency and
the review flow are the Phase 6 ones; nothing counts toward load until the athlete confirms.

Tokens: encrypted at rest (`app.integrations.crypto`), decrypted only to make a provider call,
never logged, returned or exported. Log lines carry ids, codes and counts only.
"""

import datetime as dt
import hashlib
import logging
import secrets
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import ColumnElement, and_, delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.core.rate_limit import DatabaseRateLimiter
from app.db.models import (
    Athlete,
    ImportBatch,
    ImportJob,
    OAuthState,
    ProviderConnection,
    RecoveryMetricRow,
    WearableWorkout,
)
from app.integrations.base import PROVIDER_NAMES, ProviderName, TokenSet
from app.integrations.crypto import TokenUnreadableError
from app.integrations.garmin import GarminProvider, code_challenge, new_code_verifier
from app.integrations.http import (
    BudgetExhaustedError,
    FetchBudget,
    ProviderAuthError,
    ProviderError,
    ProviderUnavailableError,
)
from app.integrations.registry import AnyProvider, ProviderRegistry
from app.integrations.whoop import WebhookSignatureError, WhoopProvider, verify_webhook
from app.schemas.connections import (
    ConnectionErrorCode,
    ConnectionOut,
    ConnectionsResponse,
    ConnectionStartRequest,
    ConnectionStartResponse,
    ConnectionStatus,
    ConnectionSyncResponse,
    WhoopWebhookEvent,
)
from app.schemas.imports import ImportCounts, ImportResult, SourceApp, WorkoutStatus
from app.services.imports import (
    ConnectionGoneError,
    ProviderStoreOptions,
    import_window,
    store_import,
)

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]

STATE_TTL = dt.timedelta(minutes=10)
REFRESH_MARGIN = dt.timedelta(seconds=60)
AUTH_FAILURES_BEFORE_ERROR = 3
SYNC_OVERLAP = dt.timedelta(days=2)
RECONCILE_WINDOW = dt.timedelta(days=3)
WEBHOOK_RECOVERY_WINDOW = dt.timedelta(days=7)
FETCH_END_MARGIN = dt.timedelta(days=1)
WEBHOOK_MAX_BYTES = 64 * 1024

STATUS_ACTIVE = "active"
STATUS_ERROR = "error"
STATUS_REVOKED = "revoked"

CallbackError = Literal[
    "invalid_state",
    "access_denied",
    "not_signed_in",
    "provider_disabled",
    "exchange_failed",
    "provider_unavailable",
    "account_in_use",
]

_ERROR_CODES: frozenset[str] = frozenset(
    {
        "provider_unavailable",
        "auth_failed",
        "reauthorize",
        "token_unreadable",
        "invalid_response",
        "permissions_missing",
    }
)


# --- helpers ----------------------------------------------------------------------------------


def state_hash(state: str) -> str:
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


def redirect_uri(settings: Settings, provider: ProviderName) -> str:
    return f"{settings.public_base_url}/api/v1/connections/{provider}/callback"


def _connection(db: Session, athlete_id: uuid.UUID, provider: str) -> ProviderConnection | None:
    return db.scalar(
        select(ProviderConnection).where(
            ProviderConnection.athlete_id == athlete_id, ProviderConnection.provider == provider
        )
    )


def _out(provider: ProviderName, enabled: bool, conn: ProviderConnection | None) -> ConnectionOut:
    if conn is None:
        return ConnectionOut(
            provider=provider,
            enabled=enabled,
            status="not_connected",
            connected_at=None,
            last_sync_at=None,
            last_error_code=None,
        )
    status: ConnectionStatus = (
        "active"
        if conn.status == STATUS_ACTIVE
        else "revoked"
        if conn.status == STATUS_REVOKED
        else "error"
    )
    code: ConnectionErrorCode | None = (
        conn.last_error_code  # type: ignore[assignment]
        if conn.last_error_code in _ERROR_CODES
        else None
    )
    return ConnectionOut(
        provider=provider,
        enabled=enabled,
        status=status,
        connected_at=conn.connected_at,
        last_sync_at=conn.last_sync_at,
        last_error_code=code,
    )


def _adapter(registry: ProviderRegistry, provider: ProviderName) -> AnyProvider:
    adapter = registry.get(provider)
    if adapter is None or not adapter.enabled:
        raise errors.provider_disabled()
    return adapter


class ConnectionTokens:
    """A connection's access token for adapter calls (`app.integrations.base.TokenSource`).

    Refreshes when the token expires within `REFRESH_MARGIN`, and on demand after a `401`.
    WHOOP (and possibly Garmin) rotate refresh tokens and invalidate the old one, so a refresh
    locks the connection
    row (`FOR UPDATE` on Postgres), re-reads it and refreshes only when nobody else just did;
    the new tokens are committed at once (the old refresh token is already dead). A row that
    vanished meanwhile (disconnect) raises `ConnectionGoneError`."""

    def __init__(
        self,
        db: Session,
        conn: ProviderConnection,
        adapter: AnyProvider,
        registry: ProviderRegistry,
        now: dt.datetime,
    ) -> None:
        self._db = db
        self._conn = conn
        self._adapter = adapter
        self._cipher = registry.cipher
        self._now = now

    def __repr__(self) -> str:
        return f"ConnectionTokens(connection_id={self._conn.id!s})"

    def access_token(self) -> str:
        conn = self._conn
        if conn.access_token_enc is None:
            raise ProviderAuthError()
        expires = conn.token_expires_at
        if expires is not None and expires - REFRESH_MARGIN <= self._now:
            return self._refresh(seen=conn.access_token_enc)
        return self._cipher.decrypt(conn.access_token_enc)

    def refreshed_access_token(self) -> str:
        return self._refresh(seen=self._conn.access_token_enc, force=True)

    def _refresh(self, *, seen: str | None, force: bool = False) -> str:
        db = self._db
        conn = db.scalar(
            select(ProviderConnection)
            .where(ProviderConnection.id == self._conn.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if conn is None:
            # Disconnected while this request ran: the athlete's own action, not a provider
            # failure (callers answer `not_connected` / store nothing).
            db.rollback()
            raise ConnectionGoneError()
        fresh = (
            conn.access_token_enc is not None
            and conn.access_token_enc != seen
            and (
                conn.token_expires_at is None or conn.token_expires_at - REFRESH_MARGIN > self._now
            )
        )
        if fresh and conn.access_token_enc is not None:
            token = self._cipher.decrypt(conn.access_token_enc)
            db.commit()  # someone else refreshed while we waited for the lock
            return token
        if conn.refresh_token_enc is None:
            db.rollback()
            raise ProviderAuthError()
        try:
            refresh_token = self._cipher.decrypt(conn.refresh_token_enc)
            tokens = self._adapter.refresh(refresh_token, now=self._now)
        except BaseException:
            db.rollback()
            raise
        _store_tokens(conn, tokens, self._cipher.encrypt, keep_refresh=True)
        db.commit()
        logger.info(
            "provider token refreshed connection_id=%s provider=%s forced=%s",
            conn.id,
            conn.provider,
            force,
        )
        return tokens.access_token


class _StaticTokens:
    """The tokens of a fresh exchange, before the connection row exists."""

    def __init__(self, tokens: TokenSet) -> None:
        self._tokens = tokens

    def __repr__(self) -> str:
        return "_StaticTokens()"

    def access_token(self) -> str:
        return self._tokens.access_token

    def refreshed_access_token(self) -> str:
        raise ProviderAuthError()


def _store_tokens(
    conn: ProviderConnection,
    tokens: TokenSet,
    encrypt: Callable[[str], str],
    *,
    keep_refresh: bool,
) -> None:
    conn.access_token_enc = encrypt(tokens.access_token)
    if tokens.refresh_token is not None:
        conn.refresh_token_enc = encrypt(tokens.refresh_token)
    elif not keep_refresh:
        conn.refresh_token_enc = None
    conn.token_expires_at = tokens.expires_at
    conn.scopes = tokens.scopes


def _record_success(db: Session, conn: ProviderConnection, now: dt.datetime) -> None:
    conn.last_sync_at = now
    conn.last_error_code = None
    conn.auth_failures = 0
    conn.updated_at = now
    db.commit()


def _record_ok(db: Session, conn: ProviderConnection, now: dt.datetime) -> None:
    """A provider call succeeded without new data (Garmin: backfill requested, permissions
    read): clear the error state, keep `last_sync_at` (the time data last arrived)."""
    conn.last_error_code = None
    conn.auth_failures = 0
    conn.updated_at = now
    db.commit()


def _record_failure(
    db: Session, connection_id: uuid.UUID, exc: BaseException, now: dt.datetime
) -> str:
    """Store why a provider call failed (a code, never a message) and return the code.
    Authorization failures count; the third in a row (or an unreadable token) sets `error`."""
    db.rollback()
    conn = db.get(ProviderConnection, connection_id, populate_existing=True)
    if isinstance(exc, TokenUnreadableError):
        code = "token_unreadable"
    elif isinstance(exc, ProviderAuthError):
        code = "auth_failed"
    elif isinstance(exc, ProviderUnavailableError):
        code = "provider_unavailable"
    else:
        code = "invalid_response"
    if conn is None:
        return code
    if code == "token_unreadable":
        conn.status = STATUS_ERROR
    elif code == "auth_failed":
        conn.auth_failures += 1
        if conn.auth_failures >= AUTH_FAILURES_BEFORE_ERROR:
            conn.status = STATUS_ERROR
            code = "reauthorize"
    conn.last_error_code = code
    conn.updated_at = now
    db.commit()
    logger.info(
        "provider call failed connection_id=%s provider=%s code=%s auth_failures=%d status=%s",
        conn.id,
        conn.provider,
        code,
        conn.auth_failures,
        conn.status,
    )
    return code


def _sync_window(
    db: Session,
    athlete: Athlete,
    conn: ProviderConnection,
    adapter: WhoopProvider,
    registry: ProviderRegistry,
    settings: Settings,
    now: dt.datetime,
    *,
    start: dt.datetime,
    kind: str,
    include_workouts: bool = True,
    include_recovery: bool = True,
    budget: FetchBudget | None = None,
) -> tuple[ImportResult, bool]:
    """Fetch [start, now + 1 day) from the provider (all network first), then store it in one
    transaction and mark the connection synced. Returns the result and whether the whole window
    was fetched: when the `budget` ran out, what was fetched is stored, the error state is
    cleared but `last_sync_at` is not advanced (the next sync or the daily job fetches the
    rest). Provider errors propagate to the caller; `ConnectionGoneError` when the connection
    was deleted or deactivated meanwhile."""
    connection_id = conn.id
    tokens = ConnectionTokens(db, conn, adapter, registry, now)
    not_before, not_after = import_window(now, settings)
    data = adapter.fetch_window(
        tokens,
        start=max(start, not_before),
        end=now + FETCH_END_MARGIN,
        not_before=not_before,
        not_after=not_after,
        include_workouts=include_workouts,
        include_recovery=include_recovery,
        fallback_tz=ZoneInfo(athlete.timezone),
        budget=budget,
    )
    result = store_import(
        db,
        athlete,
        SourceApp(adapter.name),
        kind,
        data.workouts,
        data.recovery,
        data.skipped,
        ProviderStoreOptions(
            refresh_unreviewed=True,
            replace_window=data.recovery_window,
            complete=data.complete,
            connection_id=connection_id,
        ),
    )
    stored = db.get(ProviderConnection, connection_id)
    if stored is not None:
        if data.budget_exhausted:
            _record_ok(db, stored, now)
            logger.info(
                "provider fetch incomplete connection_id=%s kind=%s reason=budget",
                connection_id,
                kind,
            )
        else:
            _record_success(db, stored, now)
    return result, not data.budget_exhausted


def _request_budget(adapter: AnyProvider, settings: Settings) -> FetchBudget:
    """The time budget of a fetch made inside an HTTP request (docs/INTEGRATIONS.md
    section 6)."""
    return adapter.http.budget(settings.integration_request_budget_seconds)


def sync_since(conn: ProviderConnection, settings: Settings, now: dt.datetime) -> dt.datetime:
    """Where a sync starts: `SYNC_OVERLAP` before the last successful sync, or the backfill
    window when the connection never completed one."""
    if conn.last_sync_at is not None:
        return conn.last_sync_at - SYNC_OVERLAP
    return now - dt.timedelta(days=settings.integration_backfill_days)


# --- listing ----------------------------------------------------------------------------------


def list_connections(
    db: Session, athlete: Athlete, registry: ProviderRegistry, settings: Settings
) -> ConnectionsResponse:
    rows = {
        row.provider: row
        for row in db.scalars(
            select(ProviderConnection).where(ProviderConnection.athlete_id == athlete.id)
        )
    }
    return ConnectionsResponse(
        providers=[_out(name, registry.enabled(name), rows.get(name)) for name in PROVIDER_NAMES],
        backfill_days=settings.integration_backfill_days,
    )


# --- OAuth ------------------------------------------------------------------------------------


def start(
    db: Session,
    athlete: Athlete,
    provider: ProviderName,
    payload: ConnectionStartRequest,
    registry: ProviderRegistry,
    settings: Settings,
    limiter: DatabaseRateLimiter,
    now: dt.datetime,
) -> ConnectionStartResponse:
    adapter = _adapter(registry, provider)
    retry_after = limiter.consume(db, f"user:{athlete.user_id}")
    if retry_after is not None:
        raise errors.connection_rate_limited(retry_after)
    state = secrets.token_urlsafe(32)
    verifier = new_code_verifier() if adapter.uses_pkce else None
    db.add(
        OAuthState(
            state_hash=state_hash(state),
            athlete_id=athlete.id,
            provider=provider,
            code_verifier_enc=(
                registry.cipher.encrypt(verifier) if verifier is not None else None
            ),  # PKCE (Garmin): only the S256 challenge leaves the server before the exchange
            redirect_after=payload.return_to,
            expires_at=now + STATE_TTL,
        )
    )
    db.commit()
    logger.info("connection started athlete_id=%s provider=%s", athlete.id, provider)
    return ConnectionStartResponse(
        authorize_url=adapter.authorize_url(
            state=state,
            redirect_uri=redirect_uri(settings, provider),
            code_challenge=code_challenge(verifier) if verifier is not None else None,
        )
    )


def _location(path: str, provider: ProviderName, error: CallbackError | None) -> str:
    if error is None:
        return f"{path}?connected={provider}"
    return f"{path}?error={error}&provider={provider}"


def _consume_state(
    db: Session, athlete: Athlete, provider: ProviderName, state: str | None, now: dt.datetime
) -> OAuthState | None:
    """The state row if it is valid for this athlete and provider, marked used atomically
    (a second or concurrent use gets None)."""
    if not state or len(state) > 256:
        return None
    row = db.scalar(select(OAuthState).where(OAuthState.state_hash == state_hash(state)))
    if (
        row is None
        or row.used_at is not None
        or row.expires_at <= now
        or row.athlete_id != athlete.id
        or row.provider != provider
    ):
        return None
    claimed = db.execute(
        update(OAuthState)
        .where(OAuthState.id == row.id, OAuthState.used_at.is_(None))
        .values(used_at=now, updated_at=now)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if int(getattr(claimed, "rowcount", 0) or 0) != 1:
        return None
    return row


def callback(
    db: Session,
    athlete: Athlete | None,
    provider: ProviderName,
    *,
    code: str | None,
    state: str | None,
    error: str | None,
    registry: ProviderRegistry,
    settings: Settings,
    now: dt.datetime,
) -> str:
    """Finish a connect flow and return the redirect location (docs/INTEGRATIONS.md section 3)."""
    default = "/you/connections"
    if athlete is None:
        return _location(default, provider, "not_signed_in")
    row = _consume_state(db, athlete, provider, state, now)
    if row is None:
        logger.info("connection callback refused athlete_id=%s reason=state", athlete.id)
        return _location(default, provider, "invalid_state")
    back = row.redirect_after
    adapter = registry.get(provider)
    if adapter is None or not adapter.enabled:
        return _location(back, provider, "provider_disabled")
    if error is not None:
        logger.info("connection declined athlete_id=%s provider=%s", athlete.id, provider)
        return _location(back, provider, "access_denied")
    if not code or len(code) > 2048:
        return _location(back, provider, "exchange_failed")
    verifier: str | None = None
    if adapter.uses_pkce:
        try:
            verifier = (
                registry.cipher.decrypt(row.code_verifier_enc)
                if row.code_verifier_enc is not None
                else None
            )
        except TokenUnreadableError:
            verifier = None
        if verifier is None:
            return _location(back, provider, "exchange_failed")
    # One time budget for every provider call of this request (launch final L4): the code
    # exchange, the user-id lookup, the old account's revocation and the backfill, so the whole
    # callback ends well before the proxy's timeout however slow the provider is.
    budget = _request_budget(adapter, settings)
    try:
        tokens = adapter.exchange_code(
            code=code,
            redirect_uri=redirect_uri(settings, provider),
            code_verifier=verifier,
            now=now,
            budget=budget,
        )
        external_id = adapter.fetch_user_id(_StaticTokens(tokens), budget=budget)
    except (ProviderUnavailableError, BudgetExhaustedError):
        logger.info(
            "connection exchange unavailable athlete_id=%s provider=%s", athlete.id, provider
        )
        return _location(back, provider, "provider_unavailable")
    except ProviderError:
        logger.info("connection exchange failed athlete_id=%s provider=%s", athlete.id, provider)
        return _location(back, provider, "exchange_failed")

    conn = _connection(db, athlete.id, provider)
    previous = _previous_account(conn, external_id, registry)
    if conn is None:
        conn = ProviderConnection(athlete_id=athlete.id, provider=provider)
        db.add(conn)
    conn.external_user_id = external_id
    _store_tokens(conn, tokens, registry.cipher.encrypt, keep_refresh=False)
    conn.status = STATUS_ACTIVE
    conn.connected_at = now
    conn.last_error_code = None
    conn.auth_failures = 0
    conn.updated_at = now
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.info(
            "connection refused athlete_id=%s provider=%s reason=in_use", athlete.id, provider
        )
        # The new tokens are simply dropped. Never revoke them: a provider revocation is
        # account-wide (WHOOP `DELETE /v2/user/access`, Garmin deregistration) and would end
        # the other athlete's working connection to the same account.
        return _location(back, provider, "account_in_use")
    if previous is not None:
        _revoke_previous_account(db, adapter, provider, previous, budget)
    logger.info(
        "connection created athlete_id=%s provider=%s connection_id=%s",
        athlete.id,
        provider,
        conn.id,
    )

    connection_id = conn.id
    backfill_start = now - dt.timedelta(days=settings.integration_backfill_days)
    try:
        if isinstance(adapter, GarminProvider):
            _garmin_backfill(db, conn, adapter, registry, now, start=backfill_start, budget=budget)
        else:
            _sync_window(
                db,
                athlete,
                conn,
                adapter,
                registry,
                settings,
                now,
                start=backfill_start,
                kind="backfill",
                budget=budget,
            )
    except ConnectionGoneError:
        pass  # disconnected while the backfill ran: nothing stored
    except BudgetExhaustedError:
        # Not a provider failure: the connection stays healthy. WHOOP's daily reconciliation
        # pull fetches the window; a Garmin athlete can run a sync (a backfill request).
        db.rollback()
        logger.info(
            "connection backfill incomplete connection_id=%s provider=%s reason=budget",
            connection_id,
            provider,
        )
    except (ProviderError, TokenUnreadableError) as exc:
        _record_failure(db, connection_id, exc, now)
    return _location(back, provider, None)


# --- Garmin: permissions and backfill (docs/INTEGRATIONS.md section 12) -----------------------


def apply_garmin_permissions(
    db: Session,
    conn: ProviderConnection,
    adapter: GarminProvider,
    granted: frozenset[str],
    now: dt.datetime,
) -> bool:
    """Apply the user's current Garmin permissions to the connection (no commit). A required
    permission missing -> `error` / `permissions_missing` (nothing more is stored until the
    athlete grants it again or reconnects). All present again -> a connection that is in
    `error` only because of permissions (`permissions_missing`) becomes `active`, unless
    another athlete's connection is active for the same Garmin user. Returns True when the required
    permissions are all granted."""
    missing = adapter.missing_permissions(granted)
    if missing:
        if conn.status != STATUS_REVOKED:
            conn.status = STATUS_ERROR
            conn.last_error_code = "permissions_missing"
            conn.updated_at = now
        logger.info("garmin permissions missing connection_id=%s missing=%d", conn.id, len(missing))
        return False
    if (
        conn.status == STATUS_ERROR
        and conn.last_error_code == "permissions_missing"
        and conn.access_token_enc is not None
    ):
        other = db.scalar(
            select(ProviderConnection.id).where(
                ProviderConnection.provider == conn.provider,
                ProviderConnection.external_user_id == conn.external_user_id,
                ProviderConnection.status == STATUS_ACTIVE,
                ProviderConnection.id != conn.id,
            )
        )
        if other is None:
            conn.status = STATUS_ACTIVE
            conn.last_error_code = None
            conn.updated_at = now
            logger.info("garmin permissions restored connection_id=%s", conn.id)
    return True


def _garmin_check_permissions(
    db: Session,
    conn: ProviderConnection,
    adapter: GarminProvider,
    registry: ProviderRegistry,
    now: dt.datetime,
    budget: FetchBudget | None = None,
) -> bool:
    """Read the user's permissions (refreshing the token when needed) and apply them; commits.
    Provider errors propagate."""
    tokens = ConnectionTokens(db, conn, adapter, registry, now)
    granted = adapter.fetch_permissions(tokens, budget=budget)
    stored = db.get(ProviderConnection, conn.id)
    if stored is None:
        return False
    ok = apply_garmin_permissions(db, stored, adapter, granted, now)
    if ok:
        stored.auth_failures = 0
        if stored.status == STATUS_ACTIVE:
            stored.last_error_code = None
    db.commit()
    return ok


def _garmin_backfill(
    db: Session,
    conn: ProviderConnection,
    adapter: GarminProvider,
    registry: ProviderRegistry,
    now: dt.datetime,
    *,
    start: dt.datetime,
    budget: FetchBudget | None = None,
) -> bool:
    """Check permissions, then ask Garmin to send [start, now) (asynchronous: the data arrives
    as push / ping notifications). False when a required permission is missing (nothing is
    requested). With a `budget`, `BudgetExhaustedError` propagates once it runs out."""
    if not _garmin_check_permissions(db, conn, adapter, registry, now, budget):
        return False
    stored = db.get(ProviderConnection, conn.id)
    if stored is None:
        return False
    requests = adapter.request_backfill(
        ConnectionTokens(db, stored, adapter, registry, now), start=start, end=now, budget=budget
    )
    stored = db.get(ProviderConnection, conn.id)
    if stored is not None:
        _record_ok(db, stored, now)
    logger.info("garmin backfill requested connection_id=%s requests=%d", conn.id, requests)
    return True


# --- sync and disconnect ----------------------------------------------------------------------


def sync(
    db: Session,
    athlete: Athlete,
    provider: ProviderName,
    registry: ProviderRegistry,
    settings: Settings,
    limiter: DatabaseRateLimiter,
    now: dt.datetime,
) -> ConnectionSyncResponse:
    adapter = _adapter(registry, provider)
    conn = _connection(db, athlete.id, provider)
    if conn is None:
        raise errors.not_connected()
    if conn.status != STATUS_ACTIVE:
        raise errors.reconnect_required()
    connection_id = conn.id
    retry_after = limiter.consume(db, f"user:{athlete.user_id}")
    if retry_after is not None:
        raise errors.connection_rate_limited(retry_after)
    since = sync_since(conn, settings, now)
    try:
        if isinstance(adapter, GarminProvider):
            # Garmin pushes data to us: a sync asks for a backfill of the window (it arrives
            # as notifications shortly after); nothing is stored by this request itself.
            start_at = max(since, import_window(now, settings)[0])
            if not _garmin_backfill(db, conn, adapter, registry, now, start=start_at):
                raise errors.reconnect_required()
            stored = _connection(db, athlete.id, provider)
            return ConnectionSyncResponse(
                connection=_out(provider, True, stored),
                counts=ImportCounts(
                    workouts_new=0,
                    workouts_existing=0,
                    recovery_days=0,
                    recovery_existing=0,
                    skipped=0,
                ),
            )
        result, complete = _sync_window(
            db,
            athlete,
            conn,
            adapter,
            registry,
            settings,
            now,
            start=since,
            kind="sync",
            budget=_request_budget(adapter, settings),
        )
    except ConnectionGoneError:
        raise errors.not_connected() from None
    except (ProviderError, TokenUnreadableError) as exc:
        code = _record_failure(db, connection_id, exc, now)
        if code == "provider_unavailable":
            raise errors.provider_unavailable() from None
        if code in ("reauthorize", "token_unreadable"):
            raise errors.reconnect_required() from None
        raise errors.provider_unavailable() from None
    stored = _connection(db, athlete.id, provider)
    return ConnectionSyncResponse(
        connection=_out(provider, True, stored), counts=result.counts, complete=complete
    )


def _revoke_quietly(
    db: Session,
    conn: ProviderConnection,
    registry: ProviderRegistry,
    now: dt.datetime,
) -> bool:
    """Best-effort revocation at the provider; True when the provider confirmed it. Skipped
    when another athlete's `active` connection uses the same provider account (a revocation
    is account-wide). Never raises: disconnect and account deletion must not depend on the
    provider (any error is logged by class name only)."""
    connection_id, provider = conn.id, conn.provider
    adapter = registry.get(provider)  # type: ignore[arg-type]
    if adapter is None or not adapter.enabled or conn.access_token_enc is None:
        return False
    if _held_elsewhere(db, provider, conn.external_user_id, exclude=connection_id):
        logger.info(
            "provider revoke skipped connection_id=%s provider=%s reason=account_in_use",
            connection_id,
            provider,
        )
        return False
    try:
        adapter.revoke(ConnectionTokens(db, conn, adapter, registry, now))
    except Exception as exc:
        db.rollback()
        logger.info(
            "provider revoke failed connection_id=%s provider=%s code=%s error=%s",
            connection_id,
            provider,
            getattr(exc, "code", "unexpected"),
            type(exc).__name__,
        )
        return False
    return True


def _held_elsewhere(db: Session, provider: str, external_id: str, *, exclude: uuid.UUID) -> bool:
    """True when another connection (another athlete's) is `active` for this provider account."""
    return (
        db.scalar(
            select(ProviderConnection.id).where(
                ProviderConnection.provider == provider,
                ProviderConnection.external_user_id == external_id,
                ProviderConnection.status == STATUS_ACTIVE,
                ProviderConnection.id != exclude,
            )
        )
        is not None
    )


def _previous_account(
    conn: ProviderConnection | None, external_id: str, registry: ProviderRegistry
) -> tuple[uuid.UUID, str, TokenSet] | None:
    """When a reconnect brings a *different* provider account: the old account's id and its
    last access token (decrypted now, before the row is overwritten), else None."""
    if conn is None or conn.access_token_enc is None or conn.external_user_id == external_id:
        return None
    try:
        access = registry.cipher.decrypt(conn.access_token_enc)
    except TokenUnreadableError:
        return None
    return conn.id, conn.external_user_id, TokenSet(access, None, None, "")


def _revoke_previous_account(
    db: Session,
    adapter: AnyProvider,
    provider: ProviderName,
    previous: tuple[uuid.UUID, str, TokenSet],
    budget: FetchBudget | None = None,
) -> None:
    """Reconnect with a different account: end the old account's access at the provider,
    best effort (its last access token; no refresh), unless another athlete's connection is
    active for it. Data imported from the old account stays under the same source."""
    connection_id, old_external, tokens = previous
    if _held_elsewhere(db, provider, old_external, exclude=connection_id):
        return
    try:
        adapter.revoke(_StaticTokens(tokens), budget=budget)
    except Exception as exc:
        logger.info(
            "previous account revoke failed connection_id=%s provider=%s error=%s",
            connection_id,
            provider,
            type(exc).__name__,
        )


def delete_source_data(db: Session, athlete_id: uuid.UUID, source_app: str) -> dict[str, int]:
    """Delete one source's imported data that the athlete has not built on: `unreviewed`,
    `ignored` and orphaned workouts (linked/added with their session deleted), every recovery
    value and the source's import records and import jobs. Linked/added workouts stay. No
    commit."""
    unreviewed_or_ignored = WearableWorkout.status.in_(
        (WorkoutStatus.UNREVIEWED.value, WorkoutStatus.IGNORED.value)
    )
    orphaned = or_(
        (WearableWorkout.status == WorkoutStatus.LINKED.value)
        & WearableWorkout.linked_session_id.is_(None),
        (WearableWorkout.status == WorkoutStatus.ADDED.value)
        & WearableWorkout.created_session_id.is_(None),
    )
    workouts = db.execute(
        delete(WearableWorkout)
        .where(
            WearableWorkout.athlete_id == athlete_id,
            WearableWorkout.source_app == source_app,
            or_(unreviewed_or_ignored, orphaned),
        )
        .execution_options(synchronize_session=False)
    )
    recovery = db.execute(
        delete(RecoveryMetricRow)
        .where(
            RecoveryMetricRow.athlete_id == athlete_id,
            RecoveryMetricRow.source_app == source_app,
        )
        .execution_options(synchronize_session=False)
    )
    db.execute(
        delete(ImportJob)
        .where(ImportJob.athlete_id == athlete_id, ImportJob.source_app == source_app)
        .execution_options(synchronize_session=False)
    )
    batches = db.execute(
        delete(ImportBatch)
        .where(ImportBatch.athlete_id == athlete_id, ImportBatch.source_app == source_app)
        .execution_options(synchronize_session=False)
    )
    return {
        "workouts": int(getattr(workouts, "rowcount", 0) or 0),
        "recovery": int(getattr(recovery, "rowcount", 0) or 0),
        "batches": int(getattr(batches, "rowcount", 0) or 0),
    }


def disconnect(
    db: Session,
    athlete: Athlete,
    provider: ProviderName,
    *,
    delete_data: bool,
    registry: ProviderRegistry,
    now: dt.datetime,
) -> None:
    """Revoke at the provider (best effort), delete the connection and its tokens, and with
    `delete_data` the source's data the athlete has not built on. Idempotent."""
    conn = _connection(db, athlete.id, provider)
    had_connection = conn is not None
    revoked = False
    if conn is not None:
        connection_id = conn.id
        revoked = _revoke_quietly(db, conn, registry, now)
        # The same row lock a provider store takes (`ProviderStoreOptions.connection_id`): a
        # store in flight finishes first (its rows are then deleted below), a later one finds
        # no connection and stores nothing.
        db.execute(
            select(ProviderConnection.id)
            .where(ProviderConnection.id == connection_id)
            .with_for_update()
        )
        db.execute(
            delete(ProviderConnection)
            .where(ProviderConnection.id == connection_id)
            .execution_options(synchronize_session=False)
        )
    counts = delete_source_data(db, athlete.id, provider) if delete_data else {}
    db.commit()
    db.expire_all()
    logger.info(
        "connection removed athlete_id=%s provider=%s had_connection=%s revoked=%s "
        "delete_data=%s workouts=%d recovery=%d",
        athlete.id,
        provider,
        had_connection,
        revoked,
        delete_data,
        counts.get("workouts", 0),
        counts.get("recovery", 0),
    )


def revoke_all_for_athlete(
    db: Session, athlete_id: uuid.UUID, registry: ProviderRegistry, now: dt.datetime
) -> int:
    """Account deletion: revoke every connection at its provider, best effort (the rows go
    with the account's cascade). Returns how many the providers confirmed."""
    connections = list(
        db.scalars(select(ProviderConnection).where(ProviderConnection.athlete_id == athlete_id))
    )
    return sum(1 for conn in connections if _revoke_quietly(db, conn, registry, now))


# --- webhooks ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class WhoopResync:
    """A recovery resync a sleep / recovery webhook asked for, run after the `204`
    (`run_whoop_resync`, a background task with its own session)."""

    connection_id: uuid.UUID
    external_user_id: str
    sleep_id: str | None
    """`*.updated` events: the sleep whose wake-up date widens the window, else None."""


@dataclass(frozen=True)
class WhoopWebhookResult:
    outcome: str
    """For the log: `ignored`, `stored`, `deleted`, `flagged`, `deferred` or `failed`."""
    resync: WhoopResync | None = None


def handle_whoop_webhook(
    db: Session,
    *,
    body: bytes,
    signature: str | None,
    timestamp: str | None,
    registry: ProviderRegistry,
    settings: Settings,
    now: dt.datetime,
) -> WhoopWebhookResult:
    """Verify, route and apply one WHOOP webhook (docs/INTEGRATIONS.md section 5). Workout
    events are applied now (one call at most); sleep and recovery events return a
    `WhoopResync` for the caller to run after answering (a 7-day fetch can take a while)."""
    adapter = registry.whoop
    secret = adapter.webhook_secret
    if not adapter.enabled or secret is None:
        raise errors.invalid_signature()
    if len(body) > WEBHOOK_MAX_BYTES:
        raise errors.payload_too_large()
    try:
        verify_webhook(secret=secret, body=body, signature=signature, timestamp=timestamp, now=now)
    except WebhookSignatureError:
        logger.info("whoop webhook refused reason=signature")
        raise errors.invalid_signature() from None
    try:
        event = WhoopWebhookEvent.model_validate_json(body)
    except ValidationError:
        raise errors.invalid_webhook() from None
    conn = db.scalar(
        select(ProviderConnection).where(
            ProviderConnection.provider == "whoop",
            ProviderConnection.external_user_id == str(event.user_id),
            ProviderConnection.status == STATUS_ACTIVE,
        )
    )
    if conn is None:
        logger.info("whoop webhook ignored reason=unknown_user type=%s", event.type[:32])
        return WhoopWebhookResult("ignored")
    athlete = db.get(Athlete, conn.athlete_id)
    if athlete is None:
        return WhoopWebhookResult("ignored")
    record_id = str(event.id).lower()
    connection_id = conn.id
    result = WhoopWebhookResult("ignored")
    try:
        if event.type == "workout.updated":
            result = WhoopWebhookResult(
                _webhook_workout_updated(
                    db, athlete, conn, adapter, registry, settings, now, record_id
                )
            )
        elif event.type == "workout.deleted":
            result = WhoopWebhookResult(_webhook_workout_deleted(db, athlete, record_id, now))
        elif event.type in (
            "sleep.updated",
            "sleep.deleted",
            "recovery.updated",
            "recovery.deleted",
        ):
            result = WhoopWebhookResult(
                "deferred",
                WhoopResync(
                    connection_id=connection_id,
                    external_user_id=conn.external_user_id,
                    sleep_id=record_id if event.type.endswith(".updated") else None,
                ),
            )
    except ConnectionGoneError:
        result = WhoopWebhookResult("ignored")  # disconnected meanwhile: nothing stored
    except (ProviderError, TokenUnreadableError) as exc:
        _record_failure(db, connection_id, exc, now)
        result = WhoopWebhookResult("failed")
    logger.info(
        "whoop webhook handled connection_id=%s type=%s outcome=%s",
        connection_id,
        event.type[:32],
        result.outcome,
    )
    return result


def run_whoop_resync(
    db: Session,
    job: WhoopResync,
    *,
    registry: ProviderRegistry,
    settings: Settings,
    now: dt.datetime,
) -> str:
    """Re-fetch the last `WEBHOOK_RECOVERY_WINDOW` of recovery values (from the day before the
    updated sleep's wake-up date when that is earlier). Runs after the webhook's `204`; the
    connection is re-read and must still be the same `active` WHOOP account. Never raises:
    a provider failure is recorded on the connection. Returns the outcome for the log."""
    adapter = registry.whoop
    outcome = "ignored"
    conn = db.get(ProviderConnection, job.connection_id, populate_existing=True)
    if (
        not adapter.enabled
        or conn is None
        or conn.provider != "whoop"
        or conn.status != STATUS_ACTIVE
        or conn.external_user_id != job.external_user_id
    ):
        logger.info("whoop resync skipped connection_id=%s", job.connection_id)
        return outcome
    athlete = db.get(Athlete, conn.athlete_id)
    if athlete is None:
        return outcome
    try:
        since = now - WEBHOOK_RECOVERY_WINDOW
        if job.sleep_id is not None:
            tokens = ConnectionTokens(db, conn, adapter, registry, now)
            woke = adapter.sleep_wake_date_by_id(tokens, job.sleep_id, ZoneInfo(athlete.timezone))
            if woke is not None:
                day_start = dt.datetime.combine(woke, dt.time(), tzinfo=dt.UTC)
                since = min(since, day_start - dt.timedelta(days=1))
        _sync_window(
            db,
            athlete,
            conn,
            adapter,
            registry,
            settings,
            now,
            start=since,
            kind="webhook",
            include_workouts=False,
        )
        outcome = "resynced"
    except ConnectionGoneError:
        db.rollback()  # disconnected meanwhile: nothing stored
    except (ProviderError, TokenUnreadableError) as exc:
        _record_failure(db, job.connection_id, exc, now)
        outcome = "failed"
    except Exception as exc:  # a background task: log the class only, never the error text
        db.rollback()
        logger.error(
            "whoop resync failed connection_id=%s error=%s", job.connection_id, type(exc).__name__
        )
        outcome = "failed"
    logger.info("whoop resync connection_id=%s outcome=%s", job.connection_id, outcome)
    return outcome


def _webhook_workout_updated(
    db: Session,
    athlete: Athlete,
    conn: ProviderConnection,
    adapter: WhoopProvider,
    registry: ProviderRegistry,
    settings: Settings,
    now: dt.datetime,
    record_id: str,
) -> str:
    connection_id = conn.id
    not_before, not_after = import_window(now, settings)
    tokens = ConnectionTokens(db, conn, adapter, registry, now)
    workout = adapter.fetch_workout(tokens, record_id, not_before=not_before, not_after=not_after)
    if workout is None:
        return "ignored"  # not scored yet, gone, or outside the import window
    store_import(
        db,
        athlete,
        SourceApp.WHOOP,
        "webhook",
        [workout],
        [],
        0,
        ProviderStoreOptions(refresh_unreviewed=True, connection_id=connection_id),
    )
    stored = db.get(ProviderConnection, connection_id)
    if stored is not None:
        _record_success(db, stored, now)
    return "stored"


def _webhook_workout_deleted(
    db: Session, athlete: Athlete, record_id: str, now: dt.datetime
) -> str:
    """Delete the stored workout unless the athlete built on it (linked / added: kept and
    flagged with `source_deleted_at`)."""
    row = db.scalar(
        select(WearableWorkout)
        .where(
            WearableWorkout.athlete_id == athlete.id,
            WearableWorkout.source_app == SourceApp.WHOOP.value,
            WearableWorkout.source_key == record_id,
        )
        .with_for_update()
    )
    if row is None:
        return "ignored"
    in_use = (row.status == WorkoutStatus.LINKED.value and row.linked_session_id is not None) or (
        row.status == WorkoutStatus.ADDED.value and row.created_session_id is not None
    )
    if in_use:
        if row.source_deleted_at is None:
            row.source_deleted_at = now
            row.updated_at = now
        db.commit()
        return "flagged"
    db.delete(row)
    db.commit()
    return "deleted"


# --- daily job --------------------------------------------------------------------------------


def reconcile_connections(
    session_factory: SessionFactory,
    registry: ProviderRegistry,
    settings: Settings,
    now: dt.datetime,
    *,
    dry_run: bool = False,
) -> int:
    """The daily job's reconciliation: for every `active` WHOOP connection the last 3 days, or
    from its sync start (`sync_since`) when that is earlier, so a fetch cut short by a request's
    time budget is finished here; for Garmin (push model, no pull) a token refresh when due and
    a permissions check, also for connections in `error` only because of `permissions_missing`
    (tokens kept), so a re-grant in Garmin Connect restores them. Each connection in its own
    session; a failure is recorded on that connection and the others still run. Returns the
    number synced (with `dry_run`, the number that would be attempted; no network, nothing
    changes)."""
    enabled = [name for name in PROVIDER_NAMES if registry.enabled(name)]
    if not enabled:
        return 0
    with session_factory() as db:
        ids = list(
            db.scalars(
                select(ProviderConnection.id).where(
                    ProviderConnection.provider.in_(enabled),
                    or_(
                        ProviderConnection.status == STATUS_ACTIVE,
                        _permissions_missing_condition(),
                    ),
                )
            )
        )
    if dry_run:
        return len(ids)
    synced = 0
    for connection_id in ids:
        with session_factory() as db:
            conn = db.get(ProviderConnection, connection_id)
            if conn is None:
                continue
            athlete = db.get(Athlete, conn.athlete_id)
            adapter = registry.get(conn.provider)  # type: ignore[arg-type]
            if athlete is None or adapter is None:
                continue
            waiting_for_permissions = isinstance(adapter, GarminProvider) and _permissions_missing(
                conn
            )
            if conn.status != STATUS_ACTIVE and not waiting_for_permissions:
                continue
            try:
                if isinstance(adapter, GarminProvider):
                    # Push model: no pull. Keep the token fresh and the permissions current.
                    if _garmin_check_permissions(db, conn, adapter, registry, now):
                        synced += 1
                    continue
                _sync_window(
                    db,
                    athlete,
                    conn,
                    adapter,
                    registry,
                    settings,
                    now,
                    start=min(now - RECONCILE_WINDOW, sync_since(conn, settings, now)),
                    kind="daily",
                )
                synced += 1
            except ConnectionGoneError:
                continue  # disconnected while it was being synced
            except (ProviderError, TokenUnreadableError) as exc:
                if waiting_for_permissions:
                    # Already `error` / `permissions_missing`: keep that state (the athlete's
                    # next step is still a re-grant) and check again tomorrow.
                    db.rollback()
                    logger.info(
                        "garmin permissions recheck failed connection_id=%s code=%s",
                        connection_id,
                        getattr(exc, "code", "token_unreadable"),
                    )
                    continue
                _record_failure(db, connection_id, exc, now)
            except Exception as exc:
                db.rollback()
                logger.error(
                    "provider reconciliation failed connection_id=%s error=%s",
                    connection_id,
                    type(exc).__name__,
                )
    return synced


def _permissions_missing_condition() -> ColumnElement[bool]:
    """A Garmin connection in `error` only because a required permission was withdrawn, with
    its tokens kept (a re-grant restores it without a reconnect)."""
    return and_(
        ProviderConnection.provider == "garmin",
        ProviderConnection.status == STATUS_ERROR,
        ProviderConnection.last_error_code == "permissions_missing",
        ProviderConnection.access_token_enc.is_not(None),
    )


def _permissions_missing(conn: ProviderConnection) -> bool:
    return (
        conn.provider == "garmin"
        and conn.status == STATUS_ERROR
        and conn.last_error_code == "permissions_missing"
        and conn.access_token_enc is not None
    )


def prune_oauth_states(db: Session, now: dt.datetime, *, dry_run: bool = False) -> int:
    """Delete OAuth states that have expired (used or not). Returns the count."""
    condition = OAuthState.expires_at <= now
    if dry_run:
        return len(list(db.scalars(select(OAuthState.id).where(condition))))
    result = db.execute(delete(OAuthState).where(condition))
    db.commit()
    return int(getattr(result, "rowcount", 0) or 0)


def webhook_headers(headers: Mapping[str, str]) -> tuple[str | None, str | None]:
    return headers.get("x-whoop-signature"), headers.get("x-whoop-signature-timestamp")
