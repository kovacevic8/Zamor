"""Row locks that only Postgres enforces (SQLite ignores FOR UPDATE). Run with `make test-db`.

Like `test_migrations.py`, these FAIL rather than skip when DATABASE_URL is not Postgres.
"""

import threading
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

from alembic import command
from app.api.errors import ApiError
from app.core.config import get_settings
from app.db.models import Athlete, GuardianInvite, GuardianLink, User
from app.services import guardian as guardian_service
from app.services.sharing import hash_code
from tests.test_migrations import alembic_config, postgres_url  # noqa: F401 (fixture)

pytestmark = pytest.mark.postgres

NOW = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
CODE = "ABCD-EFGH-JKLM"


def _person(db: Session, name: str, dob: date) -> tuple[User, Athlete]:
    user = User(
        email=f"{name}-{uuid.uuid4().hex[:8]}@example.com", password_hash="x", is_active=True
    )
    athlete = Athlete(
        user=user,
        display_name=name,
        date_of_birth=dob,
        is_minor=(NOW.date() - dob).days // 365 < 18,
        primary_sport="tennis",
        handedness="right",
        timezone="UTC",
        units="metric",
    )
    db.add_all([user, athlete])
    return user, athlete


def test_a_code_redeemed_concurrently_is_a_404_for_the_second_redeemer(
    postgres_url: str,  # noqa: F811
) -> None:
    """Transaction A holds the invite row (as a first redeem does) and marks it redeemed;
    a second redeem of the same code waits on the row lock, re-reads it after A commits and
    is a 404 that creates no link."""
    command.upgrade(alembic_config(postgres_url), "head")
    settings = get_settings()
    engine = create_engine(postgres_url)
    try:
        with Session(engine) as db:
            minor_user, minor = _person(db, "Minor", date(2010, 6, 1))
            first_user, _ = _person(db, "First", date(1980, 1, 1))
            second_user, _ = _person(db, "Second", date(1981, 1, 1))
            db.flush()
            code = f"{CODE}-{uuid.uuid4().hex[:4].upper()}"
            invite = GuardianInvite(
                minor_athlete_id=minor.id,
                code_hash=hash_code(code, settings),
                expires_at=NOW + timedelta(days=7),
                created_at=NOW,
                updated_at=NOW,
            )
            db.add(invite)
            db.commit()
            ids = (minor_user.id, first_user.id, second_user.id, minor.id, invite.id)
        minor_user_id, first_id, second_id, minor_id, invite_id = ids

        outcome: dict[str, object] = {}

        def second_redeem() -> None:
            with Session(engine) as other:
                user = other.get(User, second_id)
                assert user is not None
                try:
                    guardian_service.redeem(other, user, code, settings, NOW)
                    outcome["result"] = "redeemed"
                except ApiError as exc:
                    outcome["result"] = exc.status_code

        with Session(engine) as holder:
            locked = holder.scalar(
                select(GuardianInvite).where(GuardianInvite.id == invite_id).with_for_update()
            )
            assert locked is not None
            locked.redeemed_at = NOW
            locked.redeemed_by_user_id = first_id
            holder.flush()
            thread = threading.Thread(target=second_redeem)
            thread.start()
            thread.join(timeout=1.0)
            assert thread.is_alive(), "the second redeem must wait for the invite row lock"
            holder.commit()
        thread.join(timeout=10.0)
        assert not thread.is_alive()
        assert outcome == {"result": 404}

        with Session(engine) as db:
            links = db.scalars(
                select(GuardianLink).where(GuardianLink.minor_athlete_id == minor_id)
            ).all()
            assert links == []
            stored = db.get(GuardianInvite, invite_id)
            assert stored is not None and stored.redeemed_by_user_id == first_id
            db.execute(delete(User).where(User.id.in_([minor_user_id, first_id, second_id])))
            db.commit()
    finally:
        engine.dispose()
