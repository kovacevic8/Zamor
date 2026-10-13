"""Garmin Connect Developer Program (Health API) adapter (docs/INTEGRATIONS.md section 12).

OAuth 2.0 with PKCE (S256), then Garmin delivers data to us: **push** (the summaries in the
notification body) or **ping** (a `callbackURL` we fetch with the user's token). We never pull on
a schedule; on connect (and on an athlete's sync) we ask Garmin for a backfill, which arrives the
same way. Every URL is a setting.

Built against the commonly documented Health API shapes; Garmin's field-level specification
could not be read from here, so the items marked "unverified" in docs/INTEGRATIONS.md section 12
are on the pre-launch checklist (live verification with an approved Garmin app).

Reads only what integrations default 1 keeps: workouts (type, start/end, average/max heart
rate, distance), resting heart rate, HRV (RMSSD, `lastNightAvg`) and sleep duration. The mapping
functions are pure and copy named fields only: calories, stress, Body Battery, steps, intensity
minutes, SpO2, respiration, training readiness and everything else never leave this module.
"""

import base64
import datetime as dt
import hashlib
import hmac
import logging
import math
import re
import secrets
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlencode, urlsplit

import httpx2
from pydantic import SecretStr

from app.integrations.base import ProviderName, TokenSet, TokenSource
from app.integrations.http import (
    FetchBudget,
    ProviderAuthError,
    ProviderHttpClient,
    ProviderNotFoundError,
    ProviderResponseError,
    json_object,
    token_expiry,
)
from app.schemas.imports import RECOVERY_BOUNDS
from app.services.imports import NormalizedRecovery, NormalizedWorkout, known_workout_type

logger = logging.getLogger(__name__)

SummaryType = Literal["dailies", "sleeps", "hrv", "activities"]
SUMMARY_TYPES: tuple[SummaryType, ...] = ("dailies", "sleeps", "hrv", "activities")
"""The summary types we subscribe to and read. Every other key of a notification is ignored."""

CONFIDENCE: dict[str, float] = {"resting_hr": 0.9, "hrv_rmssd": 0.85, "sleep_min": 0.8}
"""Expert defaults, the same as WHOOP (docs/INTEGRATIONS.md section 4): overnight resting HR and
HRV; wrist-based sleep staging has its own uncertainty."""

SLEEP_STAGE_FIELDS = (
    "deepSleepDurationInSeconds",
    "lightSleepDurationInSeconds",
    "remSleepInSeconds",
)
"""Minutes asleep = deep + light + REM (awake time excluded)."""

MAX_WORKOUT_HOURS = 24
HR_BOUNDS = (20.0, 250.0)
DISTANCE_MAX_M = 1_000_000.0
MAX_OFFSET_SECONDS = 14 * 3600
BACKFILL_MAX_DAYS = 90
"""Garmin limits one backfill request to a 90-day window; longer windows are split."""
API_PATH_PREFIX = "/wellness-api/rest/"
"""Every Garmin API path (and every acceptable ping `callbackURL` path) starts with this."""
MAX_CALLBACK_URL_CHARS = 2048
_ID = re.compile(r"[A-Za-z0-9._:-]{1,64}")
_USER_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PERMISSION = re.compile(r"[A-Z0-9_]{1,64}")
_QUERY_SAFE = re.compile(r"[A-Za-z0-9._~%=&+-]*")


# --- PKCE -------------------------------------------------------------------------------------


def code_challenge(verifier: str) -> str:
    """S256: `base64url(sha256(verifier))` without padding (RFC 7636)."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def new_code_verifier() -> str:
    """64 random bytes, base64url: 86 characters from the RFC 7636 alphabet (43-128 allowed)."""
    return secrets.token_urlsafe(64)


# --- parsing helpers --------------------------------------------------------------------------


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _calendar_date(value: object) -> dt.date | None:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def _bounded(metric: str, value: float | None) -> float | None:
    if value is None:
        return None
    low, high = RECOVERY_BOUNDS[metric]
    return value if low <= value <= high else None


def user_id_of(record: Mapping[str, Any]) -> str | None:
    """A notification item's `userId` (Garmin's opaque user id), else None."""
    value = record.get("userId")
    if isinstance(value, str) and _USER_ID.fullmatch(value):
        return value
    return None


# --- mapping (pure) ---------------------------------------------------------------------------


def map_activity(
    record: Mapping[str, Any], *, not_before: dt.datetime, not_after: dt.datetime
) -> NormalizedWorkout | None:
    """An activity summary as a `NormalizedWorkout`, or None when it is not kept (unreadable,
    implausible or outside the import window). Copies only `summaryId`, `activityType`,
    `startTimeInSeconds`, `durationInSeconds`, `averageHeartRateInBeatsPerMinute`,
    `maxHeartRateInBeatsPerMinute` and `distanceInMeters`. `startTimeOffsetInSeconds` is not
    read: the local date comes from the athlete's profile timezone (the shared reconciliation
    path, as for WHOOP)."""
    key = record.get("summaryId")
    start_s = _number(record.get("startTimeInSeconds"))
    duration_s = _number(record.get("durationInSeconds"))
    if not isinstance(key, str) or not _ID.fullmatch(key) or start_s is None or duration_s is None:
        return None
    if duration_s <= 0 or duration_s > MAX_WORKOUT_HOURS * 3600:
        return None
    try:
        start = dt.datetime.fromtimestamp(start_s, tz=dt.UTC)
    except (OverflowError, OSError, ValueError):
        return None
    end = start + dt.timedelta(seconds=duration_s)
    if not not_before <= start <= not_after:
        return None
    activity_type = record.get("activityType")
    workout_type = (
        known_workout_type(activity_type)
        if isinstance(activity_type, str) and activity_type.strip()
        else "other"
    )
    avg_hr = _number(record.get("averageHeartRateInBeatsPerMinute"))
    max_hr = _number(record.get("maxHeartRateInBeatsPerMinute"))
    distance = _number(record.get("distanceInMeters"))
    return NormalizedWorkout(
        source_key=key,
        workout_type=workout_type,
        start=start,
        end=end,
        avg_hr=avg_hr if avg_hr is not None and HR_BOUNDS[0] <= avg_hr <= HR_BOUNDS[1] else None,
        max_hr=max_hr if max_hr is not None and HR_BOUNDS[0] <= max_hr <= HR_BOUNDS[1] else None,
        distance_m=distance if distance is not None and 0 <= distance <= DISTANCE_MAX_M else None,
    )


def sleep_minutes(record: Mapping[str, Any]) -> float | None:
    """Minutes asleep in a sleep summary (deep + light + REM), else None."""
    total = 0.0
    for name in SLEEP_STAGE_FIELDS:
        value = _number(record.get(name))
        if value is None:
            value = 0.0 if name == "remSleepInSeconds" else None  # REM: older devices omit it
        if value is None or value < 0:
            return None
        total += value
    return total / 60.0


@dataclass(frozen=True)
class MappedSummaries:
    workouts: list[NormalizedWorkout]
    recovery: list[NormalizedRecovery]
    skipped: int


def map_summaries(
    kind: SummaryType,
    records: Sequence[Mapping[str, Any]],
    *,
    not_before: dt.datetime,
    not_after: dt.datetime,
    first: dt.date,
    last: dt.date,
) -> MappedSummaries:
    """Normalize one summary type. Recovery values are dated by `calendarDate` and kept only in
    [first, last] (the import window as local dates); a later summary for the same metric and
    date replaces an earlier one in the same delivery (Garmin re-sends updated summaries), and
    so does a later activity with the same `summaryId`.
    `skipped` counts items of a kept type that were unreadable or implausible."""
    by_key: dict[str, NormalizedWorkout] = {}
    by_day: dict[tuple[str, dt.date], NormalizedRecovery] = {}
    skipped = 0
    for record in records:
        if kind == "activities":
            mapped = map_activity(record, not_before=not_before, not_after=not_after)
            if mapped is None:
                skipped += 1
            else:
                by_key.pop(mapped.source_key, None)
                by_key[mapped.source_key] = mapped  # a repeated summaryId: the last one wins
            continue
        day = _calendar_date(record.get("calendarDate"))
        if day is None:
            skipped += 1
            continue
        if not first <= day <= last:
            skipped += 1
            continue
        metric: str
        raw: float | None
        if kind == "dailies":
            metric, raw = "resting_hr", _number(record.get("restingHeartRateInBeatsPerMinute"))
            if raw is None:
                continue  # a daily without a resting HR: nothing we keep
        elif kind == "sleeps":
            metric, raw = "sleep_min", sleep_minutes(record)
            raw = round(raw, 1) if raw is not None else None
        else:  # hrv
            metric, raw = "hrv_rmssd", _number(record.get("lastNightAvg"))
            raw = round(raw, 1) if raw is not None else None
        value = _bounded(metric, raw)
        if value is None:
            skipped += 1
            continue
        by_day[(metric, day)] = NormalizedRecovery(metric, day, value, CONFIDENCE[metric])
    return MappedSummaries(list(by_key.values()), list(by_day.values()), skipped)


# --- notifications ----------------------------------------------------------------------------


@dataclass
class Notification:
    """A push / ping body, split by what we do with it. Items without a readable `userId` are
    dropped here; unknown keys are ignored."""

    pushed: dict[str, dict[SummaryType, list[Mapping[str, Any]]]] = field(default_factory=dict)
    """user id -> summary type -> records (push)."""
    pings: list[tuple[str, SummaryType, str]] = field(default_factory=list)
    """(user id, summary type, callbackURL) (ping)."""
    deregistrations: list[str] = field(default_factory=list)
    permission_changes: list[tuple[str, frozenset[str]]] = field(default_factory=list)
    unreadable: int = 0


def parse_notification(body: object) -> Notification | None:
    """Split a notification body; None when it is not a JSON object."""
    if not isinstance(body, Mapping):
        return None
    out = Notification()
    for key, items in body.items():
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, Mapping):
                out.unreadable += 1
                continue
            user_id = user_id_of(item)
            if user_id is None:
                out.unreadable += 1
                continue
            if key == "deregistrations":
                out.deregistrations.append(user_id)
            elif key == "userPermissionsChange":
                permissions = item.get("permissions")
                if not isinstance(permissions, list):
                    out.unreadable += 1
                    continue
                out.permission_changes.append(
                    (
                        user_id,
                        frozenset(
                            p
                            for p in permissions
                            if isinstance(p, str) and _PERMISSION.fullmatch(p)
                        ),
                    )
                )
            elif key in SUMMARY_TYPES:
                kind: SummaryType = key
                url = item.get("callbackURL")
                if url is not None:
                    if isinstance(url, str):
                        out.pings.append((user_id, kind, url))
                    else:
                        out.unreadable += 1
                    continue
                out.pushed.setdefault(user_id, {}).setdefault(kind, []).append(item)
    return out


def safe_callback_url(url: str, api_base_url: str, kind: SummaryType) -> str | None:
    """The ping `callbackURL` rebuilt from validated parts, or None (SSRF guard): `https`, the
    host exactly the configured Garmin API host (no user info, no other port than 443), the path
    the summary type's own `/wellness-api/rest/{kind}` endpoint, a plain query and no fragment.
    The request then goes to the rebuilt URL, never the raw string."""
    if len(url) > MAX_CALLBACK_URL_CHARS or any(c.isspace() or ord(c) < 32 for c in url):
        return None
    if "\\" in url:
        return None
    expected_host = (urlsplit(api_base_url).hostname or "").lower()
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != "https" or not expected_host:
        return None
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return None
    if port not in (None, 443):
        return None
    netloc = parts.netloc.lower()
    if netloc not in (expected_host, f"{expected_host}:443") or parts.hostname != expected_host:
        return None
    if parts.fragment or parts.path != f"{API_PATH_PREFIX}{kind}":
        return None
    if not _QUERY_SAFE.fullmatch(parts.query):
        return None
    return f"https://{expected_host}{parts.path}" + (f"?{parts.query}" if parts.query else "")


def path_secret_matches(expected: SecretStr | None, given: str) -> bool:
    """Constant-time comparison of the webhook path secret."""
    if expected is None:
        return False
    return hmac.compare_digest(
        expected.get_secret_value().encode("utf-8"), given.encode("utf-8", "replace")
    )


def _json_any(response: httpx2.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        raise ProviderResponseError() from None


# --- the adapter ------------------------------------------------------------------------------


@dataclass(frozen=True)
class GarminEndpoints:
    authorize_url: str
    token_url: str
    api_base_url: str


class GarminProvider:
    """The Garmin adapter. Holds the client credentials and the webhook path secret (never in
    `repr`) and an HTTP client."""

    name: ProviderName = "garmin"
    uses_pkce = True

    def __init__(
        self,
        *,
        enabled: bool,
        client_id: str | None,
        client_secret: SecretStr | None,
        webhook_path_secret: SecretStr | None,
        required_permissions: frozenset[str],
        endpoints: GarminEndpoints,
        http: ProviderHttpClient,
    ) -> None:
        self.enabled = enabled
        self._client_id = client_id or ""
        self._client_secret = client_secret
        self._webhook_path_secret = webhook_path_secret
        self.required_permissions = required_permissions
        self.endpoints = endpoints
        self.http = http

    def __repr__(self) -> str:
        return f"GarminProvider(enabled={self.enabled})"

    def webhook_path_matches(self, given: str) -> bool:
        return self.enabled and path_secret_matches(self._webhook_path_secret, given)

    def _secret(self) -> str:
        if self._client_secret is None:
            raise ProviderAuthError()
        return self._client_secret.get_secret_value()

    def _api(self, path: str) -> str:
        return f"{self.endpoints.api_base_url.rstrip('/')}{path}"

    # --- OAuth ------------------------------------------------------------------------------

    def authorize_url(self, *, state: str, redirect_uri: str, code_challenge: str | None) -> str:
        if not code_challenge:
            raise ValueError("Garmin needs a PKCE code challenge")
        query = urlencode(
            {
                "client_id": self._client_id,
                "response_type": "code",
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
                "redirect_uri": redirect_uri,
                "state": state,
            }
        )
        separator = "&" if "?" in self.endpoints.authorize_url else "?"
        return f"{self.endpoints.authorize_url}{separator}{query}"

    def _token_request(
        self, form: dict[str, str], now: dt.datetime, budget: FetchBudget | None = None
    ) -> TokenSet:
        response = self.http.request("POST", self.endpoints.token_url, data=form, budget=budget)
        if response.status_code in (400, 401, 403):
            raise ProviderAuthError()
        if response.status_code != 200:
            raise ProviderResponseError()
        body = json_object(response)
        access = body.get("access_token")
        refresh = body.get("refresh_token")
        expires_in = _number(body.get("expires_in"))
        if not isinstance(access, str) or not access:
            raise ProviderResponseError()
        return TokenSet(
            access_token=access,
            refresh_token=refresh if isinstance(refresh, str) and refresh else None,
            expires_at=token_expiry(now, expires_in),
            scopes=str(body.get("scope") or "")[:255],
        )

    def exchange_code(
        self,
        *,
        code: str,
        redirect_uri: str,
        code_verifier: str | None,
        now: dt.datetime | None = None,
        budget: FetchBudget | None = None,
    ) -> TokenSet:
        if not code_verifier:
            raise ProviderAuthError()
        return self._token_request(
            {
                "grant_type": "authorization_code",
                "client_id": self._client_id,
                "client_secret": self._secret(),
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": redirect_uri,
            },
            now or dt.datetime.now(dt.UTC),
            budget,
        )

    def refresh(self, refresh_token: str, now: dt.datetime | None = None) -> TokenSet:
        return self._token_request(
            {
                "grant_type": "refresh_token",
                "client_id": self._client_id,
                "client_secret": self._secret(),
                "refresh_token": refresh_token,
            },
            now or dt.datetime.now(dt.UTC),
        )

    # --- API calls --------------------------------------------------------------------------

    def _send(
        self,
        method: str,
        auth: TokenSource,
        url: str,
        params: Mapping[str, str | int] | None = None,
        budget: FetchBudget | None = None,
    ) -> httpx2.Response:
        """One call with the connection's token; a `401` refreshes once and retries."""
        response = self.http.request(
            method,
            url,
            headers={"Authorization": f"Bearer {auth.access_token()}"},
            params=params,
            budget=budget,
        )
        if response.status_code == 401:
            response = self.http.request(
                method,
                url,
                headers={"Authorization": f"Bearer {auth.refreshed_access_token()}"},
                params=params,
                budget=budget,
            )
            if response.status_code == 401:
                raise ProviderAuthError()
        if response.status_code == 403:
            raise ProviderAuthError()
        if response.status_code == 404:
            raise ProviderNotFoundError()
        return response

    def revoke(self, auth: TokenSource, budget: FetchBudget | None = None) -> None:
        """`DELETE /wellness-api/rest/user/registration`: deregisters the user for this app."""
        response = self._send(
            "DELETE", auth, self._api(f"{API_PATH_PREFIX}user/registration"), budget=budget
        )
        if response.status_code not in (200, 202, 204):
            raise ProviderResponseError()

    def fetch_user_id(self, auth: TokenSource, budget: FetchBudget | None = None) -> str:
        response = self._send("GET", auth, self._api(f"{API_PATH_PREFIX}user/id"), budget=budget)
        if response.status_code != 200:
            raise ProviderResponseError()
        user_id = user_id_of(json_object(response))
        if user_id is None:
            raise ProviderResponseError()
        return user_id

    def fetch_permissions(
        self, auth: TokenSource, budget: FetchBudget | None = None
    ) -> frozenset[str]:
        """The user's current permissions for this app (a JSON array of names; an object with
        a `permissions` array is accepted too)."""
        response = self._send(
            "GET", auth, self._api(f"{API_PATH_PREFIX}user/permissions"), budget=budget
        )
        if response.status_code != 200:
            raise ProviderResponseError()
        body = _json_any(response)
        if isinstance(body, Mapping):
            body = body.get("permissions")
        if not isinstance(body, list):
            raise ProviderResponseError()
        return frozenset(p for p in body if isinstance(p, str) and _PERMISSION.fullmatch(p))

    def missing_permissions(self, granted: frozenset[str]) -> frozenset[str]:
        return self.required_permissions - granted

    def request_backfill(
        self,
        auth: TokenSource,
        *,
        start: dt.datetime,
        end: dt.datetime,
        budget: FetchBudget | None = None,
    ) -> int:
        """Ask Garmin to (re)send every summary type for [start, end), in windows of at most
        `BACKFILL_MAX_DAYS`. Asynchronous: the data arrives as push / ping notifications.
        `409` (a duplicate request for a window already backfilled) counts as done. Returns the
        number of requests made."""
        requests = 0
        window_start = start
        while window_start < end:
            window_end = min(end, window_start + dt.timedelta(days=BACKFILL_MAX_DAYS))
            params: dict[str, str | int] = {
                "summaryStartTimeInSeconds": int(window_start.timestamp()),
                "summaryEndTimeInSeconds": int(window_end.timestamp()),
            }
            for kind in SUMMARY_TYPES:
                url = self._api(f"{API_PATH_PREFIX}backfill/{kind}")
                response = self._send("GET", auth, url, params, budget=budget)
                requests += 1
                if response.status_code not in (200, 202, 204, 409):
                    raise ProviderResponseError()
            window_start = window_end
        return requests

    def fetch_ping(
        self, auth: TokenSource, kind: SummaryType, callback_url: str
    ) -> list[Mapping[str, Any]]:
        """Fetch one ping's summaries. The URL must pass `safe_callback_url` (the caller has
        checked; checked again here). The body is a JSON array of summaries (an object keyed by
        the summary type is accepted too)."""
        url = safe_callback_url(callback_url, self.endpoints.api_base_url, kind)
        if url is None:
            raise ProviderResponseError()
        response = self._send("GET", auth, url)
        if response.status_code != 200:
            raise ProviderResponseError()
        body = _json_any(response)
        if isinstance(body, Mapping):
            body = body.get(kind)
        if not isinstance(body, list):
            raise ProviderResponseError()
        return [item for item in body if isinstance(item, Mapping)]
