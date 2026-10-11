"""Soreness and pain entries with the guidance rule (docs/API.md "Soreness and pain",
docs/SAFETY_AND_LANGUAGE.md, docs/DATA_MODEL.md "Phase 3"; AC3.4).

`evaluate_guidance` is the one deterministic rule, over `pain` entries only: `severe` when a
pain entry in the 7 days ending on the reference date is rated 7 or more, `persistent` when
pain entries for the region fall on 3 or more consecutive dates inside that window. Either
reason shows `GUIDANCE_MESSAGE`, a fixed sentence that suggests a qualified professional and
names no cause (it passes `app.safety.language.find_violations`; test-guarded). Soreness
entries never trigger it. Every query is filtered by the calling athlete's id. Log lines carry
ids, dates and counts only: never the note, the region or the severity.
"""

import logging
import uuid
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import errors
from app.db.base import utcnow
from app.db.models import Athlete, SorenessEntry
from app.knowledge.models import KnowledgeBase
from app.schemas.soreness import (
    Guidance,
    GuidanceReason,
    SorenessCreateResponse,
    SorenessIn,
    SorenessKind,
    SorenessOut,
    SorenessRangeResponse,
)
from app.services.auth import today_in_timezone
from app.services.wellness import check_range

logger = logging.getLogger(__name__)

GUIDANCE_MESSAGE = (
    "This pain has been severe or has lasted several days. It may be worth talking to a "
    "qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it."
)
"""The only guidance copy. One constant, safety-reviewed, rendered verbatim by the UI."""

PAIN: SorenessKind = "pain"
GUIDANCE_WINDOW_DAYS = 7
"""The rule looks at the 7 days ending on the reference date (inclusive)."""
SEVERE_THRESHOLD = 7
"""A pain entry rated this or higher in the window is `severe`."""
PERSISTENT_DAYS = 3
"""Pain entries on this many consecutive dates in the window are `persistent`."""
MAX_RANGE_DAYS = 90
"""`GET /soreness` accepts `end - start` of at most this many days."""


class SorenessLike(Protocol):
    """What `evaluate_guidance` reads from an entry (the ORM row satisfies it)."""

    @property
    def date(self) -> date: ...
    @property
    def severity(self) -> int: ...
    @property
    def kind(self) -> str: ...


# --- pure functions ---------------------------------------------------------------------------


def window_start(as_of: date, days: int = GUIDANCE_WINDOW_DAYS) -> date:
    """First day of the `days`-day window ending on `as_of`, clamped to `date.min`."""
    try:
        return as_of - timedelta(days=days - 1)
    except OverflowError:
        return date.min


def _longest_run(days: Iterable[date]) -> int:
    """Length of the longest run of consecutive dates in `days`."""
    longest = run = 0
    previous: date | None = None
    for day in sorted(set(days)):
        run = run + 1 if previous is not None and (day - previous).days == 1 else 1
        longest = max(longest, run)
        previous = day
    return longest


def evaluate_guidance(entries_for_region: Sequence[SorenessLike], as_of_date: date) -> Guidance:
    """The guidance for one region as of `as_of_date`.

    Only `pain` entries dated in the 7 days ending on `as_of_date` count (later entries and
    `soreness` entries never do). `severe`: any such entry with severity >= 7. `persistent`:
    pain entries on 3 or more consecutive dates within the window. `show` is true when either
    holds and `message` is then `GUIDANCE_MESSAGE`.
    """
    start = window_start(as_of_date)
    pain = [
        entry
        for entry in entries_for_region
        if entry.kind == PAIN and start <= entry.date <= as_of_date
    ]
    reasons: list[GuidanceReason] = []
    if any(entry.severity >= SEVERE_THRESHOLD for entry in pain):
        reasons.append("severe")
    if _longest_run(entry.date for entry in pain) >= PERSISTENT_DAYS:
        reasons.append("persistent")
    return Guidance(
        show=bool(reasons), reasons=reasons, message=GUIDANCE_MESSAGE if reasons else None
    )


def guidance_by_region(
    entries: Iterable[SorenessEntry], as_of_date: date, regions: Iterable[str] = ()
) -> dict[str, Guidance]:
    """`evaluate_guidance` per region: every region in `regions` plus every region with an
    entry in `entries`, sorted by region id."""
    by_region: dict[str, list[SorenessEntry]] = {region: [] for region in regions}
    for entry in entries:
        by_region.setdefault(entry.region_id, []).append(entry)
    return {
        region: evaluate_guidance(rows, as_of_date) for region, rows in sorted(by_region.items())
    }


def to_out(entry: SorenessEntry, kb: KnowledgeBase, guidance: Guidance) -> SorenessOut:
    region = kb.body_regions.get(entry.region_id)
    return SorenessOut(
        id=entry.id,
        date=entry.date,
        region_id=entry.region_id,
        region_name=region.name if region is not None else entry.region_id,
        severity=entry.severity,
        kind="pain" if entry.kind == PAIN else "soreness",
        note=entry.note,
        guidance=guidance,
    )


# --- persistence ------------------------------------------------------------------------------


def fetch_entries(db: Session, athlete: Athlete, start: date, end: date) -> list[SorenessEntry]:
    """The athlete's entries dated `start..end` inclusive, oldest first (then by creation).
    Shared with the weekly narrative facts (Phase 3 T4)."""
    return list(
        db.scalars(
            select(SorenessEntry)
            .where(
                SorenessEntry.athlete_id == athlete.id,
                SorenessEntry.date >= start,
                SorenessEntry.date <= end,
            )
            .order_by(SorenessEntry.date, SorenessEntry.created_at, SorenessEntry.id)
        ).all()
    )


def _region_entries(
    db: Session, athlete: Athlete, region_id: str, start: date, end: date
) -> list[SorenessEntry]:
    return list(
        db.scalars(
            select(SorenessEntry)
            .where(
                SorenessEntry.athlete_id == athlete.id,
                SorenessEntry.region_id == region_id,
                SorenessEntry.date >= start,
                SorenessEntry.date <= end,
            )
            .order_by(SorenessEntry.date)
        ).all()
    )


def create(
    db: Session,
    athlete: Athlete,
    payload: SorenessIn,
    kb: KnowledgeBase,
    *,
    now: datetime | None = None,
) -> SorenessCreateResponse:
    """Store one entry and return it with the region's guidance as of its date (`guidance`)
    and as of today in the athlete's timezone (`guidance_today`; differs for a back-filled
    entry, e.g. one that completes a run of pain days ending today).

    `region_id` must be a knowledge-base body region (422 `unknown_region`); `date` must not
    be after today in the athlete's timezone (422 `date_in_future`).
    """
    if payload.region_id not in kb.body_regions:
        raise errors.unknown_region()
    today = today_in_timezone(athlete.timezone, now if now is not None else utcnow())
    if payload.date > today:
        raise errors.date_in_future()
    entry = SorenessEntry(
        athlete_id=athlete.id,
        date=payload.date,
        region_id=payload.region_id,
        severity=payload.severity,
        kind=payload.kind,
        note=payload.note,
    )
    db.add(entry)
    db.commit()
    logger.info(
        "soreness entry created athlete_id=%s entry_id=%s date=%s",
        athlete.id,
        entry.id,
        payload.date.isoformat(),
    )
    pool = _region_entries(
        db, athlete, entry.region_id, min(window_start(entry.date), window_start(today)), today
    )
    out = to_out(entry, kb, evaluate_guidance(pool, entry.date))
    return SorenessCreateResponse(**out.model_dump(), guidance_today=evaluate_guidance(pool, today))


def get_range(
    db: Session, athlete: Athlete, start: date, end: date, kb: KnowledgeBase
) -> SorenessRangeResponse:
    """Entries in `start..end` (at most `MAX_RANGE_DAYS` days, else 422 `invalid_range`), each
    with its region's guidance as of its own date, plus `guidance_by_region` as of `end` for
    every region in the range or in the 7 days ending on `end`."""
    check_range(start, end, MAX_RANGE_DAYS)
    pool = fetch_entries(db, athlete, window_start(start), end)
    by_region: dict[str, list[SorenessEntry]] = {}
    for entry in pool:
        by_region.setdefault(entry.region_id, []).append(entry)
    items = [
        to_out(entry, kb, evaluate_guidance(by_region[entry.region_id], entry.date))
        for entry in pool
        if start <= entry.date <= end
    ]
    end_window = window_start(end)
    guidance = guidance_by_region(
        (entry for entry in pool if entry.date >= end_window),
        end,
        regions={item.region_id for item in items},
    )
    logger.info(
        "soreness range athlete_id=%s start=%s end=%s entries=%d regions=%d",
        athlete.id,
        start.isoformat(),
        end.isoformat(),
        len(items),
        len(guidance),
    )
    return SorenessRangeResponse(items=items, start=start, end=end, guidance_by_region=guidance)


def delete_entry(db: Session, athlete: Athlete, entry_id: uuid.UUID) -> None:
    """Delete one owned entry; unknown or not owned -> 404."""
    entry = db.scalar(
        select(SorenessEntry).where(
            SorenessEntry.id == entry_id, SorenessEntry.athlete_id == athlete.id
        )
    )
    if entry is None:
        raise errors.not_found()
    db.delete(entry)
    db.commit()
    logger.info("soreness entry deleted athlete_id=%s entry_id=%s", athlete.id, entry_id)
