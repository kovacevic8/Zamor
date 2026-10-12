"""The outbound HTTP client of every provider adapter (docs/INTEGRATIONS.md section 6).

One `httpx2.Client` per adapter with a per-call timeout and bounded retries: `429` (honouring
`Retry-After` up to `MAX_BACKOFF_SECONDS`), `5xx` and transport errors are retried
`MAX_RETRIES` times with exponential backoff, then raise `ProviderUnavailableError`. A call made
with a `FetchBudget` never starts or waits past it (`BudgetExhaustedError`). Every other
response is returned to the adapter, which interprets it. Tests and the fake mode pass an
`httpx2.MockTransport`; nothing here ever logs a header, a body or a token.
"""

import datetime as dt
import logging
import time
from collections.abc import Callable, Mapping
from typing import Any

import httpx2

logger = logging.getLogger(__name__)
logging.getLogger("httpx2").setLevel(logging.WARNING)
"""httpx2 logs every request URL at INFO; a Garmin ping callback URL carries a pull token in
its query string (docs/INTEGRATIONS.md section 12.7), so its request lines are never logged."""

MAX_RETRIES = 2
BASE_BACKOFF_SECONDS = 0.5
MAX_BACKOFF_SECONDS = 30.0
MAX_TOKEN_LIFETIME_SECONDS = 365 * 24 * 3600
"""An `expires_in` above this (a year) is clamped: no real token lives longer, and an absurd
value must not overflow the expiry computation."""


class ProviderError(Exception):
    """A provider call failed. `code` is the stable code stored as a connection's
    `last_error_code` (docs/INTEGRATIONS.md section 8); the message never holds a token."""

    code = "invalid_response"


class ProviderUnavailableError(ProviderError):
    """Timeouts, transport errors, `429` or `5xx` after the retries."""

    code = "provider_unavailable"


class ProviderAuthError(ProviderError):
    """The provider refused our credentials: an access token survived no refresh, or the
    refresh token / authorization code was refused."""

    code = "auth_failed"


class BudgetExhaustedError(ProviderError):
    """The fetch's time budget (`FetchBudget`) ran out before this call could be made or
    retried. Not a provider failure: the caller stores what it has and reports `complete:
    false`; it is never stored as a connection's `last_error_code`."""

    code = "budget_exhausted"


class FetchBudget:
    """A total time budget for one fetch (many calls, their retries and `Retry-After` waits),
    so a request-bound fetch ends well before the proxy's timeout. `clock` is injectable for
    tests (monotonic seconds)."""

    def __init__(self, seconds: float, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._deadline = clock() + seconds

    def __repr__(self) -> str:
        return f"FetchBudget(remaining={self.remaining():.1f})"

    def remaining(self) -> float:
        return self._deadline - self._clock()

    def exhausted(self) -> bool:
        return self.remaining() <= 0


class ProviderNotFoundError(ProviderError):
    code = "not_found"


class ProviderResponseError(ProviderError):
    """An unexpected status or a body we cannot read."""

    code = "invalid_response"


def _retry_after(response: httpx2.Response) -> float | None:
    value = response.headers.get("retry-after")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None


class ProviderHttpClient:
    def __init__(
        self,
        *,
        timeout_seconds: float,
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_retries: int = MAX_RETRIES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = httpx2.Client(
            timeout=timeout_seconds, transport=transport, follow_redirects=False
        )
        self._sleep = sleep
        self._max_retries = max_retries
        self._clock = clock

    def __repr__(self) -> str:
        return "ProviderHttpClient()"

    def close(self) -> None:
        self._client.close()

    def budget(self, seconds: float) -> FetchBudget:
        """A `FetchBudget` of `seconds` on this client's clock."""
        return FetchBudget(seconds, clock=self._clock)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, str | int] | None = None,
        data: Mapping[str, str] | None = None,
        budget: FetchBudget | None = None,
    ) -> httpx2.Response:
        """With a `budget`: no call starts once it is exhausted, and a retry whose wait would
        outlast it is not made (`BudgetExhaustedError` instead)."""
        for attempt in range(self._max_retries + 1):
            if budget is not None and budget.exhausted():
                raise BudgetExhaustedError()
            last = attempt == self._max_retries
            backoff = BASE_BACKOFF_SECONDS * (2**attempt)
            try:
                response = self._client.request(
                    method, url, headers=dict(headers or {}), params=params, data=data
                )
            except httpx2.TransportError as exc:
                logger.info(
                    "provider call failed error=%s attempt=%d", type(exc).__name__, attempt + 1
                )
                if last:
                    raise ProviderUnavailableError() from None
                self._wait(backoff, budget)
                continue
            except httpx2.HTTPError as exc:
                # Not a transport problem: the response arrived but cannot be read (e.g. a
                # `Content-Encoding` the body does not match). Not retried.
                logger.info("provider response unreadable error=%s", type(exc).__name__)
                raise ProviderResponseError() from None
            if response.status_code == 429 or response.status_code >= 500:
                logger.info("provider call status=%d attempt=%d", response.status_code, attempt + 1)
                if last:
                    raise ProviderUnavailableError()
                wait = _retry_after(response) if response.status_code == 429 else None
                self._wait(min(MAX_BACKOFF_SECONDS, wait if wait is not None else backoff), budget)
                continue
            return response
        raise ProviderUnavailableError()  # pragma: no cover - the loop always returns or raises

    def _wait(self, seconds: float, budget: FetchBudget | None) -> None:
        if budget is not None and seconds >= budget.remaining():
            logger.info("provider retry skipped reason=budget")
            raise BudgetExhaustedError()
        self._sleep(seconds)


def token_expiry(now: dt.datetime, expires_in: float | None) -> dt.datetime | None:
    """`now + expires_in` seconds, with `expires_in` clamped to (0, one year]; None when the
    provider gave no positive lifetime."""
    if expires_in is None or expires_in <= 0:
        return None
    return now + dt.timedelta(seconds=min(expires_in, MAX_TOKEN_LIFETIME_SECONDS))


def json_object(response: httpx2.Response) -> dict[str, Any]:
    """The response body as a JSON object, or `ProviderResponseError`."""
    try:
        body = response.json()
    except ValueError:
        raise ProviderResponseError() from None
    if not isinstance(body, dict):
        raise ProviderResponseError()
    return body
