"""Phase 6 T1 on the migrated Postgres schema: account deletion relies on the migrations'
`ON DELETE CASCADE` / `SET NULL` foreign keys, so the coverage proof is repeated against
`alembic upgrade head` (not `create_all`). Run with `make test-db`; FAILS rather than skips when
DATABASE_URL is not Postgres (like `test_migrations.py`).
"""

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from alembic import command
from app.db.base import Base
from app.db.models import AccessLogEntry, AccountDeletion, Grant, PlannedSession, User
from app.services.account_deletion import erase_account, reapply_deletions
from tests.account_seed import NOW, TARGET_TEXT, seed_world
from tests.test_migrations import alembic_config, postgres_url  # noqa: F401 (fixture)

pytestmark = pytest.mark.postgres


def test_erase_account_leaves_no_row_about_the_target_on_postgres(
    postgres_url: str,  # noqa: F811
) -> None:
    command.upgrade(alembic_config(postgres_url), "head")
    engine = create_engine(postgres_url)
    try:
        with Session(engine) as db:
            world = seed_world(db)
        with Session(engine) as db:
            erase_account(db, world.target.user_id, NOW)
            db.commit()
        target_ids = {world.target.user_id, world.target.athlete_id}
        with Session(engine) as db:
            for name, table in Base.metadata.tables.items():
                for column in table.c:
                    if not any(
                        fk.column.table.name in {"users", "athletes"} for fk in column.foreign_keys
                    ):
                        continue
                    hits = db.scalar(
                        select(func.count()).select_from(table).where(column.in_(target_ids))
                    )
                    assert hits == 0, f"{name}.{column.name}"
                gone = world.target_rows.get(name, set())
                if gone:
                    left = db.scalar(
                        select(func.count()).select_from(table).where(table.c.id.in_(gone))
                    )
                    assert left == 0, name
                kept = world.kept_rows.get(name, set())
                if kept:
                    present = db.scalar(
                        select(func.count()).select_from(table).where(table.c.id.in_(kept))
                    )
                    assert present == len(kept), name
                for row in db.execute(select(table).where(table.c.id.in_(gone | kept))):
                    assert TARGET_TEXT not in repr(tuple(row)), name
            log = db.get(AccessLogEntry, world.viewer_log_id)
            assert log is not None and log.viewer_user_id is None and log.grant_id is None
            approved = db.get(Grant, world.approved_grant_id)
            assert approved is not None and approved.status == "pending_guardian"
            accepted = db.get(PlannedSession, world.accepted_proposal_id)
            assert accepted is not None and accepted.created_by_user_id is None
            assert db.get(PlannedSession, world.open_proposal_id) is None
            # Clean up the other people seeded here (the database is shared across tests).
            for person in (world.coach, world.guardian, world.minor, world.other):
                erase_account(db, person.user_id, NOW)
            db.commit()
    finally:
        engine.dispose()


def test_reapply_deletions_after_a_restore_on_postgres(
    postgres_url: str,  # noqa: F811
) -> None:
    """A restored database still holds an account the newest ledger lists: `reapply_deletions`
    erases it with the same erasure (guardian approvals lapse, open proposals go), writes no
    new ledger row, and a second run erases nobody."""
    command.upgrade(alembic_config(postgres_url), "head")
    engine = create_engine(postgres_url)
    try:
        with Session(engine) as db:
            world = seed_world(db)
            db.add(AccountDeletion(user_id=world.target.user_id, deleted_at=NOW))
            db.commit()
        with Session(engine) as db:
            assert reapply_deletions(db, NOW, dry_run=True) == 1
            assert reapply_deletions(db, NOW) == 1
        with Session(engine) as db:
            assert db.get(User, world.target.user_id) is None
            approved = db.get(Grant, world.approved_grant_id)
            assert approved is not None and approved.status == "pending_guardian"
            assert db.get(PlannedSession, world.open_proposal_id) is None
            ledger = db.scalar(
                select(func.count())
                .select_from(AccountDeletion)
                .where(AccountDeletion.user_id == world.target.user_id)
            )
            assert ledger == 1
            assert reapply_deletions(db, NOW) == 0
            for person in (world.coach, world.guardian, world.minor, world.other):
                erase_account(db, person.user_id, NOW)
            db.commit()
    finally:
        engine.dispose()
