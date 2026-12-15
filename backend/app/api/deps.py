"""FastAPI dependencies: settings, DB session, current user / athlete, the database-backed rate
limiters, knowledge base and the LLM client used by the parser.

Authorization is default-deny: every protected handler depends on `get_current_athlete`, and
every query the services run is filtered by that athlete's id.
"""

import ipaddress
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings, get_settings
from app.core.email import EmailSender
from app.core.legal import LegalDocuments
from app.core.permissions import Actor, require_adult
from app.core.rate_limit import RateLimiters
from app.core.security import decode_access_token
from app.db.base import utcnow
from app.db.models import Athlete, User
from app.db.session import get_db
from app.integrations.registry import ProviderRegistry
from app.knowledge.loader import get_knowledge_base
from app.knowledge.models import KnowledgeBase
from app.parser.client import AnthropicClient, LLMClient, LLMClientError, StubLLMClient


def get_settings_dep() -> Settings:
    return get_settings()


@contextmanager
def background_db(app: FastAPI) -> Iterator[Session]:
    """A database session for a background task, which outlives the request's own session.
    Uses the app's `get_db` (or its override in tests), so it reaches the same database."""
    provider = app.dependency_overrides.get(get_db, get_db)
    sessions = provider()
    db = next(sessions)
    try:
        yield db
    finally:
        sessions.close()


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
DbDep = Annotated[Session, Depends(get_db)]


def get_current_user(request: Request, db: DbDep, settings: SettingsDep) -> User:
    """Cookie -> verified JWT -> active user whose `token_version` matches, else 401."""
    token = request.cookies.get(settings.cookie_name)
    if not token:
        raise errors.not_authenticated()
    payload = decode_access_token(token, settings)
    if payload is None:
        raise errors.not_authenticated()
    user = db.get(User, payload.user_id)
    if user is None or not user.is_active or user.token_version != payload.token_version:
        raise errors.not_authenticated()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_athlete(user: CurrentUser, db: DbDep) -> Athlete:
    athlete = db.scalar(select(Athlete).where(Athlete.user_id == user.id))
    if athlete is None:
        raise errors.not_authenticated()
    return athlete


CurrentAthlete = Annotated[Athlete, Depends(get_current_athlete)]


def get_verified_user(user: CurrentUser) -> User:
    """`get_current_user`, refused with `403 email_not_verified` until the account's email is
    confirmed (launch-final default 2): sharing, guardian invites and connecting apps."""
    if user.email_verified_at is None:
        raise errors.email_not_verified()
    return user


VerifiedUser = Annotated[User, Depends(get_verified_user)]


def get_verified_athlete(user: VerifiedUser, db: DbDep) -> Athlete:
    athlete = db.scalar(select(Athlete).where(Athlete.user_id == user.id))
    if athlete is None:
        raise errors.not_authenticated()
    return athlete


VerifiedAthlete = Annotated[Athlete, Depends(get_verified_athlete)]


def get_email_sender(request: Request) -> EmailSender:
    """The app's email backend (`app.core.email.build_email_sender`)."""
    sender: EmailSender = request.app.state.email_sender
    return sender


EmailSenderDep = Annotated[EmailSender, Depends(get_email_sender)]


def get_legal_documents(request: Request) -> LegalDocuments:
    """The legal documents read at startup (`app.core.legal.load_legal_documents`)."""
    documents: LegalDocuments = request.app.state.legal
    return documents


LegalDep = Annotated[LegalDocuments, Depends(get_legal_documents)]


def get_now() -> datetime:
    """The request's clock (UTC, timezone-aware). Phase 5 sharing services take it as an
    argument; tests override this dependency to inject a clock (cooling-off, expiry, the 18th
    birthday)."""
    return utcnow()


NowDep = Annotated[datetime, Depends(get_now)]


def get_adult_actor(user: CurrentUser, athlete: CurrentAthlete, now: NowDep) -> Actor:
    """Phase 7b: the caller, refused with `403 adults_only` when under 18 (docs/API.md
    "Organizations and teams (Phase 7b)"). Resolved before the request body is validated."""
    return require_adult(user, athlete, now)


AdultActor = Annotated[Actor, Depends(get_adult_actor)]


def get_verified_adult_actor(actor: AdultActor) -> Actor:
    """`AdultActor` for writes: `403 email_not_verified` (after `adults_only`) until the
    account's email is confirmed."""
    if actor.user.email_verified_at is None:
        raise errors.email_not_verified()
    return actor


VerifiedAdultActor = Annotated[Actor, Depends(get_verified_adult_actor)]


def get_rate_limiters(request: Request) -> RateLimiters:
    """Every database-backed limiter of this app (`app.core.rate_limit.build_rate_limiters`)."""
    limiters: RateLimiters = request.app.state.rate_limiters
    return limiters


RateLimitersDep = Annotated[RateLimiters, Depends(get_rate_limiters)]


def get_providers(request: Request) -> ProviderRegistry:
    """The app's provider adapters (`app.integrations.registry.build_providers`)."""
    providers: ProviderRegistry = request.app.state.providers
    return providers


ProvidersDep = Annotated[ProviderRegistry, Depends(get_providers)]


def get_optional_athlete(request: Request, db: DbDep, settings: SettingsDep) -> Athlete | None:
    """The signed-in athlete, or None (the OAuth callback answers with a redirect, not a 401)."""
    try:
        user = get_current_user(request, db, settings)
    except errors.ApiError:
        return None
    return db.scalar(select(Athlete).where(Athlete.user_id == user.id))


OptionalAthlete = Annotated[Athlete | None, Depends(get_optional_athlete)]


def _normalise_ip(value: str) -> str | None:
    """`value` as a canonical IP string, or None when it is not an IP address.

    An IPv4-mapped IPv6 address (`::ffff:127.0.0.1`, what a dual-stack `::` bind reports for an
    IPv4 peer) becomes the plain IPv4 address, so `TRUSTED_PROXY_IPS=127.0.0.1` matches either
    form and both forms of one client share one rate-limit bucket.
    """
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return None
    mapped = address.ipv4_mapped if isinstance(address, ipaddress.IPv6Address) else None
    return str(address if mapped is None else mapped)


def _host_key(value: str) -> str:
    """`_normalise_ip(value)`, or `value` unchanged when it is not an IP address (the
    TestClient's peer host is "testclient"; a Unix-socket peer is a path)."""
    normalised = _normalise_ip(value)
    return value if normalised is None else normalised


def get_client_ip(request: Request, settings: SettingsDep) -> str | None:
    """The address the per-IP limiters bucket by, or None when it cannot be known.

    The peer address is the client, unless it is one of `Settings.trusted_proxy_ips` (a reverse
    proxy that APPENDS to `X-Forwarded-For`; the Next.js rewrite alone does not, see docs/API.md
    "Trusted proxies"): then the client is the RIGHTMOST non-empty entry of
    `X-Forwarded-For`, the one that proxy itself appended; earlier entries are client-controlled
    and never used. A header sent by an untrusted peer is ignored. A trusted proxy that sends no
    header, or whose entry is not a valid IP address, yields None, and the login service then
    applies only the per-email bucket rather than one shared "unknown" bucket that any caller
    could fill for everyone (docs/API.md). The peer, the trusted list and the forwarded entry
    are compared and returned in canonical form (`_normalise_ip`).
    """
    if request.client is None:
        return None
    peer = _host_key(request.client.host)
    if peer not in {_host_key(proxy) for proxy in settings.trusted_proxy_ips}:
        return peer
    forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
    for entry in reversed(forwarded.split(",")):
        candidate = entry.strip()
        if candidate:
            return _normalise_ip(candidate)
    return None


ClientIpDep = Annotated[str | None, Depends(get_client_ip)]

KnowledgeBaseDep = Annotated[KnowledgeBase, Depends(get_knowledge_base)]


class UnavailableLLMClient:
    """Stand-in when `LLM_PROVIDER=anthropic` has no API key (docs/API.md "POST /sessions/parse").

    Resolving the dependency never fails, so the parse paths that need no model (`repeat`,
    `vocabulary`) work without a key. Only a request that actually reaches the model raises
    `LLMClientError`, which the parse service turns into `503 parser_unavailable` with no
    `parse_runs` row, exactly as a provider failure before any output.
    """

    model = "unavailable"

    def model_for(self, use_fallback: bool) -> str:
        return self.model

    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        json_schema: dict[str, Any],
        use_fallback: bool = False,
    ) -> dict[str, Any]:
        raise LLMClientError("provider not configured (no API key)")


def build_llm_client(settings: Settings) -> LLMClient | None:
    """The configured provider's client, or None when `anthropic` has no API key.

    `stub` -> `StubLLMClient` (deterministic, no network). `anthropic` -> `AnthropicClient`
    built from `Settings` (constructing it never contacts the network).
    """
    if settings.llm_provider == "stub":
        return StubLLMClient()
    if settings.anthropic_api_key is None:
        return None
    return AnthropicClient(
        api_key=settings.anthropic_api_key.get_secret_value(),
        workspace_id=settings.anthropic_workspace_id,
        model=settings.parser_model,
        fallback_model=settings.parser_fallback_model,
        timeout_s=settings.parser_timeout_seconds,
    )


def get_llm_client(settings: SettingsDep) -> LLMClient:
    """The parser's LLM client, chosen by `LLM_PROVIDER` (docs/API.md "POST /sessions/parse").

    Lazy about a missing key (Phase 4 decision 7): without one this is an
    `UnavailableLLMClient`, so only the `llm` path is a 503. Tests override this dependency
    with a `FakeLLMClient`.
    """
    client = build_llm_client(settings)
    return UnavailableLLMClient() if client is None else client


LLMClientDep = Annotated[LLMClient, Depends(get_llm_client)]
