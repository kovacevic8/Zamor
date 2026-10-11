import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import request_validation_error_handler
from app.api.routes import (
    account,
    auth,
    coach,
    coach_qa,
    equipment,
    guardian,
    health,
    imports,
    kb,
    load,
    matches,
    planning,
    recovery,
    reports,
    sessions,
    shared,
    sharing,
    soreness,
    tournaments,
    vocabulary,
    waitlist,
    wellness,
)
from app.core.config import get_settings
from app.core.rate_limit import build_rate_limiters

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.app_env == "production" and not settings.trusted_proxy_ips:
        # Every request then arrives from the reverse proxy's address (docs/API.md "Trusted
        # proxies"); every per-IP limit (login, signup, waitlist, guardian redeem) degrades to
        # one bucket shared by all clients.
        logger.warning(
            "per-IP rate limits key on the peer address; behind a reverse proxy this is one "
            "shared bucket. Set TRUSTED_PROXY_IPS."
        )
    if settings.db_auto_create:
        # Local SQLite dev / e2e only; production schemas come from Alembic migrations.
        from app.db.session import create_all, get_engine

        create_all(get_engine())
    yield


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
    app.include_router(health.router)
    app.include_router(load.router)
    app.include_router(auth.router)
    app.include_router(sessions.router)
    app.include_router(kb.router)
    app.include_router(waitlist.router)
    app.include_router(vocabulary.router)
    app.include_router(wellness.router)
    app.include_router(soreness.router)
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
    return app


app = create_app()
