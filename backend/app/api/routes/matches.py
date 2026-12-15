"""Match endpoints (docs/API.md "Matches"; AC4.2).

Every handler depends on `CurrentAthlete` first (401 before any validation or service runs);
the service filters every query by that athlete, so another athlete's session, match or
tournament is a 404, never a 403. Data category `matches` (`app.core.sharing`): private by
default.
"""

import uuid

from fastapi import APIRouter, Response

from app.api.deps import CurrentAthlete, DbDep
from app.api.errors import error_responses
from app.schemas.tennis import MatchCreate, MatchOut, MatchPatch
from app.services import matches as match_service

router = APIRouter(prefix="/api/v1", tags=["matches"])


@router.post(
    "/sessions/{session_id}/matches",
    status_code=201,
    response_model=MatchOut,
    responses=error_responses(401, 404, 422),
)
def create_match(
    session_id: uuid.UUID, payload: MatchCreate, athlete: CurrentAthlete, db: DbDep
) -> MatchOut:
    """Add a match to one of the athlete's sessions (after its last match; at most 10 per
    session, else `422 too_many_matches`). A `tournament_id` must be the athlete's own."""
    return match_service.create(db, athlete, session_id, payload)


@router.patch(
    "/matches/{match_id}", response_model=MatchOut, responses=error_responses(401, 404, 422)
)
def patch_match(
    match_id: uuid.UUID, payload: MatchPatch, athlete: CurrentAthlete, db: DbDep
) -> MatchOut:
    """Correct a match: only keys present are applied; an explicit null clears a nullable
    field. The merged match is re-validated (`422 invalid_match`)."""
    return match_service.patch(db, athlete, match_id, payload)


@router.delete(
    "/matches/{match_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_match(match_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Delete one match. Unknown or not owned -> 404."""
    match_service.delete(db, athlete, match_id)
