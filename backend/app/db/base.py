"""Declarative base, portable column types and shared mixins.

Portability rules (ADR 0002): unit/API tests run on SQLite in-memory, production on Postgres.
Every column type used here must work on both; Postgres-only behaviour is opted into with
`with_variant` (JSONB) and covered by `make test-db`.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator, TypeEngine


def utcnow() -> datetime:
    """Timezone-aware current time in UTC: the one wall clock of the persistence layer and the
    services. Services import it as a module-level name (`from app.db.base import utcnow`) so a
    test freezes one service's clock by monkeypatching that module's attribute
    (`app.services.sessions.utcnow`, `app.services.auth.utcnow`, ...)."""
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """A timezone-aware UTC datetime on every backend.

    Postgres `timestamptz` round-trips tz-aware values; SQLite stores naive strings, so values
    read back from SQLite are re-attached to UTC. Bound values are normalised to UTC.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetimes are not allowed; use timezone-aware UTC values")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


def json_type(*, none_as_null: bool = False) -> TypeEngine[Any]:
    """Portable JSON column: plain `JSON` on SQLite, `JSONB` on Postgres.

    `none_as_null=True` stores Python `None` as SQL NULL (used for scrubbable columns);
    the default stores it as JSON `null` (used where `null` is a meaningful value).
    """
    return JSON(none_as_null=none_as_null).with_variant(
        JSONB(none_as_null=none_as_null), "postgresql"
    )


class Base(DeclarativeBase):
    pass


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )
