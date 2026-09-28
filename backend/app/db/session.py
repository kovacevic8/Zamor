"""Engine and session management.

The engine is created lazily from `Settings.database_url`. Tests never touch it: they build
their own SQLite in-memory engine with `build_engine` and override the `get_db` dependency.
"""

from collections.abc import Iterator
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, event, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db import models as _models  # noqa: F401  (registers every table on Base.metadata)
from app.db.base import Base


def _is_sqlite(database_url: str) -> bool:
    return make_url(database_url).get_backend_name() == "sqlite"


def _is_sqlite_memory(database_url: str) -> bool:
    url = make_url(database_url)
    return url.get_backend_name() == "sqlite" and url.database in (None, "", ":memory:")


def build_engine(database_url: str) -> Engine:
    """Create an engine with the SQLite tweaks needed for tests and single-file local dev."""
    kwargs: dict[str, Any] = {}
    if _is_sqlite(database_url):
        # FastAPI runs sync handlers in a thread pool; pysqlite refuses cross-thread use by default.
        kwargs["connect_args"] = {"check_same_thread": False}
        if _is_sqlite_memory(database_url):
            # One shared connection, otherwise every checkout would see a fresh empty database.
            kwargs["poolclass"] = StaticPool
    # `hide_parameters`: a failing statement's exception must never render its bound values
    # (athlete text, emails, password hashes) into the traceback the server logs
    # (docs/API.md "Logging"). Applies to every backend.
    engine = create_engine(database_url, hide_parameters=True, **kwargs)
    if _is_sqlite(database_url):

        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def create_all(engine: Engine) -> None:
    """Create every table (tests and `DB_AUTO_CREATE=true` local dev; production uses Alembic)."""
    Base.metadata.create_all(engine)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return build_engine(get_settings().database_url)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine())


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one SQLAlchemy session per request, closed afterwards."""
    with get_session_factory()() as db:
        yield db
