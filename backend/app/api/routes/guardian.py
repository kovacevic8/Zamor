"""Guardian-side endpoints (docs/API.md "Guardian links").

Every handler depends on `CurrentUser` first (401 before anything else runs). A guardian acts
only on minors they hold an ACTIVE link to; anything else is a 404. There is no endpoint through
which a guardian creates a grant for a minor, and none that returns a minor's data: data reaches
a guardian only through `/shared/...` and a guardian-role grant the minor made.
`GET /minors/{id}/proposals` is not the minor's data either: it copies the guardian on every
planning proposal another account sent the minor (transparency, not a data share).
"""

import uuid

from fastapi import APIRouter

from app.api.deps import (
    ClientIpDep,
    CurrentUser,
    DbDep,
    NowDep,
    RateLimitersDep,
    SettingsDep,
    VerifiedUser,
)
from app.api.errors import error_responses
from app.schemas.planning import GuardianProposalListResponse
from app.schemas.sharing import (
    GuardianApproveRequest,
    GuardianGrantView,
    GuardianMinorOut,
    GuardianMinorsResponse,
    GuardianRedeemRequest,
)
from app.services import guardian as guardian_service
from app.services import planning as planning_service

router = APIRouter(prefix="/api/v1/guardian", tags=["guardian"])


@router.post(
    "/redeem",
    status_code=201,
    response_model=GuardianMinorOut,
    responses=error_responses(401, 403, 404, 409, 422, 429),
)
def redeem_invite(
    payload: GuardianRedeemRequest,
    user: VerifiedUser,
    db: DbDep,
    settings: SettingsDep,
    now: NowDep,
    limiters: RateLimitersDep,
    client_ip: ClientIpDep,
) -> GuardianMinorOut:
    """Redeem a minor's invite code (adults only). The link waits for the minor to accept.
    Rate limited per user and per client IP (`429 rate_limited`); a minor has at most 2
    guardians linked or waiting (`409 guardian_limit`). Needs a confirmed email
    (`403 email_not_verified`)."""
    guardian_service.check_redeem_rate(db, limiters.guardian_redeem, user.id, client_ip)
    return guardian_service.redeem(db, user, payload.code, settings, now)


@router.get("/minors", response_model=GuardianMinorsResponse, responses=error_responses(401))
def list_minors(user: CurrentUser, db: DbDep, now: NowDep) -> GuardianMinorsResponse:
    """Linked minors; while a link is active, the minor's coach / S&C / physio grants
    (pending ones need approval)."""
    return guardian_service.list_minors(db, user, now)


@router.get(
    "/minors/{minor_id}/proposals",
    response_model=GuardianProposalListResponse,
    responses=error_responses(401, 404),
)
def list_minor_proposals(
    minor_id: uuid.UUID, user: CurrentUser, db: DbDep, now: NowDep
) -> GuardianProposalListResponse:
    """Every planning proposal sent to a minor the caller holds an ACTIVE guardian link to:
    proposer's display name, title, planned date, status and plan structure. Needs no grant
    from the minor (the proposer's message is copied to the guardian; none of the minor's own
    data is returned). Anyone else, or a link still cooling off, gets a 404."""
    return planning_service.guardian_proposals(db, user, minor_id, now)


@router.post(
    "/grants/{grant_id}/approve",
    response_model=GuardianGrantView,
    responses=error_responses(401, 403, 404, 409, 422),
)
def approve_grant(
    grant_id: uuid.UUID,
    payload: GuardianApproveRequest,
    user: VerifiedUser,
    db: DbDep,
    now: NowDep,
) -> GuardianGrantView:
    """Approve a linked minor's pending grant to a coach, S&C coach or physio, as seen: the body
    repeats the grant view's `categories`, `digest` and `ends_at`. 409 `invalid_grant_state`
    (nothing changes) when the grant is not pending, was changed since (any of the three
    differs), or names the caller as grantee (`is_you`: another guardian must approve). Needs
    a confirmed email (`403 email_not_verified`); revoking does not."""
    return guardian_service.approve_grant(db, user, grant_id, payload, now)


@router.post(
    "/grants/{grant_id}/revoke",
    response_model=GuardianGrantView,
    responses=error_responses(401, 404),
)
def revoke_grant(
    grant_id: uuid.UUID, user: CurrentUser, db: DbDep, now: NowDep
) -> GuardianGrantView:
    """Revoke or block a linked minor's grant to a coach, S&C coach or physio."""
    return guardian_service.revoke_grant(db, user, grant_id, now)


@router.post(
    "/links/{link_id}/cancel",
    response_model=GuardianMinorOut,
    responses=error_responses(401, 404, 409),
)
def cancel_link(link_id: uuid.UUID, user: CurrentUser, db: DbDep, now: NowDep) -> GuardianMinorOut:
    """End the caller's link to a minor."""
    return guardian_service.cancel_link(db, user, link_id, now)
