"""An in-memory WHOOP server for tests and the `INTEGRATIONS_FAKE=1` development / e2e mode
(docs/INTEGRATIONS.md section 11). Never used in staging or production (the settings refuse
`INTEGRATIONS_FAKE` there, and tests build it explicitly).

`FakeWhoop.handle` is an `httpx2.MockTransport` handler serving the documented API v2 shapes:
the OAuth token endpoint (authorization code and rotating refresh tokens), the basic profile,
the workout / sleep / recovery collections with `limit` / `start` / `end` / `nextToken` paging,
records by id and `DELETE /v2/user/access`. Requests are routed by path only, so whatever base
URLs the settings name, nothing leaves the process. Tests add records, expire tokens, inject
failures and read `calls`.
"""

import datetime as dt
import secrets
import threading
import uuid
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs

import httpx2

FAKE_CLIENT_ID = "fake-whoop-client"
FAKE_CLIENT_SECRET = "fake-whoop-client-secret"
MAX_LIMIT = 25


@dataclass
class FakeUser:
    user_id: int
    workouts: list[dict[str, Any]] = field(default_factory=list)
    sleeps: list[dict[str, Any]] = field(default_factory=list)
    recoveries: list[dict[str, Any]] = field(default_factory=list)
    profile: dict[str, Any] | None = None
    """The basic profile to serve; None generates one (`user_id`, placeholder name/email)."""


@dataclass
class Failure:
    path_contains: str
    status: int
    headers: dict[str, str] = field(default_factory=dict)


def _iso(value: dt.datetime) -> str:
    return value.astimezone(dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _instant(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    return dt.datetime.fromisoformat(value).astimezone(dt.UTC)


def _json(status: int, body: object) -> httpx2.Response:
    return httpx2.Response(status, json=body)


class FakeWhoop:
    def __init__(
        self,
        *,
        client_id: str = FAKE_CLIENT_ID,
        client_secret: str = FAKE_CLIENT_SECRET,
        access_ttl_seconds: int = 3600,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.access_ttl_seconds = access_ttl_seconds
        self.users: dict[int, FakeUser] = {}
        self._codes: dict[str, int] = {}
        self._access: dict[str, int] = {}
        self._refresh: dict[str, int] = {}
        self.revoked: set[int] = set()
        self.calls: list[tuple[str, str]] = []
        self.failures: list[Failure] = []
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return f"FakeWhoop(users={len(self.users)})"

    # --- test controls -------------------------------------------------------------------

    def add_user(self, user_id: int | None = None) -> FakeUser:
        with self._lock:
            uid = user_id if user_id is not None else 10_000 + secrets.randbelow(89_999_999)
            user = self.users.setdefault(uid, FakeUser(uid))
            return user

    def issue_code(self, user_id: int) -> str:
        code = f"fake-code-{secrets.token_urlsafe(12)}"
        with self._lock:
            self._codes[code] = user_id
        return code

    def expire_access_tokens(self) -> None:
        """Every access token issued so far answers `401` from now on (refresh still works)."""
        with self._lock:
            self._access.clear()

    def revoke_refresh_tokens(self) -> None:
        """Every refresh token is refused from now on (the user revoked access at WHOOP)."""
        with self._lock:
            self._refresh.clear()
            self._access.clear()

    def fail(self, path_contains: str, status: int, times: int = 1, **headers: str) -> None:
        for _ in range(times):
            self.failures.append(Failure(path_contains, status, dict(headers)))

    def count(self, method: str, path_contains: str) -> int:
        return sum(1 for m, p in self.calls if m == method and path_contains in p)

    # --- transport -----------------------------------------------------------------------

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        self.calls.append((request.method, path))
        for index, failure in enumerate(self.failures):
            if failure.path_contains in path:
                del self.failures[index]
                return httpx2.Response(failure.status, headers=failure.headers, json={})
        if path.endswith("/oauth/oauth2/token") and request.method == "POST":
            return self._token(request)
        user = self._user_of(request)
        if user is None:
            return _json(401, {"error": "unauthorized"})
        if path.endswith("/v2/user/profile/basic"):
            return _json(
                200,
                user.profile
                or {
                    "user_id": user.user_id,
                    "email": f"user{user.user_id}@example.invalid",
                    "first_name": "Fake",
                    "last_name": "User",
                },
            )
        if path.endswith("/v2/user/access") and request.method == "DELETE":
            with self._lock:
                self.revoked.add(user.user_id)
                for store in (self._access, self._refresh):
                    for token in [t for t, uid in store.items() if uid == user.user_id]:
                        del store[token]
            return httpx2.Response(204)
        for prefix, records, key in (
            ("/v2/activity/workout", user.workouts, "start"),
            ("/v2/activity/sleep", user.sleeps, "start"),
            ("/v2/recovery", user.recoveries, "created_at"),
        ):
            if path.endswith(prefix):
                return self._collection(request, records, key)
            if prefix != "/v2/recovery" and f"{prefix}/" in path:
                record_id = path.rsplit("/", 1)[1]
                found = next((r for r in records if r.get("id") == record_id), None)
                return _json(200, found) if found is not None else _json(404, {})
        return _json(404, {})

    def _user_of(self, request: httpx2.Request) -> FakeUser | None:
        header = request.headers.get("authorization", "")
        if not header.startswith("Bearer "):
            return None
        with self._lock:
            uid = self._access.get(header.removeprefix("Bearer "))
        return self.users.get(uid) if uid is not None else None

    def _issue_tokens(self, uid: int) -> dict[str, Any]:
        access = f"fake-access-{secrets.token_urlsafe(16)}"
        refresh = f"fake-refresh-{secrets.token_urlsafe(16)}"
        with self._lock:
            self._access[access] = uid
            self._refresh[refresh] = uid
        return {
            "access_token": access,
            "expires_in": self.access_ttl_seconds,
            "refresh_token": refresh,
            "scope": "offline read:recovery read:sleep read:workout read:profile",
            "token_type": "bearer",
        }

    def _token(self, request: httpx2.Request) -> httpx2.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode("utf-8")).items()}
        if form.get("client_id") != self.client_id or form.get("client_secret") != (
            self.client_secret
        ):
            return _json(401, {"error": "invalid_client"})
        grant = form.get("grant_type")
        with self._lock:
            if grant == "authorization_code":
                uid = self._codes.pop(form.get("code", ""), None)
            elif grant == "refresh_token":
                uid = self._refresh.pop(form.get("refresh_token", ""), None)  # rotates
            else:
                uid = None
        if uid is None:
            return _json(400, {"error": "invalid_grant"})
        return _json(200, self._issue_tokens(uid))

    def _collection(
        self, request: httpx2.Request, records: list[dict[str, Any]], key: str
    ) -> httpx2.Response:
        params = request.url.params
        limit = int(params.get("limit", "10"))
        if limit > MAX_LIMIT or limit < 1:
            return _json(400, {"error": "limit"})
        start = _instant(params.get("start"))
        end = _instant(params.get("end"))
        selected = []
        for record in records:
            at = _instant(record.get(key))
            if at is None or (start is not None and at < start) or (end is not None and at >= end):
                continue
            selected.append(record)
        selected.sort(key=lambda r: str(r.get(key)), reverse=True)
        offset = int(params.get("nextToken", "0") or "0")
        page = selected[offset : offset + limit]
        next_offset = offset + limit
        next_token = str(next_offset) if next_offset < len(selected) else None
        return _json(200, {"records": page, "next_token": next_token})


# --- generated demo data (fake mode only) ------------------------------------------------------


def demo_workout(
    *, start: dt.datetime, minutes: int, sport_name: str, sport_id: int, avg_hr: int, max_hr: int
) -> dict[str, Any]:
    now = _iso(start + dt.timedelta(minutes=minutes))
    return {
        "id": str(uuid.uuid4()),
        "v1_id": None,
        "user_id": 0,
        "created_at": now,
        "updated_at": now,
        "start": _iso(start),
        "end": _iso(start + dt.timedelta(minutes=minutes)),
        "timezone_offset": "+00:00",
        "sport_name": sport_name,
        "score_state": "SCORED",
        "score": {
            "strain": 11.5,
            "average_heart_rate": avg_hr,
            "max_heart_rate": max_hr,
            "kilojoule": 2100.0,
            "percent_recorded": 100.0,
            "distance_meter": None,
            "altitude_gain_meter": None,
            "altitude_change_meter": None,
            "zone_durations": {},
        },
        "sport_id": sport_id,
    }


def demo_sleep(*, end: dt.datetime, asleep_minutes: int, nap: bool = False) -> dict[str, Any]:
    in_bed = asleep_minutes + 30
    start = end - dt.timedelta(minutes=in_bed)
    third = asleep_minutes * 60_000 // 3
    return {
        "id": str(uuid.uuid4()),
        "cycle_id": 1,
        "v1_id": None,
        "user_id": 0,
        "created_at": _iso(end),
        "updated_at": _iso(end),
        "start": _iso(start),
        "end": _iso(end),
        "timezone_offset": "+00:00",
        "nap": nap,
        "score_state": "SCORED",
        "score": {
            "stage_summary": {
                "total_in_bed_time_milli": in_bed * 60_000,
                "total_awake_time_milli": 30 * 60_000,
                "total_no_data_time_milli": 0,
                "total_light_sleep_time_milli": third,
                "total_slow_wave_sleep_time_milli": third,
                "total_rem_sleep_time_milli": asleep_minutes * 60_000 - 2 * third,
                "sleep_cycle_count": 4,
                "disturbance_count": 6,
            },
            "sleep_needed": {
                "baseline_milli": 27_000_000,
                "need_from_sleep_debt_milli": 0,
                "need_from_recent_strain_milli": 0,
                "need_from_recent_nap_milli": 0,
            },
            "respiratory_rate": 15.2,
            "sleep_performance_percentage": 90.0,
            "sleep_consistency_percentage": 80.0,
            "sleep_efficiency_percentage": 92.0,
        },
    }


def demo_recovery(*, sleep: dict[str, Any], resting_hr: int, hrv_ms: float) -> dict[str, Any]:
    return {
        "cycle_id": 1,
        "sleep_id": sleep["id"],
        "user_id": 0,
        "created_at": sleep["end"],
        "updated_at": sleep["end"],
        "score_state": "SCORED",
        "score": {
            "user_calibrating": False,
            "recovery_score": 66.0,
            "resting_heart_rate": resting_hr,
            "hrv_rmssd_milli": hrv_ms,
            "spo2_percentage": 96.0,
            "skin_temp_celsius": 33.7,
        },
    }


def seed_demo_user(fake: FakeWhoop, user: FakeUser, now: dt.datetime) -> None:
    """A week of generated sleeps and recoveries and three workouts ending before `now`."""
    today = now.astimezone(dt.UTC).replace(hour=6, minute=30, second=0, microsecond=0)
    for days_ago in range(7):
        sleep = demo_sleep(end=today - dt.timedelta(days=days_ago), asleep_minutes=420 + days_ago)
        sleep["user_id"] = user.user_id
        recovery = demo_recovery(sleep=sleep, resting_hr=52 + days_ago % 3, hrv_ms=60.0 + days_ago)
        recovery["user_id"] = user.user_id
        user.sleeps.append(sleep)
        user.recoveries.append(recovery)
    base = today.replace(hour=17, minute=0)
    for days_ago, sport, sport_id, minutes in (
        (1, "tennis", 34, 90),
        (3, "running", 0, 40),
        (5, "functional fitness", 48, 50),
    ):
        workout = demo_workout(
            start=base - dt.timedelta(days=days_ago),
            minutes=minutes,
            sport_name=sport,
            sport_id=sport_id,
            avg_hr=140,
            max_hr=176,
        )
        workout["user_id"] = user.user_id
        user.workouts.append(workout)
