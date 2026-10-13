"""The provider adapter contract (docs/INTEGRATIONS.md section 1). WHOOP implements it in J2,
Garmin in J3."""

import datetime as dt
from dataclasses import dataclass, field
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

from app.integrations.http import FetchBudget
from app.services.imports import NormalizedRecovery, NormalizedWorkout

ProviderName = Literal["whoop", "garmin"]
PROVIDER_NAMES: tuple[ProviderName, ...] = ("whoop", "garmin")


@dataclass(frozen=True)
class TokenSet:
    """Tokens from an exchange or refresh. Token fields are excluded from `repr`."""

    access_token: str = field(repr=False)
    refresh_token: str | None = field(repr=False)
    expires_at: dt.datetime | None
    scopes: str


class TokenSource(Protocol):
    """A connection's access token, as the service manages it (refresh on expiry; a forced
    refresh after a `401`)."""

    def access_token(self) -> str: ...

    def refreshed_access_token(self) -> str: ...


@dataclass(frozen=True)
class ProviderData:
    """What one fetch produced, normalized for `app.services.imports.store_import`."""

    workouts: list[NormalizedWorkout]
    recovery: list[NormalizedRecovery]
    recovery_window: tuple[dt.date, dt.date] | None
    """The dates whose recovery values this fetch fully covers (None: recovery not fetched)."""
    complete: bool
    """False when a collection hit the page cap: new items are stored, nothing is deleted."""
    skipped: int
    budget_exhausted: bool = False
    """True when the fetch's time budget ran out (`complete` is then False too): the caller
    stores what was fetched and does not advance `last_sync_at`, so the next sync or the daily
    job fetches the rest."""


class Provider(Protocol):
    name: ProviderName
    enabled: bool
    uses_pkce: bool

    def authorize_url(
        self, *, state: str, redirect_uri: str, code_challenge: str | None
    ) -> str: ...

    def exchange_code(
        self,
        *,
        code: str,
        redirect_uri: str,
        code_verifier: str | None,
        now: dt.datetime | None = None,
        budget: FetchBudget | None = None,
    ) -> TokenSet: ...

    def refresh(self, refresh_token: str, now: dt.datetime | None = None) -> TokenSet: ...

    def revoke(self, auth: TokenSource, budget: FetchBudget | None = None) -> None: ...

    def fetch_user_id(self, auth: TokenSource, budget: FetchBudget | None = None) -> str: ...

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
    ) -> ProviderData: ...

    def fetch_workout(
        self,
        auth: TokenSource,
        record_id: str,
        *,
        not_before: dt.datetime,
        not_after: dt.datetime,
    ) -> NormalizedWorkout | None: ...
