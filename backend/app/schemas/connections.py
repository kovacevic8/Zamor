"""Provider connections API contracts (docs/API.md "Connections", docs/INTEGRATIONS.md).

Nothing here ever carries a token, a scope list or the provider's user id: a connection is
shown to its owner as provider, availability, status, times and a fixed error code.
"""

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.imports import ImportCounts

ProviderName = Literal["whoop", "garmin"]
ConnectionStatus = Literal["not_connected", "active", "error", "revoked"]
ConnectionErrorCode = Literal[
    "provider_unavailable",
    "auth_failed",
    "reauthorize",
    "token_unreadable",
    "invalid_response",
    "permissions_missing",
]
"""`permissions_missing` (Garmin, J6): the athlete withdrew a permission Zamor needs (status
`error`); distinct from `reauthorize` (repeated authorization failures)."""
AppPath = Annotated[str, StringConstraints(pattern=r"^/([A-Za-z0-9_-][A-Za-z0-9/_-]{0,78})?$")]
DEFAULT_RETURN_PATH = "/you/connections"


class ConnectionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: ProviderName
    enabled: bool = Field(
        description="False when the provider is not configured on this server (shown as "
        "unavailable; every other route answers 409 provider_disabled)."
    )
    status: ConnectionStatus
    connected_at: dt.datetime | None
    last_sync_at: dt.datetime | None
    last_error_code: ConnectionErrorCode | None = Field(
        description="Why the last sync failed (a fixed code), null after a success."
    )


class ConnectionsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    providers: list[ConnectionOut]
    backfill_days: int = Field(
        ge=1,
        description="How many days of history a new connection imports "
        "(`INTEGRATION_BACKFILL_DAYS`).",
    )


class ConnectionStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    return_to: AppPath = Field(
        default=DEFAULT_RETURN_PATH,
        description="The app path the callback redirects to (relative, same origin).",
    )


class ConnectionStartResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authorize_url: str = Field(
        description="Where to send the browser: the provider's consent page (valid 10 minutes, "
        "single use)."
    )


class ConnectionSyncResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection: ConnectionOut
    counts: ImportCounts
    complete: bool = Field(
        default=True,
        description="False when the request's time budget ran out before the whole window was "
        "fetched: what was fetched is stored, and the next sync or the daily job fetches the "
        "rest. Always true for Garmin (its data arrives as notifications).",
    )


class WhoopWebhookEvent(BaseModel):
    """WHOOP webhook body, v2 model (UUID ids). Unknown extra fields are ignored."""

    model_config = ConfigDict(extra="ignore")

    user_id: (
        Annotated[int, Field(ge=0)]
        | Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
    )
    id: (
        Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,64}$")]
        | Annotated[int, Field(ge=0)]
    )
    type: Annotated[str, StringConstraints(max_length=64)]
    trace_id: Annotated[str, StringConstraints(max_length=128)] | None = None
