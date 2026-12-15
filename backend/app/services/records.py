"""The shared record: practice, clinical, nutrition and sport-psychology notes and restriction
summaries, with versions (docs/API.md "Records (Phase 7b)", docs/DATA_MODEL.md "Phase 7b";
docs/PROGRESS.md P7-D1..D6, D10, D12..D16, D27, D28, D32, D33).

Rules enforced here (route handlers only validate and call in):
- Adults only: every function takes an `Actor` (`app.api.deps.AdultActor`, 403 for a minor
  caller). A record about an athlete under 18 is a 404 to everyone else, exactly like an
  unknown id (P7-D12).
- Who reads what:
  - the author reads every version they wrote, for as long as the row exists (P7-D2);
  - the subject athlete reads every version that was ever approved (`approved_at` set:
    approved, superseded after approval, archived), never another person's draft (P7-D1);
  - anyone else reads only the lineage's current `approved` version and only when all of these
    hold: a live grant from the athlete naming `category_of_record_type(record_type)` whose
    `team_id` equals the record's (both null for a personal record) through
    `app.core.permissions.authorize` (which writes the `access_log` row), a grant role in
    `READER_ROLES_FOR_RECORD_TYPE` (`role_may_read_record`), and, for a team-scoped grant, the
    grantee's active membership role equal to the grant's role (P7-D32, enforced by
    `team_scope_active`). A restriction summary also needs the reader to be a named recipient
    and today (athlete's timezone) on or before its `ends_at` (P7-D5);
  - a `psych_note` never goes through `authorize`: author and athlete only (P7-D27);
  - a practice note the athlete wrote about themselves is theirs alone (P7-D13).
- Denials are `404 not_found`, the same answer as an unknown id; a list counts only readable
  items. Every read of an existing record by someone other than its athlete, allowed or
  denied, writes an `audit_events` row (ids and a reason code only).
- Writes (P7-D6, D16): the client never sets author, approver, status, version, lineage,
  category, sensitivity, `source` or `confidence` (the DTOs forbid the fields); the server
  stamps `source=reported`, `confidence=1.0`. Versions are never overwritten: a revision is a
  new row; only `status`, `approved_*`, `superseded_at`, `archived_at` and `updated_at` change.
  A lineage holds at most one draft and one approved version. Only the author revises,
  approves or archives. Clinical and psych notes are behind `CLINICAL_NOTES_ENABLED` for
  create, revise and approve (404 while off).
- The athlete may delete a whole lineage about them (P7-D15): every version goes, for
  everyone; one audit row (no content) keeps who deleted which record type and when.

Log lines carry ids only.
"""

import logging
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from pydantic import TypeAdapter
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.core.permissions import (
    STORED_GRANT_ACTIVE,
    Actor,
    active_guardian_ids,
    active_member,
    authorize,
    find_effective_grant,
    grant_allows,
    is_minor_at,
    team_scope_active,
)
from app.core.sharing import (
    READER_ROLES_FOR_RECORD_TYPE,
    RECORD_TYPES_BEHIND_CLINICAL_NOTES_SETTING,
    WRITER_ROLES_FOR_RECORD_TYPE,
    DataCategory,
    RecordType,
    category_of_record_type,
    role_may_read_record,
)
from app.db.models import (
    Athlete,
    Grant,
    Membership,
    Record,
    RestrictionSummaryRecipient,
    Team,
    TrainingSession,
)
from app.schemas.common import Source
from app.schemas.records import (
    SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS,
    ReceivedSummaryListResponse,
    RecipientOptionsResponse,
    RecipientOut,
    RecordApproveRequest,
    RecordCapabilities,
    RecordCreate,
    RecordListResponse,
    RecordOut,
    RecordRevision,
    RecordStatus,
    RecordVersionListResponse,
    RestrictionSharePreview,
    RestrictionSummaryCreate,
    RestrictionSummaryOut,
    RestrictionSummaryPayload,
    RestrictionSummaryRevision,
)
from app.schemas.sharing import GrantRole
from app.schemas.teams import TransitionSummaryItem
from app.services import audit
from app.services.auth import today_in_timezone
from app.services.sharing import display_names

logger = logging.getLogger(__name__)

DRAFT = RecordStatus.DRAFT.value
APPROVED = RecordStatus.APPROVED.value
SUPERSEDED = RecordStatus.SUPERSEDED.value
ARCHIVED = RecordStatus.ARCHIVED.value

HUMAN_SOURCE = Source.REPORTED.value
HUMAN_CONFIDENCE = 1.0
EVENT_AT_FUTURE_LIMIT = timedelta(hours=24)
SUMMARY_PAST_DAYS = 30
MAX_RANGE_DAYS = 366

ENDPOINT_LIST = "/api/v1/records"
ENDPOINT_ONE = "/api/v1/records/{record_id}"
ENDPOINT_VERSIONS = "/api/v1/records/{record_id}/versions"
ENDPOINT_RECEIVED = "/api/v1/records/restriction-summaries/received"

_RECORD_OUT: TypeAdapter[Any] = TypeAdapter(RecordOut)
_SUMMARY_ROLES = READER_ROLES_FOR_RECORD_TYPE[RecordType.RESTRICTION_SUMMARY]


# --- small helpers --------------------------------------------------------------------------


def known_type(value: str) -> RecordType | None:
    """The stored `record_type` as a `RecordType`; None for an unknown value (fail closed:
    never shown, never written over)."""
    try:
        return RecordType(value)
    except ValueError:
        return None


def ever_approved(row: Record) -> bool:
    """True for a version that was approved at some point (approved, superseded after
    approval, archived). A never-approved version is a draft in substance: author only."""
    return row.approved_at is not None


def _gated(record_type: RecordType, settings: Settings) -> bool:
    return (
        record_type in RECORD_TYPES_BEHIND_CLINICAL_NOTES_SETTING
        and not settings.clinical_notes_enabled
    )


def _summary_ends(row: Record) -> date:
    return date.fromisoformat(str(row.payload["ends_at"]))


def summary_start_instant(row: Record) -> datetime:
    """`effective_from` of a summary at 00:00 UTC: the `event_at` a recipient is shown."""
    start = date.fromisoformat(str(row.payload["effective_from"]))
    return datetime(start.year, start.month, start.day, tzinfo=UTC)


def _lineage(db: Session, lineage_id: uuid.UUID, *, lock: bool = False) -> list[Record]:
    query = select(Record).where(Record.lineage_id == lineage_id).order_by(Record.version)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return list(db.scalars(query).all())


def _record_or_404(db: Session, record_id: uuid.UUID) -> Record:
    row = db.get(Record, record_id)
    if row is None:
        raise errors.not_found()
    return row


def _team_names(db: Session, team_ids: Iterable[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    ids = {team_id for team_id in team_ids if team_id is not None}
    if not ids:
        return {}
    return {
        team_id: name
        for team_id, name in db.execute(select(Team.id, Team.name).where(Team.id.in_(ids)))
    }


def _recipient_ids(
    db: Session, record_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    ids = set(record_ids)
    out: dict[uuid.UUID, list[uuid.UUID]] = {record_id: [] for record_id in ids}
    if not ids:
        return out
    rows = db.execute(
        select(RestrictionSummaryRecipient.record_id, RestrictionSummaryRecipient.recipient_user_id)
        .where(RestrictionSummaryRecipient.record_id.in_(ids))
        .order_by(RestrictionSummaryRecipient.created_at, RestrictionSummaryRecipient.id)
    )
    for record_id, user_id in rows:
        out[record_id].append(user_id)
    return out


# --- the read decision ----------------------------------------------------------------------

ViewKind = Literal["author", "athlete", "grantee"]


@dataclass(frozen=True)
class Decision:
    """Whether the caller may read one version, and how. `grant` is the effective grant for a
    grantee (found without logging; the read is logged by `authorize`)."""

    kind: ViewKind | None
    reason: str
    grant: Grant | None = None

    @property
    def allowed(self) -> bool:
        return self.kind is not None


def _subject_hidden(actor: Actor, subject: Athlete, now: datetime) -> bool:
    """P7-D12: a record about an athlete under 18 is invisible to everyone else."""
    return subject.id != actor.athlete.id and is_minor_at(subject, now)


def decide(
    db: Session,
    actor: Actor,
    row: Record,
    subject: Athlete,
    now: datetime,
    *,
    recipients: Sequence[uuid.UUID] | None = None,
) -> Decision:
    """The read rules of the module docstring for one version. Pure lookup: writes nothing."""
    record_type = known_type(row.record_type)
    if record_type is None:
        return Decision(None, "unknown_type")
    if _subject_hidden(actor, subject, now):
        return Decision(None, "minor_subject")
    if row.author_user_id is not None and row.author_user_id == actor.user.id:
        return Decision("author", "author")
    if subject.id == actor.athlete.id:
        if ever_approved(row):
            return Decision("athlete", "athlete")
        return Decision(None, "draft")
    # Anyone else: the current approved version only, through a grant in the record's scope.
    if row.status != APPROVED:
        return Decision(None, "not_current")
    if record_type is RecordType.PSYCH_NOTE:
        return Decision(None, "psych_note")  # never through a grant (P7-D27)
    if record_type is RecordType.PRACTICE_NOTE and row.author_user_id == subject.user_id:
        return Decision(None, "athlete_note")  # owner-only (P7-D13)
    if record_type is RecordType.RESTRICTION_SUMMARY:
        named = (
            recipients if recipients is not None else _recipient_ids(db, [row.id]).get(row.id, [])
        )
        if actor.user.id not in named:
            return Decision(None, "not_recipient")
        if today_in_timezone(subject.timezone, now) > _summary_ends(row):
            return Decision(None, "summary_ended")
    grant = find_effective_grant(
        db,
        actor.user,
        subject,
        category_of_record_type(record_type),
        now=now,
        team_scope=row.team_id,
        roles=READER_ROLES_FOR_RECORD_TYPE[record_type],
    )
    if grant is None or not role_may_read_record(grant.role, record_type):
        return Decision(None, "no_grant")
    return Decision("grantee", "grant", grant)


def _log_grantee_read(
    db: Session, actor: Actor, subject: Athlete, row: Record, now: datetime, endpoint: str
) -> None:
    """The `access_log` row of an allowed grantee read, through the gate itself (`authorize`
    re-checks the category, the team scope, the reader roles and P7-D32)."""
    record_type = RecordType(row.record_type)
    authorize(
        db,
        actor.user,
        subject,
        category_of_record_type(record_type),
        now=now,
        endpoint=endpoint,
        team_scope=row.team_id,
        roles=READER_ROLES_FOR_RECORD_TYPE[record_type],
    )


def _audit_read(
    db: Session,
    actor: Actor,
    row: Record,
    decision: Decision,
    endpoint: str,
    now: datetime,
) -> None:
    """An `audit_events` row for a read by anyone but the subject athlete (allowed or denied).
    The athlete reading their own record is not audited (like `authorize`, which logs no row
    for the owner)."""
    if decision.kind == "athlete":
        return
    audit.record_event(
        db,
        actor_user_id=actor.user.id,
        action="record_read",
        outcome="allowed" if decision.allowed else "denied",
        reason=decision.reason,
        object_type="record",
        object_id=row.id,
        subject_athlete_id=row.athlete_id,
        team_id=row.team_id,
        endpoint=endpoint,
        now=now,
    )


# --- output ---------------------------------------------------------------------------------


@dataclass
class _Names:
    users: dict[uuid.UUID, str]
    teams: dict[uuid.UUID, str]
    athletes: dict[uuid.UUID, str]


def _names_for(
    db: Session, rows: Sequence[Record], extra_users: Iterable[uuid.UUID] = ()
) -> _Names:
    users = display_names(
        db,
        [
            *(row.author_user_id for row in rows),
            *(row.approved_by_user_id for row in rows),
            *extra_users,
        ],
    )
    athlete_ids = {row.athlete_id for row in rows}
    athletes = (
        {
            athlete_id: name
            for athlete_id, name in db.execute(
                select(Athlete.id, Athlete.display_name).where(Athlete.id.in_(athlete_ids))
            )
        }
        if athlete_ids
        else {}
    )
    return _Names(
        users=users, teams=_team_names(db, (row.team_id for row in rows)), athletes=athletes
    )


def _recipient_roles(
    db: Session,
    subject: Athlete,
    team_id: uuid.UUID | None,
    user_ids: Iterable[uuid.UUID],
    now: datetime,
) -> dict[uuid.UUID, GrantRole | None]:
    """The role of each recipient's newest *live* grant from `subject` in that scope that
    allows `restriction_summary` at `now` (shown next to the name; None when there is none any
    more: a revoked, declined, expired or out-of-scope grant names no role)."""
    ids = set(user_ids)
    out: dict[uuid.UUID, GrantRole | None] = dict.fromkeys(ids)
    if not ids:
        return out
    scope = Grant.team_id.is_(None) if team_id is None else Grant.team_id == team_id
    grants = db.scalars(
        select(Grant)
        .where(
            Grant.owner_athlete_id == subject.id,
            Grant.grantee_user_id.in_(ids),
            Grant.status == STORED_GRANT_ACTIVE,
            scope,
        )
        .order_by(Grant.created_at, Grant.id)
    ).all()
    known = {role.value for role in GrantRole}
    guardians = active_guardian_ids(db, subject, now)
    for grant in grants:
        if (
            grant.grantee_user_id is not None
            and grant.role in known
            and grant_allows(grant, subject, DataCategory.RESTRICTION_SUMMARY, now, guardians)
            and team_scope_active(db, grant, subject)
        ):
            out[grant.grantee_user_id] = GrantRole(grant.role)
    return out


def _payload_out(
    db: Session,
    row: Record,
    record_type: RecordType,
    kind: ViewKind,
    subject: Athlete,
    names: _Names,
    recipients: Sequence[uuid.UUID],
    now: datetime,
) -> dict[str, Any]:
    payload = dict(row.payload)
    if record_type is not RecordType.RESTRICTION_SUMMARY:
        return payload
    shown: list[dict[str, Any]] | None = None
    if kind in {"author", "athlete"}:
        roles = _recipient_roles(db, subject, row.team_id, recipients, now)
        shown = [
            {
                "user_id": user_id,
                "display_name": names.users.get(user_id),
                "role": roles.get(user_id),
            }
            for user_id in recipients
        ]
    return {
        "lines": list(payload.get("lines", [])),
        "effective_from": payload["effective_from"],
        "ends_at": payload["ends_at"],
        "recipients": shown,
    }


def to_out(
    db: Session,
    actor: Actor,
    row: Record,
    kind: ViewKind,
    subject: Athlete,
    names: _Names,
    *,
    is_latest: bool,
    now: datetime,
    recipients: Sequence[uuid.UUID] = (),
) -> Any:
    """One version as `RecordOut` for a caller who may read it as `kind`."""
    record_type = RecordType(row.record_type)
    event_at = row.event_at
    if record_type is RecordType.RESTRICTION_SUMMARY and kind == "grantee":
        # A recipient sees only the fixed summary fields (P7-D5): never the time the author
        # entered for the documented event, only the day the summary starts (00:00 UTC).
        event_at = summary_start_instant(row)
    return _RECORD_OUT.validate_python(
        {
            "id": row.id,
            "lineage_id": row.lineage_id,
            "version": row.version,
            "is_latest": is_latest,
            "category": category_of_record_type(record_type),
            "status": row.status,
            "athlete_id": row.athlete_id,
            "athlete_display_name": names.athletes.get(row.athlete_id, subject.display_name),
            "team_id": row.team_id,
            "team_name": None if row.team_id is None else names.teams.get(row.team_id),
            "event_at": event_at,
            "author_display_name": (
                None if row.author_user_id is None else names.users.get(row.author_user_id)
            ),
            "is_author": row.author_user_id is not None and row.author_user_id == actor.user.id,
            "approved_by_display_name": (
                None
                if row.approved_by_user_id is None
                else names.users.get(row.approved_by_user_id)
            ),
            "approved_at": row.approved_at,
            "archived_at": row.archived_at,
            "source": row.source,
            "confidence": row.confidence,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
            "record_type": record_type,
            "payload": _payload_out(db, row, record_type, kind, subject, names, recipients, now),
        }
    )


def _visible_versions(rows: Sequence[Record], kind: ViewKind) -> list[Record]:
    """The versions of one lineage a caller of `kind` sees (`rows` in version order)."""
    if kind == "author":
        return list(rows)
    if kind == "athlete":
        return [row for row in rows if ever_approved(row)]
    return [row for row in rows if row.status == APPROVED]


# --- write rights ---------------------------------------------------------------------------


def _subject_or_404(db: Session, actor: Actor, athlete_id: uuid.UUID, now: datetime) -> Athlete:
    """The subject athlete; 404 when unknown or (P7-D12) under 18 and not the caller."""
    if athlete_id == actor.athlete.id:
        return actor.athlete
    subject = db.get(Athlete, athlete_id)
    if subject is None or is_minor_at(subject, now):
        raise errors.not_found()
    return subject


def write_grant(
    db: Session,
    actor: Actor,
    subject: Athlete,
    record_type: RecordType,
    team_id: uuid.UUID | None,
    now: datetime,
) -> Grant | None:
    """Check the caller may write `record_type` about `subject` in scope `team_id` (P7-D6,
    D28): the athlete only their own practice notes (team-scoped only in a team they are an
    active member of); anyone else through a live grant in exactly that scope, in one of the
    `WRITER_ROLES_FOR_RECORD_TYPE` roles, naming its category (for a team-scoped grant the
    author is an active member in the grant's role, P7-D32). Returns the grant (None for the
    athlete), else raises 404."""
    if subject.id == actor.athlete.id:
        if record_type is not RecordType.PRACTICE_NOTE:
            raise errors.not_found()
        if team_id is not None and not active_member(db, actor.user.id, team_id):
            raise errors.not_found()
        return None
    roles, category = WRITER_ROLES_FOR_RECORD_TYPE[record_type]
    grant = find_effective_grant(
        db, actor.user, subject, category, now=now, team_scope=team_id, roles=roles
    )
    if grant is None:
        raise errors.not_found()
    return grant


def recipient_options(
    db: Session,
    subject: Athlete,
    team_id: uuid.UUID | None,
    author_user_id: uuid.UUID,
    now: datetime,
) -> dict[uuid.UUID, str]:
    """`user_id -> grant role` of everyone holding a live, effective `restriction_summary`
    grant from `subject` in exactly scope `team_id`, in a summary reader role, other than the
    author (P7-D5, D14, D32)."""
    scope = Grant.team_id.is_(None) if team_id is None else Grant.team_id == team_id
    grants = db.scalars(
        select(Grant)
        .where(
            Grant.owner_athlete_id == subject.id,
            Grant.status == "active",
            Grant.grantee_user_id.is_not(None),
            Grant.grantee_user_id != author_user_id,
            Grant.role.in_(_SUMMARY_ROLES),
            scope,
        )
        .order_by(Grant.created_at, Grant.id)
    ).all()
    guardians = active_guardian_ids(db, subject, now)
    options: dict[uuid.UUID, str] = {}
    for grant in grants:
        if grant.grantee_user_id is None or grant.grantee_user_id == subject.user_id:
            continue
        if grant_allows(
            grant, subject, DataCategory.RESTRICTION_SUMMARY, now, guardians
        ) and team_scope_active(db, grant, subject):
            options.setdefault(grant.grantee_user_id, grant.role)
    return options


def _check_summary(
    db: Session,
    actor: Actor,
    subject: Athlete,
    team_id: uuid.UUID | None,
    payload: RestrictionSummaryPayload,
    now: datetime,
) -> None:
    today = today_in_timezone(subject.timezone, now)
    if payload.ends_at < today or payload.effective_from < today - timedelta(
        days=SUMMARY_PAST_DAYS
    ):
        raise errors.invalid_summary_period()
    options = recipient_options(db, subject, team_id, actor.user.id, now)
    if not set(payload.recipient_user_ids) <= set(options):
        raise errors.invalid_recipients()


def _check_related_session(db: Session, subject: Athlete, session_id: uuid.UUID | None) -> None:
    """A practice note's `related_session_id` must be one of the subject's sessions (the author
    holds `training` through their write grant, or is the athlete)."""
    if session_id is None:
        return
    found = db.scalar(
        select(TrainingSession.id).where(
            TrainingSession.id == session_id, TrainingSession.athlete_id == subject.id
        )
    )
    if found is None:
        raise errors.not_found()


def _stored_payload(payload: Any) -> dict[str, Any]:
    data: dict[str, Any] = payload.model_dump(mode="json")
    data.pop("recipient_user_ids", None)  # recipients are rows, not payload
    return data


def _add_recipients(
    db: Session, row: Record, recipient_ids: Iterable[uuid.UUID], now: datetime
) -> None:
    for user_id in recipient_ids:
        db.add(
            RestrictionSummaryRecipient(
                record_id=row.id,
                athlete_id=row.athlete_id,
                recipient_user_id=user_id,
                created_at=now,
                updated_at=now,
            )
        )


def _audit_write(db: Session, actor: Actor, row: Record, action: str, now: datetime) -> None:
    audit.record_event(
        db,
        actor_user_id=actor.user.id,
        action=action,
        outcome="done",
        reason=row.record_type,
        object_type="record",
        object_id=row.id,
        subject_athlete_id=row.athlete_id,
        team_id=row.team_id,
        now=now,
    )


def _single_out(db: Session, actor: Actor, row: Record, subject: Athlete, now: datetime) -> Any:
    rows = _lineage(db, row.lineage_id)
    recipients = _recipient_ids(db, [row.id]).get(row.id, [])
    names = _names_for(db, [row], recipients)
    return to_out(
        db,
        actor,
        row,
        "author",
        subject,
        names,
        is_latest=row.version == max(r.version for r in rows),
        now=now,
        recipients=recipients,
    )


# --- capabilities ---------------------------------------------------------------------------


def capabilities(settings: Settings) -> RecordCapabilities:
    return RecordCapabilities(clinical_notes_enabled=settings.clinical_notes_enabled)


# --- create, revise, approve, archive, delete -----------------------------------------------


def create_record(
    db: Session, actor: Actor, payload: RecordCreate, settings: Settings, now: datetime
) -> Any:
    """Version 1 of a new lineage, status `draft`, author = caller."""
    record_type = RecordType(payload.record_type)
    if _gated(record_type, settings):
        raise errors.not_found()
    athlete_id = payload.athlete_id if payload.athlete_id is not None else actor.athlete.id
    subject = _subject_or_404(db, actor, athlete_id, now)
    team = None if payload.team_id is None else db.get(Team, payload.team_id)
    if payload.team_id is not None and team is None:
        raise errors.not_found()
    write_grant(db, actor, subject, record_type, payload.team_id, now)
    if team is not None and team.archived_at is not None:
        raise errors.team_archived()  # after the write right: only a writer learns it
    if payload.event_at > now + EVENT_AT_FUTURE_LIMIT:
        raise errors.invalid_event_time()
    if record_type is RecordType.PRACTICE_NOTE:
        _check_related_session(db, subject, payload.payload.related_session_id)  # type: ignore[union-attr]
    recipients: list[uuid.UUID] = []
    if isinstance(payload, RestrictionSummaryCreate):
        _check_summary(db, actor, subject, payload.team_id, payload.payload, now)
        recipients = list(payload.payload.recipient_user_ids)
    record_id = uuid.uuid4()
    row = Record(
        id=record_id,
        lineage_id=record_id,
        version=1,
        athlete_id=subject.id,
        team_id=payload.team_id,
        record_type=record_type.value,
        status=DRAFT,
        event_at=payload.event_at,
        author_user_id=actor.user.id,
        source=HUMAN_SOURCE,
        confidence=HUMAN_CONFIDENCE,
        payload=_stored_payload(payload.payload),
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.flush()
    _add_recipients(db, row, recipients, now)
    _audit_write(db, actor, row, "record_create", now)
    db.commit()
    logger.info(
        "record created record_id=%s athlete_id=%s record_type=%s team_id=%s",
        row.id,
        row.athlete_id,
        row.record_type,
        row.team_id,
    )
    return _single_out(db, actor, row, subject, now)


def _authored_lineage(
    db: Session, actor: Actor, record_id: uuid.UUID, now: datetime, *, lock: bool = True
) -> tuple[Record, Athlete, RecordType, list[Record]]:
    """The version, its subject, its type and its whole lineage (locked unless `lock=False`,
    for a plain read), for its author only; 404 for anyone else, an unknown type, or a minor
    subject (P7-D12). Also 404 when the lineage read under the lock no longer holds the
    version (deleted between the first read and the lock: the athlete deleted the lineage, or
    the author deleted the draft in another request)."""
    row = _record_or_404(db, record_id)
    subject = db.get(Athlete, row.athlete_id)
    record_type = known_type(row.record_type)
    if (
        subject is None
        or record_type is None
        or row.author_user_id is None
        or row.author_user_id != actor.user.id
        or _subject_hidden(actor, subject, now)
    ):
        db.rollback()
        raise errors.not_found()
    rows = _lineage(db, row.lineage_id, lock=lock)
    current = next((r for r in rows if r.id == record_id), None)
    if current is None:
        db.rollback()
        raise errors.not_found()
    return current, subject, record_type, rows


def revise_record(
    db: Session,
    actor: Actor,
    record_id: uuid.UUID,
    payload: RecordRevision,
    settings: Settings,
    now: datetime,
) -> Any:
    """Version n+1 (draft) of the lineage; a previous draft becomes `superseded`; the approved
    version stays as it is until n+1 is approved (AC7b.5)."""
    row, subject, record_type, rows = _authored_lineage(db, actor, record_id, now)
    requested = RecordType(payload.record_type)
    if _gated(record_type, settings) or _gated(requested, settings):
        db.rollback()
        raise errors.not_found()
    try:
        write_grant(db, actor, subject, record_type, row.team_id, now)
    except errors.ApiError:
        db.rollback()
        raise
    if requested is not record_type:
        db.rollback()
        raise errors.record_type_mismatch()
    if any(r.status == ARCHIVED for r in rows):
        db.rollback()
        raise errors.invalid_record_state()
    latest = max(r.version for r in rows)
    if payload.base_version != latest:
        db.rollback()
        raise errors.record_version_conflict()
    if payload.event_at > now + EVENT_AT_FUTURE_LIMIT:
        db.rollback()
        raise errors.invalid_event_time()
    recipients: list[uuid.UUID] = []
    try:
        if record_type is RecordType.PRACTICE_NOTE:
            _check_related_session(db, subject, payload.payload.related_session_id)  # type: ignore[union-attr]
        if isinstance(payload, RestrictionSummaryRevision):
            _check_summary(db, actor, subject, row.team_id, payload.payload, now)
            recipients = list(payload.payload.recipient_user_ids)
    except errors.ApiError:
        db.rollback()
        raise
    for previous in rows:
        if previous.status == DRAFT:
            previous.status = SUPERSEDED
            previous.superseded_at = now
            previous.updated_at = now
    new = Record(
        lineage_id=row.lineage_id,
        version=latest + 1,
        athlete_id=row.athlete_id,
        team_id=row.team_id,
        record_type=row.record_type,
        status=DRAFT,
        event_at=payload.event_at,
        author_user_id=actor.user.id,
        source=HUMAN_SOURCE,
        confidence=HUMAN_CONFIDENCE,
        payload=_stored_payload(payload.payload),
        created_at=now,
        updated_at=now,
    )
    db.add(new)
    db.flush()
    _add_recipients(db, new, recipients, now)
    _audit_write(db, actor, new, "record_revise", now)
    db.commit()
    logger.info(
        "record revised record_id=%s lineage_id=%s version=%s", new.id, new.lineage_id, new.version
    )
    return _single_out(db, actor, new, subject, now)


def _share_matches(
    db: Session,
    row: Record,
    payload: RecordApproveRequest,
    actor: Actor,
    subject: Athlete,
    now: datetime,
) -> bool:
    share = payload.share
    if share is None:  # pragma: no cover - checked by the caller
        return False
    named = set(_recipient_ids(db, [row.id]).get(row.id, []))
    same = (
        set(share.recipient_user_ids) == named
        and share.effective_from.isoformat() == row.payload["effective_from"]
        and share.ends_at.isoformat() == row.payload["ends_at"]
    )
    if not same:
        return False
    options = recipient_options(db, subject, row.team_id, actor.user.id, now)
    return named <= set(options)


def approve_record(
    db: Session,
    actor: Actor,
    record_id: uuid.UUID,
    payload: RecordApproveRequest,
    settings: Settings,
    now: datetime,
) -> Any:
    """The author approves their own draft; the previously approved version becomes
    `superseded` in the same transaction."""
    row, subject, record_type, rows = _authored_lineage(db, actor, record_id, now)
    if _gated(record_type, settings):
        db.rollback()
        raise errors.not_found()
    try:
        write_grant(db, actor, subject, record_type, row.team_id, now)
    except errors.ApiError:
        db.rollback()
        raise
    if row.status != DRAFT or any(r.status == ARCHIVED for r in rows):
        db.rollback()
        raise errors.invalid_record_state()
    if payload.version != row.version or row.version != max(r.version for r in rows):
        db.rollback()
        raise errors.record_version_conflict()
    is_summary = record_type is RecordType.RESTRICTION_SUMMARY
    if (payload.share is None) == is_summary:
        db.rollback()
        raise errors.share_confirmation_required()
    if is_summary:
        if not _share_matches(db, row, payload, actor, subject, now):
            db.rollback()
            raise errors.summary_changed()
        if today_in_timezone(subject.timezone, now) > _summary_ends(row):
            db.rollback()
            raise errors.invalid_summary_period()
    for previous in rows:
        if previous.status == APPROVED:
            previous.status = SUPERSEDED
            previous.superseded_at = now
            previous.updated_at = now
    row.status = APPROVED
    row.approved_by_user_id = actor.user.id
    row.approved_at = now
    row.updated_at = now
    _audit_write(db, actor, row, "record_approve", now)
    db.commit()
    logger.info(
        "record approved record_id=%s lineage_id=%s version=%s", row.id, row.lineage_id, row.version
    )
    return _single_out(db, actor, row, subject, now)


def archive_record(db: Session, actor: Actor, record_id: uuid.UUID, now: datetime) -> Any:
    """The author archives the lineage: its approved version becomes `archived` (recipients
    and grantees stop seeing it at once), an open draft is superseded, and the lineage takes
    no further versions. Needs no live grant: archiving only ever narrows what is shown."""
    _, subject, _, rows = _authored_lineage(db, actor, record_id, now)
    approved = [r for r in rows if r.status == APPROVED]
    if not approved:
        db.rollback()
        raise errors.invalid_record_state()
    target = approved[0]
    target.status = ARCHIVED
    target.archived_at = now
    target.updated_at = now
    for other in rows:
        if other.status == DRAFT:
            other.status = SUPERSEDED
            other.superseded_at = now
            other.updated_at = now
    _audit_write(db, actor, target, "record_archive", now)
    db.commit()
    logger.info("record archived record_id=%s lineage_id=%s", target.id, target.lineage_id)
    return _single_out(db, actor, target, subject, now)


def delete_draft(db: Session, actor: Actor, record_id: uuid.UUID, now: datetime) -> None:
    """The author deletes one of their drafts (never shown to anyone)."""
    row, _, _, _ = _authored_lineage(db, actor, record_id, now)
    if row.status != DRAFT:
        db.rollback()
        raise errors.invalid_record_state()
    _audit_write(db, actor, row, "record_draft_delete", now)
    db.execute(
        delete(Record).where(Record.id == row.id).execution_options(synchronize_session=False)
    )
    db.commit()
    db.expire_all()
    logger.info("record draft deleted record_id=%s", record_id)


def delete_lineage(db: Session, actor: Actor, record_id: uuid.UUID, now: datetime) -> None:
    """P7-D15: the subject athlete deletes a record about them, every version, for everyone
    (the author loses access too). Needs a version the athlete can read (one that was ever
    approved, or one they wrote); anything else is 404. One `audit_events` row records who
    deleted which record type and when, with no content; nobody is notified."""
    row = _record_or_404(db, record_id)
    if row.athlete_id != actor.athlete.id:
        raise errors.not_found()
    rows = _lineage(db, row.lineage_id, lock=True)
    if not any(r.id == record_id for r in rows):  # deleted before the lock was taken
        db.rollback()
        raise errors.not_found()
    lineage_id = row.lineage_id
    authored = row.author_user_id == actor.user.id
    if not authored and not ever_approved(row):  # the id must be a version they can read
        db.rollback()
        raise errors.not_found()
    audit.record_event(
        db,
        actor_user_id=actor.user.id,
        action="record_delete_all_versions",
        outcome="done",
        reason=row.record_type,
        object_type="record",
        object_id=row.lineage_id,
        subject_athlete_id=row.athlete_id,
        team_id=row.team_id,
        now=now,
    )
    db.execute(
        delete(Record)
        .where(Record.lineage_id == lineage_id, Record.athlete_id == actor.athlete.id)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    db.expire_all()
    logger.info(
        "record lineage deleted by athlete lineage_id=%s versions=%d", lineage_id, len(rows)
    )


# --- reads ----------------------------------------------------------------------------------


def get_record(db: Session, actor: Actor, record_id: uuid.UUID, now: datetime) -> Any:
    """One version, if the caller may read it; else 404 (audited when the record exists)."""
    row = _record_or_404(db, record_id)
    subject = db.get(Athlete, row.athlete_id)
    if subject is None:  # pragma: no cover - CASCADE
        raise errors.not_found()
    recipients = _recipient_ids(db, [row.id]).get(row.id, [])
    decision = decide(db, actor, row, subject, now, recipients=recipients)
    _audit_read(db, actor, row, decision, ENDPOINT_ONE, now)
    if not decision.allowed or decision.kind is None:
        db.commit()
        raise errors.not_found()
    if decision.kind == "grantee":
        _log_grantee_read(db, actor, subject, row, now, ENDPOINT_ONE)
    rows = _lineage(db, row.lineage_id)
    visible = _visible_versions(rows, decision.kind)
    names = _names_for(db, [row], recipients)
    out = to_out(
        db,
        actor,
        row,
        decision.kind,
        subject,
        names,
        is_latest=row.version == max(r.version for r in visible),
        now=now,
        recipients=recipients,
    )
    db.commit()
    return out


def list_versions(
    db: Session, actor: Actor, record_id: uuid.UUID, now: datetime
) -> RecordVersionListResponse:
    """The versions of the lineage the caller may read, newest first (author: all of theirs;
    athlete: every ever-approved one; a grantee or recipient: the current approved one).
    `record_id` itself must be a version the caller may read, else 404."""
    row = _record_or_404(db, record_id)
    subject = db.get(Athlete, row.athlete_id)
    if subject is None:  # pragma: no cover - CASCADE
        raise errors.not_found()
    rows = _lineage(db, row.lineage_id)
    recipients = _recipient_ids(db, [r.id for r in rows])
    requested = decide(db, actor, row, subject, now, recipients=recipients.get(row.id, []))
    if not requested.allowed:
        # The id must be a version the caller can read (a pending or superseded draft id, or
        # another author's draft, is the same 404 as an unknown id), audited against that id.
        _audit_read(db, actor, row, requested, ENDPOINT_VERSIONS, now)
        db.commit()
        raise errors.not_found()
    decisions = [
        (r, decide(db, actor, r, subject, now, recipients=recipients.get(r.id, []))) for r in rows
    ]
    readable = [(r, d) for r, d in decisions if d.allowed]
    names = _names_for(
        db, [r for r, _ in readable], [u for ids in recipients.values() for u in ids]
    )
    newest = max(r.version for r, _ in readable)
    items = []
    logged = False
    for r, d in sorted(readable, key=lambda pair: pair[0].version, reverse=True):
        assert d.kind is not None
        _audit_read(db, actor, r, d, ENDPOINT_VERSIONS, now)
        if d.kind == "grantee" and not logged:
            _log_grantee_read(db, actor, subject, r, now, ENDPOINT_VERSIONS)
            logged = True
        items.append(
            to_out(db, actor, r, d.kind, subject, names, is_latest=r.version == newest, now=now,
                   recipients=recipients.get(r.id, []))
        )  # fmt: skip
    db.commit()
    return RecordVersionListResponse(items=items)


@dataclass(frozen=True)
class _Item:
    row: Record
    kind: ViewKind
    is_latest: bool


def _lineage_item(
    db: Session,
    actor: Actor,
    subject: Athlete,
    rows: Sequence[Record],
    recipients: dict[uuid.UUID, list[uuid.UUID]],
    now: datetime,
) -> _Item | None:
    """The one version of a lineage a list shows the caller: an author's latest version, the
    athlete's current ever-approved version, a grantee's approved version; None if none."""
    latest = rows[-1]
    first = decide(db, actor, latest, subject, now, recipients=recipients.get(latest.id, []))
    if first.kind == "author":
        return _Item(latest, "author", True)
    if subject.id == actor.athlete.id:
        approved = [r for r in rows if ever_approved(r)]
        if not approved:
            return None
        return _Item(approved[-1], "athlete", True)
    for row in reversed(rows):
        if row.status == APPROVED:
            decision = decide(db, actor, row, subject, now, recipients=recipients.get(row.id, []))
            if decision.kind == "grantee":
                return _Item(row, "grantee", True)
            return None
    return None


def _list_subject(
    db: Session, actor: Actor, athlete_id: uuid.UUID | None, now: datetime
) -> Athlete | None:
    """The athlete a list is about: the caller by default; None for an unknown athlete or one
    under 18 who is not the caller (answered as an empty list, never 404)."""
    if athlete_id is None or athlete_id == actor.athlete.id:
        return actor.athlete
    subject = db.get(Athlete, athlete_id)
    if subject is None or is_minor_at(subject, now):
        return None
    return subject


def _matches_text(row: Record, needle: str) -> bool:
    payload = row.payload
    texts: list[str] = []
    if isinstance(payload.get("text"), str):
        texts.append(payload["text"])
    lines = payload.get("lines")
    if isinstance(lines, list):
        texts.extend(str(line) for line in lines)
    return any(needle in text.casefold() for text in texts)


def list_records(
    db: Session,
    actor: Actor,
    now: datetime,
    *,
    athlete_id: uuid.UUID | None,
    team_id: uuid.UUID | None,
    record_type: RecordType | None,
    status: RecordStatus | None,
    date_from: date | None,
    date_to: date | None,
    q: str | None,
    limit: int,
    offset: int,
) -> RecordListResponse:
    """The caller's readable records about one athlete (default: themselves), one item per
    lineage, newest `event_at` first: the athlete page list, timeline (`from` / `to`) and
    search (`q`). `total` counts only readable items. Never 404 because of `athlete_id`: an
    unknown athlete, a minor or someone the caller may read nothing of all answer an empty
    `200` (P7-D12; supersedes P7-D38)."""
    if (
        date_from is not None
        and date_to is not None
        and (date_to < date_from or (date_to - date_from).days >= MAX_RANGE_DAYS)
    ):
        raise errors.invalid_range(MAX_RANGE_DAYS)
    subject = _list_subject(db, actor, athlete_id, now)
    if subject is None:
        # Unknown athlete, an athlete under 18 (P7-D12) or anyone: the same empty answer as an
        # athlete with nothing the caller may read, so the list never tells athletes apart.
        return RecordListResponse(items=[], total=0, limit=limit, offset=offset)
    rows = db.scalars(
        select(Record)
        .where(Record.athlete_id == subject.id)
        .order_by(Record.lineage_id, Record.version)
    ).all()
    by_lineage: dict[uuid.UUID, list[Record]] = {}
    for row in rows:
        by_lineage.setdefault(row.lineage_id, []).append(row)
    recipients = _recipient_ids(
        db, [r.id for r in rows if r.record_type == RecordType.RESTRICTION_SUMMARY.value]
    )
    items: list[_Item] = []
    for lineage_rows in by_lineage.values():
        if known_type(lineage_rows[-1].record_type) is None:
            continue
        item = _lineage_item(db, actor, subject, lineage_rows, recipients, now)
        if item is not None:
            items.append(item)
    needle = q.casefold() if q else None

    def keep(item: _Item) -> bool:
        row = item.row
        if team_id is not None and row.team_id != team_id:
            return False
        if record_type is not None and row.record_type != record_type.value:
            return False
        if status is not None and row.status != status.value:
            return False
        day = today_in_timezone(subject.timezone, row.event_at)
        if date_from is not None and day < date_from:
            return False
        if date_to is not None and day > date_to:
            return False
        return needle is None or _matches_text(row, needle)

    kept = [item for item in items if keep(item)]
    kept.sort(key=lambda item: (item.row.event_at, str(item.row.id)), reverse=True)
    page = kept[offset : offset + limit]
    names = _names_for(
        db, [item.row for item in page], [u for ids in recipients.values() for u in ids]
    )
    logged: set[tuple[str, uuid.UUID | None]] = set()
    out = []
    for item in page:
        decision = Decision(item.kind, item.kind)
        _audit_read(db, actor, item.row, decision, ENDPOINT_LIST, now)
        key = (item.row.record_type, item.row.team_id)
        if item.kind == "grantee" and key not in logged:
            _log_grantee_read(db, actor, subject, item.row, now, ENDPOINT_LIST)
            logged.add(key)
        out.append(
            to_out(
                db,
                actor,
                item.row,
                item.kind,
                subject,
                names,
                is_latest=item.is_latest,
                now=now,
                recipients=recipients.get(item.row.id, []),
            )
        )
    db.commit()
    return RecordListResponse(items=out, total=len(kept), limit=limit, offset=offset)


def received_summaries(db: Session, actor: Actor, now: datetime) -> ReceivedSummaryListResponse:
    """Restriction summaries addressed to the caller that they may read right now, across
    athletes (each read logged and audited), soonest `ends_at` first."""
    rows = db.scalars(
        select(Record)
        .join(RestrictionSummaryRecipient, RestrictionSummaryRecipient.record_id == Record.id)
        .where(
            RestrictionSummaryRecipient.recipient_user_id == actor.user.id,
            Record.record_type == RecordType.RESTRICTION_SUMMARY.value,
            Record.status == APPROVED,
        )
    ).all()
    recipients = _recipient_ids(db, [row.id for row in rows])
    readable: list[tuple[Record, Athlete]] = []
    for row in rows:
        subject = db.get(Athlete, row.athlete_id)
        if subject is None or subject.id == actor.athlete.id:
            continue
        decision = decide(db, actor, row, subject, now, recipients=recipients.get(row.id, []))
        if decision.kind == "grantee":
            readable.append((row, subject))
    readable.sort(key=lambda pair: (_summary_ends(pair[0]), str(pair[0].id)))
    names = _names_for(db, [row for row, _ in readable])
    items: list[RestrictionSummaryOut] = []
    for row, subject in readable:
        _audit_read(db, actor, row, Decision("grantee", "grant"), ENDPOINT_RECEIVED, now)
        _log_grantee_read(db, actor, subject, row, now, ENDPOINT_RECEIVED)
        out = to_out(db, actor, row, "grantee", subject, names, is_latest=True, now=now)
        assert isinstance(out, RestrictionSummaryOut)
        items.append(out)
    db.commit()
    return ReceivedSummaryListResponse(items=items)


def list_recipient_options(
    db: Session, actor: Actor, athlete_id: uuid.UUID, team_id: uuid.UUID | None, now: datetime
) -> RecipientOptionsResponse:
    """For a caller who may write a restriction summary about the athlete in that scope (else
    404): who it can be addressed to (display name and grant role; no email hint)."""
    subject = _subject_or_404(db, actor, athlete_id, now)
    if team_id is not None and db.get(Team, team_id) is None:
        raise errors.not_found()
    write_grant(db, actor, subject, RecordType.RESTRICTION_SUMMARY, team_id, now)
    options = recipient_options(db, subject, team_id, actor.user.id, now)
    names = display_names(db, options)
    items = [
        RecipientOut(user_id=user_id, display_name=names.get(user_id), role=GrantRole(role))
        for user_id, role in options.items()
    ]
    items.sort(key=lambda item: ((item.display_name or "").casefold(), str(item.user_id)))
    return RecipientOptionsResponse(items=items)


def share_preview(
    db: Session, actor: Actor, record_id: uuid.UUID, now: datetime
) -> RestrictionSharePreview:
    """Author only, for a restriction-summary draft: exactly who will see it, which fields and
    until when, and whether every recipient is still eligible."""
    row, subject, record_type, _ = _authored_lineage(db, actor, record_id, now, lock=False)
    if record_type is not RecordType.RESTRICTION_SUMMARY:
        db.rollback()
        raise errors.not_found()
    if row.status != DRAFT:
        db.rollback()
        raise errors.invalid_record_state()
    named = _recipient_ids(db, [row.id]).get(row.id, [])
    options = recipient_options(db, subject, row.team_id, actor.user.id, now)
    names = display_names(db, named)
    roles = _recipient_roles(db, subject, row.team_id, named, now)
    team_name = None if row.team_id is None else _team_names(db, [row.team_id]).get(row.team_id)
    db.rollback()  # end the read transaction; nothing was written
    return RestrictionSharePreview(
        record_id=row.id,
        version=row.version,
        athlete_display_name=subject.display_name,
        team_name=team_name,
        recipients=[
            RecipientOut(user_id=user_id, display_name=names.get(user_id), role=roles.get(user_id))
            for user_id in named
        ],
        all_recipients_eligible=set(named) <= set(options),
        fields_shown=list(SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS),
        lines=list(row.payload.get("lines", [])),
        effective_from=date.fromisoformat(str(row.payload["effective_from"])),
        ends_at=_summary_ends(row),
    )


# --- transition report (teams service) ------------------------------------------------------


def summaries_no_longer_visible(
    db: Session,
    athlete: Athlete,
    membership: Membership,
    ended_grants: Sequence[Grant],
    names: dict[uuid.UUID, str],
) -> list[TransitionSummaryItem]:
    """P7-D8: restriction summaries about `athlete` in the membership's team that a recipient
    could read when the membership ended and no longer can, because that end revoked the
    recipient's `restriction_summary` grant. Computed from stored rows; psych notes and every
    other record type never appear here."""
    if membership.team_id is None:
        return []
    ended_at = membership.valid_to or membership.updated_at
    lost = {
        grant.grantee_user_id
        for grant in ended_grants
        if grant.grantee_user_id is not None
        and DataCategory.RESTRICTION_SUMMARY.value in grant.categories
        and grant.role in _SUMMARY_ROLES
    }
    if not lost:
        return []
    end_day = today_in_timezone(athlete.timezone, ended_at)
    rows = db.scalars(
        select(Record).where(
            Record.athlete_id == athlete.id,
            Record.record_type == RecordType.RESTRICTION_SUMMARY.value,
            Record.team_id == membership.team_id,
            Record.approved_at.is_not(None),
            Record.approved_at <= ended_at,
        )
    ).all()
    live = [
        row
        for row in rows
        if (row.superseded_at is None or row.superseded_at > ended_at)
        and (row.archived_at is None or row.archived_at > ended_at)
        and _summary_ends(row) >= end_day
    ]
    recipients = _recipient_ids(db, [row.id for row in live])
    missing = {u for ids in recipients.values() for u in ids if u in lost} - set(names)
    all_names = {**names, **display_names(db, missing)}
    items = [
        TransitionSummaryItem(
            record_id=row.id,
            recipient_display_name=all_names.get(user_id),
            ends_at=_summary_ends(row),
        )
        for row in live
        for user_id in recipients.get(row.id, [])
        if user_id in lost
    ]
    items.sort(
        key=lambda item: (item.ends_at, item.recipient_display_name or "", str(item.record_id))
    )
    return items
