from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import request_validation_error_handler
from app.api.routes import auth, health, load, sessions
from app.core.config import get_settings
from app.core.rate_limit import SlidingWindowRateLimiter


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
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
    app.include_router(health.router)
    app.include_router(load.router)
    app.include_router(auth.router)
    app.include_router(sessions.router)
    return app


app = create_app()
