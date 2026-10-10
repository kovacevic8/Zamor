"""Pre-launch waitlist (docs/API.md "Waitlist"): rate limit, age gate, insert-if-absent.

Log lines carry row ids only, never the email or the source (docs/API.md "Logging").
"""

import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import errors
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.models import WaitlistSignup
from app.schemas.waitlist import WaitlistRequest

logger = logging.getLogger(__name__)


def _email_key(email: str) -> str:
    return f"email:{email}"


def _ip_key(client_ip: str) -> str:
    return f"ip:{client_ip}"


def _existing_id(db: Session, email: str) -> str | None:
    """The id of the row already holding `email`, or None."""
    found = db.scalar(select(WaitlistSignup.id).where(WaitlistSignup.email == email))
    return None if found is None else str(found)


def join(
    db: Session,
    payload: WaitlistRequest,
    limiter: SlidingWindowRateLimiter,
    client_ip: str | None,
) -> None:
    """Add `payload.email` to the waitlist unless it is already there.

    Every request that passes body validation counts against the limiter (not only
    failures): the per-email bucket always,
    the per-IP bucket when `client_ip` is known (`app.api.deps.get_client_ip`; None means only
    the per-email bucket applies, there is deliberately no shared "unknown" bucket). The limit
    is checked before anything else. `age_confirmed` must be true (a self-declaration, not
    verification); otherwise nothing is stored. A new email is inserted; an email already on
    the list, found by the lookup or by losing a race on the unique index, is a no-op. Either
    way the caller returns the same 202, so nothing reveals whether an email was known.
    """
    email_key = _email_key(payload.email)
    keys = [email_key] if client_ip is None else [email_key, _ip_key(client_ip)]
    waits = [wait for wait in (limiter.check(key) for key in keys) if wait is not None]
    if waits:
        # Both buckets may be exhausted with different remaining windows: report the longer one.
        raise errors.waitlist_rate_limited(max(waits))
    for key in keys:
        limiter.record_attempt(key)

    if not payload.age_confirmed:
        raise errors.age_confirmation_required()

    existing_id = _existing_id(db, payload.email)
    if existing_id is not None:
        logger.info("waitlist signup already listed id=%s", existing_id)
        return

    row = WaitlistSignup(
        email=payload.email, age_confirmed=payload.age_confirmed, source=payload.source
    )
    try:
        db.add(row)
        db.flush()
        row_id = row.id  # read before commit: the session expires attributes on commit
        db.commit()
    except IntegrityError:
        # Lost a race with a concurrent signup for the same email: already on the list.
        db.rollback()
        logger.info("waitlist signup already listed (concurrent insert)")
        return
    logger.info("waitlist signup stored id=%s", row_id)
