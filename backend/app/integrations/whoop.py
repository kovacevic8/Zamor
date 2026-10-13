"""WHOOP API v2 adapter (docs/INTEGRATIONS.md sections 3-5).

Reads only what docs/PROGRESS.md integrations default 1 keeps: workouts (type, start/end,
average/max heart rate, distance), resting heart rate, HRV (RMSSD) and sleep duration. The
mapping functions are pure and copy named fields only, so every other field of a WHOOP record
(Recovery score, Strain, kilojoules, SpO2, skin temperature, sleep performance and need, ...)
never leaves this module. Only `SCORED` records are used.
"""

import base64
import datetime as dt
import hashlib
import hmac
import logging
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from pydantic import SecretStr

from app.integrations.base import ProviderData, ProviderName, TokenSet, TokenSource
from app.integrations.http import (
    BudgetExhaustedError,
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

PAGE_LIMIT = 25
"""WHOOP's maximum page size for every collection."""
SCORED = "SCORED"
RECOVERY_FETCH_MARGIN = dt.timedelta(days=3)
"""Sleeps and recoveries are fetched from this long before the window start, so that every
wake-up date from the window start on is complete (a sleep ends up to a day after it starts,
and local dates differ from UTC by up to 14 hours)."""
MAX_SLEEP_LOOKUPS = 10
"""Recoveries whose sleep is not in the fetched window: at most this many `GET sleep/{id}`."""
MAX_WORKOUT_HOURS = 24
HR_BOUNDS = (20.0, 250.0)
DISTANCE_MAX_M = 1_000_000.0

CONFIDENCE: dict[str, float] = {"resting_hr": 0.9, "hrv_rmssd": 0.85, "sleep_min": 0.8}
"""Expert defaults (docs/INTEGRATIONS.md section 4): resting HR and HRV are overnight
measurements during sleep; wrist-based sleep staging has its own uncertainty."""

SLEEP_STAGE_FIELDS = (
    "total_light_sleep_time_milli",
    "total_slow_wave_sleep_time_milli",
    "total_rem_sleep_time_milli",
)
"""Minutes asleep = light + slow wave + REM (awake and no-data time excluded)."""

WEBHOOK_MAX_AGE = dt.timedelta(minutes=5)
_OFFSET = re.compile(r"^([+-])(\d{2}):?(\d{2})$")


# --- parsing helpers --------------------------------------------------------------------------


def parse_instant(value: object) -> dt.datetime | None:
    """An ISO-8601 instant with a timezone (WHOOP sends `...Z`), else None."""
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(dt.UTC)


def parse_offset(value: object) -> dt.timezone | None:
    """WHOOP's `timezone_offset` (`-05:00`) as a fixed offset, else None."""
    if not isinstance(value, str):
        return None
    match = _OFFSET.match(value.strip())
    if match is None:
        return None
    sign, hours, minutes = match.groups()
    delta = dt.timedelta(hours=int(hours), minutes=int(minutes))
    if delta > dt.timedelta(hours=14):
        return None
    return dt.timezone(-delta if sign == "-" else delta)


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _score(record: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The record's `score` when it is `SCORED`, else None."""
    if record.get("score_state") != SCORED:
        return None
    score = record.get("score")
    return score if isinstance(score, Mapping) else None


def _record_id(record: Mapping[str, Any]) -> str | None:
    value = record.get("id")
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9-]{1,64}", value):
        return value.lower()
    return None


# --- mapping (pure) ---------------------------------------------------------------------------


def map_workout(
    record: Mapping[str, Any], *, not_before: dt.datetime, not_after: dt.datetime
) -> NormalizedWorkout | None:
    """A scored WHOOP workout as a `NormalizedWorkout`, or None when it is not kept (not
    scored, unreadable, implausible or outside the import window). Copies only `id`, `start`,
    `end`, `sport_name`, `score.average_heart_rate`, `score.max_heart_rate` and
    `score.distance_meter`."""
    score = _score(record)
    key = _record_id(record)
    start = parse_instant(record.get("start"))
    end = parse_instant(record.get("end"))
    if score is None or key is None or start is None or end is None:
        return None
    if end <= start or end - start > dt.timedelta(hours=MAX_WORKOUT_HOURS):
        return None
    if not not_before <= start <= not_after:
        return None
    sport = record.get("sport_name")
    workout_type = known_workout_type(sport) if isinstance(sport, str) and sport else "other"
    avg_hr = _number(score.get("average_heart_rate"))
    max_hr = _number(score.get("max_heart_rate"))
    distance = _number(score.get("distance_meter"))
    return NormalizedWorkout(
        source_key=key,
        workout_type=workout_type,
        start=start,
        end=end,
        avg_hr=avg_hr if avg_hr is not None and HR_BOUNDS[0] <= avg_hr <= HR_BOUNDS[1] else None,
        max_hr=max_hr if max_hr is not None and HR_BOUNDS[0] <= max_hr <= HR_BOUNDS[1] else None,
        distance_m=distance if distance is not None and 0 <= distance <= DISTANCE_MAX_M else None,
    )


def sleep_wake_date(record: Mapping[str, Any], fallback: ZoneInfo) -> dt.date | None:
    """The local date the sleep ended: `end` shifted by the sleep's own `timezone_offset`
    (where the athlete woke up), or by `fallback` (the athlete's profile timezone) when the
    offset is missing or unreadable."""
    end = parse_instant(record.get("end"))
    if end is None:
        return None
    offset = parse_offset(record.get("timezone_offset"))
    return end.astimezone(offset if offset is not None else fallback).date()


def sleep_minutes(record: Mapping[str, Any]) -> float | None:
    """Minutes asleep in a scored sleep (light + slow wave + REM), else None."""
    score = _score(record)
    if score is None:
        return None
    stages = score.get("stage_summary")
    if not isinstance(stages, Mapping):
        return None
    total = 0.0
    for name in SLEEP_STAGE_FIELDS:
        value = _number(stages.get(name))
        if value is None or value < 0:
            return None
        total += value
    return total / 60_000.0


def _bounded(metric: str, value: float | None) -> float | None:
    if value is None:
        return None
    low, high = RECOVERY_BOUNDS[metric]
    return value if low <= value <= high else None


def recovery_values(
    record: Mapping[str, Any], day: dt.date
) -> tuple[list[NormalizedRecovery], int]:
    """Resting HR and HRV (RMSSD) of a scored recovery dated `day`, and how many of the two
    were dropped (implausible or missing). Copies only `score.resting_heart_rate` and
    `score.hrv_rmssd_milli`."""
    score = _score(record)
    if score is None:
        return [], 1
    out: list[NormalizedRecovery] = []
    dropped = 0
    resting = _bounded("resting_hr", _number(score.get("resting_heart_rate")))
    hrv = _number(score.get("hrv_rmssd_milli"))
    hrv = _bounded("hrv_rmssd", round(hrv, 1) if hrv is not None else None)
    for metric, value in (("resting_hr", resting), ("hrv_rmssd", hrv)):
        if value is None:
            dropped += 1
            continue
        out.append(NormalizedRecovery(metric, day, value, CONFIDENCE[metric]))
    return out, dropped


def sleep_values(
    sleeps: list[Mapping[str, Any]],
    *,
    fallback: ZoneInfo,
    first: dt.date,
    last: dt.date,
) -> tuple[list[NormalizedRecovery], int]:
    """`sleep_min` per wake-up date in [first, last]: the sum over every scored sleep (naps
    included) that ended on that date. Returns the values and the number of sleeps dropped."""
    totals: dict[dt.date, float] = {}
    dropped = 0
    for record in sleeps:
        minutes = sleep_minutes(record)
        day = sleep_wake_date(record, fallback)
        if day is None or not first <= day <= last:
            continue
        if minutes is None:
            dropped += 1
            continue
        totals[day] = totals.get(day, 0.0) + minutes
    out: list[NormalizedRecovery] = []
    for day, minutes in sorted(totals.items()):
        value = _bounded("sleep_min", round(minutes, 1))
        if value is None:
            dropped += 1
            continue
        out.append(NormalizedRecovery("sleep_min", day, value, CONFIDENCE["sleep_min"]))
    return out, dropped


# --- webhooks ---------------------------------------------------------------------------------


class WebhookSignatureError(Exception):
    """Missing headers, a bad signature or a stale timestamp (never distinguished to callers)."""


def webhook_signature(secret: str, timestamp: str, body: bytes) -> str:
    """`base64(HMAC-SHA256(key=client_secret, msg=timestamp + raw_body))` (WHOOP's spec)."""
    digest = hmac.new(secret.encode("utf-8"), timestamp.encode("utf-8") + body, hashlib.sha256)
    return base64.b64encode(digest.digest()).decode("ascii")


def verify_webhook(
    *,
    secret: str,
    body: bytes,
    signature: str | None,
    timestamp: str | None,
    now: dt.datetime,
) -> None:
    """Raise `WebhookSignatureError` unless the signature matches (constant time) and the
    timestamp (milliseconds since the epoch) is within `WEBHOOK_MAX_AGE` of `now`."""
    if (
        not signature
        or not timestamp
        or not timestamp.isascii()
        or not timestamp.isdigit()
        or len(timestamp) > 13
    ):
        raise WebhookSignatureError()
    try:
        sent = dt.datetime.fromtimestamp(int(timestamp) / 1000.0, tz=dt.UTC)
    except (ValueError, OverflowError, OSError):
        raise WebhookSignatureError() from None
    if abs(now - sent) > WEBHOOK_MAX_AGE:
        raise WebhookSignatureError()
    expected = webhook_signature(secret, timestamp, body)
    if not hmac.compare_digest(expected.encode("ascii"), signature.strip().encode("utf-8")):
        raise WebhookSignatureError()


# --- the adapter ------------------------------------------------------------------------------


@dataclass(frozen=True)
class WhoopEndpoints:
    authorize_url: str
    token_url: str
    api_base_url: str


class WhoopProvider:
    """The WHOOP adapter. Holds the client credentials (never in `repr`) and an HTTP client."""

    name: ProviderName = "whoop"
    uses_pkce = False

    def __init__(
        self,
        *,
        enabled: bool,
        client_id: str | None,
        client_secret: SecretStr | None,
        scopes: str,
        endpoints: WhoopEndpoints,
        http: ProviderHttpClient,
        max_pages: int,
    ) -> None:
        self.enabled = enabled
        self._client_id = client_id or ""
        self._client_secret = client_secret
        self.scopes = scopes
        self.endpoints = endpoints
        self.http = http
        self.max_pages = max_pages

    def __repr__(self) -> str:
        return f"WhoopProvider(enabled={self.enabled})"

    @property
    def webhook_secret(self) -> str | None:
        return self._client_secret.get_secret_value() if self._client_secret else None

    def _secret(self) -> str:
        if self._client_secret is None:
            raise ProviderAuthError()
        return self._client_secret.get_secret_value()

    def _api(self, path: str) -> str:
        return f"{self.endpoints.api_base_url.rstrip('/')}{path}"

    # --- OAuth ------------------------------------------------------------------------------

    def authorize_url(self, *, state: str, redirect_uri: str, code_challenge: str | None) -> str:
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self._client_id,
                "redirect_uri": redirect_uri,
                "scope": self.scopes,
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
            scopes=str(body.get("scope") or self.scopes)[:255],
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
        return self._token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": self._client_id,
                "client_secret": self._secret(),
            },
            now or dt.datetime.now(dt.UTC),
            budget,
        )

    def refresh(self, refresh_token: str, now: dt.datetime | None = None) -> TokenSet:
        return self._token_request(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": self._client_id,
                "client_secret": self._secret(),
                "scope": "offline",
            },
            now or dt.datetime.now(dt.UTC),
        )

    # --- API calls --------------------------------------------------------------------------

    def _call(
        self,
        method: str,
        auth: TokenSource,
        path: str,
        params: Mapping[str, str | int] | None = None,
        budget: FetchBudget | None = None,
    ) -> Any:
        """One API call with the connection's token; a `401` refreshes once and retries."""
        url = self._api(path)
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
        if response.status_code == 404:
            raise ProviderNotFoundError()
        if response.status_code in (200, 201):
            return json_object(response)
        if response.status_code == 204 and method == "DELETE":
            return {}
        if response.status_code == 403:
            raise ProviderAuthError()
        raise ProviderResponseError()

    def revoke(self, auth: TokenSource, budget: FetchBudget | None = None) -> None:
        """`DELETE /v2/user/access`: ends this app's access for the user."""
        self._call("DELETE", auth, "/v2/user/access", budget=budget)

    def fetch_user_id(self, auth: TokenSource, budget: FetchBudget | None = None) -> str:
        body = self._call("GET", auth, "/v2/user/profile/basic", budget=budget)
        user_id = body.get("user_id")
        if isinstance(user_id, bool) or not isinstance(user_id, int | str):
            raise ProviderResponseError()
        text = str(user_id)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", text):
            raise ProviderResponseError()
        return text

    def _collection(
        self,
        auth: TokenSource,
        path: str,
        start: dt.datetime,
        end: dt.datetime,
        budget: FetchBudget | None = None,
    ) -> tuple[list[Mapping[str, Any]], bool, bool]:
        """Every record of a collection in [start, end), paging with `nextToken`. Returns the
        records, whether the collection is complete (False when the page cap or the budget was
        reached first) and whether the budget ran out (the records of the pages read so far
        are returned)."""
        records: list[Mapping[str, Any]] = []
        token: str | None = None
        for _ in range(self.max_pages):
            params: dict[str, str | int] = {
                "limit": PAGE_LIMIT,
                "start": _iso(start),
                "end": _iso(end),
            }
            if token:
                params["nextToken"] = token
            try:
                body = self._call("GET", auth, path, params, budget)
            except BudgetExhaustedError:
                logger.info("whoop collection stopped reason=budget path=%s", path)
                return records, False, True
            page = body.get("records")
            if not isinstance(page, list):
                raise ProviderResponseError()
            records.extend(item for item in page if isinstance(item, Mapping))
            next_token = body.get("next_token")
            if not next_token:
                return records, True, False
            if not isinstance(next_token, str):
                raise ProviderResponseError()
            token = next_token
        logger.info("whoop collection page cap reached path=%s", path)
        return records, False, False

    def _sleep_by_id(
        self, auth: TokenSource, sleep_id: str, budget: FetchBudget | None = None
    ) -> Mapping[str, Any] | None:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", sleep_id):
            return None
        try:
            body = self._call("GET", auth, f"/v2/activity/sleep/{sleep_id}", budget=budget)
        except ProviderNotFoundError:
            return None
        return body if isinstance(body, Mapping) else None

    def sleep_wake_date_by_id(
        self,
        auth: TokenSource,
        sleep_id: str,
        fallback: ZoneInfo,
        budget: FetchBudget | None = None,
    ) -> dt.date | None:
        record = self._sleep_by_id(auth, sleep_id, budget)
        return sleep_wake_date(record, fallback) if record is not None else None

    def fetch_workout(
        self,
        auth: TokenSource,
        record_id: str,
        *,
        not_before: dt.datetime,
        not_after: dt.datetime,
    ) -> NormalizedWorkout | None:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", record_id):
            return None
        try:
            body = self._call("GET", auth, f"/v2/activity/workout/{record_id}")
        except ProviderNotFoundError:
            return None
        return map_workout(body, not_before=not_before, not_after=not_after)

    def fetch_window(
        self,
        auth: TokenSource,
        *,
        start: dt.datetime,
        end: dt.datetime,
        not_before: dt.datetime,
        not_after: dt.datetime,
        include_workouts: bool = True,
        include_recovery: bool = True,
        fallback_tz: ZoneInfo | None = None,
        budget: FetchBudget | None = None,
    ) -> ProviderData:
        """Workouts that started in [start, end) and recovery values (resting HR, HRV RMSSD,
        sleep) for every wake-up date from `start`'s UTC date to `end`'s, normalized.

        With a `budget`: when it runs out, the workouts read so far are kept (each stands
        alone), but recovery is dropped unless both its collections were read in full (a
        partial sleep list would under-count a day's sleep and replace a correct value);
        `complete` and `budget_exhausted` are then set."""
        tz = fallback_tz or ZoneInfo("UTC")
        complete = True
        exhausted = False
        skipped = 0
        workouts: list[NormalizedWorkout] = []
        if include_workouts:
            records, done, exhausted = self._collection(
                auth, "/v2/activity/workout", start, end, budget
            )
            complete = complete and done
            for record in records:
                mapped = map_workout(record, not_before=not_before, not_after=not_after)
                if mapped is None:
                    skipped += 1
                else:
                    workouts.append(mapped)
        recovery: list[NormalizedRecovery] = []
        window: tuple[dt.date, dt.date] | None = None
        if include_recovery and not exhausted:
            recovery, window, skipped_recovery, done_recovery, exhausted = self._fetch_recovery(
                auth, start, end, not_before, not_after, tz, budget
            )
            skipped += skipped_recovery
            complete = complete and done_recovery
        if exhausted:
            complete = False
        return ProviderData(
            workouts=workouts,
            recovery=recovery,
            recovery_window=window,
            complete=complete,
            skipped=skipped,
            budget_exhausted=exhausted,
        )

    def _fetch_recovery(
        self,
        auth: TokenSource,
        start: dt.datetime,
        end: dt.datetime,
        not_before: dt.datetime,
        not_after: dt.datetime,
        tz: ZoneInfo,
        budget: FetchBudget | None,
    ) -> tuple[list[NormalizedRecovery], tuple[dt.date, dt.date] | None, int, bool, bool]:
        """Recovery values, their window, skipped count, completeness and whether the budget
        ran out (then no values and no window)."""
        first = max(start, not_before).astimezone(dt.UTC).date()
        last = min(end, not_after).astimezone(dt.UTC).date()
        fetch_from = start - RECOVERY_FETCH_MARGIN
        sleeps, done_sleeps, out_of_time = self._collection(
            auth, "/v2/activity/sleep", fetch_from, end, budget
        )
        if out_of_time:
            return [], None, 0, False, True
        recoveries, done_recoveries, out_of_time = self._collection(
            auth, "/v2/recovery", fetch_from, end, budget
        )
        if out_of_time:
            return [], None, 0, False, True
        recovery: list[NormalizedRecovery] = []
        values, skipped = sleep_values(sleeps, fallback=tz, first=first, last=last)
        recovery.extend(values)
        wake_dates: dict[str, dt.date | None] = {}
        for record in sleeps:
            key = _record_id(record)
            if key is not None:
                wake_dates[key] = sleep_wake_date(record, tz)
        lookups = 0
        for record in recoveries:
            sleep_id = record.get("sleep_id")
            if not isinstance(sleep_id, str):
                skipped += 1
                continue
            sleep_key = sleep_id.lower()
            if sleep_key not in wake_dates:
                if lookups >= MAX_SLEEP_LOOKUPS:
                    skipped += 1
                    continue
                lookups += 1
                try:
                    wake_dates[sleep_key] = self.sleep_wake_date_by_id(auth, sleep_key, tz, budget)
                except BudgetExhaustedError:
                    return [], None, 0, False, True
            day = wake_dates[sleep_key]
            if day is None:
                skipped += 1
                continue
            if not first <= day <= last:
                continue
            values, dropped = recovery_values(record, day)
            recovery.extend(values)
            skipped += dropped
        return recovery, (first, last), skipped, done_sleeps and done_recoveries, False


def _iso(value: dt.datetime) -> str:
    return value.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.") + (
        f"{value.astimezone(dt.UTC).microsecond // 1000:03d}Z"
    )
