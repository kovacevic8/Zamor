"""Seed helper for the Phase 6 account export and deletion coverage tests.

`seed_world` inserts, directly through the ORM, at least one row in EVERY table of the metadata
(except `UNSEEDED_TABLES`) that is about the target user, plus rows of other people that point at
the target (grants made to them, a minor's grant they approved as guardian, an access-log row in
which they were the viewer, proposals they sent, an invite they redeemed) and unrelated rows of
the other people. A table added later is missing here until a row is seeded for it, and
`test_seed_covers_every_table` fails, so export and deletion coverage cannot silently skip it.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import (
    AccessLogEntry,
    Activity,
    AiActivityProfileRow,
    Athlete,
    AuditEvent,
    AuthToken,
    CoachQAAudit,
    Correction,
    Equipment,
    EquipmentEvent,
    Grant,
    GroupPlan,
    GuardianInvite,
    GuardianLink,
    HealthProblem,
    IllnessNote,
    ImportBatch,
    ImportJob,
    LoadEstimateRow,
    Match,
    Measurement,
    Membership,
    OAuthState,
    Organization,
    ParseRun,
    PlannedSession,
    ProviderConnection,
    Record,
    RecoveryMetricRow,
    RestDay,
    RestrictionSummaryRecipient,
    Season,
    SorenessEntry,
    Team,
    Tournament,
    TrainingSession,
    User,
    VocabularyEntry,
    WaitlistSignup,
    WearableWorkout,
    WeeklyReport,
    WellnessCheckin,
)
from app.integrations.crypto import build_token_cipher

NOW = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
SESSION_DAY = date(2026, 10, 5)
ADULT_DOB = date(1990, 1, 1)
MINOR_DOB = date(2010, 6, 1)  # 16 at NOW
PASSWORD = "correct horse battery"
PASSWORD_HASH = hash_password(PASSWORD)
INVITE_CODE_HASH = "c0de" * 16
OTHER_INVITE_CODE_HASH = "beef" * 16
FORMULA_NOTE = '=HYPERLINK("http://evil.example","x")'
TARGET_TEXT = "Target's own words: 45 min crosscourt"

SEED_ACCESS_TOKEN = "seed-access-token-never-exported"
SEED_REFRESH_TOKEN = "seed-refresh-token-never-exported"
CIPHER = build_token_cipher(get_settings())
"""Seeded provider tokens are encrypted like real ones (the ephemeral test key)."""

UNSEEDED_TABLES: frozenset[str] = frozenset({"rate_limit_events", "job_runs", "account_deletions"})
"""Tables `seed_world` deliberately leaves empty: `rate_limit_events` holds keyed-hash counters
with no user or athlete reference (docs/DATA_MODEL.md "rate_limit_events"), filled by the
limiters themselves; `job_runs` holds the daily job's run markers (times, status, counts),
written by the job itself; `account_deletions` (the deletion ledger) is written by the
deletion itself."""


@dataclass
class Person:
    user_id: uuid.UUID
    athlete_id: uuid.UUID
    email: str
    name: str


@dataclass
class World:
    target: Person
    coach: Person
    guardian: Person
    minor: Person
    other: Person
    target_rows: dict[str, set[uuid.UUID]] = field(default_factory=dict)
    """Table -> ids of rows about the target (must all be gone after deletion)."""
    kept_rows: dict[str, set[uuid.UUID]] = field(default_factory=dict)
    """Table -> ids of other people's rows that must survive the target's deletion."""
    seeded_tables: set[str] = field(default_factory=set)
    deleted_not_exported: set[uuid.UUID] = field(default_factory=set)
    """Rows deleted with the target that are another person's data, so not in the target's
    export (an open proposal the target sent to another athlete)."""
    approved_grant_id: uuid.UUID | None = None
    revoked_grant_id: uuid.UUID | None = None
    viewer_log_id: uuid.UUID | None = None
    open_proposal_id: uuid.UUID | None = None
    accepted_proposal_id: uuid.UUID | None = None
    declined_proposal_id: uuid.UUID | None = None
    redeemed_invite_id: uuid.UUID | None = None
    target_org_id: uuid.UUID | None = None
    authored_approved_record_id: uuid.UUID | None = None
    authored_draft_record_id: uuid.UUID | None = None
    others_draft_about_target_id: uuid.UUID | None = None
    actor_audit_id: uuid.UUID | None = None
    sent_invitation_id: uuid.UUID | None = None
    attached_invitation_id: uuid.UUID | None = None

    def mark(self, row: object, *, about_target: bool) -> None:
        table = row.__table__.name  # type: ignore[attr-defined]
        row_id = row.id  # type: ignore[attr-defined]
        self.seeded_tables.add(table)
        bucket = self.target_rows if about_target else self.kept_rows
        bucket.setdefault(table, set()).add(row_id)


def make_person(db: Session, name: str, dob: date = ADULT_DOB) -> Person:
    email = f"{name.lower()}-{uuid.uuid4().hex[:6]}@example.com"
    user = User(
        email=email,
        password_hash=PASSWORD_HASH,
        is_active=True,
        email_verified_at=NOW,
        terms_accepted_at=NOW,
        terms_version="0123456789ab",
        privacy_version="ba9876543210",
    )
    age = (NOW.date() - dob).days // 365
    athlete = Athlete(
        user=user,
        display_name=name,
        date_of_birth=dob,
        is_minor=age < 18,
        primary_sport="tennis",
        timezone="UTC",
        units="metric",
    )
    db.add_all([user, athlete])
    db.flush()
    return Person(user.id, athlete.id, email, name)


def _plan(day: date) -> dict[str, object]:
    return {
        "session_date": day.isoformat(),
        "sport": "tennis",
        "activities": [
            {
                "name_raw": "Activity",
                "canonical_id": None,
                "kind": "sport_drill",
                "duration_min": 30,
                "confidence": 0.8,
                "source": "reported",
                "assumptions": [],
            }
        ],
        "overall_confidence": 0.8,
    }


def seed_athlete_data(db: Session, world: World, person: Person, *, about_target: bool) -> None:
    """One row in every athlete-data table for `person`."""
    aid = person.athlete_id
    text = TARGET_TEXT if about_target else f"{person.name} text"
    run = ParseRun(
        athlete_id=aid,
        input_text=text,
        model="fake",
        prompt_version="1.0.0",
        kb_version="0.1.0",
        raw_output={"echo": text},
        status="success",
        errors=None,
        latency_ms=5,
        attempts=1,
    )
    db.add(run)
    db.flush()
    session = TrainingSession(
        athlete_id=aid,
        session_date=SESSION_DAY,
        sport="tennis",
        duration_min=60,
        session_rpe=6,
        surface="hard",
        notes=FORMULA_NOTE if about_target else None,
        original_text=text,
        parse_run_id=run.id,
        overall_confidence=0.8,
        source="reported",
    )
    db.add(session)
    db.flush()
    activity = Activity(
        session_id=session.id,
        position=0,
        name_raw="crosscourt rally",
        canonical_id="tennis_side_to_side_drill",
        kind="sport_drill",
        duration_min=45,
        confidence=0.8,
        source="reported",
        assumptions=[],
    )
    db.add(activity)
    db.flush()
    correction = Correction(
        athlete_id=aid,
        session_id=session.id,
        activity_id=activity.id,
        field="duration_min",
        before=40,
        after=45,
    )
    estimate = LoadEstimateRow(
        session_id=session.id,
        athlete_id=aid,
        kb_version="0.1.0",
        engine_version="0.3.2",
        session_rpe_load=360.0,
        regional={},
        confidence=0.8,
        source="reported",
        computed_at=NOW,
    )
    vocab = VocabularyEntry(
        athlete_id=aid,
        phrase_normalized=f"phrase {uuid.uuid4().hex[:4]}",
        canonical_id="tennis_side_to_side_drill",
        confirmed_at=NOW,
    )
    wellness = WellnessCheckin(
        athlete_id=aid,
        date=SESSION_DAY,
        sleep_quality=5,
        fatigue=3,
        stress=2,
        soreness=4,
        note="-private wellness note" if about_target else None,
    )
    soreness = SorenessEntry(
        athlete_id=aid, date=SESSION_DAY, region_id="knee", severity=3, kind="soreness"
    )
    # Migration 0028 (health log): owner-only rows, exported and deleted with the account.
    illness = IllnessNote(
        athlete_id=aid,
        date=SESSION_DAY,
        symptoms=["sore_throat", "cough"],
        trained="reduced",
        note="=private illness note" if about_target else None,
    )
    health_problem = HealthProblem(
        athlete_id=aid,
        onset_date=SESSION_DAY,
        area="shoulder",
        side="right",
        sudden_onset=False,
        days_missed=3,
    )
    measurement = Measurement(
        athlete_id=aid,
        date=SESSION_DAY,
        measured_by="+Club physio" if about_target else None,
        kind="grip_strength_kg",
        left_value=41.5,
        right_value=46.0,
        unit="kg",
    )
    report = WeeklyReport(
        athlete_id=aid,
        week_start=SESSION_DAY,
        inputs_hash="0" * 64,
        content={"paragraphs": []},
        model="fake",
        prompt_version="1.0.0",
        status="ok",
    )
    tournament = Tournament(
        athlete_id=aid,
        name="@Club Open" if about_target else "Club Open",
        start_date=SESSION_DAY,
        end_date=SESSION_DAY + timedelta(days=2),
    )
    rest_day = RestDay(athlete_id=aid, date=SESSION_DAY + timedelta(days=1))
    ai_profile = AiActivityProfileRow(
        athlete_id=aid,
        profile_key=uuid.uuid4().hex * 2,
        status="cannot_estimate",
        request={"name": "sled pushes"},
        samples=[],
        checks=[],
        usage={},
        model="test-estimator",
        effort="medium",
        rulebook_version="0.1.0",
        prompt_version="1.0.0",
        schema_version="1.0.0",
        kb_version="0.6.0",
        calls=3,
        requested_at=NOW,
    )
    db.add_all(
        [correction, estimate, ai_profile, vocab, wellness, soreness, rest_day, report, tournament]
    )
    db.add_all([illness, health_problem, measurement])
    db.flush()
    match = Match(
        athlete_id=aid,
        session_id=session.id,
        tournament_id=tournament.id,
        position=0,
        score="6-4 6-3",
        result="won",
    )
    equipment = Equipment(athlete_id=aid, kind="racket", name="+Main racket", active=True)
    db.add_all([match, equipment])
    db.flush()
    event = EquipmentEvent(
        athlete_id=aid, equipment_id=equipment.id, kind="restrung", date=SESSION_DAY
    )
    own_plan = PlannedSession(
        athlete_id=aid,
        created_by_user_id=person.user_id,
        planned_date=SESSION_DAY + timedelta(days=10),
        title="Own plan",
        plan=_plan(SESSION_DAY + timedelta(days=10)),
        status="proposed",
    )
    batch = ImportBatch(
        athlete_id=aid,
        source_app="apple_health",
        kind="file",
        counts={"workouts_new": 1, "workouts_existing": 0, "recovery_days": 1,
                "recovery_existing": 0, "skipped": 0},
    )  # fmt: skip
    db.add_all([event, own_plan, batch])
    db.flush()
    start = datetime(2026, 10, 5, 17, 0, tzinfo=UTC)
    workout = WearableWorkout(
        athlete_id=aid,
        source_app="apple_health",
        source_key=uuid.uuid4().hex,
        workout_type="tennis",
        family="tennis",
        start_at=start,
        end_at=start + timedelta(minutes=75),
        local_date=SESSION_DAY,
        duration_min=75.0,
        avg_hr=141.0,
        max_hr=176.0,
        source="wearable",
        confidence=0.9,
        status="linked",
        linked_session_id=session.id,
        duration_replaced=True,
        previous_duration_min=60.0,
        previous_session_source="reported",
        import_batch_id=batch.id,
    )
    recovery = RecoveryMetricRow(
        athlete_id=aid,
        metric="resting_hr",
        date=SESSION_DAY,
        value=52.0,
        source_app="apple_health",
        source="wearable",
        confidence=0.9,
        import_batch_id=batch.id,
    )
    audit = CoachQAAudit(
        athlete_id=aid,
        status="answered",
        redirect_kind=None,
        prompt_version="1.0.0",
        model="fake",
        n_facts=12,
        n_citations=2,
        latency_ms=40,
        attempts=1,
    )
    connection = ProviderConnection(
        athlete_id=aid,
        provider="whoop",
        external_user_id=uuid.uuid4().hex[:12],
        access_token_enc=CIPHER.encrypt(f"{SEED_ACCESS_TOKEN}-{person.name}"),
        refresh_token_enc=CIPHER.encrypt(f"{SEED_REFRESH_TOKEN}-{person.name}"),
        token_expires_at=NOW + timedelta(hours=1),
        scopes="offline read:recovery read:sleep read:workout read:profile",
        status="active",
        connected_at=NOW,
        last_sync_at=NOW,
    )
    oauth_state = OAuthState(
        state_hash=uuid.uuid4().hex * 2,
        athlete_id=aid,
        provider="whoop",
        redirect_after="/you/connections",
        expires_at=NOW + timedelta(minutes=10),
    )
    link_token = AuthToken(
        user_id=person.user_id,
        purpose="change_email",
        token_hash=uuid.uuid4().hex * 2,
        new_email=f"new-{person.email}",
        expires_at=NOW + timedelta(hours=24),
    )
    import_job = ImportJob(
        athlete_id=aid,
        source_app="apple_health",
        status="done",
        counts=dict(batch.counts),
        batch_id=batch.id,
        finished_at=NOW,
    )
    db.add_all([workout, recovery, audit, connection, oauth_state, link_token, import_job])
    db.flush()
    for row in (run, session, activity, correction, estimate, ai_profile, vocab, wellness,
                soreness, rest_day, report, tournament, match, equipment, event, own_plan, batch,
                workout, recovery, audit, connection, oauth_state, link_token,
                import_job, illness, health_problem, measurement):  # fmt: skip
        world.mark(row, about_target=about_target)


def seed_world(db: Session) -> World:
    """The target (an adult who is also a coach and a guardian, and whose account also holds
    minor-side guardian rows so every column referencing them is populated), with other people
    around them. Commits."""
    target = make_person(db, "Target")
    world = World(
        target=target,
        coach=make_person(db, "Coachy"),
        guardian=make_person(db, "Guardo"),
        minor=make_person(db, "Minnie", MINOR_DOB),
        other=make_person(db, "Otto"),
    )
    t, c, g, m, o = world.target, world.coach, world.guardian, world.minor, world.other
    for person in (t, c, g, m, o):
        world.seeded_tables.update({"users", "athletes"})
        world.target_rows.setdefault("users", set())
        world.target_rows.setdefault("athletes", set())
        if person is t:
            world.target_rows["users"].add(t.user_id)
            world.target_rows["athletes"].add(t.athlete_id)
        else:
            world.kept_rows.setdefault("users", set()).add(person.user_id)
            world.kept_rows.setdefault("athletes", set()).add(person.athlete_id)

    seed_athlete_data(db, world, t, about_target=True)
    seed_athlete_data(db, world, o, about_target=False)

    ends = NOW + timedelta(days=90)

    def grant(owner: Person, grantee: Person, role: str, status: str, **kw: object) -> Grant:
        row = Grant(
            owner_athlete_id=owner.athlete_id,
            grantee_user_id=grantee.user_id,
            role=role,
            categories=["training", "load"],
            purpose=f"{role} purpose",
            starts_at=NOW - timedelta(days=5),
            ends_at=ends,
            status=status,
            digest=False,
            created_by_user_id=owner.user_id,
            # Launch final L3: these grants were accepted (an unaccepted grant hides its
            # grantee's display name from the owner, in the app and in the export).
            accepted_at=NOW - timedelta(days=5),
            **kw,
        )
        db.add(row)
        db.flush()
        return row

    made = grant(t, c, "coach", "active")
    received = grant(o, t, "coach", "active")
    approved = grant(
        m,
        c,
        "coach",
        "active",
        guardian_approved_by_user_id=t.user_id,
        guardian_approved_at=NOW - timedelta(days=1),
    )
    revoked = grant(
        m,
        o,
        "physio",
        "revoked",
        revoked_by_user_id=t.user_id,
        revoked_at=NOW - timedelta(days=1),
    )
    unrelated = grant(o, c, "coach", "active")
    world.mark(made, about_target=True)
    world.mark(received, about_target=True)
    world.mark(approved, about_target=False)
    world.mark(revoked, about_target=False)
    world.mark(unrelated, about_target=False)
    world.approved_grant_id = approved.id
    world.revoked_grant_id = revoked.id

    own_invite = GuardianInvite(
        minor_athlete_id=t.athlete_id,
        code_hash=INVITE_CODE_HASH,
        expires_at=NOW + timedelta(days=7),
    )
    redeemed = GuardianInvite(
        minor_athlete_id=m.athlete_id,
        code_hash=OTHER_INVITE_CODE_HASH,
        expires_at=NOW + timedelta(days=7),
        redeemed_by_user_id=t.user_id,
        redeemed_at=NOW - timedelta(days=4),
    )
    as_minor = GuardianLink(
        guardian_user_id=g.user_id, minor_athlete_id=t.athlete_id, status="pending_acceptance"
    )
    as_guardian = GuardianLink(
        guardian_user_id=t.user_id,
        minor_athlete_id=m.athlete_id,
        status="cooling_off",
        accepted_at=NOW - timedelta(days=4),
        active_from=NOW - timedelta(days=2),
    )
    other_link = GuardianLink(
        guardian_user_id=g.user_id,
        minor_athlete_id=m.athlete_id,
        status="cooling_off",
        accepted_at=NOW - timedelta(days=4),
        active_from=NOW - timedelta(days=2),
    )
    db.add_all([own_invite, redeemed, as_minor, as_guardian, other_link])
    db.flush()
    world.mark(own_invite, about_target=True)
    world.mark(redeemed, about_target=False)
    world.mark(as_minor, about_target=True)
    world.mark(as_guardian, about_target=True)
    world.mark(other_link, about_target=False)
    world.redeemed_invite_id = redeemed.id

    about = AccessLogEntry(
        owner_athlete_id=t.athlete_id,
        viewer_user_id=c.user_id,
        grant_id=made.id,
        category="training",
        endpoint="shared.sessions",
    )
    viewed_by_target = AccessLogEntry(
        owner_athlete_id=o.athlete_id,
        viewer_user_id=t.user_id,
        grant_id=received.id,
        category="training",
        endpoint="shared.sessions",
    )
    db.add_all([about, viewed_by_target])
    db.flush()
    world.mark(about, about_target=True)
    world.mark(viewed_by_target, about_target=False)
    world.viewer_log_id = viewed_by_target.id

    group = GroupPlan(
        coach_user_id=t.user_id,
        title="Footwork",
        planned_date=SESSION_DAY + timedelta(days=3),
        plan=_plan(SESSION_DAY + timedelta(days=3)),
    )
    db.add(group)
    db.flush()
    world.mark(group, about_target=True)

    other_session_id = next(iter(world.kept_rows["sessions"]))

    def proposal(status: str, **kw: object) -> PlannedSession:
        row = PlannedSession(
            athlete_id=o.athlete_id,
            created_by_user_id=t.user_id,
            group_id=group.id,
            planned_date=SESSION_DAY + timedelta(days=3),
            title="Footwork",
            plan=_plan(SESSION_DAY + timedelta(days=3)),
            status=status,
            **kw,
        )
        db.add(row)
        db.flush()
        return row

    open_one = proposal("proposed")
    accepted = proposal("accepted", accepted_session_id=other_session_id, decided_at=NOW)
    declined = proposal("declined", decided_at=NOW)
    world.mark(open_one, about_target=True)  # an open proposal goes with its proposer
    world.mark(accepted, about_target=False)
    world.mark(declined, about_target=False)
    world.open_proposal_id = open_one.id
    world.deleted_not_exported.add(open_one.id)
    world.accepted_proposal_id = accepted.id
    world.declined_proposal_id = declined.id

    seed_teams(db, world)
    seed_records(db, world)

    signup = WaitlistSignup(email=f"wait-{uuid.uuid4().hex[:6]}@example.com", age_confirmed=True)
    # The target joined the waitlist before signing up (stored lowercased; the account email
    # differs only in case here to prove the match is case-insensitive).
    own_signup = WaitlistSignup(email=t.email.upper(), age_confirmed=True)
    db.add_all([signup, own_signup])
    db.flush()
    world.mark(signup, about_target=False)
    world.mark(own_signup, about_target=True)
    world.deleted_not_exported.add(own_signup.id)

    db.commit()
    return world


def seed_teams(db: Session, world: World) -> None:
    """Phase 7b: an organization the target created (with a team and a season: they stay when
    the target is deleted, P7-D16) and the target's `org_admin` membership (goes); another
    person's organization where the target is an athlete member (goes) next to the coach's
    membership (stays); an invitation the target sent that waits for an account (stays, with
    the sender cleared) and one the target sent that is attached to the other person's account
    but not accepted (stays; the export must not name that person)."""
    t, c, o = world.target, world.coach, world.other
    own_org = Organization(name="Target Tennis Club", created_by_user_id=t.user_id)
    other_org = Organization(name="Coach Academy", created_by_user_id=c.user_id)
    db.add_all([own_org, other_org])
    db.flush()
    own_team = Team(organization_id=own_org.id, name="Juniors")
    other_team = Team(organization_id=other_org.id, name="Seniors")
    db.add_all([own_team, other_team])
    db.flush()
    season = Season(
        team_id=own_team.id,
        name="Autumn",
        starts_on=SESSION_DAY,
        ends_on=SESSION_DAY + timedelta(days=90),
    )
    db.add(season)

    def member(org: Organization, team: Team | None, person: Person, role: str) -> Membership:
        return Membership(
            organization_id=org.id,
            team_id=None if team is None else team.id,
            user_id=person.user_id,
            role=role,
            status="active",
            accepted_at=NOW - timedelta(days=20),
            valid_from=NOW - timedelta(days=20),
        )

    admin = member(own_org, None, t, "org_admin")
    as_athlete = member(other_org, other_team, t, "athlete")
    coach_admin = member(other_org, None, c, "org_admin")
    coach_member = member(other_org, other_team, c, "coach")
    waiting = Membership(
        organization_id=own_org.id,
        team_id=own_team.id,
        user_id=None,
        role="coach",
        status="invited",
        invite_email_hash="d" * 64,
        invite_email_hint="n***@example.com",
        invited_by_user_id=t.user_id,
        invite_expires_at=NOW + timedelta(days=10),
    )
    attached = Membership(
        organization_id=own_org.id,
        team_id=own_team.id,
        user_id=o.user_id,
        role="s_and_c",
        status="invited",
        invite_email_hash="e" * 64,
        invite_email_hint="o***@example.com",
        invited_by_user_id=t.user_id,
        invite_expires_at=NOW + timedelta(days=10),
    )
    db.add_all([admin, as_athlete, coach_admin, coach_member, waiting, attached])
    db.flush()
    for row in (own_org, own_team, season, waiting, attached):
        world.mark(row, about_target=False)  # stays after the target's deletion
    for row in (admin, as_athlete):
        world.mark(row, about_target=True)
    for row in (other_org, other_team, coach_admin, coach_member):
        world.mark(row, about_target=False)
    world.target_org_id = own_org.id
    world.sent_invitation_id = waiting.id
    world.attached_invitation_id = attached.id


AUTHORED_NOTE_TEXT = "Coaching note by the target about Otto"


def seed_records(db: Session, world: World) -> None:
    """Phase 7b T3 (P7-D1, D2, D33): records about the target (approved by the coach: goes;
    the coach's draft: goes and is never in the target's export; the target's own note: goes),
    records the target wrote about Otto (an approved one stays with the author cleared; a draft
    goes), restriction-summary recipients on both sides and audit rows (about the target: go;
    the target as actor about Otto: stays, anonymised)."""
    t, c, o = world.target, world.coach, world.other

    def record(
        subject: Person,
        author: Person,
        record_type: str,
        payload: dict[str, object],
        *,
        approved: bool,
    ) -> Record:
        record_id = uuid.uuid4()
        row = Record(
            id=record_id, lineage_id=record_id, version=1, athlete_id=subject.athlete_id,
            team_id=None, record_type=record_type, status="approved" if approved else "draft",
            event_at=NOW - timedelta(days=2), author_user_id=author.user_id,
            approved_by_user_id=author.user_id if approved else None,
            approved_at=NOW - timedelta(days=1) if approved else None,
            source="reported", confidence=1.0, payload=payload,
        )  # fmt: skip
        db.add(row)
        db.flush()
        return row

    summary = {"lines": ["No jumping"], "effective_from": "2026-10-10", "ends_at": "2026-10-30"}
    about_target = record(t, c, "practice_note", {"text": "Coach note"}, approved=True)
    coach_draft = record(t, c, "practice_note", {"text": "Coach draft"}, approved=False)
    own = record(t, t, "practice_note", {"text": "My own note"}, approved=True)
    summary_about_target = record(t, c, "restriction_summary", summary, approved=True)
    authored = record(o, t, "practice_note", {"text": AUTHORED_NOTE_TEXT}, approved=True)
    authored_draft = record(o, t, "practice_note", {"text": "Draft about Otto"}, approved=False)
    authored_summary = record(o, t, "restriction_summary", summary, approved=True)
    coach_summary_to_target = record(o, c, "restriction_summary", summary, approved=True)
    for row in (about_target, coach_draft, own, summary_about_target, authored_draft):
        world.mark(row, about_target=True)
    world.deleted_not_exported.add(coach_draft.id)
    for row in (authored, authored_summary, coach_summary_to_target):
        world.mark(row, about_target=False)
    world.authored_approved_record_id = authored.id
    world.authored_draft_record_id = authored_draft.id
    world.others_draft_about_target_id = coach_draft.id

    def recipient(row: Record, person: Person) -> RestrictionSummaryRecipient:
        item = RestrictionSummaryRecipient(
            record_id=row.id, athlete_id=row.athlete_id, recipient_user_id=person.user_id
        )
        db.add(item)
        db.flush()
        return item

    to_other = recipient(summary_about_target, o)  # about the target: goes
    to_coach = recipient(authored_summary, c)  # the target's summary about Otto: stays
    to_target = recipient(coach_summary_to_target, t)  # names the target: goes
    world.mark(to_other, about_target=True)
    world.mark(to_coach, about_target=False)
    world.mark(to_target, about_target=True)
    world.deleted_not_exported.add(to_target.id)

    def event(actor: Person, subject: Person, action: str, row: Record) -> AuditEvent:
        item = AuditEvent(
            actor_user_id=actor.user_id, subject_athlete_id=subject.athlete_id, team_id=None,
            action=action, outcome="allowed", reason="grant", object_type="record",
            object_id=row.id, endpoint="/api/v1/records/{record_id}",
        )  # fmt: skip
        db.add(item)
        db.flush()
        return item

    about = event(c, t, "record_read", about_target)
    as_actor = event(t, o, "record_read", authored)
    unrelated = event(c, o, "record_read", coach_summary_to_target)
    world.mark(about, about_target=True)
    world.mark(as_actor, about_target=False)
    world.mark(unrelated, about_target=False)
    world.actor_audit_id = as_actor.id
