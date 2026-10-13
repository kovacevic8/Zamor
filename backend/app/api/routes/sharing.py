"""Owner-side sharing endpoints (docs/API.md "Sharing (Phase 5)", "Guardian links",
"Access log").

Every handler depends on `CurrentAthlete` first (401 before anything else runs) and the
service filters every query by that athlete: the caller only ever manages their own grants,
invites, links and access log. Another athlete's grant or link is a 404, never a 403.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentAthlete, DbDep, NowDep, SettingsDep, VerifiedAthlete
from app.api.errors import error_responses
from app.schemas.sharing import (
    AccessLogResponse,
    GrantCreate,
    GrantListResponse,
    GrantOut,
    GrantPatch,
    GuardianInviteCreated,
    GuardianLinkListResponse,
    GuardianLinkOut,
    SharingSummary,
)
from app.services import sharing as sharing_service

router = APIRouter(prefix="/api/v1/sharing", tags=["sharing"])


@router.get("/grants", response_model=GrantListResponse, responses=error_responses(401))
def list_grants(athlete: CurrentAthlete, db: DbDep, now: NowDep) -> GrantListResponse:
    """Every grant the caller made, newest first, with its effective status and
    `needs_review`."""
    return sharing_service.list_grants(db, athlete, now)


@router.post(
    "/grants",
    status_code=201,
    response_model=GrantOut,
    responses=error_responses(401, 403, 409, 422),
)
def create_grant(
    payload: GrantCreate, athlete: VerifiedAthlete, db: DbDep, now: NowDep
) -> GrantOut:
    """Share named categories with one account in one role until `ends_at` (at most 365
    days). Under 18: a coach / S&C / physio grant waits for a verified guardian's approval.
    Needs a confirmed email (`403 email_not_verified`)."""
    return sharing_service.create_grant(db, athlete, payload, now)


@router.patch(
    "/grants/{grant_id}",
    response_model=GrantOut,
    responses=error_responses(401, 404, 409, 422),
)
def patch_grant(
    grant_id: uuid.UUID, payload: GrantPatch, athlete: CurrentAthlete, db: DbDep, now: NowDep
) -> GrantOut:
    """Edit categories, end date, purpose or digest; any PATCH marks the grant reviewed."""
    return sharing_service.patch_grant(db, athlete, grant_id, payload, now)


@router.post(
    "/grants/{grant_id}/revoke", response_model=GrantOut, responses=error_responses(401, 404)
)
def revoke_grant(grant_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, now: NowDep) -> GrantOut:
    """Stop sharing now. Idempotent."""
    return sharing_service.revoke_grant(db, athlete, grant_id, now)


@router.get("/summary", response_model=SharingSummary, responses=error_responses(401))
def sharing_summary(athlete: CurrentAthlete, db: DbDep, now: NowDep) -> SharingSummary:
    """The "Shared with N people" indicator."""
    return sharing_service.summary(db, athlete, now)


@router.get("/access-log", response_model=AccessLogResponse, responses=error_responses(401))
def access_log(
    athlete: CurrentAthlete,
    db: DbDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AccessLogResponse:
    """Who viewed what, newest first. Read-only: the log has no update or delete path."""
    return sharing_service.access_log(db, athlete, limit=limit, offset=offset)


@router.post(
    "/guardian-invites",
    status_code=201,
    response_model=GuardianInviteCreated,
    responses=error_responses(401, 403, 422),
)
def create_guardian_invite(
    athlete: VerifiedAthlete, db: DbDep, settings: SettingsDep, now: NowDep
) -> GuardianInviteCreated:
    """Under 18 only: a one-time code (shown once, valid 7 days) for a guardian to redeem.
    Needs a confirmed email (`403 email_not_verified`)."""
    return sharing_service.create_invite(db, athlete, settings, now)


@router.get(
    "/guardian-links", response_model=GuardianLinkListResponse, responses=error_responses(401)
)
def list_guardian_links(
    athlete: CurrentAthlete, db: DbDep, now: NowDep
) -> GuardianLinkListResponse:
    """The caller's guardian links with their effective status."""
    return sharing_service.list_links(db, athlete, now)


@router.post(
    "/guardian-links/{link_id}/accept",
    response_model=GuardianLinkOut,
    responses=error_responses(401, 404, 409),
)
def accept_guardian_link(
    link_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, now: NowDep
) -> GuardianLinkOut:
    """Accept a redeemed link; it becomes active after a 48-hour cooling-off period."""
    return sharing_service.accept_link(db, athlete, link_id, now)


@router.post(
    "/guardian-links/{link_id}/cancel",
    response_model=GuardianLinkOut,
    responses=error_responses(401, 404, 409),
)
def cancel_guardian_link(
    link_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, now: NowDep
) -> GuardianLinkOut:
    """Cancel a pending, cooling-off or active link."""
    return sharing_service.cancel_link_by_minor(db, athlete, link_id, now)
