"""Parse-run retention (docs/DATA_MODEL.md "Deletion and retention").

A `parse_runs` row keeps the athlete's text (`input_text`) and the model's raw output
(`raw_output`, `errors`) for parser review. Rows that no saved session references (abandoned
drafts, the superseded runs of a clarification re-parse) lose that purpose after a while, so
once they are `retention_days` old their text columns are scrubbed and `scrubbed_at` is set.
`model`, `prompt_version`, `kb_version`, `status`, `latency_ms` and `attempts` are kept for
parser-quality metrics, exactly as on session deletion.

Rows a session references are never touched here: they are scrubbed when the session is deleted
(`app.services.sessions.delete_session`). The job is global (every athlete) and idempotent.
Log lines carry counts only, never text.
"""

import logging
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, and_, exists, func, null, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.db.models import ParseRun, TrainingSession

logger = logging.getLogger(__name__)


def _stale_unlinked(cutoff: datetime) -> ColumnElement[bool]:
    """Created at or before `cutoff`, not yet scrubbed, referenced by no session."""
    linked = select(TrainingSession.id).where(TrainingSession.parse_run_id == ParseRun.id)
    return and_(
        ParseRun.created_at <= cutoff,
        ParseRun.scrubbed_at.is_(None),
        ~exists(linked),
    )


def scrub_stale_parse_runs(
    db: Session,
    *,
    now: datetime,
    retention_days: int,
    dry_run: bool = False,
) -> int:
    """Scrub every unlinked, unscrubbed parse run created `retention_days` or more days before
    `now` (a run created exactly `now - retention_days` is scrubbed). Returns the number of
    rows affected (or, with `dry_run`, the number that would be). Commits unless `dry_run`.
    """
    if retention_days < 1:
        raise ValueError("retention_days must be >= 1")
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    cutoff = now - timedelta(days=retention_days)
    criteria = _stale_unlinked(cutoff)
    if dry_run:
        count = int(db.scalar(select(func.count()).select_from(ParseRun).where(criteria)) or 0)
    else:
        result = db.execute(
            update(ParseRun)
            .where(criteria)
            .values(
                # `input_text` is Text, so Python None can only mean SQL NULL. `raw_output` and
                # `errors` are JSON columns, where None is ambiguous (SQL NULL or the JSON
                # literal `null`, decided by the type's `none_as_null` flag); `null()` names
                # SQL NULL explicitly so the scrub does not depend on that flag and a scrubbed
                # row reads back as None.
                input_text=None,
                raw_output=null(),
                errors=null(),
                scrubbed_at=now,
                updated_at=now,
            )
        )
        if not isinstance(result, CursorResult):  # pragma: no cover - UPDATE always yields one
            raise TypeError("expected a CursorResult from the UPDATE statement")
        count = int(result.rowcount)
        db.commit()
    logger.info(
        "parse runs scrubbed count=%d retention_days=%d dry_run=%s",
        count,
        retention_days,
        dry_run,
    )
    return count
