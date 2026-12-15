"""Grantee-side reads of another athlete's data (docs/API.md "Shared reads").

Every read goes through `app.core.permissions.authorize` (404 on any denial, an `access_log`
row on every allowed non-owner read) and then reuses the owner's own services with the owner's
athlete row, so a shared number is computed exactly as the owner sees it. The access-log row is
committed together with the read; a read that fails (e.g. a 422 on its range) commits nothing.

Free text never leaves through a grant in Phase 5 (it belongs to the `journal` category, which
is not shareable yet): session payloads drop `notes`, `original_text`, the parse run and the
correction history; wellness and soreness `note` are null; a match's `opponent_level` (which can
name a third party, possibly a minor) is null. A `training` grant does not reveal matches. The
weekly load payload replaces each unmapped activity's athlete-written `name_raw` with the
neutral `UNRECOGNISED_ACTIVITY` (a `load` grant must not carry the athlete's own words; the
reason code and session reference stay). Shared session activities likewise carry no athlete or
parser text: `name_raw` becomes the knowledge-base name of a mapped activity (else
`UNRECOGNISED_ACTIVITY`) and `assumptions` is empty. Structured fields that can hold words go
through `app.core.redaction` (Phase 5 T5): a `canonical_id` that is not in the current knowledge
base is null, `count_unit` is kept only when it is an allowed unit (else "count"), and every
weekly `unmapped[].reason` is the fixed text of its `reason_code` (the engine's text quotes the
id). Owners see their own data unchanged through their own endpoints.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.permissions import (
    active_guardian_ids,
    authorize,
    grant_allows,
    is_minor_at,
    owner_or_404,
    team_scope_active,
)
from app.core.redaction import allowed_count_unit, known_canonical_id, unmapped_reason_text
from app.core.sharing import DataCategory
from app.db.models import Activity, Athlete, Grant, Match, TrainingSession, User
from app.knowledge.models import KnowledgeBase
from app.schemas.common import Source, Sport, Surface
from app.schemas.load import WeeklySummary
from app.schemas.session import ActivityOut
from app.schemas.sharing import (
    GrantRole,
    SharedAthleteOut,
    SharedAthletesResponse,
    SharedMatchListResponse,
    SharedSessionListResponse,
    SharedSessionOut,
)
from app.schemas.soreness import SorenessRangeResponse
from app.schemas.tennis import HumidityBand, TemperatureBand
from app.schemas.wellness import WellnessRangeResponse
from app.services import load as load_service
from app.services import matches as match_service
from app.services import soreness as soreness_service
from app.services import wellness as wellness_service
from app.services.guardian import is_active_guardian_of
from app.services.sharing import known_categories

PREFIX = "/api/v1/shared/athletes/{athlete_id}"
ENDPOINT_SESSIONS = f"{PREFIX}/sessions"
ENDPOINT_WEEKLY = f"{PREFIX}/load/weekly"
ENDPOINT_WELLNESS = f"{PREFIX}/wellness"
ENDPOINT_SORENESS = f"{PREFIX}/soreness"
ENDPOINT_MATCHES = f"{PREFIX}/matches"

UNRECOGNISED_ACTIVITY = "Unrecognised activity"
"""Replaces `unmapped[].name_raw` (the athlete's own words) in shared load payloads."""


def without_unmapped_names(summary: WeeklySummary) -> WeeklySummary:
    """`summary` with every `unmapped[].name_raw` replaced by `UNRECOGNISED_ACTIVITY` and every
    `unmapped[].reason` by the fixed text of its `reason_code`. The numbers, reason codes and
    session references are unchanged."""
    return summary.model_copy(
        update={
            "unmapped": [
                item.model_copy(
                    update={
                        "name_raw": UNRECOGNISED_ACTIVITY,
                        "reason": unmapped_reason_text(item.reason_code),
                    }
                )
                for item in summary.unmapped
            ]
        }
    )


def _gate(
    db: Session,
    viewer: User,
    athlete_id: uuid.UUID,
    category: DataCategory,
    endpoint: str,
    now: datetime,
) -> Athlete:
    owner = owner_or_404(db, athlete_id)
    authorize(db, viewer, owner, category, now=now, endpoint=endpoint)
    return owner


# --- who shared with me ---------------------------------------------------------------------


def shared_athletes(db: Session, viewer: User, now: datetime) -> SharedAthletesResponse:
    """Athletes with a grant to the caller that is effective right now (pending, revoked,
    expired and unbacked minor grants are not listed). `is_minor` only for their guardian."""
    grants = db.scalars(
        select(Grant)
        .where(Grant.grantee_user_id == viewer.id, Grant.status == "active")
        .order_by(Grant.created_at, Grant.id)
    ).all()
    items: list[SharedAthleteOut] = []
    for grant in grants:
        owner = db.get(Athlete, grant.owner_athlete_id)
        if owner is None or owner.user_id == viewer.id:
            continue
        guardians = active_guardian_ids(db, owner, now)
        categories = [
            category
            for category in known_categories(grant.categories)
            if grant_allows(grant, owner, category, now, guardians)
        ]
        if not categories or not team_scope_active(db, grant, owner):
            continue
        is_guardian = is_active_guardian_of(db, viewer, owner, now)
        items.append(
            SharedAthleteOut(
                athlete_id=owner.id,
                display_name=owner.display_name,
                grant_id=grant.id,
                role=GrantRole(grant.role),
                categories=categories,
                ends_at=grant.ends_at,
                is_minor=is_minor_at(owner, now) if is_guardian else None,
                team_id=grant.team_id,
            )
        )
    items.sort(key=lambda item: (item.display_name.lower(), str(item.athlete_id)))
    return SharedAthletesResponse(items=items)


# --- reads ----------------------------------------------------------------------------------


def shared_activity_name(canonical_id: str | None, kb: KnowledgeBase) -> str:
    """What a grantee sees instead of the athlete's `name_raw`: the knowledge-base name when the
    activity is mapped to a known entry, else `UNRECOGNISED_ACTIVITY`."""
    definition = kb.activities.get(canonical_id) if canonical_id is not None else None
    return definition.name if definition is not None else UNRECOGNISED_ACTIVITY


def _shared_activity(activity: Activity, kb: KnowledgeBase) -> ActivityOut:
    """The stored activity without athlete or parser text: `name_raw` replaced
    (`shared_activity_name`), `assumptions` emptied, `canonical_id` null unless it is a known
    knowledge-base entry and `count_unit` restricted to the allowed units."""
    out = ActivityOut.model_validate(activity)
    return out.model_copy(
        update={
            "name_raw": shared_activity_name(out.canonical_id, kb),
            "canonical_id": known_canonical_id(out.canonical_id, kb),
            "count_unit": allowed_count_unit(out.count_unit),
            "assumptions": [],
        }
    )


def _shared_session(session: TrainingSession, kb: KnowledgeBase) -> SharedSessionOut:
    activities = sorted(session.activities, key=lambda activity: activity.position)
    return SharedSessionOut(
        id=session.id,
        session_date=session.session_date,
        sport=Sport(session.sport),
        duration_min=session.duration_min,
        session_rpe=session.session_rpe,
        surface=Surface(session.surface) if session.surface is not None else None,
        activity_count=len(activities),
        overall_confidence=session.overall_confidence,
        source=Source(session.source),
        temperature_band=(
            TemperatureBand(session.temperature_band) if session.temperature_band else None
        ),
        humidity_band=HumidityBand(session.humidity_band) if session.humidity_band else None,
        indoor=session.indoor,
        start_time=session.start_time,
        activities=[_shared_activity(activity, kb) for activity in activities],
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def sessions(
    db: Session,
    viewer: User,
    athlete_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
    kb: KnowledgeBase,
    now: datetime,
) -> SharedSessionListResponse:
    owner = _gate(db, viewer, athlete_id, DataCategory.TRAINING, ENDPOINT_SESSIONS, now)
    base = select(TrainingSession).where(TrainingSession.athlete_id == owner.id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.options(selectinload(TrainingSession.activities))
        .order_by(TrainingSession.session_date.desc(), TrainingSession.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    response = SharedSessionListResponse(
        items=[_shared_session(row, kb) for row in rows], total=total, limit=limit, offset=offset
    )
    db.commit()
    return response


def weekly_load(
    db: Session,
    viewer: User,
    athlete_id: uuid.UUID,
    start: date,
    kb: KnowledgeBase,
    now: datetime,
) -> WeeklySummary:
    owner = _gate(db, viewer, athlete_id, DataCategory.LOAD, ENDPOINT_WEEKLY, now)
    summary = load_service.weekly(db, owner, start, kb)
    if owner.user_id != viewer.id:
        summary = without_unmapped_names(summary)
        # Which activities each session held is `training` data, not `load` (launch final L4).
        summary = summary.model_copy(
            update={
                "sessions": [
                    ref.model_copy(update={"canonical_ids": []}) for ref in summary.sessions
                ]
            }
        )
    db.commit()
    return summary


def wellness(
    db: Session, viewer: User, athlete_id: uuid.UUID, start: date, end: date, now: datetime
) -> WellnessRangeResponse:
    owner = _gate(db, viewer, athlete_id, DataCategory.WELLNESS, ENDPOINT_WELLNESS, now)
    result = wellness_service.get_range(db, owner, start, end)
    result = result.model_copy(
        update={"items": [item.model_copy(update={"note": None}) for item in result.items]}
    )
    db.commit()
    return result


def soreness(
    db: Session,
    viewer: User,
    athlete_id: uuid.UUID,
    start: date,
    end: date,
    kb: KnowledgeBase,
    now: datetime,
) -> SorenessRangeResponse:
    owner = _gate(db, viewer, athlete_id, DataCategory.SORENESS, ENDPOINT_SORENESS, now)
    result = soreness_service.get_range(db, owner, start, end, kb)
    result = result.model_copy(
        update={"items": [item.model_copy(update={"note": None}) for item in result.items]}
    )
    db.commit()
    return result


def matches(
    db: Session,
    viewer: User,
    athlete_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
    now: datetime,
) -> SharedMatchListResponse:
    owner = _gate(db, viewer, athlete_id, DataCategory.MATCHES, ENDPOINT_MATCHES, now)
    base = (
        select(Match, TrainingSession.session_date)
        .join(TrainingSession, TrainingSession.id == Match.session_id)
        .where(Match.athlete_id == owner.id, TrainingSession.athlete_id == owner.id)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(
            TrainingSession.session_date.desc(),
            TrainingSession.created_at.desc(),
            Match.position,
        )
        .limit(limit)
        .offset(offset)
    ).all()
    items = [match_service.to_out(match, session_date) for match, session_date in rows]
    items = [item.model_copy(update={"opponent_level": None}) for item in items]
    response = SharedMatchListResponse(items=items, total=total, limit=limit, offset=offset)
    db.commit()
    return response
