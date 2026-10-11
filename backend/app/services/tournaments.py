"""Tournaments and the deterministic pre-tournament brief (docs/API.md "Tournaments and brief",
docs/DATA_MODEL.md "Phase 4"; AC4.3).

A tournament groups the athlete's sessions by date (`start_date..end_date`) and matches by
`matches.tournament_id`, plus unlinked matches of sessions dated in the range. The brief is
built from stored rows only: session and match counts, the estimated session-RPE load summed by
the load engine (`app.load_engine.aggregate.daily_series`) from the stored per-session
estimates, tennis minutes per surface and the previous tournament's result counts. No AI text,
no advice (Phase 4 decision 4). Every query is filtered by the calling athlete's id (another
athlete's tournament is a 404, never a 403). Log lines carry ids and counts only.
"""

import logging
import uuid
from collections import Counter
from collections.abc import Sequence
from datetime import date, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api import errors
from app.db.base import utcnow
from app.db.models import Athlete, Match, Tournament, TrainingSession
from app.knowledge.models import KnowledgeBase
from app.load_engine.aggregate import (
    SOURCE_CERTAINTY_ORDER,
    daily_series,
    session_estimate_confidence,
)
from app.schemas.common import Sport, Surface
from app.schemas.load import RegionalLoadResult, SessionLoadInput
from app.schemas.tennis import (
    MAX_TOURNAMENT_DAYS,
    BriefWindow,
    MatchOut,
    MatchResult,
    PreviousTournament,
    ResultCounts,
    TournamentBrief,
    TournamentDetail,
    TournamentIn,
    TournamentListResponse,
    TournamentOut,
    TournamentPatch,
    TournamentSessionRef,
)
from app.services import load as load_service
from app.services import matches as match_service
from app.services.auth import today_in_timezone
from app.services.sessions import logged_minutes

logger = logging.getLogger(__name__)

SHORT_WINDOW_DAYS = 7
LONG_WINDOW_DAYS = 28


# --- CRUD ------------------------------------------------------------------------------------


def _owned(db: Session, athlete: Athlete, tournament_id: uuid.UUID) -> Tournament:
    tournament = db.scalar(
        select(Tournament).where(
            Tournament.id == tournament_id, Tournament.athlete_id == athlete.id
        )
    )
    if tournament is None:
        raise errors.not_found()
    return tournament


def to_out(tournament: Tournament) -> TournamentOut:
    return TournamentOut(
        id=tournament.id,
        name=tournament.name,
        start_date=tournament.start_date,
        end_date=tournament.end_date,
        surface=Surface(tournament.surface) if tournament.surface is not None else None,
        location=tournament.location,
        created_at=tournament.created_at,
        updated_at=tournament.updated_at,
    )


def create(db: Session, athlete: Athlete, payload: TournamentIn) -> TournamentOut:
    tournament = Tournament(
        athlete_id=athlete.id,
        name=payload.name,
        start_date=payload.start_date,
        end_date=payload.end_date,
        surface=payload.surface.value if payload.surface is not None else None,
        location=payload.location,
    )
    db.add(tournament)
    db.commit()
    logger.info("tournament created athlete_id=%s tournament_id=%s", athlete.id, tournament.id)
    return to_out(tournament)


def list_tournaments(
    db: Session, athlete: Athlete, *, limit: int, offset: int
) -> TournamentListResponse:
    base = select(Tournament).where(Tournament.athlete_id == athlete.id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.order_by(Tournament.start_date.desc(), Tournament.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return TournamentListResponse(
        items=[to_out(row) for row in rows], total=total, limit=limit, offset=offset
    )


def patch(
    db: Session, athlete: Athlete, tournament_id: uuid.UUID, payload: TournamentPatch
) -> TournamentOut:
    """Apply the keys present; merged dates outside the rule -> `422 invalid_range`."""
    tournament = _owned(db, athlete, tournament_id)
    fields = payload.model_fields_set
    start = payload.start_date or tournament.start_date  # the DTO refuses explicit nulls
    end = payload.end_date or tournament.end_date
    if end < start or (end - start).days > MAX_TOURNAMENT_DAYS:
        raise errors.invalid_range(MAX_TOURNAMENT_DAYS)
    tournament.start_date, tournament.end_date = start, end
    if "name" in fields and payload.name is not None:
        tournament.name = payload.name
    if "surface" in fields:
        tournament.surface = payload.surface.value if payload.surface is not None else None
    if "location" in fields:
        tournament.location = payload.location
    tournament.updated_at = utcnow()
    db.commit()
    logger.info(
        "tournament patched athlete_id=%s tournament_id=%s fields=%s",
        athlete.id,
        tournament.id,
        ",".join(sorted(fields)),
    )
    return to_out(tournament)


def delete(db: Session, athlete: Athlete, tournament_id: uuid.UUID) -> None:
    """Delete the tournament; its matches stay with their sessions, unlinked (SET NULL)."""
    tournament = _owned(db, athlete, tournament_id)
    db.delete(tournament)
    db.commit()
    logger.info("tournament deleted athlete_id=%s tournament_id=%s", athlete.id, tournament_id)


# --- detail ----------------------------------------------------------------------------------


def _sessions_between(
    db: Session, athlete: Athlete, first: date, last: date
) -> list[TrainingSession]:
    return list(
        db.scalars(
            select(TrainingSession)
            .where(
                TrainingSession.athlete_id == athlete.id,
                TrainingSession.session_date >= first,
                TrainingSession.session_date <= last,
            )
            .options(
                selectinload(TrainingSession.activities),
                selectinload(TrainingSession.matches),
                selectinload(TrainingSession.load_estimate),
            )
            .order_by(TrainingSession.session_date, TrainingSession.created_at, TrainingSession.id)
        )
    )


def tournament_matches(
    db: Session, athlete: Athlete, tournament: Tournament
) -> list[tuple[Match, date]]:
    """Matches linked to the tournament, plus unlinked matches of sessions dated within its
    range; by session date, session creation, session id, then position."""
    rows = db.execute(
        select(Match, TrainingSession.session_date)
        .join(TrainingSession, TrainingSession.id == Match.session_id)
        .where(
            Match.athlete_id == athlete.id,
            TrainingSession.athlete_id == athlete.id,
            or_(
                Match.tournament_id == tournament.id,
                (
                    Match.tournament_id.is_(None)
                    & (TrainingSession.session_date >= tournament.start_date)
                    & (TrainingSession.session_date <= tournament.end_date)
                ),
            ),
        )
        .order_by(
            TrainingSession.session_date,
            TrainingSession.created_at,
            TrainingSession.id,
            Match.position,
        )
    ).all()
    return [(row[0], row[1]) for row in rows]


def get_detail(
    db: Session,
    athlete: Athlete,
    tournament_id: uuid.UUID,
    kb: KnowledgeBase,
    *,
    now: datetime | None = None,
) -> TournamentDetail:
    tournament = _owned(db, athlete, tournament_id)
    matches: list[MatchOut] = [
        match_service.to_out(match, day)
        for match, day in tournament_matches(db, athlete, tournament)
    ]
    sessions = _sessions_between(db, athlete, tournament.start_date, tournament.end_date)
    brief = build_brief(db, athlete, tournament, kb, now=now)
    detail = TournamentDetail(
        **to_out(tournament).model_dump(),
        matches=matches,
        sessions=[
            TournamentSessionRef(
                id=session.id,
                session_date=session.session_date,
                sport=Sport(session.sport),
                duration_min=session.duration_min,
                session_rpe=session.session_rpe,
                surface=Surface(session.surface) if session.surface is not None else None,
                match_count=len(session.matches),
            )
            for session in sessions
        ],
        brief=brief,
    )
    logger.info(
        "tournament read athlete_id=%s tournament_id=%s sessions=%d matches=%d",
        athlete.id,
        tournament.id,
        len(detail.sessions),
        len(detail.matches),
    )
    return detail


# --- brief -----------------------------------------------------------------------------------


def _load_inputs(
    db: Session, sessions: Sequence[TrainingSession], kb: KnowledgeBase
) -> list[SessionLoadInput]:
    """The sessions' stored estimates as engine inputs (a missing row is computed and stored
    first, as `GET /load/weekly` does; a stale row is used as is and counted)."""
    inputs: list[SessionLoadInput] = []
    for session in sessions:
        row = load_service.ensure_estimate(db, session, kb)
        estimate = load_service.row_to_estimate(row, session.session_date, kb)
        inputs.append(
            SessionLoadInput(
                session_id=session.id,
                session_date=session.session_date,
                sport=Sport(session.sport),
                session_rpe_load=estimate.session_rpe_load,
                regional=estimate.regional,
                confidence=estimate.confidence,
                source=estimate.source,
                stale=estimate.stale,
            )
        )
    return inputs


def _window(
    inputs: Sequence[SessionLoadInput],
    match_counts: dict[uuid.UUID, int],
    first: date,
    last: date,
    kb: KnowledgeBase,
) -> BriefWindow:
    inside = [i for i in inputs if first <= i.session_date <= last]
    exposures = [exposure for i in inside for exposure in i.regional.exposures]
    merged = RegionalLoadResult(
        kb_version=kb.version, exposures=exposures, region_totals={}, unmapped=[]
    )
    return BriefWindow(
        start=first,
        end=last,
        sessions=len(inside),
        sessions_with_load=sum(1 for i in inside if i.session_rpe_load is not None),
        total_session_rpe_load=sum(daily_series(inside, first, last)),
        confidence=session_estimate_confidence(merged),
        source=(
            max((i.source for i in inside), key=SOURCE_CERTAINTY_ORDER.index) if inside else None
        ),
        matches=sum(match_counts.get(i.session_id, 0) for i in inside),
    )


def _result_counts(results: Sequence[str]) -> ResultCounts:
    counts = Counter(results)
    return ResultCounts(**{result.value: counts.get(result.value, 0) for result in MatchResult})


def _previous(db: Session, athlete: Athlete, tournament: Tournament) -> PreviousTournament | None:
    previous = db.scalar(
        select(Tournament)
        .where(
            Tournament.athlete_id == athlete.id,
            Tournament.id != tournament.id,
            Tournament.end_date < tournament.start_date,
        )
        .order_by(
            Tournament.end_date.desc(), Tournament.start_date.desc(), Tournament.created_at.desc()
        )
        .limit(1)
    )
    if previous is None:
        return None
    matches = tournament_matches(db, athlete, previous)
    return PreviousTournament(
        id=previous.id,
        name=previous.name,
        start_date=previous.start_date,
        end_date=previous.end_date,
        matches=len(matches),
        result_summary=_result_counts([match.result for match, _ in matches]),
    )


def _days_before(day: date, days: int) -> date:
    """`day - days`, clamped to `date.min`."""
    try:
        return day - timedelta(days=days)
    except OverflowError:
        return date.min


def build_brief(
    db: Session,
    athlete: Athlete,
    tournament: Tournament,
    kb: KnowledgeBase,
    *,
    now: datetime | None = None,
) -> TournamentBrief:
    """The pre-tournament brief: the 7 and 28 days ending `as_of` (the day before the start,
    or today when that is earlier)."""
    today = today_in_timezone(athlete.timezone, now if now is not None else utcnow())
    as_of = min(today, _days_before(tournament.start_date, 1))
    long_first = _days_before(as_of, LONG_WINDOW_DAYS - 1)
    short_first = _days_before(as_of, SHORT_WINDOW_DAYS - 1)

    sessions = _sessions_between(db, athlete, long_first, as_of)
    inputs = _load_inputs(db, sessions, kb)
    match_counts = {session.id: len(session.matches) for session in sessions}

    exposure: dict[str, float] = {}
    on_surface = 0
    for session in sessions:
        if session.sport == Sport.TENNIS.value and session.surface is not None:
            exposure[session.surface] = exposure.get(session.surface, 0.0) + logged_minutes(session)
        for match in session.matches:
            if (match.surface or session.surface) == tournament.surface:
                on_surface += 1

    return TournamentBrief(
        today=today,
        as_of=as_of,
        days_until_start=(tournament.start_date - today).days,
        last_7_days=_window(inputs, match_counts, short_first, as_of, kb),
        last_28_days=_window(inputs, match_counts, long_first, as_of, kb),
        surface_exposure_28d=dict(sorted(exposure.items())),
        matches_on_this_surface_28d=on_surface if tournament.surface is not None else None,
        previous_tournament=_previous(db, athlete, tournament),
        stale_estimates=sum(1 for i in inputs if i.stale),
    )
