"""Owner-side sharing: grants, guardian invites and links (the minor's side), the access log and
the "Shared with N people" summary (docs/API.md "Sharing (Phase 5)", "Guardian links",
"Access log").

Only the owner athlete creates, edits and revokes their grants; there is no parameter through
which anyone else can name an owner. Every lookup is filtered by the caller's athlete id, so
another athlete's grant or link is a 404. Log lines carry ids only: never emails, invite codes,
purposes or display names.
"""

import hashlib
import hmac
import logging
import secrets
import uuid
from collections.abc import Iterable
from datetime import datetime
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.core.permissions import (
    CANCELLED_BY_MINOR,
    COOLING_OFF,
    INVITE_TTL,
    KNOWN_GRANT_ROLES,
    MAX_GRANT_PERIOD,
    STORED_GRANT_ACTIVE,
    STORED_GRANT_PENDING,
    STORED_GRANT_REVOKED,
    active_guardian_ids,
    effective_grant_status,
    effective_link_status,
    grant_ended_reason,
    is_adult_at,
    is_live,
    is_minor_at,
    needs_review,
)
from app.core.sharing import DataCategory
from app.db.models import AccessLogEntry, Athlete, Grant, GuardianInvite, GuardianLink, User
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
    SharingSummary,
)

logger = logging.getLogger(__name__)

CODE_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
"""30 symbols without look-alikes (no I, L, O, U, 0, 1)."""
CODE_LENGTH = 12
"""12 symbols from 30 is about 59 bits: not guessable within the 7-day validity."""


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


def revoked_by_label(grant: Grant, owner: Athlete) -> Literal["athlete", "guardian"] | None:
    if grant.status != STORED_GRANT_REVOKED or grant.revoked_by_user_id is None:
        return None
    return "athlete" if grant.revoked_by_user_id == owner.user_id else "guardian"


def known_role(value: str) -> GrantRole | None:
    """The stored role as a `GrantRole`, None for an unknown stored value."""
    return GrantRole(value) if value in KNOWN_GRANT_ROLES else None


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
        grantee_display_name=names.get(grant.grantee_user_id, ""),
        starts_at=grant.starts_at,
        ends_at=grant.ends_at,
        status=effective_grant_status(grant, owner, now, guardians),
        digest=grant.digest,
        needs_review=needs_review(grant, owner, now),
        guardian_approved_at=grant.guardian_approved_at,
        revoked_at=grant.revoked_at,
        revoked_by=revoked_by_label(grant, owner),
        ended_reason="turned_18" if grant_ended_reason(grant, owner, now) else None,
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


def create_grant(db: Session, owner: Athlete, payload: GrantCreate, now: datetime) -> GrantOut:
    """Create a grant from the caller (the owner) to an existing account.

    coach / s_and_c / physio / family: the grantee must be another existing account aged 18 or
    older (one generic 422 otherwise). guardian: the owner must be a minor and the grantee must
    hold an ACTIVE guardian link to them. family: the owner must be an adult (an adult re-granting
    a parent needs no guardian link; a minor uses `guardian`). A minor's coach / S&C / physio
    grant starts `pending_guardian`; everything else starts `active`. One live grant per grantee
    (checked with the owner's row locked).
    """
    role = GrantRole(payload.role)
    owner_minor = is_minor_at(owner, now)
    if role is GrantRole.FAMILY and owner_minor:
        raise errors.family_not_applicable()
    grantee = db.scalar(select(User).where(User.email == payload.grantee_email))
    grantee_athlete = None if grantee is None else athlete_of_user(db, grantee.id)
    if role is GrantRole.GUARDIAN:
        if not owner_minor:
            raise errors.guardian_not_applicable()
        if grantee is None or grantee.id not in active_guardian_ids(db, owner, now):
            raise errors.guardian_grantee_not_eligible()
    elif (
        grantee is None
        or not grantee.is_active
        or grantee.id == owner.user_id
        or grantee_athlete is None
        or not is_adult_at(grantee_athlete, now)
    ):
        raise errors.grantee_not_eligible()

    _check_period(now, payload.ends_at, now)
    # Lock the owner's row (Postgres) so two concurrent creates cannot both pass the
    # one-live-grant-per-grantee check below.
    db.get(Athlete, owner.id, with_for_update=True, populate_existing=True)
    existing = db.scalars(
        select(Grant).where(
            Grant.owner_athlete_id == owner.id,
            Grant.grantee_user_id == grantee.id,
            Grant.status != STORED_GRANT_REVOKED,
        )
    ).all()
    if any(is_live(grant, owner, now) for grant in existing):
        raise errors.grant_exists()

    needs_guardian = owner_minor and role in ADULT_GRANTEE_ROLES
    grant = Grant(
        owner_athlete_id=owner.id,
        grantee_user_id=grantee.id,
        role=role.value,
        categories=[category.value for category in payload.categories],
        purpose=payload.purpose,
        starts_at=now,
        ends_at=payload.ends_at,
        status=STORED_GRANT_PENDING if needs_guardian else STORED_GRANT_ACTIVE,
        digest=payload.digest,
        created_by_user_id=owner.user_id,
        reviewed_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(grant)
    db.commit()
    logger.info(
        "grant created owner_athlete_id=%s grant_id=%s grantee_user_id=%s role=%s status=%s "
        "categories=%s",
        owner.id,
        grant.id,
        grantee.id,
        role.value,
        grant.status,
        ",".join(grant.categories),
    )
    return _single(grant, owner, db, now)


def patch_grant(
    db: Session, owner: Athlete, grant_id: uuid.UUID, payload: GrantPatch, now: datetime
) -> GrantOut:
    """Edit categories, end date, purpose or digest; any PATCH marks the grant reviewed.

    A revoked or expired grant (including a guardian-role grant ended at 18) cannot be edited
    (409). While the owner is a minor, a change
    that widens a coach / S&C / physio grant (a new category, digest on, a later end date)
    sends it back to `pending_guardian` and clears the approval. Once the owner is 18, their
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

    owner_minor = is_minor_at(owner, now)
    if owner_minor and grant.role != GrantRole.GUARDIAN.value and widened:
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
    """Mark `grant` revoked (no commit). Idempotent: a revoked grant keeps its first record."""
    if grant.status == STORED_GRANT_REVOKED:
        return
    grant.status = STORED_GRANT_REVOKED
    grant.revoked_by_user_id = by_user_id
    grant.revoked_at = now
    grant.updated_at = now


def revoke_grant(db: Session, owner: Athlete, grant_id: uuid.UUID, now: datetime) -> GrantOut:
    grant = _owned_grant(db, owner, grant_id)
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
            {grant.grantee_user_id for grant, status in statuses if status is GrantStatus.ACTIVE}
        ),
        pending_guardian_count=sum(
            1 for _, status in statuses if status is GrantStatus.PENDING_GUARDIAN
        ),
        needs_review_count=sum(1 for grant in grants if needs_review(grant, owner, now)),
    )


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
