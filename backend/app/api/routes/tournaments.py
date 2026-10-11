"""Tournament endpoints with the deterministic pre-tournament brief (docs/API.md "Tournaments
and brief"; AC4.3).

Every handler depends on `CurrentAthlete` first (401 before anything else runs); the service
filters every query by that athlete (another athlete's tournament is a 404, never a 403). The
brief is computed from stored rows: no AI text, no advice. Data category `matches`.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentAthlete, DbDep, KnowledgeBaseDep
from app.api.errors import error_responses
from app.schemas.tennis import (
    TournamentDetail,
    TournamentIn,
    TournamentListResponse,
    TournamentOut,
    TournamentPatch,
)
from app.services import tournaments as tournament_service

router = APIRouter(prefix="/api/v1/tournaments", tags=["tournaments"])


@router.post("", status_code=201, response_model=TournamentOut, responses=error_responses(401, 422))
def create_tournament(payload: TournamentIn, athlete: CurrentAthlete, db: DbDep) -> TournamentOut:
    return tournament_service.create(db, athlete, payload)


@router.get("", response_model=TournamentListResponse, responses=error_responses(401))
def list_tournaments(
    athlete: CurrentAthlete,
    db: DbDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TournamentListResponse:
    """Own tournaments, newest `start_date` first."""
    return tournament_service.list_tournaments(db, athlete, limit=limit, offset=offset)


@router.get(
    "/{tournament_id}", response_model=TournamentDetail, responses=error_responses(401, 404)
)
def get_tournament(
    tournament_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, kb: KnowledgeBaseDep
) -> TournamentDetail:
    """The tournament with its matches, its sessions and the pre-tournament brief (counts,
    estimated session-RPE load in AU with confidence and source, minutes per surface)."""
    return tournament_service.get_detail(db, athlete, tournament_id, kb)


@router.patch(
    "/{tournament_id}", response_model=TournamentOut, responses=error_responses(401, 404, 422)
)
def patch_tournament(
    tournament_id: uuid.UUID, payload: TournamentPatch, athlete: CurrentAthlete, db: DbDep
) -> TournamentOut:
    """Only keys present are applied; merged dates out of order or longer than 31 days ->
    `422 invalid_range`."""
    return tournament_service.patch(db, athlete, tournament_id, payload)


@router.delete(
    "/{tournament_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_tournament(tournament_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Delete the tournament; its matches stay with their sessions, unlinked."""
    tournament_service.delete(db, athlete, tournament_id)
