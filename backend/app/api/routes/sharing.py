"""Owner-side sharing endpoints (docs/API.md "Sharing (Phase 5)", "Guardian links",
"Access log").

Every handler depends on `CurrentAthlete` first (401 before anything else runs) and the
service filters every query by that athlete: the caller only ever manages their own grants,
invites, links and access log. Another athlete's grant or link is a 404, never a 403.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query

from app.api.deps import (
    CurrentAthlete,
    CurrentUser,
    DbDep,
    EmailSenderDep,
    NowDep,
    RateLimitersDep,
    SettingsDep,
    VerifiedAthlete,
    VerifiedUser,
)
from app.api.errors import error_responses
from app.core.email import deliver
from app.schemas.sharing import (
    AccessLogResponse,
    GrantCreate,
    GrantListResponse,
    GrantOut,
    GrantPatch,
    GuardianInviteCreated,
    GuardianLinkListResponse,
    GuardianLinkOut,
    InvitationAcceptRequest,
    InvitationDecision,
    InvitationListResponse,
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
    responses=error_responses(401, 403, 409, 422, 429),
)
def create_grant(
    payload: GrantCreate,
    athlete: VerifiedAthlete,
    db: DbDep,
    settings: SettingsDep,
    limiters: RateLimitersDep,
    sender: EmailSenderDep,
    background: BackgroundTasks,
    now: NowDep,
) -> GrantOut:
    """Invite one person (by email) to receive named categories in one role until `ends_at`
    (at most 365 days). The answer is the same whether or not the email has an account: the
    grant is `pending_acceptance` until the person accepts. Under 18: after acceptance a coach /
    S&C / physio grant waits for a verified guardian's approval. Needs a confirmed email
    (`403 email_not_verified`); at most 20 attempts per day (`429 rate_limited`)."""
    grant, messages = sharing_service.create_grant(
        db, athlete, payload, settings, limiters.grant_create, now
    )
    if messages:
        background.add_task(deliver, sender, messages)
    return grant


@router.patch(
    "/grants/{grant_id}",
    response_model=GrantOut,
    responses=error_responses(401, 403, 404, 409, 422),
)
def patch_grant(
    grant_id: uuid.UUID,
    payload: GrantPatch,
    user: CurrentUser,
    athlete: CurrentAthlete,
    db: DbDep,
    now: NowDep,
) -> GrantOut:
    """Edit categories, end date, purpose or digest; any PATCH marks the grant reviewed. A change
    that widens the grant (a new category, digest on, a later end date) needs a confirmed email
    (`403 email_not_verified`); narrowing, the purpose and an empty review never do."""
    return sharing_service.patch_grant(
        db, athlete, grant_id, payload, now, verified=user.email_verified_at is not None
    )


@router.post(
    "/grants/{grant_id}/revoke", response_model=GrantOut, responses=error_responses(401, 404)
)
def revoke_grant(grant_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, now: NowDep) -> GrantOut:
    """Stop sharing now. Idempotent."""
    return sharing_service.revoke_grant(db, athlete, grant_id, now)


@router.get(
    "/invitations", response_model=InvitationListResponse, responses=error_responses(401, 403)
)
def list_invitations(
    user: VerifiedUser, db: DbDep, settings: SettingsDep, now: NowDep
) -> InvitationListResponse:
    """Sharing addressed to the caller that waits for their answer (verified email only)."""
    return sharing_service.list_invitations(db, user, settings, now)


@router.post(
    "/invitations/{grant_id}/accept",
    response_model=InvitationDecision,
    responses=error_responses(401, 403, 404, 409),
)
def accept_invitation(
    grant_id: uuid.UUID,
    seen: InvitationAcceptRequest,
    user: VerifiedUser,
    db: DbDep,
    settings: SettingsDep,
    now: NowDep,
) -> InvitationDecision:
    """Accept an invitation exactly as shown (body: its role, categories, digest and end date;
    `409 invalid_grant_state` when it changed since). Sharing starts now, or once a guardian
    approves it when the athlete is under 18 (not revealed here)."""
    return sharing_service.accept_invitation(db, user, grant_id, seen, settings, now)


@router.post(
    "/invitations/{grant_id}/decline",
    response_model=InvitationDecision,
    responses=error_responses(401, 403, 404, 409),
)
def decline_invitation(
    grant_id: uuid.UUID, user: VerifiedUser, db: DbDep, settings: SettingsDep, now: NowDep
) -> InvitationDecision:
    """Decline an invitation (final; the athlete sees "Declined")."""
    return sharing_service.decline_invitation(db, user, grant_id, settings, now)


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
    responses=error_responses(401, 403, 404, 409),
)
def accept_guardian_link(
    link_id: uuid.UUID, athlete: VerifiedAthlete, db: DbDep, now: NowDep
) -> GuardianLinkOut:
    """Accept a redeemed link; it becomes active after a 48-hour cooling-off period. Needs a
    confirmed email (`403 email_not_verified`); cancelling does not."""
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
