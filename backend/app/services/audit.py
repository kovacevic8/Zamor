"""The append-only `audit_events` trail (docs/DATA_MODEL.md "Phase 7b", P7-D10).

One function writes every row: record reads (allowed and denied), record writes, approvals,
archives and deletions, membership changes, transition-report reads and account exports. A row
holds ids, an action, an outcome (`allowed`, `denied`, `done`) and a reason code, never record
content, names or emails. Nothing here commits: the caller commits the row with the action it
records (or, for a denied read, before answering 404).
"""

import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.db.models import AuditEvent

Outcome = Literal["allowed", "denied", "done"]
ObjectType = Literal["record", "membership", "grant", "transition_report", "export"]


def record_event(
    db: Session,
    *,
    actor_user_id: uuid.UUID | None,
    action: str,
    outcome: Outcome,
    object_type: ObjectType,
    object_id: uuid.UUID | None = None,
    subject_athlete_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
    reason: str | None = None,
    endpoint: str | None = None,
    now: datetime | None = None,
) -> AuditEvent:
    """Add one `audit_events` row to `db` (no commit) and return it."""
    stamp = now if now is not None else utcnow()
    row = AuditEvent(
        actor_user_id=actor_user_id,
        subject_athlete_id=subject_athlete_id,
        team_id=team_id,
        action=action[:40],
        outcome=outcome,
        reason=None if reason is None else reason[:40],
        object_type=object_type,
        object_id=object_id,
        endpoint=None if endpoint is None else endpoint[:120],
        created_at=stamp,
        updated_at=stamp,
    )
    db.add(row)
    return row
