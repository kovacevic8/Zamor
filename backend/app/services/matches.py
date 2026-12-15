"""Matches played in a session (docs/API.md "Matches", docs/DATA_MODEL.md "Phase 4"; AC4.2).

Every query is filtered by the calling athlete's id; a session, match or tournament owned by
someone else is indistinguishable from a missing one (404, never 403). A match is the athlete's
own report: no load number is computed from it and the session's load estimate is unchanged.
Log lines carry ids and counts only, never the score, the opponent level or the rating.
"""

import logging
import uuid
from collections.abc import Iterable
from datetime import date

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import errors
from app.db.base import utcnow
from app.db.models import Athlete, Match, Tournament, TrainingSession
from app.schemas.common import Surface
from app.schemas.tennis import (
    MAX_MATCHES_PER_SESSION,
    MatchCreate,
    MatchDetail,
    MatchFormat,
    MatchIn,
    MatchOut,
    MatchPatch,
    MatchResult,
    RetiredBy,
)

logger = logging.getLogger(__name__)


def check_tournaments_owned(
    db: Session, athlete: Athlete, tournament_ids: Iterable[uuid.UUID | None]
) -> None:
    """404 unless every non-null id is one of the athlete's tournaments."""
    wanted = {tid for tid in tournament_ids if tid is not None}
    if not wanted:
        return
    found = set(
        db.scalars(
            select(Tournament.id).where(
                Tournament.id.in_(wanted), Tournament.athlete_id == athlete.id
            )
        )
    )
    if found != wanted:
        raise errors.not_found()


def match_row(
    athlete: Athlete, match: MatchIn, position: int, detail: MatchDetail | None = None
) -> Match:
    """A new (unsaved) row for `match` at `position`; ownership of `tournament_id` is the
    caller's check (`check_tournaments_owned`). The hand-entered `format`, `games_played` and
    `doubles` (migration 0030) come from `detail` when given, else from a `MatchCreate`."""
    extra: MatchDetail | MatchCreate | None = (
        detail if detail is not None else (match if isinstance(match, MatchCreate) else None)
    )
    return Match(
        format=extra.format.value if extra is not None and extra.format is not None else None,
        games_played=extra.games_played if extra is not None else None,
        doubles=extra.doubles if extra is not None else None,
        athlete_id=athlete.id,
        position=position,
        score=match.score,
        result=match.result.value,
        retired_by=match.retired_by.value if match.retired_by is not None else None,
        opponent_level=match.opponent_level,
        surface=match.surface.value if match.surface is not None else None,
        self_rating=match.self_rating,
        tournament_id=match.tournament_id,
    )


def to_out(match: Match, session_date: date) -> MatchOut:
    return MatchOut(
        id=match.id,
        session_id=match.session_id,
        session_date=session_date,
        position=match.position,
        score=match.score,
        result=MatchResult(match.result),
        retired_by=RetiredBy(match.retired_by) if match.retired_by is not None else None,
        opponent_level=match.opponent_level,
        surface=Surface(match.surface) if match.surface is not None else None,
        self_rating=match.self_rating,
        tournament_id=match.tournament_id,
        format=MatchFormat(match.format) if match.format is not None else None,
        games_played=match.games_played,
        doubles=match.doubles,
        created_at=match.created_at,
        updated_at=match.updated_at,
    )


def _owned_session(db: Session, athlete: Athlete, session_id: uuid.UUID) -> TrainingSession:
    session = db.scalar(
        select(TrainingSession).where(
            TrainingSession.id == session_id, TrainingSession.athlete_id == athlete.id
        )
    )
    if session is None:
        raise errors.not_found()
    return session


def _owned_match(db: Session, athlete: Athlete, match_id: uuid.UUID) -> tuple[Match, date]:
    row = db.execute(
        select(Match, TrainingSession.session_date)
        .join(TrainingSession, TrainingSession.id == Match.session_id)
        .where(
            Match.id == match_id,
            Match.athlete_id == athlete.id,
            TrainingSession.athlete_id == athlete.id,
        )
    ).first()
    if row is None:
        raise errors.not_found()
    return row[0], row[1]


def create(db: Session, athlete: Athlete, session_id: uuid.UUID, payload: MatchIn) -> MatchOut:
    """Append a match to the session (`position` = after the last one). At most
    `MAX_MATCHES_PER_SESSION` per session (`422 too_many_matches`). The API passes a
    `MatchCreate`, which may carry the hand-entered match detail of migration 0030."""
    session = _owned_session(db, athlete, session_id)
    check_tournaments_owned(db, athlete, [payload.tournament_id])
    count, last = db.execute(
        select(func.count(Match.id), func.max(Match.position)).where(Match.session_id == session.id)
    ).one()
    if count >= MAX_MATCHES_PER_SESSION:
        raise errors.too_many_matches(MAX_MATCHES_PER_SESSION)
    match = match_row(athlete, payload, 0 if last is None else int(last) + 1)
    match.session_id = session.id
    db.add(match)
    db.commit()
    logger.info(
        "match created athlete_id=%s session_id=%s match_id=%s", athlete.id, session.id, match.id
    )
    return to_out(match, session.session_date)


def patch(db: Session, athlete: Athlete, match_id: uuid.UUID, payload: MatchPatch) -> MatchOut:
    """Apply the keys present in `payload` (an explicit null clears a nullable field). The
    merged match is re-validated through `MatchIn` (`w/o` <-> `walkover`, `retired_by` only with
    result `retired` or a score ending in `ret`); a violation is
    `422 invalid_match` and nothing is stored. Changing `tournament_id` needs an owned
    tournament (else 404)."""
    match, session_date = _owned_match(db, athlete, match_id)
    fields = payload.model_fields_set
    if "tournament_id" in fields:
        check_tournaments_owned(db, athlete, [payload.tournament_id])
    merged = {
        "score": payload.score if "score" in fields else match.score,
        "result": payload.result if "result" in fields else MatchResult(match.result),
        "retired_by": (
            payload.retired_by
            if "retired_by" in fields
            else (RetiredBy(match.retired_by) if match.retired_by else None)
        ),
        "opponent_level": (
            payload.opponent_level if "opponent_level" in fields else match.opponent_level
        ),
        "surface": (
            payload.surface
            if "surface" in fields
            else (Surface(match.surface) if match.surface else None)
        ),
        "self_rating": payload.self_rating if "self_rating" in fields else match.self_rating,
        "tournament_id": payload.tournament_id
        if "tournament_id" in fields
        else match.tournament_id,
    }
    try:
        valid = MatchIn.model_validate(merged)
    except ValidationError as exc:
        raise errors.invalid_match(_first_message(exc)) from None
    match.score = valid.score
    match.result = valid.result.value
    match.retired_by = valid.retired_by.value if valid.retired_by is not None else None
    match.opponent_level = valid.opponent_level
    match.surface = valid.surface.value if valid.surface is not None else None
    match.self_rating = valid.self_rating
    match.tournament_id = valid.tournament_id
    if "format" in fields:
        match.format = payload.format.value if payload.format is not None else None
    if "games_played" in fields:
        match.games_played = payload.games_played
    if "doubles" in fields:
        match.doubles = payload.doubles
    match.updated_at = utcnow()
    db.commit()
    logger.info(
        "match patched athlete_id=%s match_id=%s fields=%s",
        athlete.id,
        match.id,
        ",".join(sorted(fields)),
    )
    return to_out(match, session_date)


def _first_message(exc: ValidationError) -> str:
    for error in exc.errors():
        return str(error.get("msg", "invalid match")).removeprefix("Value error, ")
    return "invalid match"


def delete(db: Session, athlete: Athlete, match_id: uuid.UUID) -> None:
    match, _ = _owned_match(db, athlete, match_id)
    db.delete(match)
    db.commit()
    logger.info("match deleted athlete_id=%s match_id=%s", athlete.id, match_id)
