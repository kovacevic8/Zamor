"""Launch readiness LR2: the daily job (`app.jobs.daily`), its retention and cleanup steps, and
the scheduler loop (`app.jobs.scheduler`) (docs/DATA_MODEL.md "Retention windows",
docs/ARCHITECTURE.md "Scheduled jobs").

Every test injects the clock (`clock=lambda: NOW`) and a temporary upload directory, so nothing
depends on the wall clock or on the real system temporary directory. The Postgres-only parts
(the advisory lock, JSONB counts) are in `test_daily_job_postgres.py`.
"""

import logging
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.uploads import TEMP_NAME_PATTERN, new_temp_path, remove_stale_temp_files
from app.db.models import (
    AccountDeletion,
    Athlete,
    AuthToken,
    CoachQAAudit,
    Grant,
    ImportJob,
    JobRun,
    Membership,
    OAuthState,
    Organization,
    ParseRun,
    RateLimitEvent,
    Team,
    TrainingSession,
    User,
    WaitlistSignup,
)
from app.jobs import daily, scheduler
from app.jobs.daily import STEPS, DailyResult, Step, main, run_daily
from app.jobs.scheduler import due_at_start, last_successful_run, next_run_at, run_forever

NOW = datetime(2026, 10, 11, 12, 0, 0, tzinfo=UTC)
SECRET = "QUOKKA-4471 marmalade backhand"
OLD_DELETED_USER = uuid.UUID("00000000-0000-4000-8000-000000000036")
YOUNG_DELETED_USER = uuid.UUID("00000000-0000-4000-8000-000000000034")
STEP_NAMES = [
    "parse_runs_scrubbed",
    "rate_limit_events_pruned",
    "import_jobs_failed",
    "upload_temp_files_removed",
    "coach_qa_pending_released",
    "job_runs_pruned",
    "account_deletions_pruned",
    "oauth_states_pruned",
    "auth_tokens_pruned",
    "waitlist_signups_pruned",
    "unattached_invitations_pruned",
    "import_jobs_pruned",
    "membership_invitations_pruned",
    "provider_connections_synced",
]
FULL_RUN_COUNTS = {
    "parse_runs_scrubbed": 2,
    "rate_limit_events_pruned": 2,
    "import_jobs_failed": 1,
    "upload_temp_files_removed": 1,
    "coach_qa_pending_released": 1,
    "job_runs_pruned": 1,
    "account_deletions_pruned": 1,
    "oauth_states_pruned": 1,
    "auth_tokens_pruned": 1,
    "waitlist_signups_pruned": 1,
    "unattached_invitations_pruned": 2,
    "import_jobs_pruned": 1,
    "membership_invitations_pruned": 2,
    "provider_connections_synced": 0,
}
"""What one real run of the daily job does to `seed_world` plus `seed_temp_files`."""


def fixed_clock() -> datetime:
    return NOW


# --- seeding (shared with test_daily_job_postgres.py) -----------------------------------------


@dataclass
class World:
    athlete_id: uuid.UUID
    old_unlinked_run: uuid.UUID
    old_failed_run: uuid.UUID
    young_run: uuid.UUID
    old_linked_run: uuid.UUID
    old_pending: uuid.UUID
    young_pending: uuid.UUID
    old_answered: uuid.UUID
    stuck_job: uuid.UUID
    young_job: uuid.UUID
    old_done_job: uuid.UUID
    recent_done_job: uuid.UUID
    kept_invitations: list[uuid.UUID]
    kept_memberships: list[uuid.UUID]


def _run(
    db: Session, athlete_id: uuid.UUID, age: timedelta, *, status: str = "success"
) -> uuid.UUID:
    run = ParseRun(
        athlete_id=athlete_id,
        input_text=SECRET,
        model="fake",
        prompt_version="1.0.0",
        kb_version="0.1.0",
        raw_output={"echo": SECRET},
        status=status,
        errors=[SECRET] if status == "failure" else None,
        latency_ms=12,
        attempts=1,
        created_at=NOW - age,
        updated_at=NOW - age,
    )
    db.add(run)
    db.flush()
    return run.id


def _audit(db: Session, athlete_id: uuid.UUID, age: timedelta, status: str) -> uuid.UUID:
    row = CoachQAAudit(
        athlete_id=athlete_id,
        status=status,
        redirect_kind=None,
        prompt_version="1.1.1",
        model=None,
        n_facts=3,
        n_citations=0,
        latency_ms=0,
        attempts=1,
        created_at=NOW - age,
        updated_at=NOW - age,
    )
    db.add(row)
    db.flush()
    return row.id


def _import_job(db: Session, athlete_id: uuid.UUID, age: timedelta, status: str) -> uuid.UUID:
    finished = None if status == "processing" else NOW - age
    row = ImportJob(
        athlete_id=athlete_id,
        source_app="apple_health",
        status=status,
        counts=None,
        error_code="invalid_import" if status == "failed" else None,
        finished_at=finished,
        created_at=NOW - age,
        updated_at=NOW - age,
    )
    db.add(row)
    db.flush()
    return row.id


def _invitation(
    db: Session,
    owner_athlete_id: uuid.UUID,
    owner_user_id: uuid.UUID,
    *,
    ends_ago: timedelta,
    revoked_ago: timedelta | None = None,
    grantee: uuid.UUID | None = None,
    accepted: bool = False,
) -> uuid.UUID:
    """A grant invitation; `ends_ago` negative means it ends in the future."""
    ends_at = NOW - ends_ago
    grant = Grant(
        owner_athlete_id=owner_athlete_id,
        grantee_user_id=grantee,
        grantee_email_hash=uuid.uuid4().hex * 2,
        grantee_email_hint="c***@example.com",
        role="coach",
        categories=["training"],
        purpose="Coaching",
        starts_at=ends_at - timedelta(days=90),
        ends_at=ends_at,
        status="revoked" if revoked_ago is not None else "pending_acceptance",
        revoked_at=None if revoked_ago is None else NOW - revoked_ago,
        created_by_user_id=owner_user_id,
        accepted_at=ends_at - timedelta(days=89) if accepted else None,
    )
    db.add(grant)
    db.flush()
    return grant.id


def _membership(
    db: Session,
    team: Team,
    *,
    created_ago: timedelta,
    status: str = "invited",
    ended_ago: timedelta | None = None,
    accepted: bool = False,
) -> uuid.UUID:
    """A team invitation (Phase 7b) created `created_ago`, expiring 14 days after creation."""
    created = NOW - created_ago
    row = Membership(
        organization_id=team.organization_id,
        team_id=team.id,
        role="athlete",
        status=status,
        ended_reason=None if ended_ago is None else ("left" if accepted else "declined"),
        invite_email_hash=uuid.uuid4().hex * 2,
        invite_email_hint="a***@example.com",
        invite_expires_at=created + timedelta(days=14),
        accepted_at=created + timedelta(days=1) if accepted else None,
        valid_from=created + timedelta(days=1) if accepted else None,
        valid_to=None if ended_ago is None else NOW - ended_ago,
        created_at=created,
        updated_at=created,
    )
    db.add(row)
    db.flush()
    return row.id


def seed_world(db: Session, email: str = "jobs@example.com") -> World:
    """One athlete with parse runs, Ask Zamor audit rows and rate-limit rows of every age."""
    user = User(email=email, password_hash="$argon2id$stub", is_active=True)
    athlete = Athlete(
        user=user,
        display_name="Jobs",
        date_of_birth=date(1996, 5, 5),
        is_minor=False,
        primary_sport="tennis",
        handedness=None,
        timezone="UTC",
        units="metric",
    )
    db.add_all([user, athlete])
    db.flush()
    aid = athlete.id
    linked = _run(db, aid, timedelta(days=60))
    db.add(
        TrainingSession(
            athlete_id=aid,
            session_date=date(2026, 8, 1),
            sport="tennis",
            original_text=SECRET,
            parse_run_id=linked,
            overall_confidence=0.8,
            source="reported",
        )
    )
    world = World(
        athlete_id=aid,
        old_unlinked_run=_run(db, aid, timedelta(days=31)),
        old_failed_run=_run(db, aid, timedelta(days=45), status="failure"),
        young_run=_run(db, aid, timedelta(days=29)),
        old_linked_run=linked,
        old_pending=_audit(db, aid, timedelta(hours=2), "pending"),
        young_pending=_audit(db, aid, timedelta(minutes=10), "pending"),
        old_answered=_audit(db, aid, timedelta(hours=5), "answered"),
        # Launch final L4: background import jobs. Stuck for 2 h -> failed; 10 min -> left
        # alone; finished 31 days ago -> deleted; finished 29 days ago -> kept.
        stuck_job=_import_job(db, aid, timedelta(hours=2), "processing"),
        young_job=_import_job(db, aid, timedelta(minutes=10), "processing"),
        old_done_job=_import_job(db, aid, timedelta(days=31), "done"),
        recent_done_job=_import_job(db, aid, timedelta(days=29), "failed"),
        kept_invitations=[],
        kept_memberships=[],
    )
    # Waitlist (180-day retention): 181 days old is deleted, 179 days old stays.
    for days, address in ((181, "old-wait@example.com"), (179, "young-wait@example.com")):
        db.add(
            WaitlistSignup(
                email=address,
                age_confirmed=True,
                created_at=NOW - timedelta(days=days),
                updated_at=NOW - timedelta(days=days),
            )
        )
    # Grant invitations never accepted: deleted 30 days after they end.
    _invitation(db, aid, user.id, ends_ago=timedelta(days=31))  # expired 31 days ago
    _invitation(db, aid, user.id, ends_ago=-timedelta(days=60), revoked_ago=timedelta(days=31))
    world.kept_invitations += [
        _invitation(db, aid, user.id, ends_ago=timedelta(days=29)),  # expired 29 days ago
        _invitation(db, aid, user.id, ends_ago=-timedelta(days=60)),  # live
        _invitation(db, aid, user.id, ends_ago=-timedelta(days=60), revoked_ago=timedelta(days=2)),
        # Accepted (the owner's own id stands in for the grantee): never deleted here. Final
        # review: the rule is "never accepted", not "never attached".
        _invitation(db, aid, user.id, ends_ago=timedelta(days=200), grantee=user.id, accepted=True),
    ]
    # Phase 7b team invitations never accepted: deleted 30 days after they ended.
    organization = Organization(name="Jobs club")
    db.add(organization)
    db.flush()
    team = Team(organization_id=organization.id, name="Jobs team")
    db.add(team)
    db.flush()
    _membership(db, team, created_ago=timedelta(days=45))  # expired 31 days ago
    _membership(  # declined 31 days ago
        db, team, created_ago=timedelta(days=32), status="ended", ended_ago=timedelta(days=31)
    )
    world.kept_memberships += [
        _membership(db, team, created_ago=timedelta(days=43)),  # expired 29 days ago
        _membership(db, team, created_ago=timedelta(days=2)),  # still waiting
        _membership(  # declined 29 days ago
            db, team, created_ago=timedelta(days=30), status="ended", ended_ago=timedelta(days=29)
        ),
        # Accepted, ended long ago: roster history, never deleted here.
        _membership(
            db,
            team,
            created_ago=timedelta(days=300),
            status="ended",
            ended_ago=timedelta(days=200),
            accepted=True,
        ),
    ]
    for age in (timedelta(days=3), timedelta(days=2)):
        db.add(RateLimitEvent(bucket="a" * 64, scope="login", created_at=NOW - age))
    db.add(RateLimitEvent(bucket="b" * 64, scope="login", created_at=NOW - timedelta(minutes=1)))
    # Integrations: one expired OAuth state (pruned) and one still valid (kept).
    for minutes, marker in ((-30, "e"), (5, "f")):
        db.add(
            OAuthState(
                state_hash=marker * 64,
                athlete_id=aid,
                provider="whoop",
                redirect_after="/you/connections",
                expires_at=NOW + timedelta(minutes=minutes),
            )
        )
    # Launch final: an emailed link token expired over a day ago (pruned) and one that expired
    # 23 hours ago (kept for now).
    for hours, marker in ((-25, "1"), (-23, "2")):
        db.add(
            AuthToken(
                user_id=user.id,
                purpose="verify_email",
                token_hash=marker * 64,
                expires_at=NOW + timedelta(hours=hours),
            )
        )
    db.add(JobRun(name="daily", started_at=NOW - timedelta(days=91), status="success", counts={}))
    db.add(JobRun(name="daily", started_at=NOW - timedelta(days=89), status="success", counts={}))
    # The deletion ledger: 36 days old is pruned (35-day retention), 34 days old stays.
    db.add(AccountDeletion(user_id=OLD_DELETED_USER, deleted_at=NOW - timedelta(days=36)))
    db.add(AccountDeletion(user_id=YOUNG_DELETED_USER, deleted_at=NOW - timedelta(days=34)))
    db.commit()
    return world


def make_temp_file(directory: Path, name: str, age: timedelta) -> Path:
    path = directory / name
    path.write_bytes(b"<HealthData>" + SECRET.encode() + b"</HealthData>")
    stamp = (NOW - age).timestamp()
    os.utime(path, (stamp, stamp))
    return path


def seed_temp_files(directory: Path) -> tuple[Path, Path]:
    """An abandoned upload (2 h old) and one still being written (10 min old)."""
    old = make_temp_file(directory, "zamor-import-abc12_x9.upload", timedelta(hours=2))
    young = make_temp_file(directory, "zamor-import-young123.upload", timedelta(minutes=10))
    return old, young


def settings_for(upload_dir: Path, **overrides: Any) -> Settings:
    return Settings(import_tmp_dir=str(upload_dir), **overrides)


# --- fixtures ---------------------------------------------------------------------------------


@pytest.fixture()
def upload_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "uploads"
    directory.mkdir()
    return directory


@pytest.fixture()
def settings(upload_dir: Path) -> Settings:
    return settings_for(upload_dir)


def run_main(
    session_factory: sessionmaker[Session], settings: Settings, *argv: str
) -> tuple[int, str]:
    import contextlib
    import io

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(
            list(argv), session_factory=session_factory, clock=fixed_clock, settings=settings
        )
    return code, out.getvalue().strip()


def counts_line(**counts: int) -> str:
    return " ".join(f"{name}={counts[name]}" for name in STEP_NAMES)


# --- a full run -------------------------------------------------------------------------------


def test_full_run_applies_every_step_and_records_the_marker(
    session_factory: sessionmaker[Session],
    db_session: Session,
    settings: Settings,
    upload_dir: Path,
) -> None:
    world = seed_world(db_session)
    old_file, young_file = seed_temp_files(upload_dir)

    code, out = run_main(session_factory, settings)

    assert code == 0
    expected = dict(FULL_RUN_COUNTS)
    assert out == f"status=success dry_run=False {counts_line(**expected)}"
    db_session.expire_all()
    # (1) + (2): stale runs no session references (an abandoned draft, a failed parse) lose
    # their text and keep their metrics; the young run and the linked run keep everything.
    for run_id in (world.old_unlinked_run, world.old_failed_run):
        run = db_session.get(ParseRun, run_id)
        assert run is not None
        assert (run.input_text, run.raw_output, run.errors) == (None, None, None)
        assert run.scrubbed_at == NOW
        assert (run.model, run.prompt_version, run.latency_ms, run.attempts) == (
            "fake",
            "1.0.0",
            12,
            1,
        )
    for run_id in (world.young_run, world.old_linked_run):
        run = db_session.get(ParseRun, run_id)
        assert run is not None and run.input_text == SECRET and run.scrubbed_at is None
    # (3)
    assert db_session.scalars(select(RateLimitEvent.bucket)).all() == ["b" * 64]
    # (4)
    assert not old_file.exists()
    assert young_file.exists()
    # (5)
    old_pending = db_session.get(CoachQAAudit, world.old_pending)
    assert old_pending is not None
    assert (old_pending.status, old_pending.updated_at, old_pending.attempts) == (
        "unavailable",
        NOW,
        1,
    )
    young_pending = db_session.get(CoachQAAudit, world.young_pending)
    assert young_pending is not None and young_pending.status == "pending"
    answered = db_session.get(CoachQAAudit, world.old_answered)
    assert answered is not None and answered.status == "answered"
    assert answered.updated_at == NOW - timedelta(hours=5)
    # The marker: this run, plus the 89-day-old one (the 91-day-old one is pruned).
    runs = db_session.scalars(select(JobRun).order_by(JobRun.started_at)).all()
    assert [r.started_at for r in runs] == [NOW - timedelta(days=89), NOW]
    marker = runs[-1]
    assert (marker.name, marker.status, marker.finished_at) == ("daily", "success", NOW)
    assert marker.counts == expected
    # (6) the deletion ledger keeps only rows inside the 35-day window.
    assert db_session.scalars(select(AccountDeletion.user_id)).all() == [YOUNG_DELETED_USER]
    # (7) expired OAuth states go; a state still inside its 10 minutes stays.
    assert db_session.scalars(select(OAuthState.state_hash)).all() == ["f" * 64]
    # (8) emailed link tokens go one day after they expire.
    assert db_session.scalars(select(AuthToken.token_hash)).all() == ["2" * 64]
    # Launch final L4: import jobs, waitlist, unattached invitations.
    jobs = {job.id: job for job in db_session.scalars(select(ImportJob))}
    assert set(jobs) == {world.stuck_job, world.young_job, world.recent_done_job}
    stuck = jobs[world.stuck_job]
    assert (stuck.status, stuck.error_code, stuck.finished_at) == ("failed", "import_failed", NOW)
    assert jobs[world.young_job].status == "processing"
    assert db_session.scalars(select(WaitlistSignup.email)).all() == ["young-wait@example.com"]
    assert set(db_session.scalars(select(Grant.id))) == set(world.kept_invitations)
    # Phase 7b: unaccepted team invitations ended over 30 days ago are gone.
    assert set(db_session.scalars(select(Membership.id))) == set(world.kept_memberships)


def test_second_run_changes_nothing(
    session_factory: sessionmaker[Session],
    db_session: Session,
    settings: Settings,
    upload_dir: Path,
) -> None:
    seed_world(db_session)
    seed_temp_files(upload_dir)
    assert run_main(session_factory, settings)[0] == 0
    snapshot = _snapshot(db_session, upload_dir)

    code, out = run_main(session_factory, settings)

    assert code == 0
    zero = dict.fromkeys(STEP_NAMES, 0)
    assert out == f"status=success dry_run=False {counts_line(**zero)}"
    after = _snapshot(db_session, upload_dir)
    # Only the second run's own marker is new.
    assert after.pop("job_runs") == snapshot.pop("job_runs") + 1
    assert after == snapshot


def _snapshot(db: Session, upload_dir: Path) -> dict[str, Any]:
    db.expire_all()
    return {
        "parse_runs": sorted(
            (str(r.id), r.input_text, r.scrubbed_at, r.updated_at)
            for r in db.scalars(select(ParseRun))
        ),
        "audit": sorted(
            (str(a.id), a.status, a.updated_at) for a in db.scalars(select(CoachQAAudit))
        ),
        "rate_limit": sorted(str(e.id) for e in db.scalars(select(RateLimitEvent))),
        "files": sorted(p.name for p in upload_dir.iterdir()),
        "job_runs": len(db.scalars(select(JobRun)).all()),
        "account_deletions": sorted(str(d.id) for d in db.scalars(select(AccountDeletion))),
        "oauth_states": sorted(str(o.state_hash) for o in db.scalars(select(OAuthState))),
        "auth_tokens": sorted(str(t.token_hash) for t in db.scalars(select(AuthToken))),
        "import_jobs": sorted(
            (str(j.id), j.status, j.updated_at) for j in db.scalars(select(ImportJob))
        ),
        "waitlist": sorted(w.email for w in db.scalars(select(WaitlistSignup))),
        "grants": sorted(str(g.id) for g in db.scalars(select(Grant))),
        "memberships": sorted(str(m.id) for m in db.scalars(select(Membership))),
    }


def test_dry_run_prints_counts_and_changes_nothing(
    session_factory: sessionmaker[Session],
    db_session: Session,
    settings: Settings,
    upload_dir: Path,
) -> None:
    seed_world(db_session)
    seed_temp_files(upload_dir)
    before = _snapshot(db_session, upload_dir)

    code, out = run_main(session_factory, settings, "--dry-run")

    assert code == 0
    expected = dict(FULL_RUN_COUNTS)
    assert out == f"status=success dry_run=True {counts_line(**expected)}"
    assert _snapshot(db_session, upload_dir) == before  # no marker written either


def test_empty_database_runs_cleanly(
    session_factory: sessionmaker[Session], settings: Settings
) -> None:
    code, out = run_main(session_factory, settings)
    assert code == 0
    assert out == f"status=success dry_run=False {counts_line(**dict.fromkeys(STEP_NAMES, 0))}"


def test_unknown_argument_is_a_usage_error(
    session_factory: sessionmaker[Session], settings: Settings
) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--days", "3"], session_factory=session_factory, settings=settings)
    assert exc.value.code == 2


def test_logs_and_output_carry_counts_only(
    session_factory: sessionmaker[Session],
    db_session: Session,
    settings: Settings,
    upload_dir: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = seed_world(db_session)
    seed_temp_files(upload_dir)
    with caplog.at_level(logging.DEBUG):
        _, out = run_main(session_factory, settings)
    logged = caplog.text + out
    for forbidden in (SECRET, "QUOKKA", str(world.athlete_id), "zamor-import-abc", str(upload_dir)):
        assert forbidden not in logged
    assert "daily job finished status=success" in caplog.text


# --- failure isolation ------------------------------------------------------------------------


def _boom(_ctx: daily.StepContext) -> int:
    raise RuntimeError(f"leaky message {SECRET}")


def test_a_failing_step_does_not_stop_the_others(
    session_factory: sessionmaker[Session],
    db_session: Session,
    settings: Settings,
    upload_dir: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = seed_world(db_session)
    old_file, _ = seed_temp_files(upload_dir)
    steps = tuple(Step(s.name, _boom) if s.name == "parse_runs_scrubbed" else s for s in STEPS)

    with caplog.at_level(logging.INFO):
        result = run_daily(session_factory, settings=settings, clock=fixed_clock, steps=steps)

    assert result.status == "failed"
    assert result.exit_code == 1
    assert result.failed == ["parse_runs_scrubbed"]
    assert result.counts["parse_runs_scrubbed"] == -1
    assert result.counts["rate_limit_events_pruned"] == 2
    assert result.counts["upload_temp_files_removed"] == 1
    assert result.counts["coach_qa_pending_released"] == 1
    assert not old_file.exists()
    db_session.expire_all()
    run = db_session.get(ParseRun, world.old_unlinked_run)
    assert run is not None and run.input_text == SECRET  # the failed step changed nothing
    pending = db_session.get(CoachQAAudit, world.old_pending)
    assert pending is not None and pending.status == "unavailable"
    marker = db_session.scalars(select(JobRun).where(JobRun.started_at == NOW)).one()
    assert marker.status == "failed"
    assert marker.counts is not None and marker.counts["parse_runs_scrubbed"] == -1
    # The exception type is logged, never its message.
    assert "step=parse_runs_scrubbed failed error=RuntimeError" in caplog.text
    assert SECRET not in caplog.text and "leaky" not in caplog.text
    assert "failed_steps=parse_runs_scrubbed" in caplog.text


def test_a_database_error_in_one_step_is_rolled_back_and_the_next_step_runs(
    session_factory: sessionmaker[Session],
    db_session: Session,
    settings: Settings,
    upload_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = seed_world(db_session)

    def failing_prune(db: Session, *_args: Any, **_kwargs: Any) -> int:
        db.execute(text("DELETE FROM rate_limit_events"))  # would delete the young row too
        db.execute(text("SELECT * FROM no_such_table"))
        return 0

    monkeypatch.setattr(daily, "prune_rate_limit_events", failing_prune)
    code, out = run_main(session_factory, settings)

    assert code == 1
    assert "rate_limit_events_pruned=-1" in out
    assert "failed_steps=rate_limit_events_pruned" in out
    db_session.expire_all()
    assert len(db_session.scalars(select(RateLimitEvent)).all()) == 3  # rolled back
    pending = db_session.get(CoachQAAudit, world.old_pending)
    assert pending is not None and pending.status == "unavailable"


def test_failing_upload_step_still_lets_database_steps_run(
    session_factory: sessionmaker[Session], db_session: Session, tmp_path: Path
) -> None:
    world = seed_world(db_session)
    not_a_dir = tmp_path / "file-not-dir"
    not_a_dir.write_text("x")
    code, out = run_main(session_factory, settings_for(not_a_dir))
    assert code == 1
    assert "upload_temp_files_removed=-1" in out
    db_session.expire_all()
    run = db_session.get(ParseRun, world.old_unlinked_run)
    assert run is not None and run.input_text is None


def test_dry_run_failure_is_reported_too(
    session_factory: sessionmaker[Session], settings: Settings
) -> None:
    steps = (Step("only", _boom),)
    result = run_daily(
        session_factory, settings=settings, clock=fixed_clock, dry_run=True, steps=steps
    )
    assert (result.status, result.exit_code, result.counts) == ("failed", 1, {"only": -1})


def test_marker_failure_fails_the_run_but_every_step_still_runs(
    session_factory: sessionmaker[Session], db_session: Session, settings: Settings
) -> None:
    world = seed_world(db_session)
    db_session.execute(text("DROP TABLE job_runs"))
    db_session.commit()

    code, out = run_main(session_factory, settings)

    assert code == 1
    assert "failed_steps=job_runs_pruned,job_run_marker" in out
    db_session.expire_all()
    run = db_session.get(ParseRun, world.old_unlinked_run)
    assert run is not None and run.input_text is None


def test_result_summary_and_exit_codes() -> None:
    assert DailyResult(status="success", dry_run=False).exit_code == 0
    assert DailyResult(status="skipped", dry_run=False).exit_code == 0
    assert DailyResult(status="failed", dry_run=False).exit_code == 1
    assert DailyResult(status="skipped", dry_run=False).summary() == "status=skipped dry_run=False"


def test_sqlite_has_no_cross_process_lock_and_always_runs(
    session_factory: sessionmaker[Session],
) -> None:
    with (
        daily.exclusive_run(session_factory) as first,
        daily.exclusive_run(session_factory) as second,
    ):
        assert (first, second) == (True, True)


# --- step 4: Ask Zamor reservations -----------------------------------------------------------


@pytest.mark.parametrize(
    ("age", "released"),
    [
        (timedelta(minutes=59), False),
        (timedelta(hours=1), False),  # "more than an hour"
        (timedelta(hours=1, seconds=1), True),
        (timedelta(days=3), True),
    ],
    ids=["59m", "1h-exactly", "1h1s", "3d"],
)
def test_pending_reservation_boundary(
    session_factory: sessionmaker[Session], db_session: Session, age: timedelta, released: bool
) -> None:
    world = seed_world(db_session)
    row_id = _audit(db_session, world.athlete_id, age, "pending")
    db_session.commit()
    from app.services.retention import release_stale_coach_qa_reservations

    count = release_stale_coach_qa_reservations(db_session, now=NOW)
    assert count == 1 + int(released)  # the seeded 2-hour-old reservation always goes
    db_session.expire_all()
    row = db_session.get(CoachQAAudit, row_id)
    assert row is not None
    assert row.status == ("unavailable" if released else "pending")
    assert (row.n_facts, row.attempts, row.prompt_version) == (3, 1, "1.1.1")


def test_release_rejects_a_naive_clock(db_session: Session) -> None:
    from app.services.retention import release_stale_coach_qa_reservations

    with pytest.raises(ValueError, match="timezone-aware"):
        release_stale_coach_qa_reservations(db_session, now=NOW.replace(tzinfo=None))


# --- step 3: upload temp files ----------------------------------------------------------------


def _remove(directory: Path, *, dry_run: bool = False) -> int:
    return remove_stale_temp_files(
        directory, now_timestamp=NOW.timestamp(), max_age_seconds=3600, dry_run=dry_run
    )


def test_new_temp_path_names_match_the_cleanup_pattern(upload_dir: Path) -> None:
    for _ in range(20):
        path = new_temp_path(str(upload_dir))
        assert path.parent == upload_dir
        assert TEMP_NAME_PATTERN.fullmatch(path.name), path.name


@pytest.mark.parametrize(
    ("age", "removed"),
    [
        (timedelta(minutes=10), False),
        (timedelta(hours=1), False),
        (timedelta(hours=1, seconds=1), True),
        (timedelta(days=2), True),
    ],
    ids=["10m", "1h-exactly", "1h1s", "2d"],
)
def test_temp_file_age_boundary(upload_dir: Path, age: timedelta, removed: bool) -> None:
    path = make_temp_file(upload_dir, "zamor-import-k2j4_9xz.upload", age)
    assert _remove(upload_dir) == int(removed)
    assert path.exists() is not removed


def test_only_our_names_are_removed(upload_dir: Path) -> None:
    old = timedelta(days=2)
    ours = make_temp_file(upload_dir, "zamor-import-k2j4_9xz.upload", old)
    others = [
        make_temp_file(upload_dir, name, old)
        for name in (
            "zamor-import-k2j4_9xz.upload.bak",
            "x-zamor-import-k2j4_9xz.upload",
            "zamor-import-.upload",
            "zamor-import-k2j4.9xz.upload",
            "zamor-import-k2j4-9xz.upload",
            "zamor-export-k2j4_9xz.upload",
            "ZAMOR-IMPORT-other001.upload",
            "export.xml",
            "someone-elses-temp-file",
        )
    ]
    assert _remove(upload_dir) == 1
    assert not ours.exists()
    assert all(path.exists() for path in others)


def test_symlinks_are_never_followed_or_removed(upload_dir: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    target = make_temp_file(outside, "zamor-import-target01.upload", timedelta(days=2))
    precious = make_temp_file(outside, "precious.txt", timedelta(days=2))
    link = upload_dir / "zamor-import-link0001.upload"
    link.symlink_to(target)
    dir_link = upload_dir / "zamor-import-link0002.upload"
    dir_link.symlink_to(outside, target_is_directory=True)
    dangling = upload_dir / "zamor-import-link0003.upload"
    dangling.symlink_to(tmp_path / "does-not-exist")
    old = (NOW - timedelta(days=2)).timestamp()
    for path in (link, dir_link, dangling):
        os.utime(path, (old, old), follow_symlinks=False)

    assert _remove(upload_dir) == 0

    assert link.is_symlink() and dir_link.is_symlink() and dangling.is_symlink()
    assert target.exists() and precious.exists()


def test_subdirectories_are_never_entered_or_removed(upload_dir: Path) -> None:
    sub = upload_dir / "zamor-import-subdir01.upload"
    sub.mkdir()
    inner = make_temp_file(sub, "zamor-import-inner001.upload", timedelta(days=2))
    old = (NOW - timedelta(days=2)).timestamp()
    os.utime(sub, (old, old))
    assert _remove(upload_dir) == 0
    assert sub.is_dir() and inner.exists()


def test_missing_directory_is_zero(tmp_path: Path) -> None:
    assert _remove(tmp_path / "never-created") == 0


def test_temp_dry_run_counts_and_keeps(upload_dir: Path) -> None:
    path = make_temp_file(upload_dir, "zamor-import-k2j4_9xz.upload", timedelta(days=2))
    assert _remove(upload_dir, dry_run=True) == 1
    assert path.exists()


def test_unset_import_tmp_dir_means_the_system_temp_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import tempfile

    from app.core.uploads import temp_dir

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    assert temp_dir(None) == tmp_path
    assert temp_dir("") == tmp_path
    assert temp_dir("/srv/uploads") == Path("/srv/uploads")


# --- settings ---------------------------------------------------------------------------------


def test_daily_hour_setting_defaults_to_3_and_is_validated() -> None:
    assert Settings().jobs_daily_hour_utc == 3
    assert Settings(jobs_daily_hour_utc=0).jobs_daily_hour_utc == 0
    assert Settings(jobs_daily_hour_utc=23).jobs_daily_hour_utc == 23
    for bad in (-1, 24):
        with pytest.raises(ValidationError):
            Settings(jobs_daily_hour_utc=bad)


# --- scheduler --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("now", "hour", "expected"),
    [
        (datetime(2026, 10, 11, 1, 30, tzinfo=UTC), 3, datetime(2026, 10, 11, 3, tzinfo=UTC)),
        (datetime(2026, 10, 11, 3, 0, tzinfo=UTC), 3, datetime(2026, 10, 12, 3, tzinfo=UTC)),
        (
            datetime(2026, 10, 11, 2, 59, 59, 999999, tzinfo=UTC),
            3,
            datetime(2026, 10, 11, 3, tzinfo=UTC),
        ),
        (datetime(2026, 10, 11, 3, 0, 1, tzinfo=UTC), 3, datetime(2026, 10, 12, 3, tzinfo=UTC)),
        (datetime(2026, 12, 31, 23, 0, tzinfo=UTC), 0, datetime(2027, 1, 1, 0, tzinfo=UTC)),
        (datetime(2028, 2, 28, 5, 0, tzinfo=UTC), 4, datetime(2028, 2, 29, 4, tzinfo=UTC)),
        (datetime(2026, 10, 11, 22, 0, tzinfo=UTC), 23, datetime(2026, 10, 11, 23, tzinfo=UTC)),
    ],
)
def test_next_run_at(now: datetime, hour: int, expected: datetime) -> None:
    assert next_run_at(now, hour) == expected


def test_next_run_at_is_utc_for_other_offsets() -> None:
    from datetime import timezone

    plus_two = timezone(timedelta(hours=2))
    # 04:30 at +02:00 is 02:30 UTC: the 03:00 UTC run is 30 minutes away.
    got = next_run_at(datetime(2026, 10, 11, 4, 30, tzinfo=plus_two).astimezone(UTC), 3)
    assert got == datetime(2026, 10, 11, 3, tzinfo=UTC)


def test_next_run_at_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        next_run_at(datetime(2026, 10, 11, 1), 3)
    with pytest.raises(ValueError):
        next_run_at(NOW, 24)


def test_due_at_start() -> None:
    assert due_at_start(None, NOW)
    assert due_at_start(NOW - timedelta(hours=24), NOW)
    assert not due_at_start(NOW - timedelta(hours=23, minutes=59), NOW)


def test_last_successful_run_ignores_failed_running_and_other_jobs(
    session_factory: sessionmaker[Session], db_session: Session
) -> None:
    assert last_successful_run(session_factory) is None
    db_session.add_all(
        [
            JobRun(name="daily", started_at=NOW - timedelta(days=3), status="success"),
            JobRun(name="daily", started_at=NOW - timedelta(days=2), status="success"),
            JobRun(name="daily", started_at=NOW - timedelta(days=1), status="failed"),
            JobRun(name="daily", started_at=NOW - timedelta(hours=1), status="running"),
            JobRun(name="other", started_at=NOW, status="success"),
        ]
    )
    db_session.commit()
    assert last_successful_run(session_factory) == NOW - timedelta(days=2)


class FakeTime:
    """A clock that only moves when the scheduler waits; stops after `stop_at`."""

    def __init__(self, start: datetime, stop_at: datetime) -> None:
        self.now = start
        self.stop_at = stop_at
        self.waits: list[float] = []

    def clock(self) -> datetime:
        return self.now

    def wait(self, seconds: float) -> bool:
        self.waits.append(seconds)
        self.now += timedelta(seconds=seconds)
        return self.now >= self.stop_at


def _recorder(
    fake: FakeTime, outcome: Callable[[], DailyResult] | None = None
) -> tuple[list[datetime], Callable[[], DailyResult]]:
    runs: list[datetime] = []

    def run_job() -> DailyResult:
        runs.append(fake.now)
        if outcome is not None:
            return outcome()
        return DailyResult(status="success", dry_run=False)

    return runs, run_job


def test_scheduler_catches_up_at_start_then_runs_daily_at_the_hour(
    session_factory: sessionmaker[Session],
) -> None:
    start = datetime(2026, 10, 11, 14, 7, tzinfo=UTC)
    fake = FakeTime(start, stop_at=datetime(2026, 10, 14, 0, 0, tzinfo=UTC))
    runs, run_job = _recorder(fake)

    run_forever(
        session_factory=session_factory,
        hour_utc=3,
        run_job=run_job,
        clock=fake.clock,
        wait=fake.wait,
    )

    assert runs == [
        start,  # no marker yet: catch-up run at start
        datetime(2026, 10, 12, 3, tzinfo=UTC),
        datetime(2026, 10, 13, 3, tzinfo=UTC),
    ]
    assert max(fake.waits) <= scheduler.MAX_SLEEP_SECONDS


def test_scheduler_skips_the_start_run_after_a_recent_success(
    session_factory: sessionmaker[Session], db_session: Session
) -> None:
    start = datetime(2026, 10, 11, 14, 7, tzinfo=UTC)
    db_session.add(JobRun(name="daily", started_at=start - timedelta(hours=11), status="success"))
    db_session.commit()
    fake = FakeTime(start, stop_at=datetime(2026, 10, 12, 12, 0, tzinfo=UTC))
    runs, run_job = _recorder(fake)

    run_forever(
        session_factory=session_factory,
        hour_utc=3,
        run_job=run_job,
        clock=fake.clock,
        wait=fake.wait,
    )

    assert runs == [datetime(2026, 10, 12, 3, tzinfo=UTC)]


def test_scheduler_runs_at_start_when_the_last_success_is_a_day_old(
    session_factory: sessionmaker[Session], db_session: Session
) -> None:
    start = datetime(2026, 10, 11, 14, 7, tzinfo=UTC)
    db_session.add(JobRun(name="daily", started_at=start - timedelta(hours=24), status="success"))
    db_session.add(JobRun(name="daily", started_at=start - timedelta(hours=1), status="failed"))
    db_session.commit()
    fake = FakeTime(start, stop_at=start + timedelta(hours=1))
    runs, run_job = _recorder(fake)

    run_forever(
        session_factory=session_factory,
        hour_utc=3,
        run_job=run_job,
        clock=fake.clock,
        wait=fake.wait,
    )

    assert runs == [start]


def test_scheduler_survives_a_crashing_and_a_failed_run(
    session_factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    start = datetime(2026, 10, 11, 14, 7, tzinfo=UTC)
    fake = FakeTime(start, stop_at=datetime(2026, 10, 14, 0, 0, tzinfo=UTC))
    outcomes = iter(["crash", "failed", "success"])

    def outcome() -> DailyResult:
        kind = next(outcomes)
        if kind == "crash":
            raise RuntimeError(f"boom {SECRET}")
        return DailyResult(status=kind, dry_run=False)

    runs, run_job = _recorder(fake, outcome)
    with caplog.at_level(logging.INFO):
        run_forever(
            session_factory=session_factory,
            hour_utc=3,
            run_job=run_job,
            clock=fake.clock,
            wait=fake.wait,
        )

    assert len(runs) == 3
    assert "scheduler daily job crashed error=RuntimeError" in caplog.text
    assert "scheduler daily job status=failed" in caplog.text
    assert SECRET not in caplog.text


def test_scheduler_runs_at_start_when_the_marker_cannot_be_read(
    session_factory: sessionmaker[Session], db_session: Session
) -> None:
    db_session.execute(text("DROP TABLE job_runs"))
    db_session.commit()
    start = datetime(2026, 10, 11, 14, 7, tzinfo=UTC)
    fake = FakeTime(start, stop_at=start + timedelta(minutes=1))
    runs, run_job = _recorder(fake)
    run_forever(
        session_factory=session_factory,
        hour_utc=3,
        run_job=run_job,
        clock=fake.clock,
        wait=fake.wait,
    )
    assert runs == [start]


def test_scheduler_with_the_real_job_writes_the_marker_it_reads(
    session_factory: sessionmaker[Session], db_session: Session, settings: Settings
) -> None:
    """End to end on SQLite: the start run records a success, so a restart within 24 hours
    does not run again."""
    start = NOW
    fake = FakeTime(start, stop_at=start + timedelta(minutes=5))

    def real_job() -> DailyResult:
        return run_daily(session_factory, settings=settings, clock=fake.clock)

    run_forever(
        session_factory=session_factory,
        hour_utc=3,
        run_job=real_job,
        clock=fake.clock,
        wait=fake.wait,
    )
    assert last_successful_run(session_factory) == start

    fake2 = FakeTime(start + timedelta(hours=2), stop_at=start + timedelta(hours=3))
    runs, run_job = _recorder(fake2)
    run_forever(
        session_factory=session_factory,
        hour_utc=3,
        run_job=run_job,
        clock=fake2.clock,
        wait=fake2.wait,
    )
    assert runs == []
