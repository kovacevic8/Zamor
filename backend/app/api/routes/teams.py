"""Organizations, teams, seasons, memberships, team invitations and transition reports
(docs/API.md "Organizations and teams (Phase 7b)").

Every handler depends on `AdultActor` (401, then `403 adults_only` for a caller under 18, before
the body is read) or, for writes, `VerifiedAdultActor` (then `403 email_not_verified`). The
service (`app.services.teams`) decides everything else; anything the caller may not see is a
404. Nothing here returns athlete data: membership is not consent.
"""

import uuid

from fastapi import APIRouter, BackgroundTasks

from app.api.deps import (
    AdultActor,
    DbDep,
    EmailSenderDep,
    NowDep,
    RateLimitersDep,
    SettingsDep,
    VerifiedAdultActor,
)
from app.api.errors import error_responses
from app.core.email import deliver
from app.schemas.teams import (
    MembershipEndResponse,
    MembershipInvitationCreate,
    MembershipInvitationDecision,
    MembershipInvitationListResponse,
    MembershipInvitationSent,
    MembershipInvitationSentListResponse,
    MembershipListResponse,
    MembershipOut,
    OrganizationCreate,
    OrganizationListResponse,
    OrganizationOut,
    SeasonCreate,
    SeasonListResponse,
    SeasonOut,
    TeamCreate,
    TeamListResponse,
    TeamOut,
    TeamRosterResponse,
    TransitionReportListResponse,
    TransitionReportOut,
)
from app.services import teams as teams_service

router = APIRouter(prefix="/api/v1", tags=["teams"])

READ = error_responses(401, 403, 404)
WRITE = error_responses(401, 403, 404, 409, 422)


# --- organizations --------------------------------------------------------------------------


@router.post(
    "/organizations",
    status_code=201,
    response_model=OrganizationOut,
    responses=error_responses(401, 403, 422),
)
def create_organization(
    payload: OrganizationCreate, actor: VerifiedAdultActor, db: DbDep, now: NowDep
) -> OrganizationOut:
    """Create an organization (and optionally its first team); the caller becomes its only
    `org_admin`. Names with contact details: `422 name_not_allowed`."""
    return teams_service.create_organization(db, actor, payload, now)


@router.get(
    "/organizations", response_model=OrganizationListResponse, responses=error_responses(401, 403)
)
def list_organizations(actor: AdultActor, db: DbDep) -> OrganizationListResponse:
    """Organizations the caller belongs to, with the teams they can see."""
    return teams_service.list_organizations(db, actor)


@router.post(
    "/organizations/{org_id}/teams", status_code=201, response_model=TeamOut, responses=WRITE
)
def create_team(
    org_id: uuid.UUID, payload: TeamCreate, actor: VerifiedAdultActor, db: DbDep, now: NowDep
) -> TeamOut:
    """Add a team (`org_admin` only; anyone else 404)."""
    return teams_service.create_team(db, actor, org_id, payload, now)


# --- teams ----------------------------------------------------------------------------------


@router.get("/teams", response_model=TeamListResponse, responses=error_responses(401, 403))
def list_teams(actor: AdultActor, db: DbDep) -> TeamListResponse:
    """The team switcher: the caller's teams and every team of an organization they run."""
    return teams_service.list_teams(db, actor)


@router.get("/teams/{team_id}", response_model=TeamOut, responses=READ)
def get_team(team_id: uuid.UUID, actor: AdultActor, db: DbDep) -> TeamOut:
    return teams_service.get_team(db, actor, team_id)


@router.post("/teams/{team_id}/seasons", status_code=201, response_model=SeasonOut, responses=WRITE)
def create_season(
    team_id: uuid.UUID, payload: SeasonCreate, actor: VerifiedAdultActor, db: DbDep, now: NowDep
) -> SeasonOut:
    """A labelled date range (`org_admin` or the team's `team_manager`)."""
    return teams_service.create_season(db, actor, team_id, payload, now)


@router.get("/teams/{team_id}/seasons", response_model=SeasonListResponse, responses=READ)
def list_seasons(team_id: uuid.UUID, actor: AdultActor, db: DbDep) -> SeasonListResponse:
    return teams_service.list_seasons(db, actor, team_id)


@router.get("/teams/{team_id}/members", response_model=TeamRosterResponse, responses=READ)
def team_roster(
    team_id: uuid.UUID, actor: AdultActor, db: DbDep, now: NowDep
) -> TeamRosterResponse:
    """Names, roles and statuses only. Athlete members see staff and themselves only."""
    return teams_service.roster(db, actor, team_id, now)


@router.post(
    "/teams/{team_id}/invitations",
    status_code=201,
    response_model=MembershipInvitationSent,
    responses=error_responses(401, 403, 404, 409, 422, 429),
)
def invite_member(
    team_id: uuid.UUID,
    payload: MembershipInvitationCreate,
    actor: VerifiedAdultActor,
    db: DbDep,
    settings: SettingsDep,
    limiters: RateLimitersDep,
    sender: EmailSenderDep,
    background: BackgroundTasks,
    now: NowDep,
) -> MembershipInvitationSent:
    """Invite one email in one role. The answer is the same whether or not the email has an
    account; it expires after 14 days."""
    sent, messages = teams_service.invite(
        db, actor, team_id, payload, settings, limiters.membership_invite, now
    )
    if messages:
        background.add_task(deliver, sender, messages)
    return sent


@router.get(
    "/teams/{team_id}/invitations",
    response_model=MembershipInvitationSentListResponse,
    responses=READ,
)
def list_team_invitations(
    team_id: uuid.UUID, actor: AdultActor, db: DbDep, now: NowDep
) -> MembershipInvitationSentListResponse:
    return MembershipInvitationSentListResponse(
        items=teams_service.list_team_invitations(db, actor, team_id, now)
    )


@router.post(
    "/teams/{team_id}/invitations/{invitation_id}/withdraw",
    response_model=MembershipInvitationSent,
    responses=WRITE,
)
def withdraw_invitation(
    team_id: uuid.UUID,
    invitation_id: uuid.UUID,
    actor: VerifiedAdultActor,
    db: DbDep,
    now: NowDep,
) -> MembershipInvitationSent:
    return teams_service.withdraw_invitation(db, actor, team_id, invitation_id, now)


# --- memberships ----------------------------------------------------------------------------


@router.get(
    "/memberships/invitations",
    response_model=MembershipInvitationListResponse,
    responses=error_responses(401, 403),
)
def list_my_invitations(
    actor: AdultActor, db: DbDep, settings: SettingsDep, now: NowDep
) -> MembershipInvitationListResponse:
    """Team invitations addressed to the caller that still wait for an answer."""
    return teams_service.list_my_invitations(db, actor, settings, now)


@router.post(
    "/memberships/invitations/{invitation_id}/accept",
    response_model=MembershipOut,
    responses=error_responses(401, 403, 404, 409),
)
def accept_invitation(
    invitation_id: uuid.UUID,
    actor: VerifiedAdultActor,
    db: DbDep,
    settings: SettingsDep,
    now: NowDep,
) -> MembershipOut:
    """Join the team in the invitation's role. Joining a team shows your name and role to the
    team. None of your training, wellness or health information is shared unless you choose to
    share it."""
    return teams_service.accept_invitation(db, actor, invitation_id, settings, now)


@router.post(
    "/memberships/invitations/{invitation_id}/decline",
    response_model=MembershipInvitationDecision,
    responses=error_responses(401, 403, 404, 409),
)
def decline_invitation(
    invitation_id: uuid.UUID,
    actor: AdultActor,
    db: DbDep,
    settings: SettingsDep,
    now: NowDep,
) -> MembershipInvitationDecision:
    """Decline a waiting invitation. Needs no verified email: declining only narrows."""
    return teams_service.decline_invitation(db, actor, invitation_id, settings, now)


@router.get(
    "/memberships", response_model=MembershipListResponse, responses=error_responses(401, 403)
)
def list_memberships(actor: AdultActor, db: DbDep, now: NowDep) -> MembershipListResponse:
    """The caller's own memberships, any status."""
    return teams_service.list_my_memberships(db, actor, now)


@router.post(
    "/memberships/{membership_id}/suspend",
    response_model=MembershipOut,
    responses=error_responses(401, 403, 404, 409),
)
def suspend_membership(
    membership_id: uuid.UUID, actor: VerifiedAdultActor, db: DbDep, now: NowDep
) -> MembershipOut:
    """`org_admin` or the team's `team_manager`. Team-scoped grants pause while suspended."""
    return teams_service.suspend_membership(db, actor, membership_id, now)


@router.post(
    "/memberships/{membership_id}/reinstate",
    response_model=MembershipOut,
    responses=error_responses(401, 403, 404, 409),
)
def reinstate_membership(
    membership_id: uuid.UUID, actor: VerifiedAdultActor, db: DbDep, now: NowDep
) -> MembershipOut:
    return teams_service.reinstate_membership(db, actor, membership_id, now)


@router.post(
    "/memberships/{membership_id}/end",
    response_model=MembershipEndResponse,
    responses=error_responses(401, 403, 404, 409),
)
def end_membership(
    membership_id: uuid.UUID, actor: AdultActor, db: DbDep, now: NowDep
) -> MembershipEndResponse:
    """Leave (the member) or remove (`org_admin`, `team_manager`). Every sharing scoped to this
    team in which the member takes part ends in the same step. Needs no verified email: ending
    only narrows what is shared."""
    return teams_service.end_membership(db, actor, membership_id, now)


@router.get(
    "/memberships/transition-reports",
    response_model=TransitionReportListResponse,
    responses=error_responses(401, 403),
)
def list_transition_reports(
    actor: AdultActor, db: DbDep, now: NowDep
) -> TransitionReportListResponse:
    """What membership ends changed for the caller as an athlete."""
    return teams_service.list_transition_reports(db, actor, now)


@router.get(
    "/memberships/transition-reports/{membership_id}",
    response_model=TransitionReportOut,
    responses=READ,
)
def get_transition_report(
    membership_id: uuid.UUID, actor: AdultActor, db: DbDep, now: NowDep
) -> TransitionReportOut:
    return teams_service.get_transition_report(db, actor, membership_id, now)
