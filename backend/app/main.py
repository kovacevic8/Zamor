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
from app.core.rate_limit import SlidingWindowRateLimiter
from app.services.reports import (
    AUTO_REGENERATE_PER_DAY,
    REGENERATE_PER_DAY,
    TOTAL_NARRATIVE_CALLS_PER_DAY,
    DailyQuota,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.app_env == "production" and not settings.trusted_proxy_ips:
        # Every request then arrives from the reverse proxy's address (docs/API.md "Trusted
        # proxies"); the per-IP login limit degrades to one bucket shared by all clients.
        logger.warning(
            "login IP rate limit keys on the peer address; behind a reverse proxy this is one "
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
    app.state.login_rate_limiter = SlidingWindowRateLimiter(
        max_attempts=settings.login_rate_limit_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    )
    app.state.waitlist_rate_limiter = SlidingWindowRateLimiter(
        max_attempts=settings.waitlist_rate_limit_attempts,
        window_seconds=settings.waitlist_rate_limit_window_seconds,
    )
    # Guardian invite-code redemptions, per user and per client IP (in memory, per process).
    app.state.guardian_redeem_rate_limiter = SlidingWindowRateLimiter(
        max_attempts=settings.guardian_redeem_rate_limit_attempts,
        window_seconds=settings.guardian_redeem_rate_limit_window_seconds,
    )
    # Account exports per user (in memory, per process; docs/API.md "Account").
    app.state.export_rate_limiter = SlidingWindowRateLimiter(
        max_attempts=settings.export_rate_limit_attempts,
        window_seconds=settings.export_rate_limit_window_seconds,
    )
    # Apple Health file imports and companion-app batches per user (in memory, per process).
    app.state.import_rate_limiter = SlidingWindowRateLimiter(
        max_attempts=settings.import_rate_limit_attempts,
        window_seconds=settings.import_rate_limit_window_seconds,
    )
    app.state.batch_import_rate_limiter = SlidingWindowRateLimiter(
        max_attempts=settings.batch_import_rate_limit_attempts,
        window_seconds=settings.batch_import_rate_limit_window_seconds,
    )
    # Weekly narrative regenerations per athlete per UTC day (in memory, per process).
    app.state.report_regenerate_quota = DailyQuota(REGENERATE_PER_DAY)
    # Automatic narrative rewrites of an already stored week, per athlete per UTC day.
    app.state.report_auto_quota = DailyQuota(AUTO_REGENERATE_PER_DAY)
    # Every narrative model call (first, automatic and manual), per athlete per UTC day.
    app.state.report_total_quota = DailyQuota(TOTAL_NARRATIVE_CALLS_PER_DAY)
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
