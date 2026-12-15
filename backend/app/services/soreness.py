"""Soreness and pain entries with the guidance rules (docs/API.md "Soreness and pain",
docs/SAFETY_AND_LANGUAGE.md "Always", docs/DATA_MODEL.md "Health log"; AC3.4; medical and
biomechanics review 2026-12-04, package H).

`evaluate_guidance` is deterministic, over the entries of one body area and side. It shows
`GUIDANCE_MESSAGE`, one fixed sentence that suggests a qualified professional and names no
cause, with one or more reasons. Every reason repeats what the athlete logged:

- `changed_training`: in the 14 days ending on the reference date, the athlete answered "did
  less or changed it" or "could not train" on 2 or more entries, or "could not train" once.
- `flag:<name>`: an optional tick on any entry in those 14 days.
- `several_days`: `pain` entries on 3 or more days of the 7 ending on the reference date (not
  necessarily consecutive).
- `over_three_weeks`: 3 or more `pain` entries in the 42 days ending on the reference date,
  the first and last more than 21 days apart, the last within the 14 days ending on it.
- `rated_high`: a `pain` entry rated 7 or more in those 7 days.

`soreness` entries count only through ticks and the training answer. The sentence and every
reason text pass `app.safety.language.find_violations` (test-guarded). Every query is filtered
by the calling athlete's id. Log lines carry ids, dates and counts only: never the note, the
area, the side, the ticks or the severity.
"""

import logging
import uuid
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta
from typing import Protocol, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import errors
from app.db.base import utcnow
from app.db.models import Athlete, SorenessEntry
from app.knowledge.models import KnowledgeBase
from app.schemas.soreness import (
    FLAG_LABELS,
    PARTICIPATION_LABELS,
    SIDE_LABELS,
    SORENESS_FLAGS,
    AreaGuidance,
    BodyAreaOut,
    BodyAreasResponse,
    Guidance,
    GuidanceReasonOut,
    OptionOut,
    Participation,
    Side,
    SorenessCreateResponse,
    SorenessFlag,
    SorenessIn,
    SorenessKind,
    SorenessOut,
    SorenessRangeResponse,
)
from app.services.auth import today_in_timezone
from app.services.wellness import check_range

logger = logging.getLogger(__name__)

GUIDANCE_MESSAGE = (
    "This may be worth having checked by a qualified professional, such as a physio or doctor. "
    "Zamor can't tell you what is causing it."
)
"""The only guidance copy. One constant, safety-reviewed, rendered verbatim by the UI."""

PAIN: SorenessKind = "pain"
GUIDANCE_WINDOW_DAYS = 7
"""`several_days` and `rated_high` look at the 7 days ending on the reference date."""
STATEMENT_WINDOW_DAYS = 14
"""Ticks and the training answer count for the 14 days ending on the reference date."""
LOOKBACK_DAYS = 42
"""`over_three_weeks` looks at the 42 days ending on the reference date; no rule reads further
back, so this is also how much history a guidance evaluation needs."""
RATED_HIGH_THRESHOLD = 7
"""A pain entry the athlete rated this or higher in the 7-day window is `rated_high`."""
SEVERAL_DAYS = 3
"""Pain entries on this many days of the 7-day window are `several_days`."""
CHANGED_TRAINING_ENTRIES = 2
"""This many entries answered `reduced` or `could_not_train` in 14 days are `changed_training`
(one `could_not_train` is enough on its own)."""
LONG_SPAN_DAYS = 21
"""`over_three_weeks`: first and last pain entry more than this many days apart."""
LONG_SPAN_ENTRIES = 3
"""`over_three_weeks`: at least this many pain entries in the lookback."""
MAX_RANGE_DAYS = 90
"""`GET /soreness` accepts `end - start` of at most this many days."""

WHOLE_BODY_AREA = "whole_body"
"""Area key of entries logged against the whole-body load region, which has no body area."""

REASON_TEXT: dict[str, str] = {
    "changed_training": "You said it stopped or changed your training.",
    "several_days": "Logged on 3 or more days this week.",
    "over_three_weeks": "Logged for more than 3 weeks.",
    "rated_high": "You rated it 7 or more.",
    "flag:night_pain": "You ticked: woke me at night.",
    "flag:hurts_to_walk": "You ticked: hurts to walk on.",
    "flag:swelling": "You ticked: swollen.",
    "flag:locking_giving_way": "You ticked: locks, catches or gives way.",
    "flag:numbness_weakness": "You ticked: numbness, tingling or weakness.",
    "flag:sudden_onset": "You ticked: started with a specific moment.",
}
"""Reason code -> its fixed text, in the order reasons are reported. Fixed copy; each line
repeats something the athlete logged and none names a cause."""

REASON_ORDER: tuple[str, ...] = (
    "changed_training",
    *(f"flag:{flag}" for flag in SORENESS_FLAGS),
    "several_days",
    "over_three_weeks",
    "rated_high",
)
_SIDE_ORDER: dict[str | None, int] = {"left": 0, "right": 1, "both": 2, "centre": 3, None: 4}

AreaKey = tuple[str, str | None]
"""(area id or `WHOLE_BODY_AREA`, side or None): what one guidance evaluation is about."""


class SorenessLike(Protocol):
    """What `evaluate_guidance` reads from an entry (the ORM row satisfies it)."""

    @property
    def date(self) -> date: ...
    @property
    def severity(self) -> int: ...
    @property
    def kind(self) -> str: ...
    @property
    def participation(self) -> str | None: ...
    @property
    def flags(self) -> list[str] | None: ...


# --- pure functions ---------------------------------------------------------------------------


def window_start(as_of: date, days: int = GUIDANCE_WINDOW_DAYS) -> date:
    """First day of the `days`-day window ending on `as_of`, clamped to `date.min`."""
    try:
        return as_of - timedelta(days=days - 1)
    except OverflowError:
        return date.min


def reasons_out(codes: Iterable[str]) -> list[GuidanceReasonOut]:
    return [GuidanceReasonOut(code=code, text=REASON_TEXT[code]) for code in codes]


def guidance_for(codes: Sequence[str]) -> Guidance:
    """The `Guidance` for reason codes already in `REASON_ORDER`."""
    return Guidance(
        show=bool(codes),
        reasons=list(codes),
        reason_details=reasons_out(codes),
        message=GUIDANCE_MESSAGE if codes else None,
    )


def reason_codes(entries_for_area: Sequence[SorenessLike], as_of_date: date) -> list[str]:
    """The reason codes for one body area and side as of `as_of_date`, in `REASON_ORDER`.
    Entries dated after `as_of_date` or more than `LOOKBACK_DAYS` before it never count."""
    lookback = [
        entry
        for entry in entries_for_area
        if window_start(as_of_date, LOOKBACK_DAYS) <= entry.date <= as_of_date
    ]
    fortnight_start = window_start(as_of_date, STATEMENT_WINDOW_DAYS)
    fortnight = [entry for entry in lookback if entry.date >= fortnight_start]
    week_start = window_start(as_of_date)
    week_pain = [entry for entry in lookback if entry.kind == PAIN and entry.date >= week_start]
    found: set[str] = set()

    changed = [entry.participation for entry in fortnight]
    limited = sum(1 for answer in changed if answer in ("reduced", "could_not_train"))
    if limited >= CHANGED_TRAINING_ENTRIES or "could_not_train" in changed:
        found.add("changed_training")

    for entry in fortnight:
        found.update(f"flag:{flag}" for flag in entry.flags or () if flag in SORENESS_FLAGS)

    if len({entry.date for entry in week_pain}) >= SEVERAL_DAYS:
        found.add("several_days")

    pain_days = sorted(entry.date for entry in lookback if entry.kind == PAIN)
    if (
        len(pain_days) >= LONG_SPAN_ENTRIES
        and (pain_days[-1] - pain_days[0]).days > LONG_SPAN_DAYS
        and pain_days[-1] >= fortnight_start
    ):
        found.add("over_three_weeks")

    if any(entry.severity >= RATED_HIGH_THRESHOLD for entry in week_pain):
        found.add("rated_high")

    return [code for code in REASON_ORDER if code in found]


def evaluate_guidance(entries_for_area: Sequence[SorenessLike], as_of_date: date) -> Guidance:
    """The guidance for one body area and side as of `as_of_date` (`reason_codes`)."""
    return guidance_for(reason_codes(entries_for_area, as_of_date))


def area_key(entry: SorenessEntry, kb: KnowledgeBase) -> AreaKey:
    """What an entry is grouped under: the area the athlete chose, else the area its region
    maps to, else `WHOLE_BODY_AREA` (or, for a region the knowledge base no longer has, the
    region id itself); with its side."""
    area = entry.area or kb.area_of_region(entry.region_id)
    if area is None:
        area = WHOLE_BODY_AREA if entry.region_id in (None, WHOLE_BODY_AREA) else entry.region_id
    return area, entry.side


def _area_name(area: str, kb: KnowledgeBase) -> str:
    known = kb.body_areas.get(area)
    if known is not None:
        return known.name
    region = kb.body_regions.get(area)
    return region.name if region is not None else area


def _grouped(
    entries: Iterable[SorenessEntry], kb: KnowledgeBase
) -> dict[AreaKey, list[SorenessEntry]]:
    groups: dict[AreaKey, list[SorenessEntry]] = {}
    for entry in entries:
        groups.setdefault(area_key(entry, kb), []).append(entry)
    return groups


def _sort_key(key: AreaKey, kb: KnowledgeBase) -> tuple[int, str, int]:
    area, side = key
    order = list(kb.body_areas)
    return (order.index(area) if area in kb.body_areas else len(order), area, _SIDE_ORDER[side])


def guidance_by_area(
    entries: Iterable[SorenessEntry], as_of_date: date, kb: KnowledgeBase
) -> list[AreaGuidance]:
    """`evaluate_guidance` per body area and side with an entry in `entries`, sorted by area
    in knowledge-base order, then side (left, right, both, centre, not stated)."""
    groups = _grouped(entries, kb)
    out: list[AreaGuidance] = []
    for key in sorted(groups, key=lambda k: _sort_key(k, kb)):
        area, side = key
        guidance = evaluate_guidance(groups[key], as_of_date)
        out.append(
            AreaGuidance(
                **guidance.model_dump(),
                area=area,
                area_name=_area_name(area, kb),
                side=cast(Side | None, side),
            )
        )
    return out


def guidance_by_region(
    entries: Iterable[SorenessEntry], as_of_date: date, kb: KnowledgeBase
) -> dict[str, Guidance]:
    """For older clients: per region id with an entry in `entries`, the reasons of every area
    and side that region's entries belong to, as of `as_of_date`; sorted by region id."""
    groups = _grouped(entries, kb)
    codes_of = {key: reason_codes(rows, as_of_date) for key, rows in groups.items()}
    by_region: dict[str, set[str]] = {}
    for key, rows in groups.items():
        for entry in rows:
            if entry.region_id is not None:
                by_region.setdefault(entry.region_id, set()).update(codes_of[key])
    return {
        region: guidance_for([code for code in REASON_ORDER if code in codes])
        for region, codes in sorted(by_region.items())
    }


def to_out(entry: SorenessEntry, kb: KnowledgeBase, guidance: Guidance) -> SorenessOut:
    area = entry.area or kb.area_of_region(entry.region_id)
    area_name = _area_name(area, kb) if area is not None else None
    region = kb.body_regions.get(entry.region_id) if entry.region_id is not None else None
    region_name = region.name if region is not None else entry.region_id or area_name or ""
    return SorenessOut(
        id=entry.id,
        date=entry.date,
        region_id=entry.region_id,
        region_name=region_name,
        area=area,
        area_name=area_name,
        side=cast(Side | None, entry.side),
        severity=entry.severity,
        kind="pain" if entry.kind == PAIN else "soreness",
        participation=cast(Participation | None, entry.participation),
        flags=[flag for flag in SORENESS_FLAGS if flag in (entry.flags or ())],
        note=entry.note,
        guidance=guidance,
    )


def body_areas(kb: KnowledgeBase) -> BodyAreasResponse:
    """`GET /soreness/areas`: the fixed lists the pain log is entered from."""
    sides: tuple[Side, ...] = ("left", "right", "both", "centre")
    answers: tuple[Participation, ...] = (
        "none",
        "full_with_symptoms",
        "reduced",
        "could_not_train",
    )
    flags: tuple[SorenessFlag, ...] = SORENESS_FLAGS
    return BodyAreasResponse(
        kb_version=kb.version,
        areas=[BodyAreaOut(id=area.id, name=area.name) for area in kb.body_areas.values()],
        region_to_area=dict(kb.region_to_area),
        sides=[OptionOut(id=side, label=SIDE_LABELS[side]) for side in sides],
        participation=[
            OptionOut(id=answer, label=PARTICIPATION_LABELS[answer]) for answer in answers
        ],
        flags=[OptionOut(id=flag, label=FLAG_LABELS[flag]) for flag in flags],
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


def create(
    db: Session,
    athlete: Athlete,
    payload: SorenessIn,
    kb: KnowledgeBase,
    *,
    now: datetime | None = None,
) -> SorenessCreateResponse:
    """Store one entry and return it with its area's guidance as of its date (`guidance`) and
    as of today in the athlete's timezone (`guidance_today`; differs for a back-filled entry).

    `region_id`, when sent, must be a knowledge-base body region (422 `unknown_region`);
    `area`, when sent, a body area (422 `unknown_area`); `date` must not be after today in the
    athlete's timezone (422 `date_in_future`). The schema requires at least one of the two.
    """
    if payload.region_id is not None and payload.region_id not in kb.body_regions:
        raise errors.unknown_region()
    if payload.area is not None and payload.area not in kb.body_areas:
        raise errors.unknown_area()
    today = today_in_timezone(athlete.timezone, now if now is not None else utcnow())
    if payload.date > today:
        raise errors.date_in_future()
    entry = SorenessEntry(
        athlete_id=athlete.id,
        date=payload.date,
        region_id=payload.region_id,
        area=payload.area,
        side=payload.side,
        severity=payload.severity,
        kind=payload.kind,
        participation=payload.participation,
        flags=list(payload.flags) or None,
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
    earliest = min(window_start(entry.date, LOOKBACK_DAYS), window_start(today, LOOKBACK_DAYS))
    key = area_key(entry, kb)
    pool = [row for row in fetch_entries(db, athlete, earliest, today) if area_key(row, kb) == key]
    out = to_out(entry, kb, evaluate_guidance(pool, entry.date))
    return SorenessCreateResponse(**out.model_dump(), guidance_today=evaluate_guidance(pool, today))


def get_range(
    db: Session, athlete: Athlete, start: date, end: date, kb: KnowledgeBase
) -> SorenessRangeResponse:
    """Entries in `start..end` (at most `MAX_RANGE_DAYS` days, else 422 `invalid_range`), each
    with its area's guidance as of its own date, plus the guidance as of `end` per area and
    side (`guidance_by_area`) and, for older clients, per region (`guidance_by_region`), for
    everything with an entry in the range or in the `LOOKBACK_DAYS` days ending on `end`."""
    check_range(start, end, MAX_RANGE_DAYS)
    pool = fetch_entries(db, athlete, window_start(start, LOOKBACK_DAYS), end)
    groups = _grouped(pool, kb)
    items = [
        to_out(entry, kb, evaluate_guidance(groups[area_key(entry, kb)], entry.date))
        for entry in pool
        if start <= entry.date <= end
    ]
    shown_from = min(start, window_start(end, LOOKBACK_DAYS))
    shown = [entry for entry in pool if entry.date >= shown_from]
    by_area = guidance_by_area(shown, end, kb)
    logger.info(
        "soreness range athlete_id=%s start=%s end=%s entries=%d areas=%d",
        athlete.id,
        start.isoformat(),
        end.isoformat(),
        len(items),
        len(by_area),
    )
    return SorenessRangeResponse(
        items=items,
        start=start,
        end=end,
        guidance_by_area=by_area,
        guidance_by_region=guidance_by_region(shown, end, kb),
    )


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
