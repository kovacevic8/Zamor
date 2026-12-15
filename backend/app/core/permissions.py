"""The single permission gate for reading another athlete's data (Phase 5 T1).

docs/PROGRESS.md Decisions 2026-10-11 (Phase 5 defaults) items 1-8 are binding; this module is
where they are enforced. Default deny everywhere:

- `authorize(db, viewer, owner, category, *, now, endpoint)` is the only way a shared-read
  service obtains permission. It returns `None` for the owner, the grant used for anyone else,
  and raises `404 not_found` on every denial (never 403, never revealing that the athlete, the
  grant or the data exists).
- A non-owner is allowed only through a grant from the owner to that viewer that is stored
  `active`, has started, has not ended (`now <= ends_at`), is not revoked and names the
  category. `GRANTABLE_CATEGORIES` bound what any grant can unlock; `journal` and `cycle` are
  never unlocked in Phase 5. Phase 7b: a grant never unlocks a category its role may not hold
  (`app.core.sharing.role_may_hold` over `ROLES_FOR_CATEGORY`: e.g. `clinical` only for physio /
  athletic trainer / clinician, `nutrition` only for nutritionist / physio / athletic trainer /
  clinician), whatever the stored row says.
- While the owner is a minor (age from date of birth in the owner's timezone, not the stored
  `is_minor` flag, so the 18th birthday takes effect on the day): a coach, S&C or physio grant
  must have been approved by a guardian who holds an ACTIVE guardian link to that minor right
  now; a guardian-role grant needs no co-approval but its grantee must hold an ACTIVE link.
  A guardian link alone grants nothing. A `family`-role grant (adult owners only) is
  rejected outright while the owner is a minor, whatever its stored approval (defence in depth;
  Phase 5 T5 decision 3).
- A grant row whose stored role or status is not a known value is inactive everywhere: it
  never allows anything and reads as `revoked` (fail closed; Phase 5 T5 decision 4).
- Every successful non-owner authorisation adds an `access_log` row to the caller's DB session;
  the shared-read service commits it together with the read, so no shared data is returned
  without its log row having been committed.
- At the owner's 18th birthday a `guardian`-role grant made while they were a minor ENDS
  (effective status `expired`, `grant_ended_reason` = `turned_18`): an adult's parent keeps no
  silent access. Coach, S&C and physio grants keep working and are flagged `needs_review`.
- Launch final L3: a grant is stored `pending_acceptance` until its grantee accepts it and
  `declined` once they decline (terminal). Neither is ever effective; both read as their own
  status to the owner (an expired `pending_acceptance` grant reads `expired`).
- `authorize_proposal` is the gate for writing a planning proposal into another athlete's
  inbox (Phase 5 T3): the same rules with the `training` category, logged like a read.
- Phase 7b (P7-D4, P7-D9): a team-scoped grant (`grants.team_id`) is effective only while the
  owner holds an `active` membership of that team and the grantee an `active` membership in a
  staff role (`GRANTEE_STAFF_ROLES`); a suspended membership pauses it (not revoked), an ended
  one has revoked it. Defence in depth for an owner under 18 (the service refuses to create
  such grants): a team-scoped grant or one in an adults-only role (`clinician`, `nutritionist`,
  `sport_psychologist`, `athletic_trainer`) allows nothing at all, and no grant unlocks
  `clinical`, `restriction_summary` or `nutrition`; the grant's other categories behave as
  before.

The status helpers are pure (no DB, no clock): the clock is always passed in.
"""

import logging
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import errors
from app.core.sharing import GRANTABLE_CATEGORIES, DataCategory, role_may_hold
from app.db.models import AccessLogEntry, Athlete, Grant, GuardianLink, Membership, User
from app.schemas.sharing import (
    ADULTS_ONLY_GRANT_ROLES,
    RESTRICTED_FOR_MINOR_CATEGORIES,
    GrantRole,
    GrantStatus,
    GuardianLinkStatus,
)
from app.schemas.teams import GRANTEE_STAFF_ROLES, MembershipStatus

logger = logging.getLogger(__name__)

ADULT_AGE = 18
COOLING_OFF = timedelta(hours=48)
"""Guardian link: time between the minor's acceptance and the link becoming active."""
INVITE_TTL = timedelta(days=7)
MAX_GRANT_PERIOD = timedelta(days=365)

TURNED_18 = "turned_18"
CANCELLED_BY_MINOR = "cancelled_by_minor"
CANCELLED_BY_GUARDIAN = "cancelled_by_guardian"

# Stored values (`grants.status`, `guardian_links.status`).
STORED_GRANT_ACTIVE = GrantStatus.ACTIVE.value
STORED_GRANT_PENDING = GrantStatus.PENDING_GUARDIAN.value
STORED_GRANT_REVOKED = GrantStatus.REVOKED.value
STORED_GRANT_PENDING_ACCEPTANCE = GrantStatus.PENDING_ACCEPTANCE.value
STORED_GRANT_DECLINED = GrantStatus.DECLINED.value
KNOWN_STORED_GRANT_STATES = frozenset(
    {
        STORED_GRANT_ACTIVE,
        STORED_GRANT_PENDING,
        STORED_GRANT_REVOKED,
        STORED_GRANT_PENDING_ACCEPTANCE,
        STORED_GRANT_DECLINED,
    }
)
TERMINAL_STORED_GRANT_STATES = frozenset({STORED_GRANT_REVOKED, STORED_GRANT_DECLINED})
"""Stored states a grant never leaves."""
KNOWN_GRANT_ROLES = frozenset(role.value for role in GrantRole)
LIVE_LINK_STATES = frozenset(
    {GuardianLinkStatus.PENDING_ACCEPTANCE.value, GuardianLinkStatus.COOLING_OFF.value}
)
"""Stored link states that are not terminal (`active` is never stored; it is derived)."""


# --- age (pure) -----------------------------------------------------------------------------


def birthday_at_age(date_of_birth: date, years: int) -> date:
    """The date on which someone born on `date_of_birth` turns `years`. A 29 February birthday
    falls on 1 March in non-leap years (as `app.services.auth.compute_age` counts)."""
    try:
        return date_of_birth.replace(year=date_of_birth.year + years)
    except ValueError:
        return date(date_of_birth.year + years, 3, 1)


def adult_from(athlete: Athlete) -> datetime:
    """The UTC instant of local midnight on the athlete's 18th birthday in their timezone."""
    birthday = birthday_at_age(athlete.date_of_birth, ADULT_AGE)
    local = datetime.combine(birthday, time(0, 0), tzinfo=ZoneInfo(athlete.timezone))
    return local.astimezone(UTC)


def is_minor_at(athlete: Athlete, now: datetime) -> bool:
    """True while `now` is before the athlete's 18th birthday in their own timezone."""
    return now < adult_from(athlete)


def is_adult_at(athlete: Athlete, now: datetime) -> bool:
    return not is_minor_at(athlete, now)


# --- statuses (pure) ------------------------------------------------------------------------


def effective_link_status(
    link: GuardianLink, minor: Athlete, now: datetime
) -> tuple[GuardianLinkStatus, datetime | None, str | None]:
    """`(status, ended_at, ended_reason)` of a link at `now`.

    Terminal stored states win. Otherwise, from the minor's 18th birthday every link is
    `ended` with reason `turned_18` (ended_at = that instant). A `cooling_off` link is `active`
    from `active_from` on.
    """
    if link.status == GuardianLinkStatus.CANCELLED.value:
        return GuardianLinkStatus.CANCELLED, link.ended_at, link.ended_reason
    if link.status == GuardianLinkStatus.ENDED.value:
        return GuardianLinkStatus.ENDED, link.ended_at, link.ended_reason
    turned_18 = adult_from(minor)
    if now >= turned_18:
        return GuardianLinkStatus.ENDED, turned_18, TURNED_18
    if link.status == GuardianLinkStatus.COOLING_OFF.value:
        if link.active_from is not None and now >= link.active_from:
            return GuardianLinkStatus.ACTIVE, None, None
        return GuardianLinkStatus.COOLING_OFF, None, None
    if link.status == GuardianLinkStatus.PENDING_ACCEPTANCE.value:
        return GuardianLinkStatus.PENDING_ACCEPTANCE, None, None
    # Unknown stored value: fail closed.
    return GuardianLinkStatus.ENDED, link.ended_at, link.ended_reason


def link_is_active(link: GuardianLink, minor: Athlete, now: datetime) -> bool:
    return effective_link_status(link, minor, now)[0] is GuardianLinkStatus.ACTIVE


def effective_grant_status(
    grant: Grant,
    owner: Athlete,
    now: datetime,
    active_guardian_ids: Iterable[uuid.UUID],
) -> GrantStatus:
    """The grant's status at `now` given the user ids holding an ACTIVE link to `owner`.

    `revoked` > `declined` > `expired` (`now > ends_at`, or a `guardian`-role grant once the
    owner is 18) > stored `pending_acceptance` > stored `pending_guardian` > minor checks:
    while the owner is a minor, an `active` coach/S&C/physio grant whose approver no longer
    holds an active link, or a guardian-role grant whose grantee no longer does, reads as
    `pending_guardian` (and denies). A row with an
    unknown stored status or role (`is_known_grant`), and a `family` grant while the owner is a
    minor, read as `revoked` (fail closed).
    """
    if grant.status == STORED_GRANT_REVOKED or not is_known_grant(grant):
        return GrantStatus.REVOKED
    if grant.status == STORED_GRANT_DECLINED:
        return GrantStatus.DECLINED
    if now > grant.ends_at or ended_at_18(grant, owner, now):
        return GrantStatus.EXPIRED
    if grant.status == STORED_GRANT_PENDING_ACCEPTANCE:
        return GrantStatus.PENDING_ACCEPTANCE
    if grant.status == STORED_GRANT_PENDING:
        return GrantStatus.PENDING_GUARDIAN
    if grant.status != STORED_GRANT_ACTIVE:
        return GrantStatus.REVOKED
    if is_minor_at(owner, now):
        if grant.role == GrantRole.FAMILY.value:
            return GrantStatus.REVOKED
        guardians = set(active_guardian_ids)
        if grant.role == GrantRole.GUARDIAN.value:
            if grant.grantee_user_id not in guardians:
                return GrantStatus.PENDING_GUARDIAN
        elif grant.guardian_approved_by_user_id not in guardians:
            return GrantStatus.PENDING_GUARDIAN
    return GrantStatus.ACTIVE


def is_known_grant(grant: Grant) -> bool:
    """True when the stored status and role are values this code knows. Anything else (a
    tampered or future row) is inactive everywhere: never effective, never live, listed to the
    owner as `revoked`. Pure."""
    return grant.status in KNOWN_STORED_GRANT_STATES and grant.role in KNOWN_GRANT_ROLES


def ended_at_18(grant: Grant, owner: Athlete, now: datetime) -> bool:
    """True when `grant` is a `guardian`-role grant made while the owner was a minor and the
    owner is 18 at `now` (local midnight of the 18th birthday in their timezone), whatever its
    stored `ends_at`: an adult's parent keeps no silent access. A guardian-role grant made after
    the 18th birthday (an explicit re-grant by the adult) is not affected. Pure."""
    if grant.role != GrantRole.GUARDIAN.value:
        return False
    turned_18 = adult_from(owner)
    return grant.created_at < turned_18 <= now


def grant_ended_reason(grant: Grant, owner: Athlete, now: datetime) -> str | None:
    """`turned_18` when the grant ended because the owner turned 18 before its own end date and
    was not revoked first; None otherwise (live, revoked, or expired at its `ends_at`)."""
    if grant.status in TERMINAL_STORED_GRANT_STATES or not ended_at_18(grant, owner, now):
        return None
    return TURNED_18 if adult_from(owner) <= grant.ends_at else None


def is_live(grant: Grant, owner: Athlete, now: datetime) -> bool:
    """Known, not revoked or declined, not past `ends_at` and not ended at 18 (it may still be
    pending acceptance or a guardian's approval)."""
    return (
        is_known_grant(grant)
        and grant.status not in TERMINAL_STORED_GRANT_STATES
        and now <= grant.ends_at
        and not ended_at_18(grant, owner, now)
    )


def needs_review(grant: Grant, owner: Athlete, now: datetime) -> bool:
    """True for a live grant made while the owner was a minor, not reviewed since they turned
    18 (decision 7: at 18 the athlete reviews every grant). Guardian-role grants have ended by
    then, so they never need review."""
    if not is_live(grant, owner, now):
        return False
    turned_18 = adult_from(owner)
    if now < turned_18 or grant.created_at >= turned_18:
        return False
    return grant.reviewed_at is None or grant.reviewed_at < turned_18


ADULTS_ONLY_GRANT_ROLE_VALUES = frozenset(role.value for role in ADULTS_ONLY_GRANT_ROLES)


def restricted_for_minor(role: str, categories: Iterable[str], team_id: uuid.UUID | None) -> bool:
    """Phase 7b (P7-D9, T2b): True for a grant (or, given one category, a use of it) an owner
    under 18 may never have: team-scoped, an adults-only role (`ADULTS_ONLY_GRANT_ROLES`), or
    naming a `RESTRICTED_FOR_MINOR_CATEGORIES` category. Pure."""
    restricted = {category.value for category in RESTRICTED_FOR_MINOR_CATEGORIES}
    return (
        team_id is not None
        or role in ADULTS_ONLY_GRANT_ROLE_VALUES
        or bool(restricted & set(categories))
    )


def stored_grant_is_consistent(role: str, categories: Iterable[str]) -> bool:
    """True when a stored grant's role is known and every category it names is grantable and
    may be held by that role (`role_may_hold`). A row breaking this can only exist around the
    API; accepting it is refused (T2b). Pure."""
    if role not in KNOWN_GRANT_ROLES:
        return False
    for value in categories:
        try:
            category = DataCategory(value)
        except ValueError:
            return False
        if category not in GRANTABLE_CATEGORIES or not role_may_hold(role, category):
            return False
    return True


def grant_allows(
    grant: Grant,
    owner: Athlete,
    category: DataCategory,
    now: datetime,
    active_guardian_ids: Iterable[uuid.UUID],
) -> bool:
    """Pure core of `authorize` for one grant (the viewer match is the caller's job)."""
    if category not in GRANTABLE_CATEGORIES:
        return False
    if category.value not in grant.categories:
        return False
    if now < grant.starts_at:
        return False
    if grant.role not in KNOWN_GRANT_ROLES:
        return False
    if not role_may_hold(grant.role, category):
        return False  # Phase 7b P7-D3: e.g. a coach grant never unlocks `clinical`
    if grant.role == GrantRole.FAMILY.value and is_minor_at(owner, now):
        return False  # decision 3: a minor's account never has an effective family grant
    if is_minor_at(owner, now) and restricted_for_minor(
        grant.role, [category.value], grant.team_id
    ):
        # Phase 7b P7-D9, whatever is stored: a minor's team-scoped or adults-only-role grant
        # allows nothing, and no grant of a minor unlocks a restricted-for-minor category.
        return False
    return effective_grant_status(grant, owner, now, active_guardian_ids) is GrantStatus.ACTIVE


# --- DB helpers -----------------------------------------------------------------------------


def active_guardian_ids(db: Session, minor: Athlete, now: datetime) -> set[uuid.UUID]:
    """User ids holding an ACTIVE guardian link to `minor` at `now` (empty once they are 18)."""
    if is_adult_at(minor, now):
        return set()
    links = db.scalars(
        select(GuardianLink).where(
            GuardianLink.minor_athlete_id == minor.id,
            GuardianLink.status == GuardianLinkStatus.COOLING_OFF.value,
        )
    ).all()
    return {link.guardian_user_id for link in links if link_is_active(link, minor, now)}


STAFF_ROLE_VALUES = frozenset(role.value for role in GRANTEE_STAFF_ROLES)


def active_member(
    db: Session,
    user_id: uuid.UUID | None,
    team_id: uuid.UUID,
    *,
    staff: bool = False,
    role: str | None = None,
) -> bool:
    """True when `user_id` holds a stored `active` membership of `team_id` (in a staff role
    from `GRANTEE_STAFF_ROLES` when `staff`; in exactly `role` when given). A `suspended`,
    `invited` or `ended` row is not active."""
    if user_id is None:
        return False
    query = (
        select(func.count())
        .select_from(Membership)
        .where(
            Membership.team_id == team_id,
            Membership.user_id == user_id,
            Membership.status == MembershipStatus.ACTIVE.value,
        )
    )
    if staff:
        query = query.where(Membership.role.in_(STAFF_ROLE_VALUES))
    if role is not None:
        query = query.where(Membership.role == role)
    return bool(db.scalar(query))


def team_scope_active(db: Session, grant: Grant, owner: Athlete) -> bool:
    """Phase 7b (P7-D4, P7-D32): True for a personal grant; for a team-scoped grant, True only
    while the owner and the grantee both hold an `active` membership of the team, the grantee's
    in a staff role equal to the grant's role (a team nutritionist's grant there can only be a
    `nutritionist` grant; a stored grant whose role differs allows nothing). While either is
    suspended the grant stays stored as it is but allows nothing."""
    if grant.team_id is None:
        return True
    return active_member(db, owner.user_id, grant.team_id) and active_member(
        db, grant.grantee_user_id, grant.team_id, staff=True, role=grant.role
    )


class _AnyScope:
    """Marker type of `ANY_SCOPE`."""

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "ANY_SCOPE"


ANY_SCOPE = _AnyScope()
"""`team_scope` of `find_effective_grant` / `authorize` when the read is not scoped by team
(every pre-records shared read: sessions, load, wellness, ...). Records pass the record's own
`team_id` (None for a personal record), so only a grant of exactly that scope can read it."""

TeamScope = uuid.UUID | None | _AnyScope


def grant_status_now(db: Session, grant: Grant, owner: Athlete, now: datetime) -> GrantStatus:
    return effective_grant_status(grant, owner, now, active_guardian_ids(db, owner, now))


def find_effective_grant(
    db: Session,
    viewer: User,
    owner: Athlete,
    category: DataCategory,
    *,
    now: datetime,
    team_scope: TeamScope = ANY_SCOPE,
    roles: Iterable[str] | None = None,
    predicate: Callable[[Grant], bool] | None = None,
) -> Grant | None:
    """The grant from `owner` to `viewer` that allows `category` at `now`, or None.

    Pure lookup: no log row, no exception. Never use it to return data; data reads go through
    `authorize`. Used where the caller must decide something before a logged read (the coach
    digest's `digest` option for minors) or where nothing of the owner's is returned to the
    viewer (hiding a lapsed coach's pending proposals from the athlete's own list).

    Phase 7b T3: `team_scope` (a team id, or None for personal grants only) keeps only grants
    whose `team_id` equals it (P7-D4: a record with `team_id = T` is read only through a grant
    with `team_id = T`, a personal record only through a grant with no team); `roles` keeps
    only grants in one of those roles (`READER_ROLES_FOR_RECORD_TYPE`,
    `WRITER_ROLES_FOR_RECORD_TYPE`).

    `predicate` keeps only grants it accepts (the coach digest: `digest` on). Since P7-D17 a
    personal and a team-scoped grant to the same person can coexist, so a caller that needs a
    property of the grant (role, `digest`) must pass it here rather than test the first
    effective grant afterwards.
    """
    if owner.user_id == viewer.id or not viewer.is_active:
        return None
    query = select(Grant).where(
        Grant.owner_athlete_id == owner.id,
        Grant.grantee_user_id == viewer.id,
        Grant.status == STORED_GRANT_ACTIVE,
    )
    if not isinstance(team_scope, _AnyScope):
        query = query.where(
            Grant.team_id.is_(None) if team_scope is None else Grant.team_id == team_scope
        )
    if roles is not None:
        allowed = set(roles)
        if not allowed:
            return None
        query = query.where(Grant.role.in_(allowed))
    candidates = db.scalars(query.order_by(Grant.created_at, Grant.id)).all()
    if not candidates:
        return None
    guardians = active_guardian_ids(db, owner, now)
    for grant in candidates:
        if predicate is not None and not predicate(grant):
            continue
        if grant_allows(grant, owner, category, now, guardians) and team_scope_active(
            db, grant, owner
        ):
            return grant
    return None


def authorize(
    db: Session,
    viewer: User,
    owner: Athlete,
    category: DataCategory,
    *,
    now: datetime,
    endpoint: str,
    team_scope: TeamScope = ANY_SCOPE,
    roles: Iterable[str] | None = None,
    predicate: Callable[[Grant], bool] | None = None,
) -> Grant | None:
    """Allow `viewer` to read `owner`'s `category` data at `now`, or raise `404 not_found`.

    Returns None when the viewer is the owner (no log row), else the grant that allowed the
    read, after adding an `access_log` row (viewer, owner, grant, category, `endpoint`) to `db`
    without committing: the caller commits it with the read. Logs ids only. `team_scope` and
    `roles` / `predicate` narrow the grants considered (`find_effective_grant`), so the logged
    grant is the one that allowed the read.
    """
    if owner.user_id == viewer.id:
        return None
    grant = find_effective_grant(
        db,
        viewer,
        owner,
        category,
        now=now,
        team_scope=team_scope,
        roles=roles,
        predicate=predicate,
    )
    if grant is None:
        logger.info(
            "shared read denied owner_athlete_id=%s viewer_user_id=%s category=%s",
            owner.id,
            viewer.id,
            category.value,
        )
        raise errors.not_found()
    db.add(
        AccessLogEntry(
            owner_athlete_id=owner.id,
            viewer_user_id=viewer.id,
            grant_id=grant.id,
            category=category.value,
            endpoint=endpoint,
            created_at=now,
            updated_at=now,
        )
    )
    db.flush()
    logger.info(
        "shared read allowed owner_athlete_id=%s viewer_user_id=%s grant_id=%s category=%s",
        owner.id,
        viewer.id,
        grant.id,
        category.value,
    )
    return grant


PROPOSER_ROLES: frozenset[str] = frozenset({GrantRole.COACH.value, GrantRole.S_AND_C.value})
"""Grant roles whose grantee may send planning proposals (never physio, guardian or family)."""

DIGEST_ROLES: frozenset[str] = frozenset(
    {
        GrantRole.COACH.value,
        GrantRole.S_AND_C.value,
        GrantRole.PHYSIO.value,
        GrantRole.ATHLETIC_TRAINER.value,
    }
)
"""Grant roles that put the owner in the grantee's coach exception digest. T2b: the athletic
trainer like the physio; never nutritionist or sport psychologist (least privilege, P7-D25)."""

ENDPOINT_PROPOSE = "planning.propose"
"""`access_log.endpoint` of a planning proposal (`POST /planning/groups`)."""


def authorize_proposal(db: Session, proposer: User, owner: Athlete, *, now: datetime) -> Grant:
    """Allow `proposer` to put a planned session into `owner`'s proposals, or raise 404.

    A proposal is a write into the athlete's own space, not a read, but it needs the same
    permission as reading their training: an effective grant from `owner` to `proposer` naming
    `training` (for a minor: approved by a guardian with an ACTIVE link) whose role is in
    `PROPOSER_ROLES` (coach, s_and_c). Any other role is the same 404 as no grant, with no log
    row. It is logged like a
    read (`access_log` row, category `training`, endpoint `planning.propose`) so the athlete
    sees it in "who viewed what". Proposing to oneself is a 404 (own plans have their own
    endpoint). Nothing is committed here.
    """
    if owner.user_id == proposer.id:
        raise errors.not_found()
    effective = find_effective_grant(
        db, proposer, owner, DataCategory.TRAINING, now=now, roles=PROPOSER_ROLES
    )
    if effective is None:
        logger.info("proposal denied owner_athlete_id=%s viewer_user_id=%s", owner.id, proposer.id)
        raise errors.not_found()
    grant = authorize(
        db,
        proposer,
        owner,
        DataCategory.TRAINING,
        now=now,
        endpoint=ENDPOINT_PROPOSE,
        roles=PROPOSER_ROLES,
    )
    if grant is None:  # unreachable: the owner case is handled above
        raise errors.not_found()
    return grant


def owner_or_404(db: Session, athlete_id: uuid.UUID) -> Athlete:
    """The athlete row for a shared read, or 404 (same response as a denial)."""
    athlete = db.get(Athlete, athlete_id)
    if athlete is None:
        raise errors.not_found()
    return athlete


# --- Phase 7b actors ------------------------------------------------------------------------


@dataclass(frozen=True)
class Actor:
    """The signed-in caller of a Phase 7b endpoint: the account and its athlete row, already
    checked to be 18 or over (`app.api.deps.AdultActor`)."""

    user: User
    athlete: Athlete


def require_adult(user: User, athlete: Athlete, now: datetime) -> Actor:
    """`Actor` for an adult caller, else `403 adults_only` (P7-D9). Age from the date of birth
    in the athlete's own timezone at `now`, never the stored `is_minor` flag."""
    if is_minor_at(athlete, now):
        logger.info("adults only refused user_id=%s", user.id)
        raise errors.adults_only()
    return Actor(user=user, athlete=athlete)
