"""Recovery metrics and response analyses (docs/API.md "Recovery", "Insights"; Phase 6 AC6.3,
AC6.5). Owner-only: there is no shared read path for either."""

from fastapi import APIRouter, Response

from app.api.deps import CurrentAthlete, DbDep, KnowledgeBaseDep, NowDep
from app.api.errors import error_responses
from app.schemas.imports import SourceApp
from app.schemas.recovery import AssociationsResponse, RecoveryResponse
from app.services import insights as insights_service
from app.services import recovery as recovery_service

router = APIRouter(prefix="/api/v1", tags=["recovery"])


@router.get("/recovery", response_model=RecoveryResponse, responses=error_responses(401))
def get_recovery(athlete: CurrentAthlete, db: DbDep, now: NowDep) -> RecoveryResponse:
    """Resting heart rate, HRV (SDNN from Apple Health, RMSSD from WHOOP / Garmin / Health
    Connect; never mixed) and sleep duration against the athlete's own 28 days."""
    return recovery_service.get_recovery(db, athlete, now)


@router.delete(
    "/recovery", status_code=204, response_class=Response, responses=error_responses(401)
)
def delete_recovery(
    athlete: CurrentAthlete, db: DbDep, source_app: SourceApp | None = None
) -> None:
    """Delete imported recovery values (one source app, or all when omitted)."""
    recovery_service.delete_recovery(db, athlete, source_app)


@router.get(
    "/insights/associations",
    response_model=AssociationsResponse,
    responses=error_responses(401),
)
def get_associations(
    athlete: CurrentAthlete, db: DbDep, kb: KnowledgeBaseDep, now: NowDep
) -> AssociationsResponse:
    """The engine's fixed catalogue of associations in the athlete's own history, each with n."""
    return insights_service.associations(db, athlete, kb, now)
