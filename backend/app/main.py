import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import rate_limit_unavailable_handler, request_validation_error_handler
from app.api.routes import (
    account,
    auth,
    coach,
    coach_qa,
    connections,
    demo,
    equipment,
    guardian,
    health,
    health_records,
    illness,
    imports,
    kb,
    legal,
    load,
    matches,
    planning,
    records,
    recovery,
    reports,
    rest_days,
    safety_notes,
    sessions,
    shared,
    sharing,
    soreness,
    teams,
    tournaments,
    vocabulary,
    waitlist,
    wellness,
)
from app.core.config import DEPLOYED_ENVS, get_settings
from app.core.email import build_email_sender
from app.core.legal import check_legal_documents, load_legal_documents
from app.core.rate_limit import (
    RateLimitUnavailableError,
    build_rate_limiters,
    dispose_limiter_engines,
)
from app.integrations.registry import build_providers

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.app_env in DEPLOYED_ENVS and settings.rate_limit_pepper is None:
        # Allowed (the pepper is then derived from JWT_SECRET), but rotating JWT_SECRET then
        # also resets every rate-limit count (docs/DEPLOYMENT.md "Configuration").
        logger.warning(
            "RATE_LIMIT_PEPPER is not set; rate-limit buckets use a key derived from JWT_SECRET"
        )
    if settings.app_env == "staging" and settings.email_backend != "smtp":
        logger.warning("EMAIL_BACKEND is not smtp: account emails are logged, not sent")
    if settings.db_auto_create:
        # Local SQLite dev / e2e only; production schemas come from Alembic migrations.
        from app.db.session import create_all, get_engine

        create_all(get_engine())
    yield
    dispose_limiter_engines()  # close the limiter's own pool (app.core.rate_limit)
    app.state.providers.close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="AthleteOS API",
        version="0.1.0",
        description="Load values are relative estimates (AU), not medical measurements.",
        lifespan=lifespan,
    )
    # 422 entries are `{loc, msg, type}` only: never echo submitted passwords or athlete text.
    app.add_exception_handler(RequestValidationError, request_validation_error_handler)
    # A limiter that cannot reach its own connection pool in time refuses the request (fail
    # closed): 503 rate_limit_unavailable with Retry-After (app.core.rate_limit).
    app.add_exception_handler(RateLimitUnavailableError, rate_limit_unavailable_handler)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Every limiter and narrative quota, database-backed and shared by every process
    # (app.core.rate_limit, docs/API.md "Rate limits").
    app.state.rate_limiters = build_rate_limiters(settings)
    # Provider adapters (docs/INTEGRATIONS.md); a provider is enabled only with credentials.
    app.state.providers = build_providers(settings)
    # Account emails (app.core.email) and the legal documents, read once (app.core.legal):
    # production refuses to start while either document is still the template.
    app.state.email_sender = build_email_sender(settings)
    app.state.legal = load_legal_documents(settings)
    check_legal_documents(settings, app.state.legal)
    app.include_router(health.router)
    app.include_router(load.router)
    app.include_router(auth.router)
    if settings.demo_login_enabled:
        # Development preview only; refused in production by the settings validation.
        app.include_router(demo.router)
    app.include_router(legal.router)
    app.include_router(sessions.router)
    app.include_router(kb.router)
    app.include_router(waitlist.router)
    app.include_router(vocabulary.router)
    app.include_router(wellness.router)
    app.include_router(soreness.router)
    app.include_router(illness.router)
    app.include_router(health_records.problems_router)
    app.include_router(health_records.measurements_router)
    app.include_router(safety_notes.router)
    app.include_router(rest_days.router)
    app.include_router(reports.router)
    app.include_router(matches.router)
    app.include_router(tournaments.router)
    app.include_router(equipment.router)
    app.include_router(sharing.router)
    app.include_router(guardian.router)
    app.include_router(shared.router)
    app.include_router(planning.router)
    app.include_router(coach.router)
    app.include_router(account.router)
    app.include_router(imports.router)
    app.include_router(recovery.router)
    app.include_router(coach_qa.router)
    app.include_router(connections.router)
    app.include_router(teams.router)
    app.include_router(records.router)
    if settings.integrations_fake:  # development / test only (refused elsewhere by Settings)
        app.include_router(connections.fake_router)
    return app


app = create_app()
