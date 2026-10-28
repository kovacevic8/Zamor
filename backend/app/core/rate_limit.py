"""Database-backed rate limiting shared by every process and kept across restarts
(docs/ARCHITECTURE.md "Rate limiting", docs/API.md "Rate limits").

Every counted request is one `rate_limit_events` row. A limiter counts the rows of a bucket
inside its window(s); a request is allowed while every window is below its maximum.

- **No raw identifiers.** A bucket is `HMAC-SHA256(pepper, scope + key)`; the pepper is
  `RATE_LIMIT_PEPPER` or, unset, derived from `JWT_SECRET`, and is never stored. Emails and IP
  addresses never reach the table.
- **Race-safe.** Every write runs in its own short transaction that first takes a per-bucket
  lock: `pg_advisory_xact_lock(hashtext(bucket))` on Postgres (released at commit), a
  process-wide lock on SQLite (tests, single-process local dev). `consume` counts and inserts
  under that lock, so N concurrent requests never pass a limit together.
- **Independent of the request's transaction and pool.** On Postgres the limiter runs on its
  own small engine (`limiter_engine`: one per database URL per process, `RATE_LIMIT_POOL_SIZE`
  + `RATE_LIMIT_MAX_OVERFLOW` connections, `RATE_LIMIT_POOL_TIMEOUT_SECONDS` checkout timeout),
  never on the request's pool: a request already holds one request-pool connection, so taking a
  second one from the same pool could deadlock a worker under concurrency (every request holding
  one connection, waiting for another). It commits at once, so a counted attempt stays counted
  when the request later fails, and the request's transaction is never held or committed by the
  limiter. **Fail closed:** when no limiter connection frees up within the timeout the limiter
  raises `RateLimitUnavailableError` (the API answers `503 rate_limit_unavailable` with
  `Retry-After`); a limited request is never let through uncounted.
- **SQLite caveat.** SQLite (tests, single-process local dev) has no second engine: the limiter
  uses the request's own bind. With the in-memory `StaticPool` that is the request's single
  shared connection, so these tests cannot show pool exhaustion or transaction independence;
  the limiter is called there before the request writes anything. The `postgres`-marked tests
  (`make test-db`: `test_rate_limit_postgres.py`) are the guard for both.
- **Retry-After** is the time until enough of the bucket's events leave the window.
- `prune_rate_limit_events` deletes rows older than the longest window (the daily job).
"""

import hashlib
import hmac
import math
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import Connection, Engine, create_engine, delete, func, select, text
from sqlalchemy import exc as sa_exc
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.base import utcnow
from app.db.models import RateLimitEvent

Clock = Callable[[], datetime]

DAY_SECONDS = 86_400
"""Daily quotas (`DatabaseDailyQuota`) count a UTC day: their rows are never needed for longer."""

_PEPPER_LABEL = b"athleteos/rate-limit-pepper/v1"
_SQLITE_LOCK = threading.Lock()
"""SQLite has no advisory locks: one process-wide lock serialises every limiter transaction
(SQLite is tests and single-process local dev only; production is Postgres)."""


def rate_limit_pepper(settings: Settings) -> bytes:
    """The HMAC key for buckets: `RATE_LIMIT_PEPPER`, else a key derived from `JWT_SECRET`
    (never the JWT secret itself, so a leaked bucket hash says nothing about token signing)."""
    secret = settings.rate_limit_pepper or settings.jwt_secret
    return hmac.new(secret.get_secret_value().encode(), _PEPPER_LABEL, hashlib.sha256).digest()


def bucket_for(pepper: bytes, scope: str, key: str) -> str:
    """The stored bucket of `key` in `scope`: 64 hex characters, not reversible without the
    pepper."""
    message = f"{scope}\x1f{key}".encode()
    return hmac.new(pepper, message, hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class Window:
    """At most `max_attempts` counted requests in any `seconds`-long window."""

    max_attempts: int
    seconds: float

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.seconds <= 0:
            raise ValueError("window seconds must be > 0")


class RateLimitUnavailableError(RuntimeError):
    """No limiter connection could be had within `RATE_LIMIT_POOL_TIMEOUT_SECONDS`. The request
    is refused (fail closed: `503 rate_limit_unavailable`), never let through uncounted."""

    retry_after_seconds = 5


_LIMITER_ENGINES: dict[str, Engine] = {}
_LIMITER_ENGINES_LOCK = threading.Lock()


def limiter_engine(bind: Engine | Connection) -> Engine:
    """The engine the limiter writes through for the database behind `bind`.

    Postgres: a separate engine with its own small pool, built once per database URL per
    process and kept for the life of the process (see the module docstring). SQLite: `bind`'s
    own engine (the in-memory `StaticPool` has one connection only; see "SQLite caveat")."""
    engine = bind.engine
    if engine.dialect.name != "postgresql":
        return engine
    key = engine.url.render_as_string(hide_password=False)
    with _LIMITER_ENGINES_LOCK:
        found = _LIMITER_ENGINES.get(key)
        if found is None:
            settings = get_settings()
            found = create_engine(
                engine.url,
                pool_size=settings.rate_limit_pool_size,
                max_overflow=settings.rate_limit_max_overflow,
                pool_timeout=settings.rate_limit_pool_timeout_seconds,
                pool_pre_ping=True,
                hide_parameters=True,
            )
            _LIMITER_ENGINES[key] = found
        return found


def dispose_limiter_engines() -> None:
    """Close every limiter pool (tests; a process about to fork)."""
    with _LIMITER_ENGINES_LOCK:
        for engine in _LIMITER_ENGINES.values():
            engine.dispose()
        _LIMITER_ENGINES.clear()


@contextmanager
def _locked(db: Session, buckets: Sequence[str]) -> Iterator[Session]:
    """A new short transaction on the limiter's own engine (`limiter_engine`), holding the lock
    of every bucket (taken in sorted order, so two multi-bucket requests cannot deadlock),
    committed on exit. `db` (the request's session) is only used to find the database."""
    engine = limiter_engine(db.get_bind())
    if engine.dialect.name == "postgresql":
        try:
            connection = engine.connect()
        except sa_exc.TimeoutError as error:
            raise RateLimitUnavailableError("no rate-limit connection available") from error
        with (
            connection,
            Session(bind=connection, expire_on_commit=False) as session,
            session.begin(),
        ):
            for bucket in sorted(set(buckets)):
                session.execute(
                    text("SELECT pg_advisory_xact_lock(hashtext(:bucket))"),
                    {"bucket": bucket},
                )
            yield session
    else:
        with (
            _SQLITE_LOCK,
            Session(bind=engine, expire_on_commit=False) as session,
            session.begin(),
        ):
            yield session


def _count_since(session: Session, bucket: str, since: datetime) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(RateLimitEvent)
            .where(RateLimitEvent.bucket == bucket, RateLimitEvent.created_at > since)
        )
        or 0
    )


def _wait(session: Session, bucket: str, window: Window, now: datetime) -> int | None:
    """None when `bucket` is below `window`'s maximum at `now`, else whole seconds until it is
    (when the event whose expiry frees a slot leaves the window), at least 1."""
    since = now - timedelta(seconds=window.seconds)
    used = _count_since(session, bucket, since)
    if used < window.max_attempts:
        return None
    oldest_needed = session.scalar(
        select(RateLimitEvent.created_at)
        .where(RateLimitEvent.bucket == bucket, RateLimitEvent.created_at > since)
        .order_by(RateLimitEvent.created_at.asc(), RateLimitEvent.id.asc())
        .offset(used - window.max_attempts)
        .limit(1)
    )
    if oldest_needed is None:  # pragma: no cover - the count above saw it
        return 1
    remaining = (oldest_needed + timedelta(seconds=window.seconds) - now).total_seconds()
    return max(1, math.ceil(remaining))


class DatabaseRateLimiter:
    """A sliding-window limiter over `rate_limit_events` (see the module docstring).

    One limiter has a `scope` (part of every bucket hash, so equal keys of different limiters
    never share a count) and one or more windows that all count the same events (the parse
    limiter: 60 per hour and 300 per 24 hours). Every method takes the request's `db` only to
    reach its database; the limiter's reads and writes run in their own short transaction.
    """

    def __init__(
        self,
        scope: str,
        windows: Sequence[Window],
        *,
        pepper: bytes,
        clock: Clock | None = None,
    ) -> None:
        if not scope or len(scope) > 32:
            raise ValueError("scope must be 1-32 characters")
        if not windows:
            raise ValueError("at least one window is required")
        self.scope = scope
        self.windows: tuple[Window, ...] = tuple(windows)
        self._pepper = pepper
        self.clock = clock

    @classmethod
    def single(
        cls,
        scope: str,
        max_attempts: int,
        window_seconds: float,
        *,
        pepper: bytes,
        clock: Clock | None = None,
    ) -> "DatabaseRateLimiter":
        return cls(scope, [Window(max_attempts, window_seconds)], pepper=pepper, clock=clock)

    def replace(
        self,
        *,
        windows: Sequence[Window] | None = None,
        max_attempts: int | None = None,
        window_seconds: float | None = None,
        clock: Clock | None = None,
    ) -> "DatabaseRateLimiter":
        """A copy with other windows and/or clock, same scope and pepper (tests, config)."""
        new_windows = list(windows) if windows is not None else list(self.windows)
        if max_attempts is not None or window_seconds is not None:
            if len(new_windows) != 1:
                raise ValueError("max_attempts/window_seconds need exactly one window")
            [only] = new_windows
            new_windows = [
                Window(
                    only.max_attempts if max_attempts is None else max_attempts,
                    only.seconds if window_seconds is None else window_seconds,
                )
            ]
        return DatabaseRateLimiter(
            self.scope,
            new_windows,
            pepper=self._pepper,
            clock=clock if clock is not None else self.clock,
        )

    @property
    def max_attempts(self) -> int:
        """The first window's maximum (single-window limiters)."""
        return self.windows[0].max_attempts

    @property
    def window_seconds(self) -> float:
        """The first window's length (single-window limiters)."""
        return self.windows[0].seconds

    @property
    def longest_window_seconds(self) -> float:
        return max(window.seconds for window in self.windows)

    def now(self) -> datetime:
        return self.clock() if self.clock is not None else utcnow()

    def bucket(self, key: str) -> str:
        return bucket_for(self._pepper, self.scope, key)

    def _wait_in(self, session: Session, key: str, now: datetime) -> int | None:
        waits = [_wait(session, self.bucket(key), window, now) for window in self.windows]
        found = [wait for wait in waits if wait is not None]
        return max(found) if found else None

    def _insert(self, session: Session, key: str, now: datetime) -> None:
        session.add(RateLimitEvent(bucket=self.bucket(key), scope=self.scope, created_at=now))

    def check(self, db: Session, *keys: str) -> int | None:
        """None when every key may proceed, else the longest wait in whole seconds. Counts
        nothing (use `consume` to count atomically)."""
        now = self.now()
        with _locked(db, [self.bucket(key) for key in keys]) as session:
            waits = [self._wait_in(session, key, now) for key in keys]
        found = [wait for wait in waits if wait is not None]
        return max(found) if found else None

    def consume(self, db: Session, *keys: str) -> int | None:
        """Atomically: when every key is below every window, count one event for each key and
        return None; otherwise count nothing and return the longest wait in whole seconds."""
        return consume_all(db, [(self, key) for key in keys])

    def hit(self, db: Session, *keys: str) -> None:
        """Count one event for each key, unconditionally."""
        now = self.now()
        with _locked(db, [self.bucket(key) for key in keys]) as session:
            for key in dict.fromkeys(keys):
                self._insert(session, key, now)

    def release(self, db: Session, key: str) -> None:
        """Give back the newest event of `key` (a reserved attempt that turned out not to
        count, such as a successful login's per-IP reservation). No-op when there is none."""
        bucket = self.bucket(key)
        with _locked(db, [bucket]) as session:
            newest = session.scalar(
                select(RateLimitEvent.id)
                .where(RateLimitEvent.bucket == bucket)
                .order_by(RateLimitEvent.created_at.desc(), RateLimitEvent.id.desc())
                .limit(1)
            )
            if newest is not None:
                session.execute(delete(RateLimitEvent).where(RateLimitEvent.id == newest))

    def reset(self, db: Session, *keys: str) -> None:
        """Forget every event of each key (a successful login clears its email's failures)."""
        buckets = [self.bucket(key) for key in keys]
        with _locked(db, buckets) as session:
            session.execute(delete(RateLimitEvent).where(RateLimitEvent.bucket.in_(buckets)))

    def count(self, db: Session, key: str) -> int:
        """Events of `key` inside the longest window (tests, diagnostics)."""
        since = self.now() - timedelta(seconds=self.longest_window_seconds)
        with _locked(db, [self.bucket(key)]) as session:
            return _count_since(session, self.bucket(key), since)


def consume_all(db: Session, items: Sequence[tuple[DatabaseRateLimiter, str]]) -> int | None:
    """`consume` across several limiters in one transaction (signup: per IP and per email with
    different limits). Counts one event per distinct bucket only when every (limiter, key) is
    within limits; otherwise counts nothing and returns the longest wait."""
    if not items:
        return None
    buckets = [limiter.bucket(key) for limiter, key in items]
    with _locked(db, buckets) as session:
        stamps = {id(limiter): limiter.now() for limiter, _ in items}
        waits = [limiter._wait_in(session, key, stamps[id(limiter)]) for limiter, key in items]
        found = [wait for wait in waits if wait is not None]
        if found:
            return max(found)
        seen: set[str] = set()
        for (limiter, key), bucket in zip(items, buckets, strict=True):
            if bucket not in seen:
                seen.add(bucket)
                limiter._insert(session, key, stamps[id(limiter)])
    return None


class DatabaseDailyQuota:
    """A per-key counter that restarts at each UTC day, over `rate_limit_events` (the weekly
    report's narrative budgets). The day is part of the bucket hash, so a day's uses are the
    rows of that bucket; `release` gives back one use (a provider failure does not count)."""

    def __init__(
        self,
        scope: str,
        limit: int,
        *,
        pepper: bytes,
        clock: Clock | None = None,
    ) -> None:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        if not scope or len(scope) > 32:
            raise ValueError("scope must be 1-32 characters")
        self.scope = scope
        self.limit = limit
        self._pepper = pepper
        self.clock = clock

    def with_limit(self, limit: int) -> "DatabaseDailyQuota":
        """A copy with another limit, same scope, pepper and clock (tests)."""
        return DatabaseDailyQuota(self.scope, limit, pepper=self._pepper, clock=self.clock)

    def _now(self) -> datetime:
        return self.clock() if self.clock is not None else utcnow()

    def bucket(self, key: str, day: date) -> str:
        return bucket_for(self._pepper, self.scope, f"{key}\x1f{day.isoformat()}")

    @staticmethod
    def _used(session: Session, bucket: str) -> int:
        return int(
            session.scalar(
                select(func.count())
                .select_from(RateLimitEvent)
                .where(RateLimitEvent.bucket == bucket)
            )
            or 0
        )

    def remaining(self, db: Session, key: str, day: date) -> int:
        bucket = self.bucket(key, day)
        with _locked(db, [bucket]) as session:
            return max(0, self.limit - self._used(session, bucket))

    def consume(self, db: Session, key: str, day: date) -> bool:
        """Count one use; False (and nothing counted) when the day's quota is spent."""
        bucket = self.bucket(key, day)
        with _locked(db, [bucket]) as session:
            if self._used(session, bucket) >= self.limit:
                return False
            session.add(RateLimitEvent(bucket=bucket, scope=self.scope, created_at=self._now()))
            return True

    def release(self, db: Session, key: str, day: date) -> None:
        """Give back one use taken by `consume`; never goes above the limit."""
        bucket = self.bucket(key, day)
        with _locked(db, [bucket]) as session:
            newest = session.scalar(
                select(RateLimitEvent.id)
                .where(RateLimitEvent.bucket == bucket)
                .order_by(RateLimitEvent.created_at.desc(), RateLimitEvent.id.desc())
                .limit(1)
            )
            if newest is not None:
                session.execute(delete(RateLimitEvent).where(RateLimitEvent.id == newest))


# --- configuration -----------------------------------------------------------------------------


@dataclass
class RateLimiters:
    """Every limiter of one app, built from `Settings` (`create_app` stores it on
    `app.state.rate_limiters`). Two apps built from the same settings share every count
    through the database. Mutable so a test can swap one limiter for a `replace`d copy."""

    login: DatabaseRateLimiter
    signup_ip: DatabaseRateLimiter
    signup_email: DatabaseRateLimiter
    waitlist: DatabaseRateLimiter
    guardian_redeem: DatabaseRateLimiter
    export: DatabaseRateLimiter
    file_import: DatabaseRateLimiter
    batch_import: DatabaseRateLimiter
    parse: DatabaseRateLimiter
    connection_start: DatabaseRateLimiter
    connection_sync: DatabaseRateLimiter
    resend_verification: DatabaseRateLimiter
    password_reset_email: DatabaseRateLimiter
    password_reset_ip: DatabaseRateLimiter
    change_email: DatabaseRateLimiter
    grant_create: DatabaseRateLimiter
    profile: DatabaseRateLimiter
    membership_invite: DatabaseRateLimiter
    narrative_total: DatabaseDailyQuota
    narrative_regenerate: DatabaseDailyQuota
    narrative_auto: DatabaseDailyQuota


REGENERATE_PER_DAY = 3
"""Manual weekly-report regenerations allowed per athlete per UTC day."""
AUTO_REGENERATE_PER_DAY = 10
"""Automatic rewrites (on `GET`, after the inputs changed) of an already stored week allowed per
athlete per UTC day; the first narrative of a week does not count."""


def build_rate_limiters(settings: Settings) -> RateLimiters:
    pepper = rate_limit_pepper(settings)

    def single(scope: str, attempts: int, seconds: int) -> DatabaseRateLimiter:
        return DatabaseRateLimiter.single(scope, attempts, seconds, pepper=pepper)

    return RateLimiters(
        login=single(
            "login", settings.login_rate_limit_attempts, settings.login_rate_limit_window_seconds
        ),
        signup_ip=single(
            "signup_ip",
            settings.signup_ip_rate_limit_attempts,
            settings.signup_ip_rate_limit_window_seconds,
        ),
        signup_email=single(
            "signup_email",
            settings.signup_email_rate_limit_attempts,
            settings.signup_email_rate_limit_window_seconds,
        ),
        waitlist=single(
            "waitlist",
            settings.waitlist_rate_limit_attempts,
            settings.waitlist_rate_limit_window_seconds,
        ),
        guardian_redeem=single(
            "guardian_redeem",
            settings.guardian_redeem_rate_limit_attempts,
            settings.guardian_redeem_rate_limit_window_seconds,
        ),
        export=single(
            "export", settings.export_rate_limit_attempts, settings.export_rate_limit_window_seconds
        ),
        file_import=single(
            "file_import",
            settings.import_rate_limit_attempts,
            settings.import_rate_limit_window_seconds,
        ),
        batch_import=single(
            "batch_import",
            settings.batch_import_rate_limit_attempts,
            settings.batch_import_rate_limit_window_seconds,
        ),
        parse=DatabaseRateLimiter(
            "parse",
            [
                Window(settings.parse_rate_limit_per_hour, 3600),
                Window(settings.parse_rate_limit_per_day, DAY_SECONDS),
            ],
            pepper=pepper,
        ),
        connection_start=single(
            "connection_start",
            settings.connection_start_rate_limit_attempts,
            settings.connection_start_rate_limit_window_seconds,
        ),
        connection_sync=single(
            "connection_sync",
            settings.connection_sync_rate_limit_attempts,
            settings.connection_sync_rate_limit_window_seconds,
        ),
        resend_verification=single(
            "resend_verification",
            settings.resend_verification_rate_limit_attempts,
            settings.resend_verification_rate_limit_window_seconds,
        ),
        password_reset_email=single(
            "password_reset_email",
            settings.password_reset_email_rate_limit_attempts,
            settings.password_reset_rate_limit_window_seconds,
        ),
        password_reset_ip=single(
            "password_reset_ip",
            settings.password_reset_ip_rate_limit_attempts,
            settings.password_reset_rate_limit_window_seconds,
        ),
        change_email=single(
            "change_email",
            settings.change_email_rate_limit_attempts,
            settings.change_email_rate_limit_window_seconds,
        ),
        grant_create=single(
            "grant_create",
            settings.grant_create_rate_limit_attempts,
            settings.grant_create_rate_limit_window_seconds,
        ),
        profile=single(
            "profile",
            settings.profile_rate_limit_attempts,
            settings.profile_rate_limit_window_seconds,
        ),
        membership_invite=single(
            "membership_invite",
            settings.membership_invite_rate_limit_attempts,
            settings.membership_invite_rate_limit_window_seconds,
        ),
        narrative_total=DatabaseDailyQuota(
            "narrative_total", settings.narrative_daily_limit, pepper=pepper
        ),
        narrative_regenerate=DatabaseDailyQuota(
            "narrative_regenerate", REGENERATE_PER_DAY, pepper=pepper
        ),
        narrative_auto=DatabaseDailyQuota("narrative_auto", AUTO_REGENERATE_PER_DAY, pepper=pepper),
    )


def retention_seconds(settings: Settings) -> float:
    """How long a `rate_limit_events` row can still count: the longest configured window, and
    at least one day (daily quotas)."""
    limiters = build_rate_limiters(settings)
    windows = [
        limiter.longest_window_seconds
        for limiter in (
            limiters.login,
            limiters.signup_ip,
            limiters.signup_email,
            limiters.waitlist,
            limiters.guardian_redeem,
            limiters.export,
            limiters.file_import,
            limiters.batch_import,
            limiters.parse,
            limiters.connection_start,
            limiters.connection_sync,
            limiters.resend_verification,
            limiters.password_reset_email,
            limiters.password_reset_ip,
            limiters.change_email,
            limiters.grant_create,
            limiters.profile,
            limiters.membership_invite,
        )
    ]
    return max([float(DAY_SECONDS), *windows])


def prune_rate_limit_events(
    db: Session, now: datetime, settings: Settings | None = None, *, dry_run: bool = False
) -> int:
    """Delete every `rate_limit_events` row older than `retention_seconds` before `now` (no row
    that old can count any more) and commit; returns the number deleted (with `dry_run`, the
    number that would be, and nothing changes). Run by the daily job (`app.jobs.daily`)."""
    cutoff = now - timedelta(seconds=retention_seconds(settings or get_settings()))
    if dry_run:
        return int(
            db.scalar(
                select(func.count())
                .select_from(RateLimitEvent)
                .where(RateLimitEvent.created_at < cutoff)
            )
            or 0
        )
    result = db.execute(delete(RateLimitEvent).where(RateLimitEvent.created_at < cutoff))
    db.commit()
    return int(getattr(result, "rowcount", 0) or 0)
