"""Coach exception digest (docs/API.md "Coach digest").

`CurrentUser` first (401 before anything else runs). Only athletes who grant the caller `load`
(minors: with the guardian-approved `digest` option) are included; each included athlete's week
is read through `app.core.permissions.authorize` and logged for that athlete.
"""

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbDep, KnowledgeBaseDep, NowDep
from app.api.errors import error_responses
from app.api.routes.load import WeeklyStart
from app.schemas.planning import CoachDigestResponse
from app.services import planning as planning_service

router = APIRouter(prefix="/api/v1/coach", tags=["coach"])


@router.get("/digest", response_model=CoachDigestResponse, responses=error_responses(401, 422))
def coach_digest(
    user: CurrentUser, db: DbDep, kb: KnowledgeBaseDep, now: NowDep, start: WeeklyStart
) -> CoachDigestResponse:
    """Descriptive observations about each sharing athlete's week relative to their own
    history (fixed templates; never risk, never a ranking)."""
    return planning_service.coach_digest(db, user, start, kb, now)
