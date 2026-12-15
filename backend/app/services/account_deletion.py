"""Account deletion (docs/API.md "POST /account/delete", docs/DATA_MODEL.md "Account export and
deletion"; docs/PROGRESS.md Phase 6 default 7).

Immediate and irreversible, in one transaction, after the account's password is re-entered and
`DELETE` is typed. Only the signed-in user's own account can be deleted; there is no path that
deletes another person's account. What happens to each kind of row:

- Every row about the athlete goes: all athlete-data tables (sessions, activities, corrections,
  parse runs, load estimates, vocabulary, wellness, soreness, illness notes, health-problem
  records, measurements, weekly reports, tournaments,
  matches, equipment and events, planned sessions; Phase 6: import batches, imported workouts,
  recovery metrics and the Ask Zamor audit; integrations: provider connections and OAuth
  states, each connection first revoked at its provider, best effort, before the erase
  transaction), the grants they made and the grants made to
  them, their guardian invites and their guardian links (as the minor or as the guardian), the
  group plans they authored, and the access-log rows about them. These go by the database's
  `ON DELETE CASCADE` from `users` / `athletes` when the user row is deleted last.
- Grants this user approved as a guardian return to `pending_guardian` with the approval
  cleared, exactly as when a guardian link is cancelled (`app.services.sharing.end_link`).
- Open proposals (`planned_sessions.status = proposed`) this user sent to other athletes are
  deleted. Answered ones (accepted, declined, withdrawn) are the athlete's own record and stay,
  with `created_by_user_id` and `group_id` set to NULL by the foreign keys (`ON DELETE SET
  NULL`); an accepted proposal's session is the athlete's own and is untouched.
- Other owners' access-log rows in which this user was the viewer stay (time, category,
  endpoint) with `viewer_user_id` NULL: the one anonymising update the append-only log allows
  (`app.db.models.anonymise_access_log_viewer`). Their `grant_id` becomes NULL when the grant
  goes (SET NULL).
- The account's emailed link tokens (`auth_tokens`: verification, password reset, email
  change) go with the `users` row (`ON DELETE CASCADE`), so no outstanding link works.
- A pre-launch `waitlist_signups` row whose email equals the account's email
  (case-insensitive) is deleted too (decision 2026-10-11, the protective option): the waitlist
  is never joined to athlete data, but the same person asked for their data to go.
- `rate_limit_events` rows stay until pruned (up to about two days by default): they are keyed
  hashes with no user or athlete reference, and the request that deletes the account itself
  counts.
- One `account_deletions` row (the deletion ledger: the user's random id and the time, nothing
  else) is written in the same transaction (decision 2026-10-11, the protective option). After
  a backup restore, `reapply_deletions` (`python -m app.jobs.reapply_deletions`) erases again
  every listed user the restored database still holds, with this same `erase_account`. The
  daily job deletes ledger rows after 35 days (docs/DEPLOYMENT.md "Restore").
- Other references to this user that are not "about" them become NULL through their foreign
  keys: `grants.revoked_by_user_id` (a grant this guardian revoked stays revoked),
  `guardian_invites.redeemed_by_user_id` (the invite stays used).
- Phase 7b: the user's open memberships (active, suspended) and the team invitations attached
  to them go. Their *ended* memberships stay anonymised (`user_id`, the invited-email hash and
  hint NULL; migration 0025 made `memberships.user_id` ON DELETE SET NULL), and so do the
  grants to them that a membership end revoked (`grantee_user_id` NULL, still `revoked`, still
  `ended_by_membership_id`): an athlete's transition report and the `team` label of those
  grants survive, naming "a deleted account". Organizations and teams stay
  (RESTRICT, P7-D16): `organizations.created_by_user_id`, `memberships.invited_by_user_id` and
  `ended_by_user_id` become NULL. An organization whose only `org_admin` deleted their account
  keeps its teams, members and seasons but has no admin until one is appointed (open question,
  P7-D16): nobody can add teams to it, and its team managers keep managing their own teams.
- Phase 7b T3: records about the athlete (every version, of every author) and their summary
  recipients go (CASCADE), as do the `audit_events` rows about them. Versions the user wrote
  about other athletes that were never approved are deleted; approved ones stay on that
  athlete's record with `author_user_id` / `approved_by_user_id` NULL (P7-D33). Recipient rows
  naming the user go (CASCADE). Other athletes' `audit_events` rows in which the user was the
  actor keep everything but the actor (`app.db.models.anonymise_audit_actor`).

Log lines carry ids only.
"""

import logging
import uuid
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.api import errors
from app.core.permissions import STORED_GRANT_ACTIVE, STORED_GRANT_PENDING, STORED_GRANT_REVOKED
from app.core.rate_limit import DatabaseRateLimiter
from app.core.security import verify_password
from app.db.models import (
    AccountDeletion,
    Athlete,
    Grant,
    Membership,
    PlannedSession,
    Record,
    User,
    WaitlistSignup,
    anonymise_access_log_viewer,
    anonymise_audit_actor,
)
from app.integrations.registry import ProviderRegistry
from app.schemas.account import AccountDeleteRequest
from app.schemas.planning import PlanStatus
from app.schemas.teams import MembershipStatus
from app.services.auth import login_limiter_keys, release_login_reservation
from app.services.connections import revoke_all_for_athlete

logger = logging.getLogger(__name__)

MEMBERSHIP_ENDED = MembershipStatus.ENDED.value


def delete_account(
    db: Session,
    user: User,
    payload: AccountDeleteRequest,
    limiter: DatabaseRateLimiter,
    client_ip: str | None,
    now: datetime,
    providers: ProviderRegistry | None = None,
) -> None:
    """Re-authenticate `user` and erase their account, or raise.

    The login limiter's buckets for this account's email (and the client IP) are checked first
    and the attempt reserved atomically (`429 rate_limited`, nothing counted); a wrong password
    keeps the reservation, so it counts as a failed login, and is `401 invalid_credentials`.
    `payload.confirm` is already exactly `DELETE` (the DTO rejects anything else with a 422)."""
    keys = login_limiter_keys(user.email, client_ip)
    retry_after = limiter.consume(db, *keys)
    if retry_after is not None:
        logger.info("account deletion rate limited user_id=%s", user.id)
        raise errors.account_delete_rate_limited(retry_after)
    if not verify_password(user.password_hash, payload.password):
        logger.info("account deletion refused (password) user_id=%s", user.id)
        raise errors.account_delete_wrong_password()
    if providers is not None:
        # Integrations: end every provider connection at the provider first, best effort
        # (docs/INTEGRATIONS.md section 9); the rows go with the cascade below.
        athlete_id = db.scalar(select(Athlete.id).where(Athlete.user_id == user.id))
        if athlete_id is not None:
            revoke_all_for_athlete(db, athlete_id, providers, now)
    erase_account(db, user.id, now)
    db.commit()
    # Best effort (never raises for an unavailable rate-limit store): the account is already
    # gone, so the request must still answer 204 and clear the cookie.
    release_login_reservation(db, limiter, keys)


def erase_account(
    db: Session, user_id: uuid.UUID, now: datetime, *, record_deletion: bool = True
) -> None:
    """Delete everything about `user_id` (see the module docstring) and, unless
    `record_deletion` is False (a re-application of a ledger row that already exists), add the
    user's id to the deletion ledger. No commit: the caller commits once, so the deletion and
    its ledger row are all or nothing."""
    user = db.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None:
        raise errors.not_authenticated()
    athlete_id = db.scalar(select(Athlete.id).where(Athlete.user_id == user_id))

    # A deleted guardian's approvals lapse exactly as on link cancel: stored status back to
    # pending (an active grant), approval cleared; revoked grants stay revoked.
    approved = db.scalars(
        select(Grant)
        .where(
            Grant.guardian_approved_by_user_id == user_id,
            Grant.status != STORED_GRANT_REVOKED,
        )
        .with_for_update()
    ).all()
    for grant in approved:
        grant.guardian_approved_by_user_id = None
        grant.guardian_approved_at = None
        if grant.status == STORED_GRANT_ACTIVE:
            grant.status = STORED_GRANT_PENDING
        grant.updated_at = now
    db.flush()

    # Open proposals this user sent to other athletes (their own rows go with their athlete).
    db.execute(
        delete(PlannedSession)
        .where(
            PlannedSession.created_by_user_id == user_id,
            PlannedSession.status == PlanStatus.PROPOSED.value,
        )
        .execution_options(synchronize_session=False)
    )

    anonymised = anonymise_access_log_viewer(db, user_id)

    # Phase 7b review (M): an ended membership is part of other people's history (the
    # athlete's transition report). Open ones and waiting invitations go; ended ones are
    # anonymised, with the revoked grants their end produced (otherwise the grants would go
    # with the grantee and the report with them).
    db.execute(
        delete(Membership)
        .where(Membership.user_id == user_id, Membership.status != MEMBERSHIP_ENDED)
        .execution_options(synchronize_session=False)
    )
    db.execute(
        update(Membership)
        .where(Membership.user_id == user_id)
        .values(user_id=None, invite_email_hash=None, invite_email_hint=None)
        .execution_options(synchronize_session=False)
    )
    db.execute(
        update(Grant)
        .where(
            Grant.grantee_user_id == user_id,
            Grant.status == STORED_GRANT_REVOKED,
            Grant.ended_by_membership_id.is_not(None),
        )
        .values(grantee_user_id=None, grantee_email_hash=None, grantee_email_hint=None)
        .execution_options(synchronize_session=False)
    )

    # Phase 7b T3: versions this user wrote about other athletes that were never approved
    # (drafts, and drafts replaced by a newer draft) were never shown to anyone and go now;
    # approved versions stay on that athlete's record with the author cleared (P7-D33, by the
    # foreign keys' SET NULL). Records about this athlete go with the athlete (CASCADE).
    drafts = db.execute(
        delete(Record)
        .where(Record.author_user_id == user_id, Record.approved_at.is_(None))
        .execution_options(synchronize_session=False)
    )
    drafts_deleted = int(getattr(drafts, "rowcount", 0) or 0)
    audit_anonymised = anonymise_audit_actor(db, user_id)

    waitlist = db.execute(
        delete(WaitlistSignup)
        .where(func.lower(WaitlistSignup.email) == user.email.strip().lower())
        .execution_options(synchronize_session=False)
    )
    waitlist_rows = int(getattr(waitlist, "rowcount", 0) or 0)

    # Last: the user row. `ON DELETE CASCADE` removes the athlete and every row about them;
    # `ON DELETE SET NULL` clears the remaining references (module docstring).
    db.execute(delete(User).where(User.id == user_id).execution_options(synchronize_session=False))
    if record_deletion:
        db.add(AccountDeletion(user_id=user_id, deleted_at=now))
        db.flush()
    db.expunge_all()
    if not record_deletion:
        return  # a re-application (`reapply_deletions`) logs its count only, never ids
    logger.info(
        "account deleted user_id=%s athlete_id=%s approvals_reset=%s access_log_anonymised=%s "
        "waitlist_rows=%s record_drafts_deleted=%s audit_anonymised=%s",
        user_id,
        athlete_id,
        len(approved),
        anonymised,
        waitlist_rows,
        drafts_deleted,
        audit_anonymised,
    )


def reapply_deletions(db: Session, now: datetime, *, dry_run: bool = False) -> int:
    """Erase again every user in the deletion ledger that this database still holds (after a
    backup restore: docs/DEPLOYMENT.md "Restore"), one transaction per user, with the same
    `erase_account` as a user-initiated deletion (no password check: the user already asked).
    Writes no new ledger row. Idempotent: a second run finds nobody. Returns the number of
    users erased (with `dry_run`, that would be; nothing changes)."""
    ledger_ids = set(db.scalars(select(AccountDeletion.user_id).distinct()).all())
    if not ledger_ids:
        return 0
    present = sorted(db.scalars(select(User.id).where(User.id.in_(ledger_ids))).all(), key=str)
    if dry_run:
        return len(present)
    for user_id in present:
        erase_account(db, user_id, now, record_deletion=False)
        db.commit()
    return len(present)
