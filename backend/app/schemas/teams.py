"""Phase 7b organizations, teams, seasons and memberships DTOs (docs/API.md "Organizations and
teams (Phase 7b)"; docs/DATA_MODEL.md "Phase 7b: organizations, teams and the shared record").

Rules these shapes encode:
- Membership is not consent: nothing here carries athlete data. A roster shows display names,
  roles and statuses only (P7-D7).
- Adults only (P7-D9): every endpoint using these shapes answers `403 adults_only` for a caller
  under 18, and invitations never attach to a minor's account.
- Invitations follow the grant-invitation pattern (launch final L3): an email goes in, is never
  stored or returned (a keyed hash and a masked hint are), and the answer is the same whether or
  not the email has an account. The invitee accepts without a body: the role comes from the
  invitation, never from the client.
- Nothing a client sends names a creator, an inviter, a status or `valid_from` / `valid_to`;
  the server sets them. An unknown field is a `422` (`extra="forbid"` everywhere).
"""

import datetime as dt
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.sharing import DataCategory
from app.schemas.common import NormalisedEmail
from app.schemas.sharing import GrantRole


class TeamRole(StrEnum):
    """`memberships.role`. `org_admin` is organization-wide (its membership has no team); every
    other role belongs to one team."""

    ORG_ADMIN = "org_admin"
    TEAM_MANAGER = "team_manager"
    COACH = "coach"
    S_AND_C = "s_and_c"
    PHYSIO = "physio"
    CLINICIAN = "clinician"
    NUTRITIONIST = "nutritionist"
    """Phase 7b T2b. Staff; invites nobody."""
    SPORT_PSYCHOLOGIST = "sport_psychologist"
    """Phase 7b T2b. Staff; invites nobody."""
    ATHLETIC_TRAINER = "athletic_trainer"
    """Phase 7b T2b. Staff with the physio's rights; invites nobody."""
    ATHLETE = "athlete"


STAFF_ROLES: frozenset[TeamRole] = frozenset(set(TeamRole) - {TeamRole.ATHLETE})
"""Roles that see the full roster of their team (names, roles, statuses; never athlete data)."""

GRANTEE_STAFF_ROLES: frozenset[TeamRole] = frozenset(
    {
        TeamRole.COACH,
        TeamRole.S_AND_C,
        TeamRole.PHYSIO,
        TeamRole.CLINICIAN,
        TeamRole.NUTRITIONIST,
        TeamRole.SPORT_PSYCHOLOGIST,
        TeamRole.ATHLETIC_TRAINER,
    }
)
"""Team roles that may be the grantee of a team-scoped grant (P7-D4: "a staff role"). Managers
and admins administer the team; they read athlete data only through a grant like anyone else,
and never `clinical` or `restriction_summary` by role alone (AC7b.3). T2b adds nutritionist,
sport psychologist and athletic trainer (the last exactly like physio). Which categories the
grant may carry is decided by its grant role (`app.core.sharing.ROLES_FOR_CATEGORY`), not by
the membership role."""

INVITABLE_ROLES: frozenset[TeamRole] = frozenset(set(TeamRole) - {TeamRole.ORG_ADMIN})
"""Roles an invitation may carry. In Phase 7b the organization's creator is its only
`org_admin` (no org-admin invitations yet)."""

INVITABLE_BY: dict[TeamRole, frozenset[TeamRole]] = {
    TeamRole.ORG_ADMIN: INVITABLE_ROLES,
    TeamRole.TEAM_MANAGER: INVITABLE_ROLES,
    TeamRole.COACH: frozenset({TeamRole.ATHLETE}),
}
"""P7-D7: who may invite which roles (the inviter's active membership role). Any other role
(`s_and_c`, `physio`, `clinician`, and from T2b `nutritionist`, `sport_psychologist`,
`athletic_trainer`, `athlete`) invites nobody (`404 not_found`, as for a team the caller does
not belong to). An `org_admin` or `team_manager` may invite every T2b role."""


class MembershipStatus(StrEnum):
    """Effective status. A stored `invited` row past `invite_expires_at` reads `ended` with
    reason `expired`."""

    INVITED = "invited"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    ENDED = "ended"


class MembershipEndedReason(StrEnum):
    DECLINED = "declined"
    WITHDRAWN = "withdrawn"
    EXPIRED = "expired"
    LEFT = "left"
    """The member ended their own membership."""
    REMOVED = "removed"
    """An `org_admin` or `team_manager` ended it."""


OrgName = Annotated[str, StringConstraints(min_length=1, max_length=120, strip_whitespace=True)]
TeamName = Annotated[str, StringConstraints(min_length=1, max_length=80, strip_whitespace=True)]
SeasonName = Annotated[str, StringConstraints(min_length=1, max_length=60, strip_whitespace=True)]

MAX_SEASON_DAYS = 366


# --- organizations and teams ----------------------------------------------------------------


class OrganizationCreate(BaseModel):
    """`POST /organizations`. The caller becomes the organization's `org_admin`; there is no
    owner, creator or admin field."""

    model_config = ConfigDict(extra="forbid")

    name: OrgName = Field(description="Checked by the contact-detail filter, like display names.")
    first_team_name: TeamName | None = Field(
        default=None, description="Optional: also create the first team in the same request."
    )


class TeamOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    organization_id: UUID
    organization_name: str
    name: str
    my_role: TeamRole | None = Field(
        description=(
            "The caller's role through an active (or suspended) membership of this team, or "
            "`org_admin` for an admin of the organization; null otherwise."
        )
    )
    my_membership_id: UUID | None
    my_status: MembershipStatus | None
    archived_at: dt.datetime | None
    created_at: dt.datetime
    updated_at: dt.datetime


class TeamListResponse(BaseModel):
    """`GET /teams`: the team switcher (teams with a non-ended membership of the caller, plus
    every team of an organization the caller administers)."""

    model_config = ConfigDict(extra="forbid")

    items: list[TeamOut] = Field(description="Organization name, then team name.")


class OrganizationOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str
    is_admin: bool = Field(description="True when the caller is an active `org_admin`.")
    teams: list[TeamOut] = Field(description="Teams the caller can see in this organization.")
    created_at: dt.datetime
    updated_at: dt.datetime


class OrganizationListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[OrganizationOut]


class TeamCreate(BaseModel):
    """`POST /organizations/{org_id}/teams` (org_admin)."""

    model_config = ConfigDict(extra="forbid")

    name: TeamName


class SeasonCreate(BaseModel):
    """`POST /teams/{team_id}/seasons` (org_admin, team_manager). A label with dates; nothing is
    filtered or hidden by season in Phase 7b."""

    model_config = ConfigDict(extra="forbid")

    name: SeasonName
    starts_on: dt.date
    ends_on: dt.date = Field(
        description=f"On or after `starts_on`, at most {MAX_SEASON_DAYS} days."
    )

    @model_validator(mode="after")
    def _dates(self) -> "SeasonCreate":
        if self.ends_on < self.starts_on:
            raise ValueError("ends_on must be on or after starts_on")
        if (self.ends_on - self.starts_on).days > MAX_SEASON_DAYS:
            raise ValueError(f"a season covers at most {MAX_SEASON_DAYS} days")
        return self


class SeasonOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    team_id: UUID
    name: str
    starts_on: dt.date
    ends_on: dt.date
    created_at: dt.datetime
    updated_at: dt.datetime


class SeasonListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SeasonOut] = Field(description="Newest `starts_on` first.")


# --- roster and memberships -----------------------------------------------------------------


class RosterMemberOut(BaseModel):
    """One roster row. No athlete data, no email, no date of birth."""

    model_config = ConfigDict(extra="forbid")

    membership_id: UUID
    display_name: str | None = Field(
        description="Null while an invitation waits (the person's name is shown once accepted)."
    )
    email_hint: str | None = Field(
        description=(
            "The invited email, masked (`b***@example.com`), for a waiting invitation only, and "
            "only to an `org_admin`, a `team_manager` or the person who sent it; null otherwise."
        )
    )
    role: TeamRole
    status: MembershipStatus
    valid_from: dt.datetime | None
    valid_to: dt.datetime | None
    is_you: bool


class TeamRosterResponse(BaseModel):
    """`GET /teams/{team_id}/members`. Staff see every row; an athlete member sees the staff
    rows and their own row only (P7-D7: membership exposes no other athlete)."""

    model_config = ConfigDict(extra="forbid")

    items: list[RosterMemberOut] = Field(description="Role, then display name.")


class MembershipInvitationCreate(BaseModel):
    """`POST /teams/{team_id}/invitations`. Same answer whether or not the email has an
    account; the email is never stored, logged or returned."""

    model_config = ConfigDict(extra="forbid")

    email: NormalisedEmail
    role: TeamRole = Field(description="Never `org_admin`; a coach may invite `athlete` only.")

    @model_validator(mode="after")
    def _invitable(self) -> "MembershipInvitationCreate":
        if self.role not in INVITABLE_ROLES:
            raise ValueError("this role cannot be invited")
        return self


class MembershipInvitationSent(BaseModel):
    """An invitation as the inviting side sees it (create response and roster detail)."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    team_id: UUID
    role: TeamRole
    email_hint: str
    status: MembershipStatus
    expires_at: dt.datetime
    created_at: dt.datetime


class MembershipInvitationSentListResponse(BaseModel):
    """`GET /teams/{team_id}/invitations`: waiting invitations of the team."""

    model_config = ConfigDict(extra="forbid")

    items: list[MembershipInvitationSent] = Field(description="Newest first.")


class MembershipInvitationOut(BaseModel):
    """An invitation addressed to the caller (`GET /memberships/invitations`)."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    organization_name: str
    team_name: str
    role: TeamRole
    invited_by_display_name: str | None = Field(description="Null if that account is gone.")
    expires_at: dt.datetime
    created_at: dt.datetime


class MembershipInvitationListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[MembershipInvitationOut] = Field(description="Newest first.")


class MembershipInvitationDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    decision: Literal["accepted", "declined"]


class MembershipOut(BaseModel):
    """One of the caller's memberships, or (for an admin / manager) one they changed."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    organization_id: UUID
    organization_name: str
    team_id: UUID | None = Field(description="Null only for an `org_admin` membership.")
    team_name: str | None
    role: TeamRole
    status: MembershipStatus
    valid_from: dt.datetime | None
    valid_to: dt.datetime | None
    ended_reason: MembershipEndedReason | None
    created_at: dt.datetime
    updated_at: dt.datetime


class MembershipListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[MembershipOut] = Field(description="Active first, then newest.")


# --- membership end and transition report ---------------------------------------------------

TRANSITION_RECORDS_NOTE = (
    "Records written in this team's context stay part of your record. This team's staff can no "
    "longer see them through this team, but anyone who wrote a record keeps access to what "
    "they wrote. You can delete any record about you."
)
"""Fixed copy for `TransitionReportOut.records_note` (P7-D8)."""


class TransitionGrantItem(BaseModel):
    """A grant the membership end revoked: what was shared, with whom, and until when."""

    model_config = ConfigDict(extra="forbid")

    grant_id: UUID
    grantee_display_name: str | None = Field(description="Null if that account is gone.")
    role: GrantRole | None
    categories: list[DataCategory]
    was_until: dt.datetime = Field(description="The grant's own end date before it was ended.")
    ended_at: dt.datetime


class TransitionSummaryItem(BaseModel):
    """A restriction summary that stopped being visible to one recipient."""

    model_config = ConfigDict(extra="forbid")

    record_id: UUID
    recipient_display_name: str | None
    ends_at: dt.date = Field(description="The summary's own end date.")


class TransitionReportOut(BaseModel):
    """What a membership end changed for the caller as an athlete (P7-D8)."""

    model_config = ConfigDict(extra="forbid")

    membership_id: UUID = Field(description="The membership that ended (theirs or the caller's).")
    organization_name: str
    team_name: str
    member_display_name: str | None = Field(
        description="Who left or was removed; null if that account is gone."
    )
    you_left: bool = Field(description="True when it was the caller's own membership.")
    ended_at: dt.datetime
    grants_ended: list[TransitionGrantItem]
    summaries_no_longer_visible: list[TransitionSummaryItem]
    records_note: str = Field(description="Fixed text (`TRANSITION_RECORDS_NOTE`).")


class TransitionReportListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[TransitionReportOut] = Field(description="Newest `ended_at` first.")


class MembershipEndResponse(BaseModel):
    """`POST /memberships/{id}/end`."""

    model_config = ConfigDict(extra="forbid")

    membership: MembershipOut
    grants_ended_count: int = Field(
        ge=0, description="Team-linked grants revoked in the same transaction."
    )
    transition_report: TransitionReportOut | None = Field(
        description="Set when the caller ended their own athlete membership; null otherwise."
    )
