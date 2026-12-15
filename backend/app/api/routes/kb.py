"""Knowledge-base endpoints (docs/API.md "GET /kb/activities", "GET /kb/structures").

Read-only, static per deployment, but auth-required like every other `/api/v1` resource: the
list feeds the "help us understand this drill" picker, and there is no reason to serve it to
anonymous callers.
"""

from fastapi import APIRouter

from app.api.deps import CurrentAthlete, KnowledgeBaseDep
from app.api.errors import error_responses
from app.schemas.load import KBActivitiesResponse, KBStructuresResponse
from app.services import load as load_service

router = APIRouter(prefix="/api/v1/kb", tags=["kb"])


@router.get("/activities", response_model=KBActivitiesResponse, responses=error_responses(401))
def list_kb_activities(_athlete: CurrentAthlete, kb: KnowledgeBaseDep) -> KBActivitiesResponse:
    """Every knowledge-base activity (`id`, `name`, `sport`, `kind`, `base_unit`), sorted by
    name then id, with the knowledge-base version."""
    return load_service.list_kb_activities(kb)


@router.get("/structures", response_model=KBStructuresResponse, responses=error_responses(401))
def list_kb_structures(_athlete: CurrentAthlete, kb: KnowledgeBaseDep) -> KBStructuresResponse:
    """Every muscle, tendon, fascia and ligament of the knowledge base (`id`, `name`, `kind`,
    `region_id`), in knowledge-base order, with the knowledge-base version. Names for the
    `structures` rows of `GET /load/weekly`."""
    return load_service.list_kb_structures(kb)
