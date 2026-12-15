"""Account data export (docs/API.md "GET /account/export", docs/DATA_MODEL.md "Account export and
deletion"; docs/PROGRESS.md Phase 6 default 6).

Generated on request for the signed-in user only and returned directly; nothing is stored and
nothing of the content is logged. Three formats from one in-memory snapshot (`collect`):

- JSON: `export_version`, `generated_at`, `engine_version`, `kb_version`, the `profile` and
  `tables` (every exported table as a list of rows, oldest first).
- CSV: a zip with `export_info.csv`, `profile.csv` and one `<table>.csv` per exported table
  (UTF-8, header row even when empty; text cells guarded against spreadsheet formula injection).
- PDF: a readable summary (profile, row counts, the last 12 weeks of sessions with their
  estimated load). The JSON and CSV exports are the complete record.

What is exported (`TABLE_EXPORTS`, rows selected by `_rows_about`): every column of every row
about the user, raw data only (engine-computed weekly summaries are not exported; the stored
per-session `load_estimates` are). People appear only by display name: every column that
references `users.id` or `athletes.id` is replaced by `<name>_display_name` (null when that
account no longer exists), so no other person's id or email is in the file. Never exported:
`password_hash`, `token_version`, `guardian_invites.code_hash`, provider tokens, OAuth state
hashes and PKCE verifiers, emailed link token hashes, invited-email hashes (`DROPPED_COLUMNS`).
A test fails when a table in the metadata is neither exported nor listed in `NOT_EXPORTED`.

Phase 7b: the organizations the user created, their teams and seasons; the user's memberships
(any status) and the team invitations they sent (with the masked hint, never the hash), each
with its organization and team name; and, for a verified adult, team invitations addressed to
their email that wait for an account. The invited person of an invitation the user sent is
never named (not even after a decline) unless they accepted, exactly as in the app.

Phase 7b T3: records about the athlete that were ever approved (never another person's draft)
and every version the user wrote about anyone (drafts included; the subject appears by display
name only, nothing else of that athlete), the recipients of those summaries, and the
`audit_events` rows about the athlete. A psych note is only ever in its author's and its
athlete's export. Each export adds an `audit_events` row (`account_export`) after it is built.
"""

import csv
import io
import json
import logging
import unicodedata
import uuid
import zipfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from fpdf import FPDF
from sqlalchemy import ColumnElement, Select, Table, and_, or_, select
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import get_settings
from app.core.permissions import is_adult_at
from app.core.rate_limit import DatabaseRateLimiter
from app.db.base import Base
from app.db.models import Athlete, User
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.schemas.account import ExportFormat
from app.services import audit
from app.services.auth import today_in_timezone
from app.services.sharing import grantee_email_hash
from app.services.teams import team_invite_email_hash

logger = logging.getLogger(__name__)

EXPORT_VERSION = "1"
PDF_WEEKS = 12

DROPPED_COLUMNS: frozenset[tuple[str, str]] = frozenset(
    {
        ("users", "password_hash"),
        ("users", "token_version"),
        ("guardian_invites", "code_hash"),  # never exported in any form
        # Integrations: provider tokens, OAuth state hashes and PKCE verifiers are secrets
        # (docs/INTEGRATIONS.md section 7): the connection itself is exported without them.
        ("provider_connections", "access_token_enc"),
        ("provider_connections", "refresh_token_enc"),
        ("oauth_states", "state_hash"),
        ("oauth_states", "code_verifier_enc"),
        # Emailed link tokens (launch final): the hash of a secret; the row itself (purpose,
        # requested new email, times) is exported.
        ("auth_tokens", "token_hash"),
        # Launch final L3: a keyed hash of the email an owner typed for an invitation; the
        # masked hint is exported instead.
        ("grants", "grantee_email_hash"),
        # Phase 7b: the keyed hash of an invited email (team invitations); the hint is exported.
        ("memberships", "invite_email_hash"),
        # Phase 7b review (K): a platform-wide insertion counter; used for ordering only (it
        # would tell how many audit rows everyone wrote in between).
        ("audit_events", "seq"),
    }
)

PROFILE_USER_COLUMNS: tuple[str, ...] = (
    "id",
    "email",
    "is_active",
    "created_at",
    "updated_at",
    "email_verified_at",
    "terms_accepted_at",
    "terms_version",
    "privacy_version",
    "primary_use",
)
"""`users` columns in the profile (the account's own email; never the hash or token version)."""

PRIMARY_USE_LABELS: dict[str, str] = {
    "athlete": "Athlete",
    "staff": "Coach or staff",
    "guardian": "Parent or guardian",
}
"""PDF labels for `users.primary_use` (JSON and CSV carry the stored value)."""

NOT_EXPORTED: dict[str, str] = {
    "users": "the account itself: exported as `profile` (PROFILE_USER_COLUMNS) only",
    "athletes": "the athlete profile: exported as `profile`",
    "waitlist_signups": "pre-launch emails with no user or athlete reference; a row with the "
    "account's email is deleted with the account (app.services.account_deletion)",
    "rate_limit_events": "rate-limit counters: keyed hashes with no user or athlete reference, "
    "pruned once older than the longest window (app.core.rate_limit)",
    "job_runs": "the daily job's run markers: times, status and counts, no user or athlete "
    "reference (app.jobs.daily)",
    "account_deletions": "the deletion ledger: ids of accounts already erased, never the "
    "exporting user's own (app.services.account_deletion)",
}
"""Tables deliberately not in `tables`, with the reason. Every other table in the metadata
must be in `TABLE_EXPORTS` (test-enforced)."""

_OWN_ROWS_BY_ATHLETE_ID = (
    "sessions",
    "parse_runs",
    "corrections",
    "load_estimates",
    "ai_activity_profiles",
    "vocabulary_entries",
    "wellness_checkins",
    "soreness_entries",
    "illness_notes",
    "health_problems",
    "measurements",
    "rest_days",
    "weekly_reports",
    "tournaments",
    "matches",
    "equipment",
    "equipment_events",
    "planned_sessions",
    "import_batches",
    "import_jobs",
    "wearable_workouts",
    "recovery_metrics",
    "coach_qa_audit",
    "provider_connections",
    "oauth_states",
)


@dataclass(frozen=True)
class Subject:
    user_id: uuid.UUID
    athlete_id: uuid.UUID
    invite_hash: str | None = None
    """`grantee_email_hash` of the account's email when it is verified and the athlete is an
    adult: invitations addressed to that email and not yet attached to the account are exported
    as received grants."""
    team_invite_hash: str | None = None
    """Phase 7b: the same for team invitations (`team_invite_email_hash`)."""


@dataclass(frozen=True)
class TableExport:
    """How one table is exported: which rows (`where`) and any extra derived columns."""

    name: str
    where: Callable[[Table, Subject], ColumnElement[bool]]
    extras: tuple[str, ...] = ()
    """Derived columns appended after the table's own (see `_extra_values`)."""


def _by_athlete(table: Table, subject: Subject) -> ColumnElement[bool]:
    return table.c.athlete_id == subject.athlete_id


def _activities(table: Table, subject: Subject) -> ColumnElement[bool]:
    sessions = Base.metadata.tables["sessions"]
    return table.c.session_id.in_(
        select(sessions.c.id).where(sessions.c.athlete_id == subject.athlete_id)
    )


def _grants(table: Table, subject: Subject) -> ColumnElement[bool]:
    clauses = [
        table.c.owner_athlete_id == subject.athlete_id,
        table.c.grantee_user_id == subject.user_id,
    ]
    if subject.invite_hash is not None:
        clauses.append(
            and_(
                table.c.grantee_user_id.is_(None),
                table.c.grantee_email_hash == subject.invite_hash,
            )
        )
    return or_(*clauses)


def _guardian_invites(table: Table, subject: Subject) -> ColumnElement[bool]:
    return table.c.minor_athlete_id == subject.athlete_id


def _guardian_links(table: Table, subject: Subject) -> ColumnElement[bool]:
    return or_(
        table.c.minor_athlete_id == subject.athlete_id,
        table.c.guardian_user_id == subject.user_id,
    )


def _access_log(table: Table, subject: Subject) -> ColumnElement[bool]:
    # Rows about this athlete only (who viewed their data). Reads this user made of other
    # athletes' data are those athletes' records and are not exported.
    return table.c.owner_athlete_id == subject.athlete_id


def _group_plans(table: Table, subject: Subject) -> ColumnElement[bool]:
    return table.c.coach_user_id == subject.user_id


def _by_user(table: Table, subject: Subject) -> ColumnElement[bool]:
    return table.c.user_id == subject.user_id


def _created_orgs(subject: Subject) -> Select[tuple[uuid.UUID]]:
    organizations = Base.metadata.tables["organizations"]
    return select(organizations.c.id).where(organizations.c.created_by_user_id == subject.user_id)


def _organizations(table: Table, subject: Subject) -> ColumnElement[bool]:
    return table.c.created_by_user_id == subject.user_id


def _teams(table: Table, subject: Subject) -> ColumnElement[bool]:
    return table.c.organization_id.in_(_created_orgs(subject))


def _seasons(table: Table, subject: Subject) -> ColumnElement[bool]:
    teams = Base.metadata.tables["teams"]
    return table.c.team_id.in_(
        select(teams.c.id).where(teams.c.organization_id.in_(_created_orgs(subject)))
    )


def _memberships(table: Table, subject: Subject) -> ColumnElement[bool]:
    clauses = [
        table.c.user_id == subject.user_id,
        table.c.invited_by_user_id == subject.user_id,
    ]
    if subject.team_invite_hash is not None:
        clauses.append(
            and_(
                table.c.user_id.is_(None),
                table.c.invite_email_hash == subject.team_invite_hash,
            )
        )
    return or_(*clauses)


def _records(table: Table, subject: Subject) -> ColumnElement[bool]:
    """Phase 7b T3 (P7-D1, D2): every version about the athlete that was ever approved (never
    another person's draft), plus every version the user wrote about anyone, drafts included.
    A psych note is therefore only in its author's and its athlete's export."""
    return or_(
        and_(table.c.athlete_id == subject.athlete_id, table.c.approved_at.is_not(None)),
        table.c.author_user_id == subject.user_id,
    )


def _restriction_summary_recipients(table: Table, subject: Subject) -> ColumnElement[bool]:
    """The recipients of every exported restriction-summary version."""
    records = Base.metadata.tables["records"]
    return table.c.record_id.in_(select(records.c.id).where(_records(records, subject)))


AUDIT_ACTION_DELETE_ALL_VERSIONS = "record_delete_all_versions"


def _audit_events(table: Table, subject: Subject) -> ColumnElement[bool]:
    """Rows about this athlete only (like `access_log`): rows where the user was only the actor
    concern other athletes' records and are not exported.

    Phase 7b review (L, P7-D1 / D34): a row about a record is exported only when its object is
    a version about the athlete that was ever approved, or it is the athlete's own deletion of
    a whole lineage (object = lineage id). So the creation, revision, reads and deletion of a
    draft (a version never approved, kept or deleted) never reach the athlete, and neither do
    rows about versions that no longer exist (a lineage the athlete deleted, beyond their own
    deletion row; drafts deleted with their author). Those rows stay stored (P7-D16)."""
    records = Base.metadata.tables["records"]
    shown_versions = select(records.c.id).where(
        records.c.athlete_id == subject.athlete_id, records.c.approved_at.is_not(None)
    )
    return and_(
        table.c.subject_athlete_id == subject.athlete_id,
        or_(
            table.c.object_type != "record",
            table.c.action == AUDIT_ACTION_DELETE_ALL_VERSIONS,
            table.c.object_id.in_(shown_versions),
        ),
    )


TABLE_EXPORTS: tuple[TableExport, ...] = (
    *(TableExport(name, _by_athlete) for name in _OWN_ROWS_BY_ATHLETE_ID),
    TableExport("activities", _activities),
    TableExport("grants", _grants, extras=("direction",)),
    TableExport("guardian_invites", _guardian_invites),
    TableExport("guardian_links", _guardian_links, extras=("your_role",)),
    TableExport("access_log", _access_log, extras=("role",)),
    TableExport("group_plans", _group_plans),
    TableExport("auth_tokens", _by_user),
    TableExport("organizations", _organizations),
    TableExport("teams", _teams),
    TableExport("seasons", _seasons),
    TableExport("memberships", _memberships, extras=("organization_name", "team_name")),
    TableExport("records", _records, extras=("team_name",)),
    TableExport("restriction_summary_recipients", _restriction_summary_recipients),
    TableExport("audit_events", _audit_events),
)
"""Every exported table, in output order (a table's position does not change its content)."""

EXPORTED_TABLES: frozenset[str] = frozenset(spec.name for spec in TABLE_EXPORTS)


# --- column mapping -------------------------------------------------------------------------


def _person_reference(table: Table, column: str) -> str | None:
    """`"users"` / `"athletes"` when `column` references a person, else None."""
    for fk in table.c[column].foreign_keys:
        target = fk.column.table.name
        if target in {"users", "athletes"}:
            return target
    return None


def _display_name_key(column: str) -> str:
    """`grantee_user_id` -> `grantee_display_name`, `owner_athlete_id` ->
    `owner_athlete_display_name`, `athlete_id` -> `athlete_display_name`."""
    stem = column.removesuffix("_id")
    stem = stem.removesuffix("_user")
    return f"{stem}_display_name"


def output_columns(spec: TableExport) -> list[str]:
    """The exported column names of `spec.name`, in table order, then its extras."""
    table = Base.metadata.tables[spec.name]
    names: list[str] = []
    for column in table.c:
        if (spec.name, column.name) in DROPPED_COLUMNS:
            continue
        if _person_reference(table, column.name) is not None:
            names.append(_display_name_key(column.name))
        else:
            names.append(column.name)
    names.extend(spec.extras)
    return names


# --- snapshot -------------------------------------------------------------------------------


@dataclass
class ExportSnapshot:
    generated_at: datetime
    engine_version: str
    kb_version: str
    profile: dict[str, Any]
    tables: dict[str, list[dict[str, Any]]]
    timezone: str
    columns: dict[str, list[str]] = field(default_factory=dict)


def _rows_about(db: Session, spec: TableExport, subject: Subject) -> list[Mapping[str, Any]]:
    table = Base.metadata.tables[spec.name]
    if spec.name == "audit_events":
        order = [table.c.created_at, table.c.seq]  # insertion order (K)
    elif "created_at" in table.c:
        order = [table.c.created_at, table.c.id]
    else:
        order = [table.c.id]
    statement = select(table).where(spec.where(table, subject)).order_by(*order)
    return [dict(row._mapping) for row in db.execute(statement)]


def _names(
    db: Session, user_ids: set[uuid.UUID], athlete_ids: set[uuid.UUID]
) -> tuple[dict[uuid.UUID, str], dict[uuid.UUID, str]]:
    by_user: dict[uuid.UUID, str] = {}
    by_athlete: dict[uuid.UUID, str] = {}
    if user_ids:
        for user_id, name in db.execute(
            select(Athlete.user_id, Athlete.display_name).where(Athlete.user_id.in_(user_ids))
        ):
            by_user[user_id] = name
    if athlete_ids:
        for athlete_id, name in db.execute(
            select(Athlete.id, Athlete.display_name).where(Athlete.id.in_(athlete_ids))
        ):
            by_athlete[athlete_id] = name
    return by_user, by_athlete


def _jsonable(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    return value


def _extra_values(
    spec: TableExport,
    row: Mapping[str, Any],
    subject: Subject,
    grant_roles: Mapping[uuid.UUID, str],
    org_team_names: tuple[Mapping[uuid.UUID, str], Mapping[uuid.UUID, str]] = ({}, {}),
) -> dict[str, Any]:
    if spec.name == "grants":
        return {
            "direction": "made" if row["owner_athlete_id"] == subject.athlete_id else "received"
        }
    if spec.name == "guardian_links":
        return {
            "your_role": "minor" if row["minor_athlete_id"] == subject.athlete_id else "guardian"
        }
    if spec.name == "access_log":
        grant_id = row["grant_id"]
        return {"role": None if grant_id is None else grant_roles.get(grant_id)}
    if spec.name == "memberships":
        org_names, team_names = org_team_names
        team_id = row["team_id"]
        return {
            "organization_name": org_names.get(row["organization_id"]),
            "team_name": None if team_id is None else team_names.get(team_id),
        }
    if spec.name == "records":
        team_names = org_team_names[1]
        team_id = row["team_id"]
        return {"team_name": None if team_id is None else team_names.get(team_id)}
    return {}


def _hidden_grantee(
    spec: TableExport, column: str, row: Mapping[str, Any], subject: Subject
) -> bool:
    """True for the grantee of a grant this athlete made that was never accepted: the owner
    learns the person's display name only once they accept (launch final L3), in the export
    as in the app."""
    if spec.name == "memberships":
        # Phase 7b: an invitation the user sent names its person only once accepted (who
        # declined, or whether the email reached an account, is never revealed).
        return (
            column in {"user_id", "ended_by_user_id"}
            and row["user_id"] != subject.user_id
            and row["accepted_at"] is None
        )
    return (
        spec.name == "grants"
        and column == "grantee_user_id"
        and row["owner_athlete_id"] == subject.athlete_id
        and row["accepted_at"] is None
    )


RECEIVED_GRANT_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "owner_athlete_display_name",
        "grantee_display_name",
        "role",
        "categories",
        "digest",
        "starts_at",
        "ends_at",
        "accepted_at",
        "declined_at",
        "created_at",
        "status",
        "direction",
    }
)
"""The columns of a grant made TO the user that carry a value in their export: what the grantee
sees in the app. Everything else (purpose, the guardian's approval, who revoked, the owner's
review, `updated_at`, the masked email) is null, so a grantee's export never says that the
athlete is a minor or who their guardian is."""

RECEIVED_STATUS = {
    "active": "accepted",
    "pending_guardian": "accepted",
    "pending_acceptance": "pending_acceptance",
    "declined": "declined",
}
"""A received grant's status as the grantee knows it; anything else (revoked, unknown) is
`ended`. `pending_guardian` reads `accepted`: the grantee is never told about the guardian
step."""


def _received_view(out: dict[str, Any]) -> dict[str, Any]:
    view = {key: (value if key in RECEIVED_GRANT_KEYS else None) for key, value in out.items()}
    view["status"] = RECEIVED_STATUS.get(str(out.get("status")), "ended")
    return view


def _grant_roles(db: Session, grant_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not grant_ids:
        return {}
    grants = Base.metadata.tables["grants"]
    return {
        grant_id: role
        for grant_id, role in db.execute(
            select(grants.c.id, grants.c.role).where(grants.c.id.in_(grant_ids))
        )
    }


def _org_team_names(
    db: Session, memberships: Sequence[Mapping[str, Any]]
) -> tuple[dict[uuid.UUID, str], dict[uuid.UUID, str]]:
    organizations = Base.metadata.tables["organizations"]
    teams = Base.metadata.tables["teams"]
    org_ids = {row["organization_id"] for row in memberships if "organization_id" in row}
    team_ids = {row["team_id"] for row in memberships if row["team_id"] is not None}
    org_names: dict[uuid.UUID, str] = {}
    team_names: dict[uuid.UUID, str] = {}
    if org_ids:
        for org_id, name in db.execute(
            select(organizations.c.id, organizations.c.name).where(organizations.c.id.in_(org_ids))
        ):
            org_names[org_id] = name
    if team_ids:
        for team_id, name in db.execute(
            select(teams.c.id, teams.c.name).where(teams.c.id.in_(team_ids))
        ):
            team_names[team_id] = name
    return org_names, team_names


def collect(
    db: Session, user: User, athlete: Athlete, kb: KnowledgeBase, now: datetime
) -> ExportSnapshot:
    """Everything about `user` / `athlete`, JSON-ready (UUIDs and dates as strings)."""
    # Waiting invitations addressed to this email: only for a verified adult (the same accounts
    # they can ever be attached to; a minor's export never lists them, L6 decision c).
    invite_hash = (
        grantee_email_hash(user.email, get_settings())
        if user.email_verified_at is not None and is_adult_at(athlete, now)
        else None
    )
    team_invite_hash = (
        team_invite_email_hash(user.email, get_settings()) if invite_hash is not None else None
    )
    subject = Subject(
        user_id=user.id,
        athlete_id=athlete.id,
        invite_hash=invite_hash,
        team_invite_hash=team_invite_hash,
    )
    raw: dict[str, list[Mapping[str, Any]]] = {
        spec.name: _rows_about(db, spec, subject) for spec in TABLE_EXPORTS
    }
    user_ids: set[uuid.UUID] = set()
    athlete_ids: set[uuid.UUID] = set()
    for spec in TABLE_EXPORTS:
        table = Base.metadata.tables[spec.name]
        for column in table.c:
            target = _person_reference(table, column.name)
            if target is None:
                continue
            ids = {row[column.name] for row in raw[spec.name] if row[column.name] is not None}
            (user_ids if target == "users" else athlete_ids).update(ids)
    by_user, by_athlete = _names(db, user_ids, athlete_ids)
    grant_roles = _grant_roles(
        db, {row["grant_id"] for row in raw["access_log"] if row["grant_id"] is not None}
    )
    org_team_names = _org_team_names(db, [*raw["memberships"], *raw["records"]])

    tables: dict[str, list[dict[str, Any]]] = {}
    columns: dict[str, list[str]] = {}
    for spec in TABLE_EXPORTS:
        table = Base.metadata.tables[spec.name]
        out_rows: list[dict[str, Any]] = []
        for row in raw[spec.name]:
            out: dict[str, Any] = {}
            for column in table.c:
                if (spec.name, column.name) in DROPPED_COLUMNS:
                    continue
                value = row[column.name]
                target = _person_reference(table, column.name)
                if target is not None:
                    names = by_user if target == "users" else by_athlete
                    out[_display_name_key(column.name)] = (
                        None
                        if value is None or _hidden_grantee(spec, column.name, row, subject)
                        else names.get(value)
                    )
                else:
                    out[column.name] = _jsonable(value)
            out.update(_extra_values(spec, row, subject, grant_roles, org_team_names))
            if spec.name == "grants" and out["direction"] == "received":
                out = _received_view(out)
            out_rows.append(out)
        tables[spec.name] = out_rows
        columns[spec.name] = output_columns(spec)

    profile: dict[str, Any] = {
        "user_id": str(user.id),
        "email": user.email,
        "is_active": user.is_active,
        "account_created_at": user.created_at.isoformat(),
        "email_verified_at": _jsonable(user.email_verified_at),
        "terms_accepted_at": _jsonable(user.terms_accepted_at),
        "terms_version": user.terms_version,
        "privacy_version": user.privacy_version,
        "primary_use": user.primary_use,
        "athlete_id": str(athlete.id),
        "display_name": athlete.display_name,
        "date_of_birth": athlete.date_of_birth.isoformat(),
        "is_minor": athlete.is_minor,
        "primary_sport": athlete.primary_sport,
        "secondary_sports": list(athlete.secondary_sports),
        "handedness": athlete.handedness,
        "backhand": athlete.backhand,
        "max_heart_rate": athlete.max_heart_rate,
        "timezone": athlete.timezone,
        "units": athlete.units,
        "ai_coach_opt_in": athlete.ai_coach_opt_in,
        "ai_coach_opt_in_at": _jsonable(athlete.ai_coach_opt_in_at),
    }
    return ExportSnapshot(
        generated_at=now,
        engine_version=ENGINE_VERSION,
        kb_version=kb.version,
        profile=profile,
        tables=tables,
        timezone=athlete.timezone,
        columns=columns,
    )


# --- formats --------------------------------------------------------------------------------


def to_json(snapshot: ExportSnapshot) -> bytes:
    document = {
        "export_version": EXPORT_VERSION,
        "generated_at": snapshot.generated_at.isoformat(),
        "engine_version": snapshot.engine_version,
        "kb_version": snapshot.kb_version,
        "profile": snapshot.profile,
        "tables": snapshot.tables,
    }
    return json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")


FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_cell(value: Any) -> str:
    """One CSV cell. Text that a spreadsheet would read as a formula (starts with `=`, `+`,
    `-`, `@`, tab or carriage return) is prefixed with a single quote; numbers, booleans,
    dates and JSON values (objects and lists, written as JSON) are written as they are."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value) if isinstance(value, float) else str(value)
    if isinstance(value, dict | list):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    text = str(value)
    if text.startswith(FORMULA_PREFIXES):
        return "'" + text
    return text


def _csv_bytes(header: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([csv_cell(row.get(name)) for name in header])
    return buffer.getvalue().encode("utf-8")


def to_csv_zip(snapshot: ExportSnapshot) -> bytes:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        info = {
            "export_version": EXPORT_VERSION,
            "generated_at": snapshot.generated_at.isoformat(),
            "engine_version": snapshot.engine_version,
            "kb_version": snapshot.kb_version,
        }
        zf.writestr("export_info.csv", _csv_bytes(list(info), [info]))
        zf.writestr("profile.csv", _csv_bytes(list(snapshot.profile), [snapshot.profile]))
        for spec in TABLE_EXPORTS:
            zf.writestr(
                f"{spec.name}.csv",
                _csv_bytes(snapshot.columns[spec.name], snapshot.tables[spec.name]),
            )
    return archive.getvalue()


_PDF_REPLACEMENTS: dict[str, str] = {
    chr(0x2014): "-",  # em dash
    chr(0x2013): "-",  # en dash
    chr(0x2018): "'",
    chr(0x2019): "'",
    chr(0x201C): '"',
    chr(0x201D): '"',
    chr(0x2026): "...",
    chr(0x00A0): " ",
}


def pdf_text(value: str) -> str:
    """`value` in latin-1 for the PDF core fonts: common punctuation mapped, accents kept where
    latin-1 has them, otherwise stripped (NFKD), anything left as `?`. Control characters
    become spaces."""
    out: list[str] = []
    for ch in value:
        ch = _PDF_REPLACEMENTS.get(ch, ch)
        if len(ch) == 1 and unicodedata.category(ch).startswith("C"):
            out.append(" ")
            continue
        try:
            ch.encode("latin-1")
            out.append(ch)
            continue
        except UnicodeEncodeError:
            pass
        decomposed = "".join(
            c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c)
        )
        try:
            decomposed.encode("latin-1")
            out.append(decomposed or "?")
        except UnicodeEncodeError:
            out.append("?")
    return "".join(out)


TABLE_LABELS: dict[str, str] = {
    "sessions": "Sessions",
    "activities": "Activities",
    "corrections": "Corrections",
    "parse_runs": "Parser runs",
    "load_estimates": "Session load estimates",
    "ai_activity_profiles": "AI activity estimates (profiles, raw answers and checks)",
    "vocabulary_entries": "Saved phrases",
    "wellness_checkins": "Wellness check-ins",
    "soreness_entries": "Soreness and pain entries",
    "illness_notes": "Illness notes",
    "health_problems": "Health problems you recorded",
    "measurements": "Measurements taken by a professional",
    "rest_days": "Rest days",
    "weekly_reports": "Weekly summaries",
    "tournaments": "Tournaments",
    "matches": "Matches",
    "equipment": "Equipment",
    "equipment_events": "Equipment events",
    "planned_sessions": "Planned sessions",
    "grants": "Sharing grants (made and received)",
    "guardian_invites": "Guardian invites",
    "guardian_links": "Guardian links",
    "access_log": "Access history (who viewed your data)",
    "group_plans": "Group plans you proposed",
    "import_batches": "Wearable imports",
    "import_jobs": "Apple Health import jobs (status and counts only)",
    "wearable_workouts": "Imported workouts",
    "recovery_metrics": "Imported recovery values",
    "coach_qa_audit": "Ask Zamor questions (counts only, no text)",
    "provider_connections": "Connected apps (no access keys)",
    "oauth_states": "App connection attempts",
    "auth_tokens": "Email links (verification, password reset, email change)",
    "organizations": "Organizations you created",
    "teams": "Teams of organizations you created",
    "seasons": "Seasons of those teams",
    "memberships": "Team memberships and team invitations",
    "records": "Records about you and records you wrote",
    "restriction_summary_recipients": "Who each restriction summary is addressed to",
    "audit_events": "Record and team activity about you (no content)",
}


def _fmt_number(value: Any) -> str:
    if value is None:
        return "-"
    number = float(value)
    return str(int(number)) if number.is_integer() else f"{number:.1f}"


def _recent_session_rows(snapshot: ExportSnapshot, kb: KnowledgeBase) -> list[list[str]]:
    today = today_in_timezone(snapshot.timezone, snapshot.generated_at)
    since = today - timedelta(weeks=PDF_WEEKS)
    activities: dict[str, list[dict[str, Any]]] = {}
    for activity in snapshot.tables["activities"]:
        activities.setdefault(activity["session_id"], []).append(activity)
    loads = {row["session_id"]: row for row in snapshot.tables["load_estimates"]}
    sessions = [
        row
        for row in snapshot.tables["sessions"]
        if since <= date.fromisoformat(row["session_date"]) <= today
    ]
    sessions.sort(key=lambda row: (row["session_date"], row["created_at"]), reverse=True)
    rows: list[list[str]] = []
    for session in sessions:
        names: list[str] = []
        for activity in sorted(activities.get(session["id"], []), key=lambda a: a["position"]):
            definition = kb.activities.get(activity["canonical_id"] or "")
            names.append(definition.name if definition is not None else activity["name_raw"])
        label = ", ".join(names) or "-"
        if len(label) > 120:
            label = label[:117] + "..."
        estimate = loads.get(session["id"])
        load = estimate["session_rpe_load"] if estimate is not None else None
        rows.append(
            [
                session["session_date"],
                label,
                _fmt_number(session["duration_min"]),
                _fmt_number(session["session_rpe"]),
                "-" if load is None else f"Estimated {_fmt_number(load)}",
            ]
        )
    return rows


PDF_LOAD_NOTE = (
    "Estimated load is session duration x session RPE, in arbitrary units (AU). It is a "
    "relative estimate from what you logged, not a medical measurement. '-' means it could "
    "not be estimated (no duration or RPE) or has not been computed yet."
)


def to_pdf(snapshot: ExportSnapshot, kb: KnowledgeBase) -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_title("Zamor data export")
    pdf.set_creator("Zamor")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Zamor data export", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=9)
    pdf.multi_cell(
        0,
        5,
        pdf_text(
            f"Generated {snapshot.generated_at.strftime('%Y-%m-%d %H:%M')} UTC. "
            f"Load engine {snapshot.engine_version}, knowledge base {snapshot.kb_version}. "
            "This is a summary; the JSON and CSV exports contain all of your data."
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Profile", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=10)
    profile = snapshot.profile
    for label, value in (
        ("Name", profile["display_name"]),
        ("Email", profile["email"]),
        ("Date of birth", profile["date_of_birth"]),
        ("Sport", profile["primary_sport"]),
        ("Other sports", ", ".join(profile["secondary_sports"]) or "-"),
        ("Handedness", profile["handedness"] or "-"),
        ("Timezone", profile["timezone"]),
        ("Units", profile["units"]),
        ("Main use", PRIMARY_USE_LABELS.get(profile["primary_use"], profile["primary_use"])),
        ("Account created", profile["account_created_at"][:10]),
    ):
        pdf.cell(40, 6, pdf_text(label))
        pdf.cell(0, 6, pdf_text(str(value)), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "What your export contains", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=10)
    for spec in TABLE_EXPORTS:
        pdf.cell(90, 6, pdf_text(TABLE_LABELS.get(spec.name, spec.name)))
        pdf.cell(0, 6, str(len(snapshot.tables[spec.name])), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, f"Sessions in the last {PDF_WEEKS} weeks", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=9)
    rows = _recent_session_rows(snapshot, kb)
    if not rows:
        pdf.cell(0, 6, "No sessions logged in this period.", new_x="LMARGIN", new_y="NEXT")
    else:
        with pdf.table(
            col_widths=(22, 88, 22, 14, 34),
            text_align=("LEFT", "LEFT", "RIGHT", "RIGHT", "RIGHT"),
            first_row_as_headings=True,
        ) as table:
            header = table.row()
            for title in ("Date", "Activities", "Duration (min)", "RPE", "Estimated load (AU)"):
                header.cell(title)
            for values in rows:
                line = table.row()
                for value in values:
                    line.cell(pdf_text(value))
    pdf.ln(2)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 4, pdf_text(PDF_LOAD_NOTE), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


# --- entry point ----------------------------------------------------------------------------

MEDIA_TYPES: dict[ExportFormat, str] = {
    ExportFormat.JSON: "application/json",
    ExportFormat.CSV: "application/zip",
    ExportFormat.PDF: "application/pdf",
}
EXTENSIONS: dict[ExportFormat, str] = {
    ExportFormat.JSON: "json",
    ExportFormat.CSV: "zip",
    ExportFormat.PDF: "pdf",
}


@dataclass(frozen=True)
class ExportFile:
    content: bytes
    media_type: str
    filename: str


def check_export_rate(db: Session, limiter: DatabaseRateLimiter, user_id: uuid.UUID) -> None:
    """Count one export for `user_id`, or raise `429 rate_limited` when the window is full."""
    retry_after = limiter.consume(db, f"user:{user_id}")
    if retry_after is not None:
        logger.info("account export rate limited user_id=%s", user_id)
        raise errors.export_rate_limited(retry_after)


def export_account(
    db: Session,
    user: User,
    athlete: Athlete,
    export_format: ExportFormat,
    kb: KnowledgeBase,
    limiter: DatabaseRateLimiter,
    now: datetime,
) -> ExportFile:
    """Build the signed-in user's export in `export_format` (rate limited per user)."""
    check_export_rate(db, limiter, user.id)
    snapshot = collect(db, user, athlete, kb, now)
    audit.record_event(
        db,
        actor_user_id=user.id,
        action="account_export",
        outcome="done",
        reason=export_format.value,
        object_type="export",
        subject_athlete_id=athlete.id,
        now=now,
    )
    db.commit()
    if export_format is ExportFormat.JSON:
        content = to_json(snapshot)
    elif export_format is ExportFormat.CSV:
        content = to_csv_zip(snapshot)
    else:
        content = to_pdf(snapshot, kb)
    day = today_in_timezone(athlete.timezone, now).isoformat()
    logger.info(
        "account export generated user_id=%s format=%s bytes=%s",
        user.id,
        export_format.value,
        len(content),
    )
    return ExportFile(
        content=content,
        media_type=MEDIA_TYPES[export_format],
        filename=f"zamor-export-{day}.{EXTENSIONS[export_format]}",
    )
