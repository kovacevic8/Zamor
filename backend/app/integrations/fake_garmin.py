"""An in-memory Garmin Health API server for tests and the `INTEGRATIONS_FAKE=1` development /
e2e mode (docs/INTEGRATIONS.md section 12.9). Never used in staging or production (the settings
refuse `INTEGRATIONS_FAKE` there, and tests build it explicitly).

`FakeGarmin.handle` is an `httpx2.MockTransport` handler: the OAuth 2.0 token endpoint
(authorization code **with PKCE verification** and rotating refresh tokens), `user/id`,
`user/permissions`, `DELETE user/registration`, the four backfill endpoints and the ping
callback URLs. A backfill request does what Garmin does asynchronously: it queues the matching
summaries as notification bodies in `outbox` (push, or ping for the types in `ping_kinds`).
Tests post them to the real webhook route; fake mode delivers them through the same handler
(`connections.deliver_fake_garmin`). Requests are routed by path, so nothing leaves the process.
"""

import base64
import datetime as dt
import hashlib
import secrets
import threading
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlencode

import httpx2

FAKE_CLIENT_ID = "fake-garmin-client"
FAKE_CLIENT_SECRET = "fake-garmin-client-secret"
FAKE_WEBHOOK_PATH_SECRET = "fake-garmin-webhook-path-secret-0123456789"
FAKE_API_HOST = "apis.garmin.com"
ALL_PERMISSIONS = ("ACTIVITY_EXPORT", "HEALTH_EXPORT", "WORKOUT_IMPORT")
KINDS = ("dailies", "sleeps", "hrv", "activities")


@dataclass
class FakeGarminUser:
    user_id: str
    dailies: list[dict[str, Any]] = field(default_factory=list)
    sleeps: list[dict[str, Any]] = field(default_factory=list)
    hrv: list[dict[str, Any]] = field(default_factory=list)
    activities: list[dict[str, Any]] = field(default_factory=list)
    permissions: list[str] = field(default_factory=lambda: list(ALL_PERMISSIONS))

    def records(self, kind: str) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = getattr(self, kind)
        return records


@dataclass
class Failure:
    path_contains: str
    status: int


def _json(status: int, body: object) -> httpx2.Response:
    return httpx2.Response(status, json=body)


def s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _summary_time(record: dict[str, Any]) -> int | None:
    value = record.get("startTimeInSeconds")
    if isinstance(value, int):
        return value
    day = record.get("calendarDate")
    if isinstance(day, str):
        return int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.UTC).timestamp())
    return None


class FakeGarmin:
    def __init__(
        self,
        *,
        client_id: str = FAKE_CLIENT_ID,
        client_secret: str = FAKE_CLIENT_SECRET,
        webhook_path_secret: str = FAKE_WEBHOOK_PATH_SECRET,
        access_ttl_seconds: int = 86400,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.webhook_path_secret = webhook_path_secret
        self.access_ttl_seconds = access_ttl_seconds
        self.users: dict[str, FakeGarminUser] = {}
        self._codes: dict[str, tuple[str, str]] = {}
        self._access: dict[str, str] = {}
        self._refresh: dict[str, str] = {}
        self._pings: dict[str, tuple[str, list[dict[str, Any]]]] = {}
        self._backfilled: set[tuple[str, str, int, int]] = set()
        self.deregistered: set[str] = set()
        self.outbox: list[dict[str, Any]] = []
        self.ping_kinds: set[str] = set()
        self.calls: list[tuple[str, str]] = []
        self.failures: list[Failure] = []
        self.last_token_form: dict[str, str] = {}
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return f"FakeGarmin(users={len(self.users)})"

    # --- test controls -------------------------------------------------------------------

    def add_user(self, user_id: str | None = None) -> FakeGarminUser:
        with self._lock:
            uid = user_id or f"fake-garmin-{secrets.token_hex(8)}"
            return self.users.setdefault(uid, FakeGarminUser(uid))

    def issue_code(self, user_id: str, code_challenge: str) -> str:
        code = f"fake-garmin-code-{secrets.token_urlsafe(12)}"
        with self._lock:
            self._codes[code] = (user_id, code_challenge)
        return code

    def expire_access_tokens(self) -> None:
        with self._lock:
            self._access.clear()

    def revoke_refresh_tokens(self) -> None:
        with self._lock:
            self._refresh.clear()
            self._access.clear()

    def fail(self, path_contains: str, status: int, times: int = 1) -> None:
        for _ in range(times):
            self.failures.append(Failure(path_contains, status))

    def count(self, method: str, path_contains: str) -> int:
        return sum(1 for m, p in self.calls if m == method and path_contains in p)

    def drain(self) -> list[dict[str, Any]]:
        """The queued notification bodies (oldest first), emptying the outbox."""
        with self._lock:
            bodies, self.outbox = self.outbox, []
        return bodies

    def ping_body(self, user_id: str, kind: str, records: list[dict[str, Any]]) -> dict[str, Any]:
        """A ping notification whose callback URL serves `records` (with the user's token)."""
        token = secrets.token_hex(12)
        with self._lock:
            self._pings[token] = (user_id, records)
        query = urlencode(
            {"uploadStartTimeInSeconds": 1, "uploadEndTimeInSeconds": 2, "token": token}
        )
        url = f"https://{FAKE_API_HOST}/wellness-api/rest/{kind}?{query}"
        return {kind: [{"userId": user_id, "callbackURL": url}]}

    # --- transport -----------------------------------------------------------------------

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        self.calls.append((request.method, path))
        for index, failure in enumerate(self.failures):
            if failure.path_contains in path:
                del self.failures[index]
                return _json(failure.status, {})
        if path.endswith("/oauth/token") and request.method == "POST":
            return self._token(request)
        user = self._user_of(request)
        if user is None:
            return _json(401, {"error": "unauthorized"})
        rest = path.split("/wellness-api/rest/", 1)[-1]
        if rest == "user/id" and request.method == "GET":
            return _json(200, {"userId": user.user_id})
        if rest == "user/permissions" and request.method == "GET":
            return _json(200, list(user.permissions))
        if rest == "user/registration" and request.method == "DELETE":
            with self._lock:
                self.deregistered.add(user.user_id)
                for store in (self._access, self._refresh):
                    for token in [t for t, uid in store.items() if uid == user.user_id]:
                        del store[token]
            return httpx2.Response(204)
        if rest.startswith("backfill/") and request.method == "GET":
            return self._backfill(user, rest.removeprefix("backfill/"), request)
        if rest in KINDS and request.method == "GET":
            token = request.url.params.get("token", "")
            with self._lock:
                found = self._pings.get(token)
            if found is None or found[0] != user.user_id:
                return _json(404, {})
            return _json(200, found[1])
        return _json(404, {})

    def _user_of(self, request: httpx2.Request) -> FakeGarminUser | None:
        header = request.headers.get("authorization", "")
        if not header.startswith("Bearer "):
            return None
        with self._lock:
            uid = self._access.get(header.removeprefix("Bearer "))
        return self.users.get(uid) if uid is not None else None

    def _issue_tokens(self, uid: str) -> dict[str, Any]:
        access = f"fake-garmin-access-{secrets.token_urlsafe(16)}"
        refresh = f"fake-garmin-refresh-{secrets.token_urlsafe(16)}"
        with self._lock:
            self._access[access] = uid
            self._refresh[refresh] = uid
        return {
            "access_token": access,
            "token_type": "bearer",
            "expires_in": self.access_ttl_seconds,
            "refresh_token": refresh,
            "refresh_token_expires_in": 7_775_999,
            "scope": "PARTNER_READ CONNECT_READ",
            "jti": secrets.token_hex(8),
        }

    def _token(self, request: httpx2.Request) -> httpx2.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode("utf-8")).items()}
        self.last_token_form = {k: v for k, v in form.items() if k in ("grant_type", "client_id")}
        if form.get("client_id") != self.client_id or form.get("client_secret") != (
            self.client_secret
        ):
            return _json(401, {"error": "invalid_client"})
        grant = form.get("grant_type")
        uid: str | None = None
        with self._lock:
            if grant == "authorization_code":
                found = self._codes.pop(form.get("code", ""), None)
                verifier = form.get("code_verifier", "")
                if found is not None and verifier and s256(verifier) == found[1]:
                    uid = found[0]
            elif grant == "refresh_token":
                uid = self._refresh.pop(form.get("refresh_token", ""), None)  # rotates
        if uid is None:
            return _json(400, {"error": "invalid_grant"})
        return _json(200, self._issue_tokens(uid))

    def _backfill(
        self, user: FakeGarminUser, kind: str, request: httpx2.Request
    ) -> httpx2.Response:
        if kind not in KINDS:
            return _json(404, {})
        try:
            start = int(request.url.params.get("summaryStartTimeInSeconds", ""))
            end = int(request.url.params.get("summaryEndTimeInSeconds", ""))
        except ValueError:
            return _json(400, {})
        if end <= start or end - start > 90 * 86400:
            return _json(400, {"errorMessage": "window"})
        key = (user.user_id, kind, start, end)
        with self._lock:
            if key in self._backfilled:
                return _json(409, {"errorMessage": "duplicate backfill"})
            self._backfilled.add(key)
        records = [
            r
            for r in user.records(kind)
            if (at := _summary_time(r)) is not None and start <= at < end
        ]
        if records:
            if kind in self.ping_kinds:
                body = self.ping_body(user.user_id, kind, records)
            else:
                body = {kind: [{"userId": user.user_id, **r} for r in records]}
            with self._lock:
                self.outbox.append(body)
        return httpx2.Response(202)


# --- generated demo data (fake mode only) ------------------------------------------------------


def seed_demo_garmin_user(fake: FakeGarmin, user: FakeGarminUser, now: dt.datetime) -> None:
    """A week of generated dailies, sleeps and HRV and three activities ending before `now`.
    Fake mode delivers dailies by ping and the rest by push, so both paths run end to end."""
    fake.ping_kinds = {"dailies"}
    today = now.astimezone(dt.UTC).date()
    for days_ago in range(7):
        day = today - dt.timedelta(days=days_ago)
        midnight = int(dt.datetime.combine(day, dt.time(), tzinfo=dt.UTC).timestamp())
        user.dailies.append(
            {
                "summaryId": f"d-{user.user_id[-8:]}-{day.isoformat()}",
                "calendarDate": day.isoformat(),
                "startTimeInSeconds": midnight,
                "durationInSeconds": 86400,
                "restingHeartRateInBeatsPerMinute": 50 + days_ago % 3,
                "steps": 8000,
                "activeKilocalories": 600,
                "averageStressLevel": 30,
                "bodyBatteryChargedValue": 60,
            }
        )
        user.sleeps.append(
            {
                "summaryId": f"s-{user.user_id[-8:]}-{day.isoformat()}",
                "calendarDate": day.isoformat(),
                "startTimeInSeconds": midnight - 8 * 3600,
                "durationInSeconds": 8 * 3600,
                "deepSleepDurationInSeconds": 5400,
                "lightSleepDurationInSeconds": 14400 + days_ago * 60,
                "remSleepInSeconds": 5400,
                "awakeDurationInSeconds": 1800,
                "validation": "ENHANCED_FINAL",
            }
        )
        user.hrv.append(
            {
                "summaryId": f"h-{user.user_id[-8:]}-{day.isoformat()}",
                "calendarDate": day.isoformat(),
                "startTimeInSeconds": midnight - 8 * 3600,
                "durationInSeconds": 8 * 3600,
                "lastNightAvg": 58 + days_ago,
                "lastNight5MinHigh": 90,
            }
        )
    base = dt.datetime.combine(today, dt.time(17, 0), tzinfo=dt.UTC)
    for days_ago, activity_type, minutes in (
        (1, "TENNIS", 90),
        (3, "RUNNING", 40),
        (5, "STRENGTH_TRAINING", 50),
    ):
        start = base - dt.timedelta(days=days_ago)
        user.activities.append(
            {
                "summaryId": f"a-{user.user_id[-8:]}-{days_ago}",
                "activityId": 1000 + days_ago,
                "activityType": activity_type,
                "startTimeInSeconds": int(start.timestamp()),
                "startTimeOffsetInSeconds": 0,
                "durationInSeconds": minutes * 60,
                "averageHeartRateInBeatsPerMinute": 138,
                "maxHeartRateInBeatsPerMinute": 175,
                "distanceInMeters": 6000.0 if activity_type == "RUNNING" else None,
                "activeKilocalories": 500,
            }
        )
