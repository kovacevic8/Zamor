"""Garmin push / ping notifications (docs/INTEGRATIONS.md section 12.5).

`POST /api/v1/webhooks/garmin/{GARMIN_WEBHOOK_PATH_SECRET}` carries no cookie and no signature:
the secret path is its authentication (constant-time comparison; anything else is a `404`).
Every item's `userId` must map to a Garmin connection, else the item is ignored. The response
is `200` as soon as the body is read and the pushed summaries are stored; ping callback URLs are
fetched afterwards (`fetch_pings`, run as a background task by the route) and only when the URL
is on the configured Garmin API host over https (`safe_callback_url`, the SSRF guard).

Idempotent: activities are keyed by `summaryId` (`source_key`); a recovery value replaces the
stored value of the same metric and date. Deregistration -> `revoked` with the tokens deleted;
a permission change that removes a required permission -> `error` / `permissions_missing`.
Log lines carry connection ids, kinds and counts only: never Garmin user ids, URLs, tokens or
bodies.
"""

import datetime as dt
import json
import logging
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.db.models import Athlete, ProviderConnection
from app.integrations.crypto import TokenUnreadableError
from app.integrations.garmin import (
    GarminProvider,
    MappedSummaries,
    SummaryType,
    map_summaries,
    parse_notification,
    safe_callback_url,
)
from app.integrations.http import ProviderError
from app.integrations.registry import ProviderRegistry
from app.schemas.imports import SourceApp
from app.services.connections import (
    STATUS_ACTIVE,
    STATUS_ERROR,
    STATUS_REVOKED,
    ConnectionTokens,
    _record_failure,
    _record_success,
    apply_garmin_permissions,
)
from app.services.imports import (
    ConnectionGoneError,
    NormalizedRecovery,
    NormalizedWorkout,
    ProviderStoreOptions,
    import_window,
    store_import,
)

logger = logging.getLogger(__name__)

WEBHOOK_MAX_BYTES = 2 * 1024 * 1024
"""Garmin batches summaries into one notification; the production proxy's default `/api` body
limit is 2 MiB (`API_MAX_BODY`), so a larger body never reaches us anyway."""
MAX_PINGS_PER_NOTIFICATION = 50
"""Ping callback URLs fetched per notification; the rest are ignored (logged as a count). A
backfill request or the athlete's sync re-requests a window if anything was missed."""


@dataclass(frozen=True)
class Ping:
    connection_id: uuid.UUID
    kind: SummaryType
    url: str


@dataclass
class NotificationResult:
    """What one notification did (counts only), and the pings left to fetch."""

    stored: int = 0
    ignored: int = 0
    revoked: int = 0
    permission_changes: int = 0
    refused_urls: int = 0
    pings: tuple[Ping, ...] = ()


def webhook_allowed(registry: ProviderRegistry, path_secret: str) -> bool:
    """True when Garmin is enabled and `path_secret` is the configured one (constant time)."""
    adapter = registry.garmin
    return adapter is not None and adapter.webhook_path_matches(path_secret)


def _garmin(registry: ProviderRegistry) -> GarminProvider:
    adapter = registry.garmin
    if adapter is None or not adapter.enabled:
        raise errors.not_found()
    return adapter


def _connections_of(db: Session, user_id: str, statuses: Sequence[str]) -> list[ProviderConnection]:
    return list(
        db.scalars(
            select(ProviderConnection).where(
                ProviderConnection.provider == "garmin",
                ProviderConnection.external_user_id == user_id,
                ProviderConnection.status.in_(tuple(statuses)),
            )
        )
    )


def _active(db: Session, user_id: str) -> ProviderConnection | None:
    """The one `active` connection of this Garmin user (unique per provider), else None."""
    return next(iter(_connections_of(db, user_id, (STATUS_ACTIVE,))), None)


def _window(
    athlete: Athlete, settings: Settings, now: dt.datetime
) -> tuple[dt.datetime, dt.datetime, dt.date, dt.date]:
    not_before, not_after = import_window(now, settings)
    tz = ZoneInfo(athlete.timezone)
    return not_before, not_after, not_before.astimezone(tz).date(), not_after.astimezone(tz).date()


def _store(
    db: Session,
    athlete: Athlete,
    conn_id: uuid.UUID,
    summaries: Mapping[SummaryType, Sequence[Mapping[str, Any]]],
    settings: Settings,
    now: dt.datetime,
) -> int:
    """Map and store one connection's summaries in one import; returns the items stored."""
    not_before, not_after, first, last = _window(athlete, settings, now)
    workouts: list[NormalizedWorkout] = []
    recovery: list[NormalizedRecovery] = []
    skipped = 0
    for kind, records in summaries.items():
        mapped: MappedSummaries = map_summaries(
            kind, records, not_before=not_before, not_after=not_after, first=first, last=last
        )
        workouts.extend(mapped.workouts)
        recovery.extend(mapped.recovery)
        skipped += mapped.skipped
    if not workouts and not recovery and not skipped:
        return 0
    try:
        store_import(
            db,
            athlete,
            SourceApp.GARMIN,
            "webhook",
            workouts,
            recovery,
            skipped,
            ProviderStoreOptions(refresh_unreviewed=True, connection_id=conn_id),
        )
    except ConnectionGoneError:
        return 0  # disconnected or deactivated meanwhile: nothing stored
    stored = db.get(ProviderConnection, conn_id)
    if stored is not None:
        _record_success(db, stored, now)
    return len(workouts) + len(recovery)


def handle_notification(
    db: Session,
    *,
    path_secret: str,
    body: bytes,
    registry: ProviderRegistry,
    settings: Settings,
    now: dt.datetime,
) -> NotificationResult:
    """Apply one push / ping notification: deregistrations, permission changes and pushed
    summaries now; the pings that passed the URL guard are returned for `fetch_pings`."""
    adapter = _garmin(registry)
    if not adapter.webhook_path_matches(path_secret):
        raise errors.not_found()
    if len(body) > WEBHOOK_MAX_BYTES:
        raise errors.payload_too_large()
    try:
        parsed = json.loads(body)
    except (ValueError, UnicodeDecodeError, RecursionError):
        # RecursionError: deeply nested arrays (well under the size limit) exhaust the parser.
        raise errors.invalid_webhook() from None
    note = parse_notification(parsed)
    if note is None:
        raise errors.invalid_webhook()
    result = NotificationResult(ignored=note.unreadable)

    for user_id in note.deregistrations:
        rows = _connections_of(db, user_id, (STATUS_ACTIVE, STATUS_ERROR))
        if not rows:
            result.ignored += 1
        for row in rows:
            row.status = STATUS_REVOKED
            row.access_token_enc = None
            row.refresh_token_enc = None
            row.token_expires_at = None
            row.last_error_code = None
            row.updated_at = now
            result.revoked += 1
            logger.info("garmin deregistration connection_id=%s", row.id)
        db.commit()

    for user_id, permissions in note.permission_changes:
        rows = _connections_of(db, user_id, (STATUS_ACTIVE, STATUS_ERROR))
        if not rows:
            result.ignored += 1
        for row in rows:
            apply_garmin_permissions(db, row, adapter, permissions, now)
            result.permission_changes += 1
        db.commit()

    for user_id, summaries in note.pushed.items():
        conn = _active(db, user_id)
        athlete = db.get(Athlete, conn.athlete_id) if conn is not None else None
        if conn is None or athlete is None:
            result.ignored += sum(len(records) for records in summaries.values())
            continue
        result.stored += _store(db, athlete, conn.id, summaries, settings, now)

    pings: list[Ping] = []
    for user_id, kind, url in note.pings:
        conn = _active(db, user_id)
        if conn is None:
            result.ignored += 1
            continue
        safe = safe_callback_url(url, adapter.endpoints.api_base_url, kind)
        if safe is None:
            result.refused_urls += 1
            continue
        if len(pings) >= MAX_PINGS_PER_NOTIFICATION:
            result.ignored += 1
            continue
        pings.append(Ping(conn.id, kind, safe))
    result.pings = tuple(pings)
    logger.info(
        "garmin notification handled stored=%d ignored=%d revoked=%d permission_changes=%d "
        "pings=%d refused_urls=%d",
        result.stored,
        result.ignored,
        result.revoked,
        result.permission_changes,
        len(pings),
        result.refused_urls,
    )
    return result


def fetch_pings(
    db: Session,
    pings: Sequence[Ping],
    *,
    registry: ProviderRegistry,
    settings: Settings,
    now: dt.datetime,
) -> int:
    """Fetch each ping's summaries with its connection's own token and store them. A failure
    is recorded on that connection (a code) and the others still run. Returns items stored."""
    adapter = registry.garmin
    if adapter is None or not adapter.enabled:
        return 0
    stored_items = 0
    for ping in pings:
        conn = db.get(ProviderConnection, ping.connection_id, populate_existing=True)
        if conn is None or conn.status != STATUS_ACTIVE or conn.provider != "garmin":
            continue
        athlete = db.get(Athlete, conn.athlete_id)
        if athlete is None:
            continue
        try:
            records = adapter.fetch_ping(
                ConnectionTokens(db, conn, adapter, registry, now), ping.kind, ping.url
            )
            stored_items += _store(
                db, athlete, ping.connection_id, {ping.kind: records}, settings, now
            )
        except ConnectionGoneError:
            db.rollback()
            continue  # disconnected while the ping was fetched: nothing stored
        except (ProviderError, TokenUnreadableError) as exc:
            _record_failure(db, ping.connection_id, exc, now)
        except Exception as exc:  # a background task: never let one ping stop the others
            db.rollback()
            logger.error(
                "garmin ping failed connection_id=%s error=%s",
                ping.connection_id,
                type(exc).__name__,
            )
    return stored_items


def deliver_fake_garmin(
    db: Session, registry: ProviderRegistry, settings: Settings, now: dt.datetime
) -> int:
    """`INTEGRATIONS_FAKE` only: deliver what the fake Garmin queued (after a backfill request)
    through the same notification handler the webhook route uses. Returns the bodies delivered."""
    fake = registry.fake_garmin
    if fake is None or not settings.integrations_fake:
        return 0
    bodies = fake.drain()
    for body in bodies:
        result = handle_notification(
            db,
            path_secret=fake.webhook_path_secret,
            body=json.dumps(body).encode("utf-8"),
            registry=registry,
            settings=settings,
            now=now,
        )
        fetch_pings(db, result.pings, registry=registry, settings=settings, now=now)
    return len(bodies)
