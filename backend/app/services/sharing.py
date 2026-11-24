"""Owner-side sharing: grants, guardian invites and links (the minor's side), the access log and
the "Shared with N people" summary (docs/API.md "Sharing (Phase 5)", "Guardian links",
"Access log").

Only the owner athlete creates, edits and revokes their grants; there is no parameter through
which anyone else can name an owner. Every lookup is filtered by the caller's athlete id, so
another athlete's grant or link is a 404. Log lines carry ids only: never emails, invite codes,
purposes or display names.

Launch final L3 (neutral creation, acceptance): `POST /sharing/grants` answers the same way
whether or not the typed email has an account. The email is never stored: only a keyed HMAC
(`grantee_email_hash`) and a masked hint for the owner. A grant starts `pending_acceptance`; it
is attached to an account (`grantee_user_id`) only when that account is active, adult and has
verified the same email, at creation or later (`attach_invitations`: on verification and when
the person opens their invitations), and goes live only when that person accepts
(`accept_invitation`). Only an already verified adult account is emailed about it; an unknown
address never is.

Phase 7b (docs/API.md "Team-scoped grants"): a grant may carry a `team_id`. The owner must be an
active member of that team to create it (404 otherwise) and the grantee an active staff member of
it to accept it (409 `team_membership_required`). One live grant per person and scope: a personal
grant and a team-scoped grant to the same person can coexist. A team-scoped grant, a `clinician`
grant and any grant naming `clinical` / `restriction_summary` are refused for an owner under 18
(403 `adults_only` to the owner; a grantee asked to accept such a row gets a 404, P7-D12).
"""

import hashlib
import hmac
import logging
import secrets
import time
import uuid
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.core.email import OutgoingEmail, grant_invitation_email
from app.core.permissions import (
    CANCELLED_BY_MINOR,
    COOLING_OFF,
    INVITE_TTL,
    KNOWN_GRANT_ROLES,
    MAX_GRANT_PERIOD,
    STORED_GRANT_ACTIVE,
    STORED_GRANT_DECLINED,
    STORED_GRANT_PENDING,
    STORED_GRANT_PENDING_ACCEPTANCE,
    STORED_GRANT_REVOKED,
    TERMINAL_STORED_GRANT_STATES,
    active_guardian_ids,
    active_member,
    effective_grant_status,
    effective_link_status,
    grant_ended_reason,
    is_adult_at,
    is_live,
    is_minor_at,
    needs_review,
    restricted_for_minor,
    stored_grant_is_consistent,
)
from app.core.rate_limit import DatabaseRateLimiter
from app.core.sharing import DataCategory, role_may_hold
from app.db.models import (
    AccessLogEntry,
    Athlete,
    Grant,
    GuardianInvite,
    GuardianLink,
    Membership,
    User,
)
from app.schemas.sharing import (
    ADULT_GRANTEE_ROLES,
    AccessLogItem,
    AccessLogResponse,
    GrantCreate,
    GrantListResponse,
    GrantOut,
    GrantPatch,
    GrantRole,
    GrantStatus,
    GuardianInviteCreated,
    GuardianLinkListResponse,
    GuardianLinkOut,
    GuardianLinkStatus,
    InvitationAcceptRequest,
    InvitationDecision,
    InvitationListResponse,
    InvitationOut,
    SharingSummary,
)
from app.schemas.teams import MembershipStatus

logger = logging.getLogger(__name__)

CODE_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
"""30 symbols without look-alikes (no I, L, O, U, 0, 1)."""
CODE_LENGTH = 12
"""12 symbols from 30 is about 59 bits: not guessable within the 7-day validity."""

ADULT_GRANTEE_ROLE_VALUES = frozenset(role.value for role in ADULT_GRANTEE_ROLES)
_EMAIL_HASH_LABEL = b"athleteos/grant-invite-email/v1"
INVITATION_EMAIL_INTERVAL = timedelta(days=7)
"""At most one invitation email per owner and invited address in this period."""
INVITATIONS_PATH = "/shared"
"""Where the invitation email points (the app's "Shared with you" area; no token, no data)."""


# --- shared helpers -------------------------------------------------------------------------


def display_names(db: Session, user_ids: Iterable[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    """`user_id -> athlete display name` for the given users (every user has an athlete row)."""
    ids = {user_id for user_id in user_ids if user_id is not None}
    if not ids:
        return {}
    rows = db.execute(select(Athlete.user_id, Athlete.display_name).where(Athlete.user_id.in_(ids)))
    return {user_id: name for user_id, name in rows}


def athlete_of_user(db: Session, user_id: uuid.UUID) -> Athlete | None:
    return db.scalar(select(Athlete).where(Athlete.user_id == user_id))


def revoked_by_label(grant: Grant, owner: Athlete) -> Literal["athlete", "guardian", "team"] | None:
    """Who ended a revoked grant. Phase 7b: `team` when a team membership end revoked it
    (`ended_by_membership_id`), or when someone other than the owner revoked a team-scoped grant
    (an admin or manager ending a membership; a guardian never holds a team-scoped grant)."""
    if grant.status != STORED_GRANT_REVOKED:
        return None
    if grant.ended_by_membership_id is not None:
        return "team"
    if grant.revoked_by_user_id is None:
        return None
    if grant.revoked_by_user_id == owner.user_id:
        return "athlete"
    return "team" if grant.team_id is not None else "guardian"


def known_role(value: str) -> GrantRole | None:
    """The stored role as a `GrantRole`, None for an unknown stored value."""
    return GrantRole(value) if value in KNOWN_GRANT_ROLES else None


def name_of(names: dict[uuid.UUID, str], user_id: uuid.UUID | None) -> str | None:
    return None if user_id is None else names.get(user_id)


def keyed_email_hash(email: str, settings: Settings, label: bytes) -> str:
    """HMAC-SHA256 (hex) of the trimmed, lowercased email under a key derived from
    `RATE_LIMIT_PEPPER` (else `JWT_SECRET`) and `label`, so each use (grant invitations, team
    invitations) has its own key, different from every rate-limit bucket key."""
    secret = settings.rate_limit_pepper or settings.jwt_secret
    key = hmac.new(secret.get_secret_value().encode(), label, hashlib.sha256).digest()
    return hmac.new(key, email.strip().lower().encode(), hashlib.sha256).hexdigest()


def grantee_email_hash(email: str, settings: Settings) -> str:
    """`keyed_email_hash` with the grant-invitation label; rotating the secret orphans
    invitations still waiting for an account (documented in docs/DATA_MODEL.md)."""
    return keyed_email_hash(email, settings, _EMAIL_HASH_LABEL)


def mask_email(email: str) -> str:
    """`bo@example.com` -> `b***@example.com`: what the owner typed, without the address."""
    local, _, domain = email.strip().lower().partition("@")
    return f"{local[:1]}***@{domain}"


def known_categories(values: Iterable[str]) -> list[DataCategory]:
    """The stored category values that are `DataCategory` members, in stored order."""
    known = {category.value for category in DataCategory}
    return [DataCategory(value) for value in values if value in known]


def to_grant_out(
    grant: Grant,
    owner: Athlete,
    now: datetime,
    guardians: set[uuid.UUID],
    names: dict[uuid.UUID, str],
) -> GrantOut:
    """The owner's view of `grant`. A row with an unknown stored role or status is listed, never
    a 500: status `revoked` (inactive everywhere, `is_known_grant`), `role` null when the stored
    role is unknown, and only the known category values (Phase 5 T5 decision 4)."""
    return GrantOut(
        id=grant.id,
        role=known_role(grant.role),
        categories=known_categories(grant.categories),
        purpose=grant.purpose,
        grantee_display_name=(
            name_of(names, grant.grantee_user_id) if grant.accepted_at is not None else None
        ),
        grantee_email_hint=grant.grantee_email_hint,
        starts_at=grant.starts_at,
        ends_at=grant.ends_at,
        status=effective_grant_status(grant, owner, now, guardians),
        digest=grant.digest,
        needs_review=needs_review(grant, owner, now),
        guardian_approved_at=grant.guardian_approved_at,
        revoked_at=grant.revoked_at,
        revoked_by=revoked_by_label(grant, owner),
        ended_reason="turned_18" if grant_ended_reason(grant, owner, now) else None,
        accepted_at=grant.accepted_at,
        declined_at=grant.declined_at,
        team_id=grant.team_id,
        created_at=grant.created_at,
        updated_at=grant.updated_at,
    )


def _owned_grant(db: Session, owner: Athlete, grant_id: uuid.UUID, *, lock: bool = False) -> Grant:
    """The owner's grant, else 404. `lock` takes the row lock (Postgres `FOR UPDATE`) and
    re-reads the row, so a concurrent guardian approval (`guardian.approve_grant`, which locks
    the same row) is either fully seen or waits for this transaction."""
    query = select(Grant).where(Grant.id == grant_id, Grant.owner_athlete_id == owner.id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    grant = db.scalar(query)
    if grant is None:
        raise errors.not_found()
    return grant


def _check_period(starts_at: datetime, ends_at: datetime, now: datetime) -> None:
    if ends_at <= now or ends_at > starts_at + MAX_GRANT_PERIOD:
        raise errors.invalid_grant_period(MAX_GRANT_PERIOD.days)


def _single(grant: Grant, owner: Athlete, db: Session, now: datetime) -> GrantOut:
    guardians = active_guardian_ids(db, owner, now)
    return to_grant_out(grant, owner, now, guardians, display_names(db, [grant.grantee_user_id]))


# --- grants ---------------------------------------------------------------------------------


def list_grants(db: Session, owner: Athlete, now: datetime) -> GrantListResponse:
    grants = db.scalars(
        select(Grant)
        .where(Grant.owner_athlete_id == owner.id)
        .order_by(Grant.created_at.desc(), Grant.id)
    ).all()
    guardians = active_guardian_ids(db, owner, now)
    names = display_names(db, [grant.grantee_user_id for grant in grants])
    return GrantListResponse(
        items=[to_grant_out(grant, owner, now, guardians, names) for grant in grants]
    )


def eligible_account(db: Session, user: User | None, now: datetime) -> bool:
    """True for an active account with a verified email whose athlete is 18 or older: the only
    accounts an invitation (a grant's, or a team's in Phase 7b) is attached to (and emailed).
    Runs the same queries for None (an unknown email) as for an account, so both take comparable
    time."""
    athlete = athlete_of_user(db, user.id if user is not None else uuid.uuid4())
    return (
        user is not None
        and user.is_active
        and user.email_verified_at is not None
        and athlete is not None
        and is_adult_at(athlete, now)
    )


def _same_scope(team_id: uuid.UUID | None) -> ColumnElement[bool]:
    """Grants in the same scope: the same team, or (for a personal grant) no team."""
    return Grant.team_id.is_(None) if team_id is None else Grant.team_id == team_id


def _team_role_mismatch(db: Session, user_id: uuid.UUID, team_id: uuid.UUID, role: str) -> bool:
    """P7-D32: True when `user_id` holds an open (active or suspended) membership of `team_id`
    in a role other than `role`. Not a member yet: False (accepting needs the membership)."""
    roles = set(
        db.scalars(
            select(Membership.role).where(
                Membership.team_id == team_id,
                Membership.user_id == user_id,
                Membership.status.in_(
                    [MembershipStatus.ACTIVE.value, MembershipStatus.SUSPENDED.value]
                ),
            )
        ).all()
    )
    return bool(roles) and role not in roles


def create_grant(
    db: Session,
    owner: Athlete,
    payload: GrantCreate,
    settings: Settings,
    limiter: DatabaseRateLimiter,
    now: datetime,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[GrantOut, list[OutgoingEmail]]:
    """Invite one person (by email) to receive named categories in one role.

    Neutral (launch final L3): for coach / S&C / physio / family the answer, the stored row
    (apart from `grantee_user_id`) and the timing (`GRANT_CREATE_MIN_RESPONSE_SECONDS` floor)
    are the same whether the email is unknown, unverified, an under-18 account, a deactivated
    account or a verified adult. The grant is always `pending_acceptance` with no grantee
    display name. It is attached to the account at once only when that account is an active,
    verified adult (who is then emailed, after the response); otherwise it waits
    (`attach_invitations`). Rate limited per owner, every attempt counted, before anything else.

    Kept from Phase 5: family is adults-only (422 `family_not_applicable`), guardian is
    minors-only (422 `guardian_not_applicable`) and its grantee must hold an ACTIVE guardian link
    to the owner (422 otherwise: the minor knows their linked guardians, so this reveals
    nothing new); the end date rule; one live grant per typed email (409 `grant_exists`, keyed by
    the email hash, so it answers the same for known and unknown emails). The caller's own email
    is 422 (compared with the caller's own address only).
    """
    retry_after = limiter.consume(db, f"athlete:{owner.id}")
    if retry_after is not None:
        logger.info("grant create rate limited owner_athlete_id=%s", owner.id)
        raise errors.grant_create_rate_limited(retry_after)
    started = clock()
    role = GrantRole(payload.role)
    owner_minor = is_minor_at(owner, now)
    categories = [category.value for category in payload.categories]
    if owner_minor and restricted_for_minor(role.value, categories, payload.team_id):
        # Phase 7b P7-D9 / T2b: never a team-scoped grant, an adults-only role (clinician,
        # nutritionist, sport psychologist, athletic trainer) or a restricted category.
        logger.info("grant create refused (adults only) owner_athlete_id=%s", owner.id)
        raise errors.adults_only()
    if payload.team_id is not None and not active_member(db, owner.user_id, payload.team_id):
        raise errors.not_found()
    if role is GrantRole.FAMILY and owner_minor:
        raise errors.family_not_applicable()
    if role is GrantRole.GUARDIAN and not owner_minor:
        raise errors.guardian_not_applicable()
    owner_user = db.get(User, owner.user_id)
    if owner_user is None or payload.grantee_email == owner_user.email.strip().lower():
        raise errors.grantee_is_self()
    _check_period(now, payload.ends_at, now)

    email_hash = grantee_email_hash(payload.grantee_email, settings)
    grantee = db.scalar(select(User).where(User.email == payload.grantee_email))
    eligible = eligible_account(db, grantee, now)
    if role is GrantRole.GUARDIAN:
        if grantee is None or grantee.id not in active_guardian_ids(db, owner, now):
            raise errors.guardian_grantee_not_eligible()
        attach_to: User | None = grantee
    else:
        attach_to = grantee if eligible else None
    if (
        payload.team_id is not None
        and attach_to is not None
        and _team_role_mismatch(db, attach_to.id, payload.team_id, role.value)
    ):
        # P7-D32: in a team, the grant's role is the grantee's membership role there.
        logger.info("grant create refused (team role) owner_athlete_id=%s", owner.id)
        raise errors.team_role_mismatch()

    # Lock the owner's row (Postgres) so two concurrent creates cannot both pass the
    # one-live-grant-per-grantee check below.
    db.get(Athlete, owner.id, with_for_update=True, populate_existing=True)
    same_person = Grant.grantee_email_hash == email_hash
    if role is GrantRole.GUARDIAN and attach_to is not None:
        # A linked guardian's identity is known to the minor: also match grants made before
        # emails were hashed.
        same_person = same_person | (Grant.grantee_user_id == attach_to.id)
    existing = db.scalars(
        select(Grant).where(
            Grant.owner_athlete_id == owner.id,
            same_person,
            _same_scope(payload.team_id),
            Grant.status.not_in(TERMINAL_STORED_GRANT_STATES),
        )
    ).all()
    if any(is_live(grant, owner, now) for grant in existing):
        db.rollback()
        raise errors.grant_exists()

    grant = Grant(
        owner_athlete_id=owner.id,
        grantee_user_id=None if attach_to is None else attach_to.id,
        grantee_email_hash=email_hash,
        grantee_email_hint=mask_email(payload.grantee_email),
        role=role.value,
        categories=categories,
        purpose=payload.purpose,
        starts_at=now,
        ends_at=payload.ends_at,
        status=STORED_GRANT_PENDING_ACCEPTANCE,
        digest=payload.digest,
        created_by_user_id=owner.user_id,
        reviewed_at=now,
        team_id=payload.team_id,
        created_at=now,
        updated_at=now,
    )
    # At most one invitation email per owner and address per 7 days (final review): an owner who
    # revokes and re-invites cannot flood someone's inbox. Asked for every email, known or not.
    recently_invited = db.scalar(
        select(Grant.id)
        .where(
            Grant.owner_athlete_id == owner.id,
            Grant.grantee_email_hash == email_hash,
            Grant.created_at > now - INVITATION_EMAIL_INTERVAL,
        )
        .limit(1)
    )
    db.add(grant)
    db.commit()
    messages: list[OutgoingEmail] = []
    if (
        attach_to is not None
        and attach_to.email_verified_at is not None
        and recently_invited is None
    ):
        messages.append(
            grant_invitation_email(attach_to.email, f"{settings.public_base_url}{INVITATIONS_PATH}")
        )
    logger.info(
        "grant created owner_athlete_id=%s grant_id=%s role=%s status=%s categories=%s",
        owner.id,
        grant.id,
        role.value,
        grant.status,
        ",".join(grant.categories),
    )
    out = _single(grant, owner, db, now)
    remaining = settings.grant_create_min_response_seconds - (clock() - started)
    if remaining > 0:
        sleep(remaining)
    return out, messages


def patch_grant(
    db: Session,
    owner: Athlete,
    grant_id: uuid.UUID,
    payload: GrantPatch,
    now: datetime,
    *,
    verified: bool = True,
) -> GrantOut:
    """Edit categories, end date, purpose or digest; any PATCH marks the grant reviewed.

    A grant still `pending_acceptance` stays so (the person accepts what it says when they
    answer). A revoked, declined or expired grant (including a guardian-role grant ended at
    18) cannot be edited (409). While the owner is a minor, a change that widens a coach /
    S&C / physio grant (a new category, digest on, a later end date) sends it back to
    `pending_guardian` and clears the approval. Once the owner is 18, their
    PATCH (their own review) activates a grant left `pending_guardian` from their minority.
    The grant row is locked while this is decided and written.
    """
    # Locked: without it, an approval committed between this read and the write would survive
    # a widening edit (the write would not touch status or approver, unchanged from the stale
    # read), leaving the widened grant approved (hardening H6, test_hardening_postgres.py).
    grant = _owned_grant(db, owner, grant_id, lock=True)
    if not is_live(grant, owner, now):
        db.rollback()
        raise errors.invalid_grant_state()
    widened = False
    if payload.categories is not None:
        new = [category.value for category in payload.categories]
        added = [c for c in payload.categories if c.value not in set(grant.categories)]
        if any(not role_may_hold(grant.role, category) for category in added):
            # Phase 7b P7-D3: the stored role decides (`ROLES_FOR_CATEGORY`).
            db.rollback()
            raise errors.category_not_allowed_for_role()
        widened = widened or not set(new) <= set(grant.categories)
        grant.categories = new
    if payload.ends_at is not None:
        try:
            _check_period(grant.starts_at, payload.ends_at, now)
        except errors.ApiError:
            # Release the row lock now (and drop the category edit above), as approve_grant does.
            db.rollback()
            raise
        widened = widened or payload.ends_at > grant.ends_at
        grant.ends_at = payload.ends_at
    if payload.purpose is not None:
        grant.purpose = payload.purpose
    if payload.digest is not None:
        widened = widened or (payload.digest and not grant.digest)
        grant.digest = payload.digest

    if widened and not verified:
        # L6 decision (a): widening sharing needs a confirmed email, like creating it;
        # narrowing and reviewing never do (a pre-launch account can always reduce sharing).
        db.rollback()
        raise errors.email_not_verified()
    owner_minor = is_minor_at(owner, now)
    if (
        widened
        and owner_minor
        and restricted_for_minor(grant.role, grant.categories, grant.team_id)
    ):
        # Phase 7b P7-D9 (closes the T1 known gap): a minor never widens into a team-scoped,
        # adults-only-role or restricted-category grant.
        db.rollback()
        raise errors.adults_only()
    if grant.status == STORED_GRANT_PENDING_ACCEPTANCE:
        # Not accepted yet: the edit changes what the person is asked to accept; the guardian
        # step (for a minor) comes after acceptance, with the grant as it is then.
        pass
    elif owner_minor and grant.role != GrantRole.GUARDIAN.value and widened:
        grant.status = STORED_GRANT_PENDING
        grant.guardian_approved_by_user_id = None
        grant.guardian_approved_at = None
    elif not owner_minor and grant.status == STORED_GRANT_PENDING:
        grant.status = STORED_GRANT_ACTIVE
    grant.reviewed_at = now
    grant.updated_at = now
    db.commit()
    logger.info(
        "grant patched owner_athlete_id=%s grant_id=%s status=%s widened=%s",
        owner.id,
        grant.id,
        grant.status,
        widened,
    )
    return _single(grant, owner, db, now)


def revoke(grant: Grant, by_user_id: uuid.UUID, now: datetime) -> None:
    """Mark `grant` revoked (no commit). Idempotent: a revoked grant keeps its first record, and a
    declined one stays declined (both terminal)."""
    if grant.status in TERMINAL_STORED_GRANT_STATES:
        return
    grant.status = STORED_GRANT_REVOKED
    grant.revoked_by_user_id = by_user_id
    grant.revoked_at = now
    grant.updated_at = now


def revoke_grant(db: Session, owner: Athlete, grant_id: uuid.UUID, now: datetime) -> GrantOut:
    """Locked like `accept_invitation`: a revoke racing an acceptance either lands after it
    (revoked) or before it (the acceptance is then refused); it is never undone."""
    grant = _owned_grant(db, owner, grant_id, lock=True)
    revoke(grant, owner.user_id, now)
    db.commit()
    logger.info("grant revoked owner_athlete_id=%s grant_id=%s by=owner", owner.id, grant.id)
    return _single(grant, owner, db, now)


def summary(db: Session, owner: Athlete, now: datetime) -> SharingSummary:
    grants = db.scalars(select(Grant).where(Grant.owner_athlete_id == owner.id)).all()
    guardians = active_guardian_ids(db, owner, now)
    statuses = [(grant, effective_grant_status(grant, owner, now, guardians)) for grant in grants]
    return SharingSummary(
        shared_with_count=len(
            {
                grant.grantee_user_id
                for grant, status in statuses
                if status is GrantStatus.ACTIVE and grant.grantee_user_id is not None
            }
        ),
        pending_guardian_count=sum(
            1 for _, status in statuses if status is GrantStatus.PENDING_GUARDIAN
        ),
        needs_review_count=sum(1 for grant in grants if needs_review(grant, owner, now)),
        pending_acceptance_count=sum(
            1 for _, status in statuses if status is GrantStatus.PENDING_ACCEPTANCE
        ),
    )


# --- invitations (the grantee's side, launch final L3) ---------------------------------------


def attach_invitations(db: Session, user: User, settings: Settings, now: datetime) -> int:
    """Attach every waiting invitation addressed to `user`'s email (by hash) to `user`, when the
    account is active, verified and adult. No commit; returns how many were attached. Called
    when an email is verified (signup link, password reset, email change) and before the
    invitations are read or answered (covers an account that has since turned 18). Never
    attaches an owner's own grant to them. The grant stays `pending_acceptance`."""
    if not eligible_account(db, user, now):
        return 0
    athlete = athlete_of_user(db, user.id)
    waiting = db.scalars(
        select(Grant).where(
            Grant.grantee_user_id.is_(None),
            Grant.grantee_email_hash == grantee_email_hash(user.email, settings),
            Grant.status == STORED_GRANT_PENDING_ACCEPTANCE,
        )
    ).all()
    ids = [
        grant.id
        for grant in waiting
        if (athlete is None or grant.owner_athlete_id != athlete.id) and now <= grant.ends_at
    ]
    if not ids:
        return 0
    # Only `grantee_user_id` changes: `updated_at` is set to itself so its `onupdate` does not
    # fire. The owner reads `updated_at` (list, export), and a bump would tell them when the
    # invited person signed up or verified (L6). Core UPDATE, re-checked in its WHERE clause.
    result = db.execute(
        update(Grant)
        .where(
            Grant.id.in_(ids),
            Grant.grantee_user_id.is_(None),
            Grant.status == STORED_GRANT_PENDING_ACCEPTANCE,
        )
        .values(grantee_user_id=user.id, updated_at=Grant.updated_at)
        .execution_options(synchronize_session=False)
    )
    for grant in waiting:
        db.expire(grant)
    attached = int(getattr(result, "rowcount", 0) or 0)
    logger.info("grant invitations attached user_id=%s count=%d", user.id, attached)
    return attached


def _owner_or_none(db: Session, grant: Grant) -> Athlete | None:
    return db.get(Athlete, grant.owner_athlete_id)


def list_invitations(
    db: Session, user: User, settings: Settings, now: datetime
) -> InvitationListResponse:
    """Grants addressed to the caller still waiting for their answer (not expired), newest first:
    the owner's display name, role, categories, digest flag and end date (no purpose text)."""
    if attach_invitations(db, user, settings, now):
        db.commit()
    rows = db.scalars(
        select(Grant)
        .where(
            Grant.grantee_user_id == user.id,
            Grant.status == STORED_GRANT_PENDING_ACCEPTANCE,
        )
        .order_by(Grant.created_at.desc(), Grant.id)
    ).all()
    items: list[InvitationOut] = []
    for grant in rows:
        owner = _owner_or_none(db, grant)
        role = known_role(grant.role)
        if owner is None or role is None:
            continue
        if effective_grant_status(grant, owner, now, ()) is not GrantStatus.PENDING_ACCEPTANCE:
            continue
        items.append(
            InvitationOut(
                id=grant.id,
                owner_display_name=owner.display_name,
                role=role,
                categories=known_categories(grant.categories),
                digest=grant.digest,
                ends_at=grant.ends_at,
                team_id=grant.team_id,
                created_at=grant.created_at,
            )
        )
    return InvitationListResponse(items=items)


def _invitation_for(
    db: Session, user: User, grant_id: uuid.UUID, settings: Settings, now: datetime
) -> tuple[Grant, Athlete]:
    """The caller's invitation, locked (Postgres `FOR UPDATE`) and re-read, else 404. Anyone
    else's grant, an id that does not exist and an invitation not attached to the caller are
    the same 404. A grant no longer waiting (accepted, declined, revoked, expired) is 409."""
    attach_invitations(db, user, settings, now)
    grant = db.scalar(
        select(Grant)
        .where(Grant.id == grant_id, Grant.grantee_user_id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    owner = None if grant is None else _owner_or_none(db, grant)
    if grant is None or owner is None:
        db.rollback()
        raise errors.not_found()
    if effective_grant_status(grant, owner, now, ()) is not GrantStatus.PENDING_ACCEPTANCE:
        db.rollback()
        raise errors.invalid_grant_state()
    return grant, owner


def _matches_invitation(grant: Grant, seen: InvitationAcceptRequest) -> bool:
    """The grant still has the role, categories (as a set), digest and end date the grantee
    saw in `GET /sharing/invitations`."""
    return (
        grant.role == seen.role.value
        and set(grant.categories) == {category.value for category in seen.categories}
        and grant.digest == seen.digest
        and grant.ends_at == seen.ends_at
    )


def accept_invitation(
    db: Session,
    user: User,
    grant_id: uuid.UUID,
    seen: InvitationAcceptRequest,
    settings: Settings,
    now: datetime,
) -> InvitationDecision:
    """Accept exactly what the grantee saw: `active`, or `pending_guardian` when the owner is
    under 18 now and the role is coach / S&C / physio (a verified guardian then approves it as
    before). 409 `invalid_grant_state` when the role, categories, digest or end date differ from
    `seen` (the owner changed it after the grantee looked; it stays pending). 409 `grant_exists`
    when the same owner already shares with the caller through an accepted live grant: checked
    with the owner's athlete row locked (as `create_grant`), so two invitations from one owner
    accepted at the same moment leave one live grant."""
    grant, owner = _invitation_for(db, user, grant_id, settings, now)
    if is_minor_at(owner, now) and restricted_for_minor(
        grant.role, grant.categories, grant.team_id
    ):
        # Phase 7b P7-D9 / P7-D12: such a grant can only exist around the API; the grantee is
        # an adult who must not learn the athlete's age, so this is the plain 404.
        db.rollback()
        logger.info("grant acceptance refused (restricted for minor) grant_id=%s", grant_id)
        raise errors.not_found()
    if not stored_grant_is_consistent(grant.role, grant.categories):
        # Phase 7b T2b: a stored row naming a category its role may not hold (or one no grant
        # may name, such as `mental_health`) can only exist around the API: plain 404.
        db.rollback()
        logger.info("grant acceptance refused (role / category) grant_id=%s", grant_id)
        raise errors.not_found()
    if not _matches_invitation(grant, seen):
        db.rollback()
        logger.info("grant acceptance refused (changed) grant_id=%s", grant_id)
        raise errors.invitation_changed()
    if grant.team_id is not None and not active_member(
        db, user.id, grant.team_id, staff=True, role=grant.role
    ):
        # P7-D32: the grantee's active membership must be in the grant's own role.
        db.rollback()
        logger.info("grant acceptance refused (team membership) grant_id=%s", grant_id)
        raise errors.team_membership_required()
    db.get(Athlete, owner.id, with_for_update=True, populate_existing=True)
    others = db.scalars(
        select(Grant).where(
            Grant.owner_athlete_id == owner.id,
            Grant.grantee_user_id == user.id,
            Grant.id != grant.id,
            _same_scope(grant.team_id),
            Grant.status.in_([STORED_GRANT_ACTIVE, STORED_GRANT_PENDING]),
        )
    ).all()
    if any(is_live(other, owner, now) for other in others):
        db.rollback()
        raise errors.invitation_duplicate()
    needs_guardian = is_minor_at(owner, now) and grant.role in ADULT_GRANTEE_ROLE_VALUES
    grant.status = STORED_GRANT_PENDING if needs_guardian else STORED_GRANT_ACTIVE
    grant.accepted_at = now
    grant.updated_at = now
    db.commit()
    logger.info(
        "grant accepted grant_id=%s grantee_user_id=%s status=%s", grant.id, user.id, grant.status
    )
    return InvitationDecision(id=grant.id, decision="accepted")


def decline_invitation(
    db: Session, user: User, grant_id: uuid.UUID, settings: Settings, now: datetime
) -> InvitationDecision:
    """Decline: `declined` (terminal). The owner sees "Declined" and may invite again."""
    grant, _ = _invitation_for(db, user, grant_id, settings, now)
    grant.status = STORED_GRANT_DECLINED
    grant.declined_at = now
    grant.updated_at = now
    db.commit()
    logger.info("grant declined grant_id=%s grantee_user_id=%s", grant.id, user.id)
    return InvitationDecision(id=grant.id, decision="declined")


# --- access log -----------------------------------------------------------------------------


def access_log(db: Session, owner: Athlete, *, limit: int, offset: int) -> AccessLogResponse:
    """Who viewed what: the owner's access-log rows, newest first (read-only)."""
    base = select(AccessLogEntry).where(AccessLogEntry.owner_athlete_id == owner.id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.order_by(AccessLogEntry.created_at.desc(), AccessLogEntry.id)
        .limit(limit)
        .offset(offset)
    ).all()
    names = display_names(db, [row.viewer_user_id for row in rows])
    grant_ids = {row.grant_id for row in rows if row.grant_id is not None}
    roles: dict[uuid.UUID, str] = (
        {
            row[0]: row[1]
            for row in db.execute(select(Grant.id, Grant.role).where(Grant.id.in_(grant_ids)))
        }
        if grant_ids
        else {}
    )
    items = [
        AccessLogItem(
            id=row.id,
            viewer_display_name=(
                names.get(row.viewer_user_id) if row.viewer_user_id is not None else None
            ),
            role=known_role(roles[row.grant_id]) if row.grant_id in roles else None,
            category=DataCategory(row.category),
            viewed_at=row.created_at,
        )
        for row in rows
    ]
    return AccessLogResponse(items=items, total=total, limit=limit, offset=offset)


# --- guardian invites and links (the minor's side) ------------------------------------------


def normalise_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def hash_code(code: str, settings: Settings) -> str:
    """HMAC-SHA256 of the normalised code keyed with the server secret (hex, 64 chars)."""
    key = settings.jwt_secret.get_secret_value().encode()
    return hmac.new(key, normalise_code(code).encode(), hashlib.sha256).hexdigest()


def _new_code() -> str:
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    return "-".join(raw[i : i + 4] for i in range(0, CODE_LENGTH, 4))


def create_invite(
    db: Session, minor: Athlete, settings: Settings, now: datetime
) -> GuardianInviteCreated:
    """A one-time code for a guardian, valid 7 days. Only its hash is stored. Earlier open
    invites of the same minor are closed (expire now)."""
    if not is_minor_at(minor, now):
        raise errors.guardian_not_applicable()
    open_invites = db.scalars(
        select(GuardianInvite).where(
            GuardianInvite.minor_athlete_id == minor.id,
            GuardianInvite.redeemed_at.is_(None),
            GuardianInvite.expires_at > now,
        )
    ).all()
    for invite in open_invites:
        invite.expires_at = now
        invite.updated_at = now
    code = _new_code()
    invite = GuardianInvite(
        minor_athlete_id=minor.id,
        code_hash=hash_code(code, settings),
        expires_at=now + INVITE_TTL,
        created_at=now,
        updated_at=now,
    )
    db.add(invite)
    db.commit()
    logger.info(
        "guardian invite created minor_athlete_id=%s invite_id=%s closed=%d",
        minor.id,
        invite.id,
        len(open_invites),
    )
    return GuardianInviteCreated(code=code, expires_at=invite.expires_at)


def to_link_out(
    link: GuardianLink, minor: Athlete, now: datetime, names: dict[uuid.UUID, str]
) -> GuardianLinkOut:
    status, ended_at, reason = effective_link_status(link, minor, now)
    return GuardianLinkOut(
        id=link.id,
        guardian_display_name=names.get(link.guardian_user_id, ""),
        status=status,
        accepted_at=link.accepted_at,
        active_from=link.active_from,
        ended_at=ended_at,
        ended_reason=reason,
        created_at=link.created_at,
    )


def list_links(db: Session, minor: Athlete, now: datetime) -> GuardianLinkListResponse:
    links = db.scalars(
        select(GuardianLink)
        .where(GuardianLink.minor_athlete_id == minor.id)
        .order_by(GuardianLink.created_at.desc(), GuardianLink.id)
    ).all()
    names = display_names(db, [link.guardian_user_id for link in links])
    return GuardianLinkListResponse(items=[to_link_out(link, minor, now, names) for link in links])


def _minor_link(db: Session, minor: Athlete, link_id: uuid.UUID) -> GuardianLink:
    link = db.scalar(
        select(GuardianLink).where(
            GuardianLink.id == link_id, GuardianLink.minor_athlete_id == minor.id
        )
    )
    if link is None:
        raise errors.not_found()
    return link


def accept_link(db: Session, minor: Athlete, link_id: uuid.UUID, now: datetime) -> GuardianLinkOut:
    """The minor accepts a redeemed link: `cooling_off` until `now + 48 h`, then active."""
    link = _minor_link(db, minor, link_id)
    status, _, _ = effective_link_status(link, minor, now)
    if status is not GuardianLinkStatus.PENDING_ACCEPTANCE:
        raise errors.invalid_link_state()
    link.status = GuardianLinkStatus.COOLING_OFF.value
    link.accepted_at = now
    link.active_from = now + COOLING_OFF
    link.updated_at = now
    db.commit()
    logger.info("guardian link accepted minor_athlete_id=%s link_id=%s", minor.id, link.id)
    return to_link_out(link, minor, now, display_names(db, [link.guardian_user_id]))


def end_link(
    db: Session,
    link: GuardianLink,
    minor: Athlete,
    by_user_id: uuid.UUID,
    reason: str,
    now: datetime,
) -> None:
    """Cancel a live link (no commit) and revoke the minor's guardian-role grants to that
    guardian. Every grant of the minor that guardian approved and that is not revoked loses the
    approval (`guardian_approved_by_user_id` / `guardian_approved_at` cleared, stored
    `pending_guardian`), so it stays denied until an active guardian approves it, and a
    re-linked guardian must approve it again (Phase 5 T5 decision 2)."""
    status, _, _ = effective_link_status(link, minor, now)
    if status not in {
        GuardianLinkStatus.PENDING_ACCEPTANCE,
        GuardianLinkStatus.COOLING_OFF,
        GuardianLinkStatus.ACTIVE,
    }:
        raise errors.invalid_link_state()
    link.status = GuardianLinkStatus.CANCELLED.value
    link.ended_at = now
    link.ended_reason = reason
    link.updated_at = now
    guardian_grants = db.scalars(
        select(Grant).where(
            Grant.owner_athlete_id == minor.id,
            Grant.grantee_user_id == link.guardian_user_id,
            Grant.role == GrantRole.GUARDIAN.value,
        )
    ).all()
    for grant in guardian_grants:
        revoke(grant, by_user_id, now)
    approved = db.scalars(
        select(Grant).where(
            Grant.owner_athlete_id == minor.id,
            Grant.guardian_approved_by_user_id == link.guardian_user_id,
            Grant.status != STORED_GRANT_REVOKED,
        )
    ).all()
    for grant in approved:
        grant.guardian_approved_by_user_id = None
        grant.guardian_approved_at = None
        if grant.status == STORED_GRANT_ACTIVE:
            grant.status = STORED_GRANT_PENDING
        grant.updated_at = now


def cancel_link_by_minor(
    db: Session, minor: Athlete, link_id: uuid.UUID, now: datetime
) -> GuardianLinkOut:
    link = _minor_link(db, minor, link_id)
    end_link(db, link, minor, minor.user_id, CANCELLED_BY_MINOR, now)
    db.commit()
    logger.info(
        "guardian link cancelled minor_athlete_id=%s link_id=%s by=minor", minor.id, link.id
    )
    return to_link_out(link, minor, now, display_names(db, [link.guardian_user_id]))
