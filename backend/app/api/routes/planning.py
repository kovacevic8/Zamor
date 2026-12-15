"""Planning endpoints (docs/API.md "Planning (Phase 5)").

Every handler depends on the cookie first (`CurrentUser` / `CurrentAthlete`: 401 before anything
else runs). Coach-side routes act through `app.core.permissions` (`authorize_proposal`,
`authorize`): a missing, pending, revoked or expired grant, another category, or a minor's grant
without an active guardian's approval is a 404 identical to an unknown id, never a 403. Athlete
-side routes act on the caller's own planned sessions only. Plans are structure only and a
proposal's title comes from a fixed list; there is no free-text field between accounts (AC5.6).
"""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.ai_estimates import RunsAiEstimates
from app.api.deps import (
    CurrentAthlete,
    CurrentUser,
    DbDep,
    KnowledgeBaseDep,
    NowDep,
    VerifiedUser,
)
from app.api.errors import error_responses
from app.schemas.load import PlannedVsActual
from app.schemas.planning import (
    GroupPlanCreate,
    GroupPlanListResponse,
    GroupPlanOut,
    PlanAcceptRequest,
    PlanAcceptResponse,
    PlanCreate,
    PlannedSessionListResponse,
    PlannedSessionOut,
)
from app.services import planning as planning_service

router = APIRouter(prefix="/api/v1/planning", tags=["planning"])

RangeDate = Annotated[dt.date, Query(description="YYYY-MM-DD, inclusive.")]


# --- coach: group proposals -------------------------------------------------------------------


@router.post(
    "/groups",
    status_code=201,
    response_model=GroupPlanOut,
    responses=error_responses(401, 403, 404, 422),
)
def create_group(
    payload: GroupPlanCreate, user: VerifiedUser, db: DbDep, kb: KnowledgeBaseDep, now: NowDep
) -> GroupPlanOut:
    """Propose a planned session to athletes who grant the caller `training` (for minors:
    guardian-approved). One proposal per athlete; any athlete without such a grant makes the
    whole request a 404 and nothing is created. Structure only: activity names become the
    knowledge-base names; the title is one of the fixed proposal titles (422 otherwise, the value
    is never echoed). A minor's active guardians can read every proposal sent to them. Needs a
    confirmed email (`403 email_not_verified`)."""
    return planning_service.create_group(db, user, payload, kb, now)


@router.get("/groups", response_model=GroupPlanListResponse, responses=error_responses(401))
def list_groups(user: CurrentUser, db: DbDep, now: NowDep) -> GroupPlanListResponse:
    """The caller's group proposals. A recipient's name and status are shown only while that
    athlete grants the caller `training` (each view is logged for the athlete)."""
    return planning_service.list_groups(db, user, now)


@router.post(
    "/groups/{group_id}/withdraw",
    response_model=GroupPlanOut,
    responses=error_responses(401, 404),
)
def withdraw_group(group_id: uuid.UUID, user: CurrentUser, db: DbDep, now: NowDep) -> GroupPlanOut:
    """Withdraw the caller's group: open proposals become `withdrawn`. Idempotent."""
    return planning_service.withdraw_group(db, user, group_id, now)


# --- athlete: own plans and proposals ---------------------------------------------------------


@router.post(
    "/plans",
    status_code=201,
    response_model=PlannedSessionOut,
    responses=error_responses(401, 422),
)
def create_plan(
    payload: PlanCreate, athlete: CurrentAthlete, db: DbDep, kb: KnowledgeBaseDep, now: NowDep
) -> PlannedSessionOut:
    """Add a planned session to the caller's own plan (structure only, as for proposals; the
    title must pass the language checker: 422 `invalid_plan`)."""
    return planning_service.create_own_plan(db, athlete, payload, kb, now)


@router.get(
    "/plans",
    response_model=PlannedSessionListResponse,
    responses=error_responses(401, 422),
)
def list_plans(
    athlete: CurrentAthlete, db: DbDep, now: NowDep, start: RangeDate, end: RangeDate
) -> PlannedSessionListResponse:
    """The caller's planned sessions dated `start..end` (at most 92 days): own plans and
    proposals, any status."""
    return planning_service.list_plans(db, athlete, start, end, now)


@router.get(
    "/proposals",
    response_model=PlannedSessionListResponse,
    responses=error_responses(401),
)
def list_proposals(athlete: CurrentAthlete, db: DbDep, now: NowDep) -> PlannedSessionListResponse:
    """Open proposals to the caller from accounts that still have access."""
    return planning_service.list_proposals(db, athlete, now)


@router.post(
    "/proposals/{plan_id}/accept",
    status_code=201,
    response_model=PlanAcceptResponse,
    responses=error_responses(401, 404, 409, 422),
    dependencies=[RunsAiEstimates],
)
def accept_plan(
    plan_id: uuid.UUID,
    payload: PlanAcceptRequest,
    athlete: CurrentAthlete,
    db: DbDep,
    now: NowDep,
) -> PlanAcceptResponse:
    """Log an open planned session (own plan or proposal) as the caller's own session, as
    planned or with adjustments. The estimate is computed as for any logged session."""
    return planning_service.accept(db, athlete, plan_id, payload, now)


@router.post(
    "/proposals/{plan_id}/decline",
    response_model=PlannedSessionOut,
    responses=error_responses(401, 404, 409),
)
def decline_plan(
    plan_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, now: NowDep
) -> PlannedSessionOut:
    """Decline an open planned session (own plan or proposal)."""
    return planning_service.decline(db, athlete, plan_id, now)


@router.get(
    "/proposals/{plan_id}/comparison",
    response_model=PlannedVsActual,
    responses=error_responses(401, 404),
)
def plan_comparison(
    plan_id: uuid.UUID, user: CurrentUser, db: DbDep, kb: KnowledgeBaseDep, now: NowDep
) -> PlannedVsActual:
    """Planned vs actual of an accepted planned session: for its athlete, and for the coach who
    proposed it through a `load` grant (logged). Estimates, not a judgement of compliance."""
    return planning_service.comparison(db, user, plan_id, kb, now)
