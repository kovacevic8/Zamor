"""Organizations, teams, seasons, memberships, team invitations, membership end and the
transition report (docs/API.md "Organizations and teams (Phase 7b)", docs/DATA_MODEL.md
"Phase 7b"; docs/PROGRESS.md P7-D4, D7, D8, D9, D12, D16).

Rules enforced here (route handlers only validate and call in):
- Adults only: every function takes an `Actor`, which `app.api.deps.AdultActor` builds only for
  a caller aged 18 or over. A membership whose person is under 18 (it cannot be created through
  the API: invitations never attach to a minor's account) is invisible to everyone else: it is
  left out of rosters and is a 404 to manage (P7-D12: no adult learns an athlete's age).
- Membership is not consent: nothing here returns athlete data. Rosters carry display names,
  roles and statuses only.
- Anything the caller may not see is `404 not_found`, the same answer as an unknown id.
- Invitations follow the grant-invitation pattern (launch final L3): the email is never stored
  (a keyed hash and a masked hint are), the answer is the same for any email, never faster than
  `GRANT_CREATE_MIN_RESPONSE_SECONDS`, and an invitation attaches only to an active, verified,
  adult account (`app.services.sharing.eligible_account`); an under-18 account is treated
  exactly like an unknown email.
- "Membership" in the visibility rules means a stored `active` or `suspended` row: a waiting
  invitation shows the invitee nothing of the team but the invitation itself.
- Ending a membership revokes, in the same transaction, every live grant with that team scope
  in which the member is the owner or the grantee (P7-D8).

Log lines carry ids, roles and statuses only (never names or emails).
"""

import logging
import time
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.core.contact_filter import contains_contact_details
from app.core.email import OutgoingEmail, team_invitation_email
from app.core.permissions import (
    TERMINAL_STORED_GRANT_STATES,
    Actor,
    is_live,
    is_minor_at,
)
from app.core.rate_limit import DatabaseRateLimiter
from app.db.models import Athlete, Grant, Membership, Organization, Season, Team, User
from app.schemas.teams import (
    INVITABLE_BY,
    STAFF_ROLES,
    TRANSITION_RECORDS_NOTE,
    MembershipEndedReason,
    MembershipEndResponse,
    MembershipInvitationCreate,
    MembershipInvitationDecision,
    MembershipInvitationListResponse,
    MembershipInvitationOut,
    MembershipInvitationSent,
    MembershipListResponse,
    MembershipOut,
    MembershipStatus,
    OrganizationCreate,
    OrganizationListResponse,
    OrganizationOut,
    RosterMemberOut,
    SeasonCreate,
    SeasonListResponse,
    SeasonOut,
    TeamCreate,
    TeamListResponse,
    TeamOut,
    TeamRole,
    TeamRosterResponse,
    TransitionGrantItem,
    TransitionReportListResponse,
    TransitionReportOut,
    TransitionSummaryItem,
)
from app.services import audit
from app.services.records import summaries_no_longer_visible
from app.services.sharing import (
    INVITATION_EMAIL_INTERVAL,
    display_names,
    eligible_account,
    keyed_email_hash,
    known_categories,
    known_role,
    mask_email,
    revoke,
)

logger = logging.getLogger(__name__)

TEAM_INVITE_TTL = timedelta(days=14)
_TEAM_INVITE_EMAIL_LABEL = b"athleteos/team-invite-email/v1"
TEAM_INVITATIONS_PATH = "/teams"
"""Where the invitation email points (the app's teams area; no token, no data)."""

INVITED = MembershipStatus.INVITED.value
ACTIVE = MembershipStatus.ACTIVE.value
SUSPENDED = MembershipStatus.SUSPENDED.value
ENDED = MembershipStatus.ENDED.value
OPEN_MEMBER_STATES = frozenset({ACTIVE, SUSPENDED})
"""Stored states of a membership (as opposed to an invitation or an ended row)."""
NOT_ENDED_STATES = frozenset({INVITED, ACTIVE, SUSPENDED})
"""Stored states the partial unique indexes cover (`status <> 'ended'`)."""
KNOWN_ROLES = frozenset(role.value for role in TeamRole)
_ROLE_ORDER = {role.value: index for index, role in enumerate(TeamRole)}


# --- audit hook -----------------------------------------------------------------------------


def audit_membership_event(
    db: Session,
    *,
    actor_user_id: uuid.UUID,
    action: str,
    object_id: uuid.UUID | None,
    team_id: uuid.UUID | None,
    object_type: Literal["membership", "transition_report"] = "membership",
    subject_athlete_id: uuid.UUID | None = None,
    now: datetime | None = None,
) -> None:
    """The single place membership changes and transition-report reads are audited (P7-D10):
    one append-only `audit_events` row (actor, team, action, outcome `done`, object type and
    id; never names, emails or content), added to `db` without committing so it is committed
    with the change it records. A transition-report read names its athlete
    (`subject_athlete_id`), so the row is part of that athlete's export."""
    audit.record_event(
        db,
        actor_user_id=actor_user_id,
        action=action,
        outcome="done",
        object_type=object_type,
        object_id=object_id,
        subject_athlete_id=subject_athlete_id,
        team_id=team_id,
        now=now,
    )
    logger.info(
        "membership audit action=%s object_type=%s object_id=%s team_id=%s actor_user_id=%s",
        action,
        object_type,
        object_id,
        team_id,
        actor_user_id,
    )


# --- pure helpers ---------------------------------------------------------------------------


def team_invite_email_hash(email: str, settings: Settings) -> str:
    """Keyed HMAC of the invited email (label `athleteos/team-invite-email/v1`)."""
    return keyed_email_hash(email, settings, _TEAM_INVITE_EMAIL_LABEL)


def effective_status(
    membership: Membership, now: datetime
) -> tuple[MembershipStatus, MembershipEndedReason | None, datetime | None]:
    """`(status, ended_reason, valid_to)` at `now`. A stored `invited` row past
    `invite_expires_at` reads `ended` / `expired` (valid_to = the expiry). An unknown stored
    status or role reads `ended` (fail closed)."""
    if membership.role not in KNOWN_ROLES:
        return MembershipStatus.ENDED, None, membership.valid_to
    if membership.status == INVITED:
        expires = membership.invite_expires_at
        if expires is not None and now > expires:
            return MembershipStatus.ENDED, MembershipEndedReason.EXPIRED, expires
        return MembershipStatus.INVITED, None, None
    if membership.status in OPEN_MEMBER_STATES:
        return MembershipStatus(membership.status), None, None
    reason = membership.ended_reason
    known = {item.value for item in MembershipEndedReason}
    return (
        MembershipStatus.ENDED,
        MembershipEndedReason(reason) if reason in known else None,
        membership.valid_to,
    )


def _is_waiting(membership: Membership, now: datetime) -> bool:
    return effective_status(membership, now)[0] is MembershipStatus.INVITED


def _check_name(*names: str | None) -> None:
    for name in names:
        if name is not None and contains_contact_details(name):
            raise errors.name_not_allowed()


# --- lookups --------------------------------------------------------------------------------


@dataclass(frozen=True)
class TeamAccess:
    """What the caller is in one team: their open membership (active or suspended) of it, and
    their active `org_admin` membership of its organization."""

    team: Team
    organization: Organization
    membership: Membership | None
    admin: Membership | None

    @property
    def role(self) -> TeamRole | None:
        if self.membership is not None:
            return TeamRole(self.membership.role)
        return TeamRole.ORG_ADMIN if self.admin is not None else None

    @property
    def active_role(self) -> TeamRole | None:
        """The role the caller acts in: `org_admin`, else their membership role if active."""
        if self.admin is not None:
            return TeamRole.ORG_ADMIN
        if self.membership is not None and self.membership.status == ACTIVE:
            return TeamRole(self.membership.role)
        return None

    @property
    def is_manager(self) -> bool:
        """`org_admin` or the team's active `team_manager`."""
        return self.active_role in {TeamRole.ORG_ADMIN, TeamRole.TEAM_MANAGER}

    @property
    def sees_all_rows(self) -> bool:
        """Staff (any role but athlete, active or suspended) and admins see the whole roster."""
        if self.admin is not None:
            return True
        return self.membership is not None and TeamRole(self.membership.role) in STAFF_ROLES


def _admin_membership(db: Session, user_id: uuid.UUID, org_id: uuid.UUID) -> Membership | None:
    return db.scalar(
        select(Membership)
        .where(
            Membership.organization_id == org_id,
            Membership.team_id.is_(None),
            Membership.user_id == user_id,
            Membership.role == TeamRole.ORG_ADMIN.value,
            Membership.status == ACTIVE,
        )
        .order_by(Membership.created_at, Membership.id)
        .limit(1)
    )


def _open_membership(db: Session, user_id: uuid.UUID, team_id: uuid.UUID) -> Membership | None:
    return db.scalar(
        select(Membership)
        .where(
            Membership.team_id == team_id,
            Membership.user_id == user_id,
            Membership.status.in_(OPEN_MEMBER_STATES),
            Membership.role.in_(KNOWN_ROLES),
        )
        .order_by(Membership.created_at, Membership.id)
        .limit(1)
    )


def _access(db: Session, actor: Actor, team: Team) -> TeamAccess | None:
    organization = db.get(Organization, team.organization_id)
    if organization is None:  # pragma: no cover - RESTRICT keeps it
        return None
    membership = _open_membership(db, actor.user.id, team.id)
    admin = _admin_membership(db, actor.user.id, organization.id)
    if membership is None and admin is None:
        return None
    return TeamAccess(team, organization, membership, admin)


def _visible_team(db: Session, actor: Actor, team_id: uuid.UUID) -> TeamAccess:
    """The team and the caller's place in it, or 404 when the caller has no open membership of
    it and does not administer its organization."""
    team = db.get(Team, team_id)
    access = None if team is None else _access(db, actor, team)
    if access is None:
        raise errors.not_found()
    return access


def _minor_user_ids(
    db: Session, user_ids: Iterable[uuid.UUID | None], now: datetime
) -> set[uuid.UUID]:
    ids = {user_id for user_id in user_ids if user_id is not None}
    if not ids:
        return set()
    athletes = db.scalars(select(Athlete).where(Athlete.user_id.in_(ids))).all()
    return {athlete.user_id for athlete in athletes if is_minor_at(athlete, now)}


def _names_of(
    db: Session, org_ids: Iterable[uuid.UUID], team_ids: Iterable[uuid.UUID | None]
) -> tuple[dict[uuid.UUID, str], dict[uuid.UUID, str]]:
    orgs = set(org_ids)
    teams = {i for i in team_ids if i is not None}
    org_names: dict[uuid.UUID, str] = {}
    team_names: dict[uuid.UUID, str] = {}
    if orgs:
        for org_id, name in db.execute(
            select(Organization.id, Organization.name).where(Organization.id.in_(orgs))
        ):
            org_names[org_id] = name
    if teams:
        for team_id, name in db.execute(select(Team.id, Team.name).where(Team.id.in_(teams))):
            team_names[team_id] = name
    return org_names, team_names


# --- output builders ------------------------------------------------------------------------


def _team_out(access: TeamAccess) -> TeamOut:
    shown = access.membership if access.membership is not None else access.admin
    status = MembershipStatus(shown.status) if shown is not None else None
    return TeamOut(
        id=access.team.id,
        organization_id=access.organization.id,
        organization_name=access.organization.name,
        name=access.team.name,
        my_role=access.role,
        my_membership_id=shown.id if shown is not None else None,
        my_status=status,
        archived_at=access.team.archived_at,
        created_at=access.team.created_at,
        updated_at=access.team.updated_at,
    )


def _membership_out(db: Session, membership: Membership, now: datetime) -> MembershipOut:
    org_names, team_names = _names_of(db, [membership.organization_id], [membership.team_id])
    return _membership_out_named(membership, now, org_names, team_names)


def _membership_out_named(
    membership: Membership,
    now: datetime,
    org_names: dict[uuid.UUID, str],
    team_names: dict[uuid.UUID, str],
) -> MembershipOut:
    status, reason, valid_to = effective_status(membership, now)
    return MembershipOut(
        id=membership.id,
        organization_id=membership.organization_id,
        organization_name=org_names.get(membership.organization_id, ""),
        team_id=membership.team_id,
        team_name=None if membership.team_id is None else team_names.get(membership.team_id),
        role=TeamRole(membership.role) if membership.role in KNOWN_ROLES else TeamRole.ATHLETE,
        status=status,
        valid_from=membership.valid_from,
        valid_to=valid_to,
        ended_reason=reason,
        created_at=membership.created_at,
        updated_at=membership.updated_at,
    )


def _sent_out(membership: Membership, now: datetime) -> MembershipInvitationSent:
    status = effective_status(membership, now)[0]
    if membership.team_id is None or membership.invite_expires_at is None:  # pragma: no cover
        raise errors.not_found()
    return MembershipInvitationSent(
        id=membership.id,
        team_id=membership.team_id,
        role=TeamRole(membership.role),
        email_hint=membership.invite_email_hint or "",
        status=status,
        expires_at=membership.invite_expires_at,
        created_at=membership.created_at,
    )


# --- organizations and teams ----------------------------------------------------------------


def create_organization(
    db: Session, actor: Actor, payload: OrganizationCreate, now: datetime
) -> OrganizationOut:
    """Create an organization; the caller becomes its `org_admin` (P7-D7), and optionally its
    first team is created in the same transaction."""
    _check_name(payload.name, payload.first_team_name)
    organization = Organization(
        name=payload.name, created_by_user_id=actor.user.id, created_at=now, updated_at=now
    )
    db.add(organization)
    db.flush()
    admin = Membership(
        organization_id=organization.id,
        team_id=None,
        user_id=actor.user.id,
        role=TeamRole.ORG_ADMIN.value,
        status=ACTIVE,
        accepted_at=now,
        valid_from=now,
        created_at=now,
        updated_at=now,
    )
    db.add(admin)
    teams: list[Team] = []
    if payload.first_team_name is not None:
        team = Team(
            organization_id=organization.id,
            name=payload.first_team_name,
            created_at=now,
            updated_at=now,
        )
        db.add(team)
        teams.append(team)
    db.flush()
    audit_membership_event(
        db, actor_user_id=actor.user.id, action="org_admin_created", object_id=admin.id,
        team_id=None, now=now,
    )  # fmt: skip
    db.commit()
    logger.info(
        "organization created organization_id=%s user_id=%s teams=%d",
        organization.id,
        actor.user.id,
        len(teams),
    )
    return OrganizationOut(
        id=organization.id,
        name=organization.name,
        is_admin=True,
        teams=[_team_out(TeamAccess(team, organization, None, admin)) for team in teams],
        created_at=organization.created_at,
        updated_at=organization.updated_at,
    )


def _my_open_memberships(db: Session, actor: Actor) -> list[Membership]:
    return list(
        db.scalars(
            select(Membership).where(
                Membership.user_id == actor.user.id,
                Membership.status.in_(OPEN_MEMBER_STATES),
                Membership.role.in_(KNOWN_ROLES),
            )
        ).all()
    )


def _visible_accesses(db: Session, actor: Actor) -> list[TeamAccess]:
    """Every team the caller can see: teams with their open membership, plus every team of an
    organization they administer (actively)."""
    memberships = _my_open_memberships(db, actor)
    admin_of = {
        m.organization_id: m
        for m in memberships
        if m.team_id is None and m.role == TeamRole.ORG_ADMIN.value and m.status == ACTIVE
    }
    by_team = {m.team_id: m for m in memberships if m.team_id is not None}
    conditions = []
    if by_team:
        conditions.append(Team.id.in_(set(by_team)))
    if admin_of:
        conditions.append(Team.organization_id.in_(set(admin_of)))
    if not conditions:
        return []
    teams = db.scalars(select(Team).where(or_(*conditions))).all()
    org_ids = {team.organization_id for team in teams}
    orgs = (
        {o.id: o for o in db.scalars(select(Organization).where(Organization.id.in_(org_ids)))}
        if org_ids
        else {}
    )
    accesses = [
        TeamAccess(
            team,
            orgs[team.organization_id],
            by_team.get(team.id),
            admin_of.get(team.organization_id),
        )
        for team in teams
        if team.organization_id in orgs
    ]
    accesses.sort(key=lambda a: (a.organization.name.lower(), a.team.name.lower(), str(a.team.id)))
    return accesses


def list_organizations(db: Session, actor: Actor) -> OrganizationListResponse:
    """Organizations where the caller has an open membership, each with the teams they can
    see (`is_admin` for an active `org_admin`: every team)."""
    memberships = _my_open_memberships(db, actor)
    org_ids = {m.organization_id for m in memberships}
    if not org_ids:
        return OrganizationListResponse(items=[])
    orgs = db.scalars(select(Organization).where(Organization.id.in_(org_ids))).all()
    accesses = _visible_accesses(db, actor)
    items = []
    for org in sorted(orgs, key=lambda o: (o.name.lower(), str(o.id))):
        is_admin = any(
            m.organization_id == org.id
            and m.team_id is None
            and m.role == TeamRole.ORG_ADMIN.value
            and m.status == ACTIVE
            for m in memberships
        )
        items.append(
            OrganizationOut(
                id=org.id,
                name=org.name,
                is_admin=is_admin,
                teams=[_team_out(a) for a in accesses if a.organization.id == org.id],
                created_at=org.created_at,
                updated_at=org.updated_at,
            )
        )
    return OrganizationListResponse(items=items)


def create_team(
    db: Session, actor: Actor, org_id: uuid.UUID, payload: TeamCreate, now: datetime
) -> TeamOut:
    """`org_admin` of that organization only; anyone else (and an unknown id) 404."""
    organization = db.get(Organization, org_id)
    admin = None if organization is None else _admin_membership(db, actor.user.id, org_id)
    if organization is None or admin is None:
        raise errors.not_found()
    _check_name(payload.name)
    team = Team(organization_id=org_id, name=payload.name, created_at=now, updated_at=now)
    db.add(team)
    db.commit()
    logger.info("team created team_id=%s organization_id=%s", team.id, org_id)
    return _team_out(TeamAccess(team, organization, None, admin))


def list_teams(db: Session, actor: Actor) -> TeamListResponse:
    return TeamListResponse(items=[_team_out(a) for a in _visible_accesses(db, actor)])


def get_team(db: Session, actor: Actor, team_id: uuid.UUID) -> TeamOut:
    return _team_out(_visible_team(db, actor, team_id))


# --- seasons --------------------------------------------------------------------------------


def _season_out(season: Season) -> SeasonOut:
    return SeasonOut(
        id=season.id,
        team_id=season.team_id,
        name=season.name,
        starts_on=season.starts_on,
        ends_on=season.ends_on,
        created_at=season.created_at,
        updated_at=season.updated_at,
    )


def create_season(
    db: Session, actor: Actor, team_id: uuid.UUID, payload: SeasonCreate, now: datetime
) -> SeasonOut:
    """`org_admin` or the team's active `team_manager`; anyone else 404."""
    access = _visible_team(db, actor, team_id)
    if not access.is_manager:
        raise errors.not_found()
    season = Season(
        team_id=team_id,
        name=payload.name,
        starts_on=payload.starts_on,
        ends_on=payload.ends_on,
        created_at=now,
        updated_at=now,
    )
    db.add(season)
    db.commit()
    logger.info("season created season_id=%s team_id=%s", season.id, team_id)
    return _season_out(season)


def list_seasons(db: Session, actor: Actor, team_id: uuid.UUID) -> SeasonListResponse:
    """Any active member or an `org_admin`; anyone else 404."""
    access = _visible_team(db, actor, team_id)
    if access.active_role is None:
        raise errors.not_found()
    seasons = db.scalars(
        select(Season)
        .where(Season.team_id == team_id)
        .order_by(Season.starts_on.desc(), Season.created_at.desc(), Season.id)
    ).all()
    return SeasonListResponse(items=[_season_out(season) for season in seasons])


# --- roster ---------------------------------------------------------------------------------


def roster(db: Session, actor: Actor, team_id: uuid.UUID, now: datetime) -> TeamRosterResponse:
    """`GET /teams/{id}/members` (T1 decision 4.8). Staff (active or suspended, any role but
    athlete) and admins see every member row and every waiting invitation (no name); an athlete
    member sees the staff rows and their own row only. Ended memberships are listed with
    `valid_to`; invitations that ended unanswered are not roster rows. `email_hint` only on a
    waiting invitation and only for an `org_admin`, the team's active `team_manager` or its
    sender. Rows of anyone under 18 are never shown to others (P7-D12)."""
    access = _visible_team(db, actor, team_id)
    rows = db.scalars(
        select(Membership).where(Membership.team_id == team_id, Membership.role.in_(KNOWN_ROLES))
    ).all()
    minors = _minor_user_ids(db, (row.user_id for row in rows), now)
    names = display_names(db, (row.user_id for row in rows))
    items: list[RosterMemberOut] = []
    for row in rows:
        is_you = row.user_id == actor.user.id
        if row.user_id in minors and not is_you:
            continue
        status, _, valid_to = effective_status(row, now)
        waiting = status is MembershipStatus.INVITED
        if not waiting and row.accepted_at is None:
            continue  # declined, withdrawn or expired invitation: never a member
        # An athlete member sees staff members and themselves, never another athlete and never
        # an invitation (membership exposes no other athlete, P7-D7).
        hidden_from_athlete = waiting or TeamRole(row.role) not in STAFF_ROLES
        if not access.sees_all_rows and not is_you and hidden_from_athlete:
            continue
        hint = None
        if waiting and (access.is_manager or row.invited_by_user_id == actor.user.id):
            hint = row.invite_email_hint
        items.append(
            RosterMemberOut(
                membership_id=row.id,
                display_name=None if waiting else names.get(row.user_id) if row.user_id else None,
                email_hint=hint,
                role=TeamRole(row.role),
                status=status,
                valid_from=row.valid_from,
                valid_to=valid_to,
                is_you=is_you and not waiting,
            )
        )
    items.sort(
        key=lambda item: (
            _ROLE_ORDER[item.role.value],
            item.display_name is None,
            (item.display_name or "").lower(),
            str(item.membership_id),
        )
    )
    return TeamRosterResponse(items=items)


# --- invitations (the inviting side) --------------------------------------------------------


def _expire_waiting(db: Session, team_id: uuid.UUID, now: datetime) -> None:
    """Store the end of every invitation of the team past its expiry (status `ended`, reason
    `expired`, valid_to = the expiry), so it no longer holds a place in the partial unique
    indexes. No commit."""
    stale = db.scalars(
        select(Membership).where(
            Membership.team_id == team_id,
            Membership.status == INVITED,
            Membership.invite_expires_at < now,
        )
    ).all()
    for row in stale:
        row.status = ENDED
        row.ended_reason = MembershipEndedReason.EXPIRED.value
        row.valid_to = row.invite_expires_at
        row.updated_at = now


def invite(
    db: Session,
    actor: Actor,
    team_id: uuid.UUID,
    payload: MembershipInvitationCreate,
    settings: Settings,
    limiter: DatabaseRateLimiter,
    now: datetime,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[MembershipInvitationSent, list[OutgoingEmail]]:
    """Invite one email to the team in one role (P7-D7, launch final L3 pattern).

    Rate limited per inviter, every attempt counted, before anything else. Who may invite which
    roles: `INVITABLE_BY` by the caller's acting role (`org_admin`, the team's active
    `team_manager` or `coach`); anyone else 404. The answer, the stored row (apart from
    `user_id`) and the timing floor are the same whatever the email: unknown, unverified, under
    18, deactivated or a verified adult. Only a verified adult account without an open
    membership of the team gets the invitation attached at once (and one email after the
    response, at most one per team and address per 7 days). `409 membership_exists` only when
    the email's hash matches a non-ended membership or waiting invitation of the team (worded
    for the inviter, `errors.membership_invitation_exists`). The timing floor applies to every
    answer after the rate limit, refusals included (`finally`)."""
    retry_after = limiter.consume(db, f"user:{actor.user.id}")
    if retry_after is not None:
        logger.info("membership invite rate limited user_id=%s", actor.user.id)
        raise errors.membership_invite_rate_limited(retry_after)
    started = clock()
    try:
        return _invite(db, actor, team_id, payload, settings, now)
    finally:
        remaining = settings.grant_create_min_response_seconds - (clock() - started)
        if remaining > 0:
            sleep(remaining)


def _invite(
    db: Session,
    actor: Actor,
    team_id: uuid.UUID,
    payload: MembershipInvitationCreate,
    settings: Settings,
    now: datetime,
) -> tuple[MembershipInvitationSent, list[OutgoingEmail]]:
    """`invite` after the rate limit, without the timing floor."""
    access = _visible_team(db, actor, team_id)
    acting = access.active_role
    allowed = INVITABLE_BY.get(acting) if acting is not None else None
    if allowed is None or payload.role not in allowed:
        raise errors.not_found()

    email_hash = team_invite_email_hash(payload.email, settings)
    invitee = db.scalar(select(User).where(User.email == payload.email))
    eligible = eligible_account(db, invitee, now)
    # Lock the team row (Postgres) so two concurrent invitations of one email cannot both pass
    # the check below; the partial unique index is the last line.
    db.get(Team, team_id, with_for_update=True, populate_existing=True)
    _expire_waiting(db, team_id, now)
    taken = db.scalar(
        select(func.count())
        .select_from(Membership)
        .where(
            Membership.team_id == team_id,
            Membership.invite_email_hash == email_hash,
            Membership.status.in_(NOT_ENDED_STATES),
        )
    )
    if taken:
        db.rollback()
        raise errors.membership_invitation_exists()
    attach_to: User | None = None
    if eligible and invitee is not None:
        already = db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(
                Membership.team_id == team_id,
                Membership.user_id == invitee.id,
                Membership.status.in_(NOT_ENDED_STATES),
            )
        )
        attach_to = None if already else invitee
    recently_invited = db.scalar(
        select(Membership.id)
        .where(
            Membership.team_id == team_id,
            Membership.invite_email_hash == email_hash,
            Membership.created_at > now - INVITATION_EMAIL_INTERVAL,
        )
        .limit(1)
    )
    membership = Membership(
        organization_id=access.organization.id,
        team_id=team_id,
        user_id=None if attach_to is None else attach_to.id,
        role=payload.role.value,
        status=INVITED,
        invite_email_hash=email_hash,
        invite_email_hint=mask_email(payload.email),
        invited_by_user_id=actor.user.id,
        invite_expires_at=now + TEAM_INVITE_TTL,
        created_at=now,
        updated_at=now,
    )
    db.add(membership)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise errors.membership_invitation_exists() from None
    audit_membership_event(
        db, actor_user_id=actor.user.id, action="invite", object_id=membership.id,
        team_id=team_id, now=now,
    )  # fmt: skip
    db.commit()
    messages: list[OutgoingEmail] = []
    if attach_to is not None and recently_invited is None:
        messages.append(
            team_invitation_email(
                attach_to.email, f"{settings.public_base_url}{TEAM_INVITATIONS_PATH}"
            )
        )
    logger.info(
        "membership invitation created membership_id=%s team_id=%s role=%s",
        membership.id,
        team_id,
        membership.role,
    )
    return _sent_out(membership, now), messages


def list_team_invitations(
    db: Session, actor: Actor, team_id: uuid.UUID, now: datetime
) -> list[MembershipInvitationSent]:
    """Waiting invitations: every one for an `org_admin` / active `team_manager`, the caller's
    own for an active `coach`; 404 for anyone else."""
    access = _visible_team(db, actor, team_id)
    acting = access.active_role
    if acting not in {TeamRole.ORG_ADMIN, TeamRole.TEAM_MANAGER, TeamRole.COACH}:
        raise errors.not_found()
    query = select(Membership).where(
        Membership.team_id == team_id,
        Membership.status == INVITED,
        Membership.role.in_(KNOWN_ROLES),
    )
    if acting is TeamRole.COACH:
        query = query.where(Membership.invited_by_user_id == actor.user.id)
    rows = db.scalars(query.order_by(Membership.created_at.desc(), Membership.id)).all()
    return [_sent_out(row, now) for row in rows if _is_waiting(row, now)]


def withdraw_invitation(
    db: Session, actor: Actor, team_id: uuid.UUID, invitation_id: uuid.UUID, now: datetime
) -> MembershipInvitationSent:
    """The sender, an `org_admin` or the team's active `team_manager`: status `ended`, reason
    `withdrawn`. Not waiting: 409."""
    access = _visible_team(db, actor, team_id)
    row = db.scalar(
        select(Membership)
        .where(
            Membership.id == invitation_id,
            Membership.team_id == team_id,
            Membership.accepted_at.is_(None),
            Membership.invite_expires_at.is_not(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None or not (access.is_manager or row.invited_by_user_id == actor.user.id):
        db.rollback()
        raise errors.not_found()
    if not _is_waiting(row, now):
        db.rollback()
        raise errors.invalid_membership_state()
    row.status = ENDED
    row.ended_reason = MembershipEndedReason.WITHDRAWN.value
    row.valid_to = now
    row.ended_by_user_id = actor.user.id
    row.updated_at = now
    audit_membership_event(
        db, actor_user_id=actor.user.id, action="withdraw", object_id=row.id, team_id=team_id,
        now=now,
    )  # fmt: skip
    db.commit()
    logger.info("membership invitation withdrawn membership_id=%s team_id=%s", row.id, team_id)
    return _sent_out(row, now)


# --- invitations (the invited side) ---------------------------------------------------------


def attach_membership_invitations(
    db: Session, user: User, settings: Settings, now: datetime
) -> int:
    """Attach every waiting team invitation addressed to `user`'s email (by hash) to `user`,
    when the account is active, verified and 18 or older (never a minor's: P7-D9). Skips a team
    where the user already has a non-ended membership or invitation. No commit; returns how
    many were attached. `updated_at` is left as it was, so the inviting side cannot tell when
    the person signed up or verified (as for grants, L6)."""
    if not eligible_account(db, user, now):
        return 0
    waiting = db.scalars(
        select(Membership)
        .where(
            Membership.user_id.is_(None),
            Membership.invite_email_hash == team_invite_email_hash(user.email, settings),
            Membership.status == INVITED,
        )
        .order_by(Membership.created_at, Membership.id)
    ).all()
    candidates = [row for row in waiting if _is_waiting(row, now)]
    if not candidates:
        return 0
    taken = set(
        db.scalars(
            select(Membership.team_id).where(
                Membership.user_id == user.id, Membership.status.in_(NOT_ENDED_STATES)
            )
        ).all()
    )
    attached = 0
    for row in candidates:
        if row.team_id in taken:
            continue
        result = db.execute(
            update(Membership)
            .where(
                Membership.id == row.id,
                Membership.user_id.is_(None),
                Membership.status == INVITED,
            )
            .values(user_id=user.id, updated_at=Membership.updated_at)
            .execution_options(synchronize_session=False)
        )
        count = int(getattr(result, "rowcount", 0) or 0)
        if count:
            taken.add(row.team_id)
            attached += count
        db.expire(row)
    if attached:
        logger.info("membership invitations attached user_id=%s count=%d", user.id, attached)
    return attached


def list_my_invitations(
    db: Session, actor: Actor, settings: Settings, now: datetime
) -> MembershipInvitationListResponse:
    if attach_membership_invitations(db, actor.user, settings, now):
        db.commit()
    rows = [
        row
        for row in db.scalars(
            select(Membership)
            .where(
                Membership.user_id == actor.user.id,
                Membership.status == INVITED,
                Membership.role.in_(KNOWN_ROLES),
                Membership.team_id.is_not(None),
            )
            .order_by(Membership.created_at.desc(), Membership.id)
        ).all()
        if _is_waiting(row, now)
    ]
    org_names, team_names = _names_of(
        db, (row.organization_id for row in rows), (row.team_id for row in rows)
    )
    inviters = display_names(db, (row.invited_by_user_id for row in rows))
    items = [
        MembershipInvitationOut(
            id=row.id,
            organization_name=org_names.get(row.organization_id, ""),
            team_name=team_names.get(row.team_id, "") if row.team_id else "",
            role=TeamRole(row.role),
            invited_by_display_name=(
                inviters.get(row.invited_by_user_id) if row.invited_by_user_id else None
            ),
            expires_at=row.invite_expires_at or now,
            created_at=row.created_at,
        )
        for row in rows
    ]
    return MembershipInvitationListResponse(items=items)


def _my_invitation(
    db: Session, actor: Actor, invitation_id: uuid.UUID, settings: Settings, now: datetime
) -> Membership:
    """The caller's invitation, locked, else 404; not waiting any more: 409."""
    attach_membership_invitations(db, actor.user, settings, now)
    row = db.scalar(
        select(Membership)
        .where(
            Membership.id == invitation_id,
            Membership.user_id == actor.user.id,
            Membership.team_id.is_not(None),
            Membership.role.in_(KNOWN_ROLES),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        db.rollback()
        raise errors.not_found()
    if not _is_waiting(row, now):
        db.rollback()
        raise errors.invalid_membership_state()
    return row


def accept_invitation(
    db: Session, actor: Actor, invitation_id: uuid.UUID, settings: Settings, now: datetime
) -> MembershipOut:
    """No body: the role is the invitation's. Status `active`, `valid_from` = now."""
    row = _my_invitation(db, actor, invitation_id, settings, now)
    other = db.scalar(
        select(func.count())
        .select_from(Membership)
        .where(
            Membership.team_id == row.team_id,
            Membership.user_id == actor.user.id,
            Membership.id != row.id,
            Membership.status.in_(NOT_ENDED_STATES),
        )
    )
    if other:
        db.rollback()
        raise errors.membership_exists()
    row.status = ACTIVE
    row.accepted_at = now
    row.valid_from = now
    row.updated_at = now
    audit_membership_event(
        db, actor_user_id=actor.user.id, action="accept", object_id=row.id, team_id=row.team_id,
        now=now,
    )  # fmt: skip
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise errors.membership_exists() from None
    logger.info("membership accepted membership_id=%s role=%s", row.id, row.role)
    return _membership_out(db, row, now)


def decline_invitation(
    db: Session, actor: Actor, invitation_id: uuid.UUID, settings: Settings, now: datetime
) -> MembershipInvitationDecision:
    row = _my_invitation(db, actor, invitation_id, settings, now)
    row.status = ENDED
    row.ended_reason = MembershipEndedReason.DECLINED.value
    row.valid_to = now
    row.ended_by_user_id = actor.user.id
    row.updated_at = now
    audit_membership_event(
        db, actor_user_id=actor.user.id, action="decline", object_id=row.id, team_id=row.team_id,
        now=now,
    )  # fmt: skip
    db.commit()
    logger.info("membership invitation declined membership_id=%s", row.id)
    return MembershipInvitationDecision(id=row.id, decision="declined")


# --- memberships ----------------------------------------------------------------------------


_STATUS_ORDER = {
    MembershipStatus.ACTIVE: 0,
    MembershipStatus.SUSPENDED: 1,
    MembershipStatus.INVITED: 2,
    MembershipStatus.ENDED: 3,
}


def list_my_memberships(db: Session, actor: Actor, now: datetime) -> MembershipListResponse:
    """The caller's own memberships, any status (an invitation attached to them included)."""
    rows = db.scalars(
        select(Membership).where(
            Membership.user_id == actor.user.id, Membership.role.in_(KNOWN_ROLES)
        )
    ).all()
    org_names, team_names = _names_of(
        db, (row.organization_id for row in rows), (row.team_id for row in rows)
    )
    items = [_membership_out_named(row, now, org_names, team_names) for row in rows]
    items.sort(key=lambda m: (_STATUS_ORDER[m.status], -m.created_at.timestamp(), str(m.id)))
    return MembershipListResponse(items=items)


@dataclass(frozen=True)
class ManagedMembership:
    membership: Membership
    is_self: bool
    may_manage: bool
    """The caller is an active `org_admin` of its organization or the team's active
    `team_manager`."""


def _managed(
    db: Session, actor: Actor, membership_id: uuid.UUID, now: datetime
) -> ManagedMembership:
    """The membership (locked) and the caller's rights over it, or 404 when the caller is
    neither its member nor someone who manages it, or when its person is under 18 and is not
    the caller (P7-D12)."""
    row = db.scalar(
        select(Membership)
        .where(Membership.id == membership_id, Membership.role.in_(KNOWN_ROLES))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        db.rollback()
        raise errors.not_found()
    is_self = row.user_id == actor.user.id
    may_manage = _admin_membership(db, actor.user.id, row.organization_id) is not None
    if not may_manage and row.team_id is not None:
        mine = _open_membership(db, actor.user.id, row.team_id)
        may_manage = (
            mine is not None and mine.status == ACTIVE and mine.role == TeamRole.TEAM_MANAGER.value
        )
    hidden = not is_self and row.user_id in _minor_user_ids(db, [row.user_id], now)
    if hidden or not (is_self or may_manage):
        db.rollback()
        raise errors.not_found()
    return ManagedMembership(row, is_self, may_manage)


def _set_suspension(
    db: Session, actor: Actor, membership_id: uuid.UUID, now: datetime, *, suspend: bool
) -> MembershipOut:
    managed = _managed(db, actor, membership_id, now)
    if not managed.may_manage:
        db.rollback()
        raise errors.not_found()
    row = managed.membership
    expected = ACTIVE if suspend else SUSPENDED
    if managed.is_self or row.status != expected or row.team_id is None:
        db.rollback()
        raise errors.invalid_membership_state()
    row.status = SUSPENDED if suspend else ACTIVE
    row.updated_at = now
    audit_membership_event(
        db,
        actor_user_id=actor.user.id,
        action="suspend" if suspend else "reinstate",
        object_id=row.id,
        team_id=row.team_id,
        now=now,
    )
    db.commit()
    logger.info("membership %s membership_id=%s", row.status, row.id)
    return _membership_out(db, row, now)


def suspend_membership(
    db: Session, actor: Actor, membership_id: uuid.UUID, now: datetime
) -> MembershipOut:
    """While suspended, the member's team-scoped grants (as owner or grantee) allow nothing
    (`app.core.permissions.team_scope_active`); they are not revoked."""
    return _set_suspension(db, actor, membership_id, now, suspend=True)


def reinstate_membership(
    db: Session, actor: Actor, membership_id: uuid.UUID, now: datetime
) -> MembershipOut:
    return _set_suspension(db, actor, membership_id, now, suspend=False)


def _revoke_team_grants(
    db: Session, membership: Membership, by_user_id: uuid.UUID, now: datetime
) -> int:
    """Revoke every live grant scoped to the membership's team in which its person is the owner
    or the grantee (P7-D8), marking `ended_by_membership_id`. No commit."""
    if membership.team_id is None or membership.user_id is None:
        return 0
    member_athlete_id = db.scalar(select(Athlete.id).where(Athlete.user_id == membership.user_id))
    involved = [Grant.grantee_user_id == membership.user_id]
    if member_athlete_id is not None:
        involved.append(Grant.owner_athlete_id == member_athlete_id)
    grants = db.scalars(
        select(Grant)
        .where(
            Grant.team_id == membership.team_id,
            or_(*involved),
            Grant.status.not_in(TERMINAL_STORED_GRANT_STATES),
        )
        .order_by(Grant.created_at, Grant.id)
        .with_for_update()
    ).all()
    ended = 0
    for grant in grants:
        owner = db.get(Athlete, grant.owner_athlete_id)
        if owner is None or not is_live(grant, owner, now):
            continue
        revoke(grant, by_user_id, now)
        grant.ended_by_membership_id = membership.id
        ended += 1
    return ended


def end_membership(
    db: Session, actor: Actor, membership_id: uuid.UUID, now: datetime
) -> MembershipEndResponse:
    """By the member (`left`) or an `org_admin` / the team's active `team_manager`
    (`removed`). In one transaction: status `ended`, `valid_to` = now, and every live grant of
    that team scope where the member is owner or grantee revoked (P7-D8, AC7b.6). Personal
    records never move. The only active `org_admin` cannot be ended (`409 last_org_admin`)."""
    managed = _managed(db, actor, membership_id, now)
    row = managed.membership
    if row.status not in OPEN_MEMBER_STATES:
        db.rollback()
        raise errors.invalid_membership_state()
    if row.role == TeamRole.ORG_ADMIN.value:
        others = db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(
                Membership.organization_id == row.organization_id,
                Membership.team_id.is_(None),
                Membership.role == TeamRole.ORG_ADMIN.value,
                Membership.status == ACTIVE,
                Membership.id != row.id,
            )
        )
        if not others:
            db.rollback()
            raise errors.last_org_admin()
    reason = MembershipEndedReason.LEFT if managed.is_self else MembershipEndedReason.REMOVED
    row.status = ENDED
    row.ended_reason = reason.value
    row.valid_to = now
    row.ended_by_user_id = actor.user.id
    row.updated_at = now
    ended = _revoke_team_grants(db, row, actor.user.id, now)
    audit_membership_event(
        db, actor_user_id=actor.user.id, action="end", object_id=row.id, team_id=row.team_id,
        now=now,
    )  # fmt: skip
    db.commit()
    logger.info(
        "membership ended membership_id=%s team_id=%s reason=%s grants_ended=%d",
        row.id,
        row.team_id,
        reason.value,
        ended,
    )
    report = None
    if managed.is_self and row.role == TeamRole.ATHLETE.value:
        report = _report(db, actor, row, now)
    return MembershipEndResponse(
        membership=_membership_out(db, row, now),
        grants_ended_count=ended,
        transition_report=report,
    )


# --- transition reports ---------------------------------------------------------------------


def _report_memberships(db: Session, actor: Actor) -> list[Membership]:
    """Ended memberships that revoked at least one of the caller's grants, plus the caller's own
    ended athlete memberships."""
    revoking = select(Grant.ended_by_membership_id).where(
        Grant.owner_athlete_id == actor.athlete.id, Grant.ended_by_membership_id.is_not(None)
    )
    return list(
        db.scalars(
            select(Membership).where(
                Membership.team_id.is_not(None),
                Membership.status == ENDED,
                Membership.accepted_at.is_not(None),
                or_(
                    Membership.id.in_(revoking),
                    (Membership.user_id == actor.user.id)
                    & (Membership.role == TeamRole.ATHLETE.value),
                ),
            )
        ).all()
    )


def _report(
    db: Session, actor: Actor, membership: Membership, now: datetime
) -> TransitionReportOut:
    """Computed from stored rows (P7-D8): the grants this end revoked from the caller (grantee
    name only once they had accepted, as everywhere), and the restriction summaries that stopped
    being visible (T3: empty until records exist). Nothing is copied."""
    grants = db.scalars(
        select(Grant)
        .where(
            Grant.ended_by_membership_id == membership.id,
            Grant.owner_athlete_id == actor.athlete.id,
        )
        .order_by(Grant.revoked_at, Grant.id)
    ).all()
    names = display_names(db, [membership.user_id, *(g.grantee_user_id for g in grants)])
    org_names, team_names = _names_of(db, [membership.organization_id], [membership.team_id])
    ended_at = membership.valid_to or membership.updated_at
    summaries: list[TransitionSummaryItem] = summaries_no_longer_visible(
        db, actor.athlete, membership, grants, names
    )
    return TransitionReportOut(
        membership_id=membership.id,
        organization_name=org_names.get(membership.organization_id, ""),
        team_name=team_names.get(membership.team_id, "") if membership.team_id else "",
        member_display_name=(
            names.get(membership.user_id) if membership.user_id is not None else None
        ),
        you_left=membership.user_id == actor.user.id,
        ended_at=ended_at,
        grants_ended=[
            TransitionGrantItem(
                grant_id=grant.id,
                grantee_display_name=(
                    names.get(grant.grantee_user_id)
                    if grant.accepted_at is not None and grant.grantee_user_id is not None
                    else None
                ),
                role=known_role(grant.role),
                categories=known_categories(grant.categories),
                was_until=grant.ends_at,
                ended_at=grant.revoked_at or ended_at,
            )
            for grant in grants
        ],
        summaries_no_longer_visible=summaries,
        records_note=TRANSITION_RECORDS_NOTE,
    )


def list_transition_reports(
    db: Session, actor: Actor, now: datetime
) -> TransitionReportListResponse:
    memberships = _report_memberships(db, actor)
    reports = [_report(db, actor, m, now) for m in memberships]
    reports.sort(key=lambda r: (r.ended_at, str(r.membership_id)), reverse=True)
    for membership in memberships:
        audit_membership_event(
            db,
            actor_user_id=actor.user.id,
            action="transition_report_read",
            object_id=membership.id,
            team_id=membership.team_id,
            object_type="transition_report",
            subject_athlete_id=actor.athlete.id,
            now=now,
        )
    db.commit()
    return TransitionReportListResponse(items=reports)


def get_transition_report(
    db: Session, actor: Actor, membership_id: uuid.UUID, now: datetime
) -> TransitionReportOut:
    """One of the caller's reports; anyone else's (or an unknown id) is 404."""
    for membership in _report_memberships(db, actor):
        if membership.id == membership_id:
            report = _report(db, actor, membership, now)
            audit_membership_event(
                db,
                actor_user_id=actor.user.id,
                action="transition_report_read",
                object_id=membership.id,
                team_id=membership.team_id,
                object_type="transition_report",
                subject_athlete_id=actor.athlete.id,
                now=now,
            )
            db.commit()
            return report
    raise errors.not_found()
