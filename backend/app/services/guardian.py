"""Guardian side: redeem a minor's invite code, see linked minors and their pending grants,
approve or revoke a minor's grants to coaches / S&C / physios, cancel a link
(docs/API.md "Guardian links").

A guardian never creates grants for a minor and never sees the minor's data through the link
alone: data reaches a guardian only through a guardian-role grant the minor made
(`app.core.permissions.authorize`). Every action requires an ACTIVE link (accepted by the minor,
48-hour cooling-off over, minor still under 18); otherwise the minor's grants are a 404.
Log lines carry ids only: never codes, emails or names.
"""

import logging
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.core.permissions import (
    CANCELLED_BY_GUARDIAN,
    LIVE_LINK_STATES,
    STORED_GRANT_ACTIVE,
    STORED_GRANT_PENDING,
    active_guardian_ids,
    effective_grant_status,
    effective_link_status,
    is_minor_at,
    link_is_active,
)
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.models import Athlete, Grant, GuardianInvite, GuardianLink, User
from app.schemas.sharing import (
    ADULT_GRANTEE_ROLES,
    GrantRole,
    GrantStatus,
    GuardianApproveRequest,
    GuardianGrantView,
    GuardianLinkStatus,
    GuardianMinorOut,
    GuardianMinorsResponse,
)
from app.services.sharing import (
    athlete_of_user,
    display_names,
    end_link,
    hash_code,
    known_categories,
    revoke,
)

logger = logging.getLogger(__name__)

ADULT_GRANTEE_ROLE_VALUES = frozenset(role.value for role in ADULT_GRANTEE_ROLES)

MAX_GUARDIANS = 2
"""Most guardian links a minor can have that are pending acceptance, cooling off or active."""

_LIVE_EFFECTIVE = frozenset(
    {
        GuardianLinkStatus.PENDING_ACCEPTANCE,
        GuardianLinkStatus.COOLING_OFF,
        GuardianLinkStatus.ACTIVE,
    }
)


def check_redeem_rate(
    limiter: SlidingWindowRateLimiter, user_id: uuid.UUID, client_ip: str | None
) -> None:
    """Count one redeem attempt per user, and per client IP when it is known, or raise
    `429 rate_limited` before anything else (invite codes are not guessable, but there is no
    reason to allow unlimited tries). Like the waitlist, every attempt counts, not only
    failures; None means the IP is unknown and only the per-user bucket applies."""
    keys = [f"user:{user_id}"] if client_ip is None else [f"user:{user_id}", f"ip:{client_ip}"]
    waits = [wait for wait in (limiter.check(key) for key in keys) if wait is not None]
    if waits:
        logger.info("guardian invite redeem rate limited guardian_user_id=%s", user_id)
        raise errors.guardian_redeem_rate_limited(max(waits))
    for key in keys:
        limiter.record_attempt(key)


def _guardian_view(
    grant: Grant,
    minor: Athlete,
    now: datetime,
    guardians: set[uuid.UUID],
    names: dict[uuid.UUID, str],
    viewer_id: uuid.UUID,
) -> GuardianGrantView:
    return GuardianGrantView(
        id=grant.id,
        role=GrantRole(grant.role),
        categories=known_categories(grant.categories),
        grantee_display_name=names.get(grant.grantee_user_id, ""),
        status=effective_grant_status(grant, minor, now, guardians),
        digest=grant.digest,
        ends_at=grant.ends_at,
        is_you=grant.grantee_user_id == viewer_id,
    )


def _minor_out(db: Session, link: GuardianLink, minor: Athlete, now: datetime) -> GuardianMinorOut:
    """`link` as its guardian (`link.guardian_user_id`) sees it."""
    status, _, _ = effective_link_status(link, minor, now)
    grants: list[GuardianGrantView] = []
    if status is GuardianLinkStatus.ACTIVE:
        guardians = active_guardian_ids(db, minor, now)
        rows = db.scalars(
            select(Grant)
            .where(
                Grant.owner_athlete_id == minor.id,
                Grant.role.in_(ADULT_GRANTEE_ROLE_VALUES),
                Grant.status.in_([STORED_GRANT_ACTIVE, STORED_GRANT_PENDING]),
            )
            .order_by(Grant.created_at.desc(), Grant.id)
        ).all()
        live = [row for row in rows if now <= row.ends_at]
        names = display_names(db, [row.grantee_user_id for row in live])
        grants = [
            _guardian_view(row, minor, now, guardians, names, link.guardian_user_id) for row in live
        ]
    return GuardianMinorOut(
        link_id=link.id,
        minor_athlete_id=minor.id,
        minor_display_name=minor.display_name,
        status=status,
        active_from=link.active_from,
        grants=grants,
    )


def redeem(
    db: Session, guardian: User, code: str, settings: Settings, now: datetime
) -> GuardianMinorOut:
    """An adult redeems a minor's invite code -> a `pending_acceptance` link.

    The redeemer's own age is checked first (18+, else 422), so the response never says whether
    a code exists before that. An unknown, used or expired code, or the minor's own account, is
    a 404. A second live link between the same two accounts is `409 guardian_link_exists`; a
    minor who already has `MAX_GUARDIANS` links pending, cooling off or active is
    `409 guardian_limit` (the code stays unused). The invite row is locked (Postgres) and
    re-read before `redeemed_at` is checked, so a code redeemed concurrently is a 404 for the
    second caller; the minor's row is locked while the links are counted, so two concurrent
    redemptions of different codes cannot both pass the cap.
    """
    guardian_athlete = athlete_of_user(db, guardian.id)
    if guardian_athlete is None or is_minor_at(guardian_athlete, now):
        raise errors.guardian_must_be_adult()
    invite = db.scalar(
        select(GuardianInvite)
        .where(GuardianInvite.code_hash == hash_code(code, settings))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if invite is None or invite.redeemed_at is not None or now >= invite.expires_at:
        logger.info("guardian invite redeem refused guardian_user_id=%s", guardian.id)
        raise errors.not_found()
    minor = db.get(Athlete, invite.minor_athlete_id, with_for_update=True)
    if minor is None or minor.user_id == guardian.id or not is_minor_at(minor, now):
        raise errors.not_found()
    live = [
        link
        for link in db.scalars(
            select(GuardianLink).where(
                GuardianLink.minor_athlete_id == minor.id,
                GuardianLink.status.in_(LIVE_LINK_STATES),
            )
        ).all()
        if effective_link_status(link, minor, now)[0] in _LIVE_EFFECTIVE
    ]
    if any(link.guardian_user_id == guardian.id for link in live):
        raise errors.guardian_link_exists()
    if len(live) >= MAX_GUARDIANS:
        logger.info(
            "guardian invite redeem refused (limit) guardian_user_id=%s minor_athlete_id=%s",
            guardian.id,
            minor.id,
        )
        raise errors.guardian_limit(MAX_GUARDIANS)
    invite.redeemed_by_user_id = guardian.id
    invite.redeemed_at = now
    invite.updated_at = now
    link = GuardianLink(
        guardian_user_id=guardian.id,
        minor_athlete_id=minor.id,
        status=GuardianLinkStatus.PENDING_ACCEPTANCE.value,
        created_at=now,
        updated_at=now,
    )
    db.add(link)
    db.commit()
    logger.info(
        "guardian invite redeemed invite_id=%s link_id=%s guardian_user_id=%s minor_athlete_id=%s",
        invite.id,
        link.id,
        guardian.id,
        minor.id,
    )
    return _minor_out(db, link, minor, now)


def list_minors(db: Session, guardian: User, now: datetime) -> GuardianMinorsResponse:
    """The caller's links that are not cancelled or ended (pending, cooling-off, active), with
    the minor's coach / S&C / physio grants (pending and active) while the link is active."""
    links = db.scalars(
        select(GuardianLink)
        .where(
            GuardianLink.guardian_user_id == guardian.id,
            GuardianLink.status.in_(LIVE_LINK_STATES),
        )
        .order_by(GuardianLink.created_at.desc(), GuardianLink.id)
    ).all()
    items: list[GuardianMinorOut] = []
    for link in links:
        minor = db.get(Athlete, link.minor_athlete_id)
        if minor is None:
            continue
        status, _, _ = effective_link_status(link, minor, now)
        if status in {GuardianLinkStatus.CANCELLED, GuardianLinkStatus.ENDED}:
            continue
        items.append(_minor_out(db, link, minor, now))
    return GuardianMinorsResponse(items=items)


def _grant_for_guardian(
    db: Session, guardian: User, grant_id: uuid.UUID, now: datetime
) -> tuple[Grant, Athlete]:
    """A coach / S&C / physio grant of a minor the caller holds an ACTIVE link to, else 404.
    The grant row is locked (Postgres) and re-read, so a concurrent edit by the minor is either
    seen here or waits for this transaction."""
    grant = db.get(Grant, grant_id, with_for_update=True, populate_existing=True)
    if grant is None or grant.role not in ADULT_GRANTEE_ROLE_VALUES:
        raise errors.not_found()
    minor = db.get(Athlete, grant.owner_athlete_id)
    if minor is None or guardian.id not in active_guardian_ids(db, minor, now):
        raise errors.not_found()
    return grant, minor


def _matches_snapshot(grant: Grant, seen: GuardianApproveRequest) -> bool:
    """The grant still has the categories (as a set), digest and end date the guardian saw."""
    return (
        set(grant.categories) == {category.value for category in seen.categories}
        and grant.digest == seen.digest
        and grant.ends_at == seen.ends_at
    )


def approve_grant(
    db: Session,
    guardian: User,
    grant_id: uuid.UUID,
    seen: GuardianApproveRequest,
    now: datetime,
) -> GuardianGrantView:
    """Approve a minor's pending grant to a coach / S&C / physio, exactly as the guardian saw it.

    409 `invalid_grant_state` (the grant stays as it is) when its effective status is not
    `pending_guardian`, when the grantee is the caller (another active guardian must approve a
    grant to a guardian; creating it stays allowed), or when its categories, digest or end
    date differ from `seen` (the minor changed it after the guardian looked). The grant row is
    locked while this is checked and written.
    """
    grant, minor = _grant_for_guardian(db, guardian, grant_id, now)
    guardians = active_guardian_ids(db, minor, now)
    if effective_grant_status(grant, minor, now, guardians) is not GrantStatus.PENDING_GUARDIAN:
        db.rollback()
        raise errors.invalid_grant_state()
    if grant.grantee_user_id == guardian.id:
        db.rollback()
        logger.info(
            "grant approval refused (self) grant_id=%s guardian_user_id=%s", grant_id, guardian.id
        )
        raise errors.self_approval()
    if not _matches_snapshot(grant, seen):
        db.rollback()
        logger.info(
            "grant approval refused (changed) grant_id=%s guardian_user_id=%s",
            grant_id,
            guardian.id,
        )
        raise errors.grant_changed()
    grant.status = STORED_GRANT_ACTIVE
    grant.guardian_approved_by_user_id = guardian.id
    grant.guardian_approved_at = now
    grant.updated_at = now
    db.commit()
    logger.info(
        "grant approved by guardian grant_id=%s guardian_user_id=%s minor_athlete_id=%s",
        grant.id,
        guardian.id,
        minor.id,
    )
    names = display_names(db, [grant.grantee_user_id])
    return _guardian_view(grant, minor, now, guardians, names, guardian.id)


def revoke_grant(
    db: Session, guardian: User, grant_id: uuid.UUID, now: datetime
) -> GuardianGrantView:
    """Revoke (or block, when pending) a minor's grant to a coach / S&C / physio."""
    grant, minor = _grant_for_guardian(db, guardian, grant_id, now)
    revoke(grant, guardian.id, now)
    db.commit()
    logger.info(
        "grant revoked grant_id=%s by=guardian guardian_user_id=%s minor_athlete_id=%s",
        grant.id,
        guardian.id,
        minor.id,
    )
    guardians = active_guardian_ids(db, minor, now)
    names = display_names(db, [grant.grantee_user_id])
    return _guardian_view(grant, minor, now, guardians, names, guardian.id)


def cancel_link(db: Session, guardian: User, link_id: uuid.UUID, now: datetime) -> GuardianMinorOut:
    link = db.scalar(
        select(GuardianLink).where(
            GuardianLink.id == link_id, GuardianLink.guardian_user_id == guardian.id
        )
    )
    if link is None:
        raise errors.not_found()
    minor = db.get(Athlete, link.minor_athlete_id)
    if minor is None:
        raise errors.not_found()
    end_link(db, link, minor, guardian.id, CANCELLED_BY_GUARDIAN, now)
    db.commit()
    logger.info(
        "guardian link cancelled link_id=%s by=guardian guardian_user_id=%s", link.id, guardian.id
    )
    return _minor_out(db, link, minor, now)


def is_active_guardian_of(db: Session, user: User, minor: Athlete, now: datetime) -> bool:
    links = db.scalars(
        select(GuardianLink).where(
            GuardianLink.guardian_user_id == user.id,
            GuardianLink.minor_athlete_id == minor.id,
        )
    ).all()
    return any(link_is_active(link, minor, now) for link in links)
