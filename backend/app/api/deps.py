"""FastAPI dependencies: settings, DB session, current user / athlete, login rate limiter,
knowledge base and the LLM client used by the parser.

Authorization is default-deny: every protected handler depends on `get_current_athlete`, and
every query the services run is filtered by that athlete's id.
"""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import decode_access_token
from app.db.models import Athlete, User
from app.db.session import get_db
from app.knowledge.loader import get_knowledge_base
from app.knowledge.models import KnowledgeBase
from app.parser.client import AnthropicClient, LLMClient, StubLLMClient


def get_settings_dep() -> Settings:
    return get_settings()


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


def get_login_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    limiter: SlidingWindowRateLimiter = request.app.state.login_rate_limiter
    return limiter


LoginRateLimiterDep = Annotated[SlidingWindowRateLimiter, Depends(get_login_rate_limiter)]


def get_client_ip(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


ClientIpDep = Annotated[str, Depends(get_client_ip)]

KnowledgeBaseDep = Annotated[KnowledgeBase, Depends(get_knowledge_base)]


def get_llm_client(settings: SettingsDep) -> LLMClient:
    """The parser's LLM client, chosen by `LLM_PROVIDER` (docs/API.md "POST /sessions/parse").

    `stub` -> `StubLLMClient` (deterministic, no network). `anthropic` -> `AnthropicClient`
    built from `Settings`; without an API key the parser is unavailable (503) and nothing is
    stored. Tests override this dependency with a `FakeLLMClient`.
    """
    if settings.llm_provider == "stub":
        return StubLLMClient()
    if settings.anthropic_api_key is None:
        raise errors.parser_unavailable()
    return AnthropicClient(
        api_key=settings.anthropic_api_key.get_secret_value(),
        model=settings.parser_model,
        fallback_model=settings.parser_fallback_model,
        timeout_s=settings.parser_timeout_seconds,
    )


LLMClientDep = Annotated[LLMClient, Depends(get_llm_client)]
