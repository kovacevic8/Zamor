"""Email verification, password reset and email change (launch final, docs/API.md "Auth
endpoints"; launch-final defaults 1-3).

Emailed links carry a random token (`secrets.token_urlsafe(32)`, 256 bits) in the URL fragment
(`{PUBLIC_BASE_URL}/verify-email#token=...`), so it never reaches a server or proxy log or a
Referer header. Only its SHA-256 is stored (`auth_tokens.token_hash`). Every token is single
use (`used_at`) and short-lived: verification and email change 24 hours, password reset 30
minutes. Any unknown, expired, used or mismatched token is the same `400 invalid_token`.

Services return the messages to send; the route hands them to the sender after the transaction
has committed (`app.core.email.deliver`, usually as a background task), so a slow or failing mail
server never breaks or delays the request. Only resend-verification sends synchronously and
reports a failure (`503 email_unavailable`).

Log lines carry ids and template names only: never an address, a token or a link.
"""

import hashlib
import logging
import secrets
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from enum import StrEnum

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.core.email import (
    EmailSender,
    OutgoingEmail,
    deliver,
    email_change_confirm_email,
    email_change_notice_email,
    password_changed_email,
    password_reset_email,
    verification_email,
)
from app.core.rate_limit import RateLimiters, consume_all
from app.core.security import hash_password, verify_password
from app.db.models import AuthToken, User
from app.schemas.auth import ChangeEmailRequest, PasswordResetConfirm
from app.services.auth import login_limiter_keys, release_login_reservation
from app.services.sharing import attach_invitations
from app.services.teams import attach_membership_invitations

logger = logging.getLogger(__name__)

VERIFY_EMAIL_TTL = timedelta(hours=24)
RESET_PASSWORD_TTL = timedelta(minutes=30)
CHANGE_EMAIL_TTL = timedelta(hours=24)
TOKEN_BYTES = 32

VERIFY_PATH = "/verify-email"
RESET_PATH = "/reset-password"
CHANGE_EMAIL_PATH = "/confirm-email-change"


class TokenPurpose(StrEnum):
    VERIFY_EMAIL = "verify_email"
    RESET_PASSWORD = "reset_password"
    CHANGE_EMAIL = "change_email"


_TTL = {
    TokenPurpose.VERIFY_EMAIL: VERIFY_EMAIL_TTL,
    TokenPurpose.RESET_PASSWORD: RESET_PASSWORD_TTL,
    TokenPurpose.CHANGE_EMAIL: CHANGE_EMAIL_TTL,
}


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def link(settings: Settings, path: str, token: str) -> str:
    """The emailed link. The token is in the fragment: never sent to a server."""
    return f"{settings.public_base_url}{path}#token={token}"


def issue_token(
    db: Session,
    user_id: uuid.UUID,
    purpose: TokenPurpose,
    now: datetime,
    *,
    new_email: str | None = None,
) -> str:
    """Add a token row (no commit) and return the raw token for the link."""
    token = secrets.token_urlsafe(TOKEN_BYTES)
    db.add(
        AuthToken(
            user_id=user_id,
            purpose=purpose.value,
            token_hash=hash_token(token),
            new_email=new_email,
            expires_at=now + _TTL[purpose],
            created_at=now,
            updated_at=now,
        )
    )
    return token


def consume_outstanding(
    db: Session, user_id: uuid.UUID, purposes: tuple[TokenPurpose, ...], now: datetime
) -> int:
    """Mark every unused token of `user_id` with one of `purposes` as used (no commit)."""
    result = db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user_id,
            AuthToken.purpose.in_([purpose.value for purpose in purposes]),
            AuthToken.used_at.is_(None),
        )
        .values(used_at=now, updated_at=now)
        .execution_options(synchronize_session=False)
    )
    return int(getattr(result, "rowcount", 0) or 0)


def _valid_token(db: Session, token: str, purpose: TokenPurpose, now: datetime) -> AuthToken:
    """The unused, unexpired token row for `token` (locked), or `400 invalid_token`."""
    row = db.scalar(
        select(AuthToken)
        .where(AuthToken.token_hash == hash_token(token), AuthToken.purpose == purpose.value)
        .with_for_update()
    )
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise errors.invalid_token()
    return row


def _locked_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None or not user.is_active:
        raise errors.invalid_token()
    return user


# --- verification ------------------------------------------------------------------------------


def verification_message(
    db: Session, user: User, settings: Settings, now: datetime
) -> OutgoingEmail:
    """Issue a verification token for `user` (no commit) and build its email."""
    token = issue_token(db, user.id, TokenPurpose.VERIFY_EMAIL, now)
    return verification_email(user.email, link(settings, VERIFY_PATH, token))


def issue_verification(db: Session, user: User, settings: Settings, now: datetime) -> OutgoingEmail:
    """After signup: store a verification token and return its email (sent after commit)."""
    message = verification_message(db, user, settings, now)
    db.commit()
    db.refresh(user)
    return message


def verify_email(db: Session, token: str, settings: Settings, now: datetime) -> User:
    """Mark the token's account verified and every outstanding verification token used, and
    attach sharing invitations waiting for this email (launch final L3)."""
    row = _valid_token(db, token, TokenPurpose.VERIFY_EMAIL, now)
    user = _locked_user(db, row.user_id)
    if user.email_verified_at is None:
        user.email_verified_at = now
    consume_outstanding(db, user.id, (TokenPurpose.VERIFY_EMAIL,), now)
    attach_invitations(db, user, settings, now)
    attach_membership_invitations(db, user, settings, now)
    db.commit()
    db.refresh(user)
    logger.info("email verified user_id=%s", user.id)
    return user


def resend_verification(
    db: Session,
    user: User,
    limiters: RateLimiters,
    sender: EmailSender,
    settings: Settings,
    now: datetime,
) -> None:
    """Send a new verification link now (rate limited per user). Already verified: nothing is
    sent. A send failure is reported (`503 email_unavailable`)."""
    retry_after = limiters.resend_verification.consume(db, f"user:{user.id}")
    if retry_after is not None:
        logger.info("resend verification rate limited user_id=%s", user.id)
        raise errors.email_rate_limited(retry_after)
    if user.email_verified_at is not None:
        return
    message = verification_message(db, user, settings, now)
    db.commit()
    if not deliver(sender, [message]):
        raise errors.email_unavailable()
    logger.info("verification email resent user_id=%s", user.id)


# --- password reset ----------------------------------------------------------------------------


def request_password_reset(
    db: Session,
    email: str,
    limiters: RateLimiters,
    client_ip: str | None,
    settings: Settings,
    now: datetime,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> list[OutgoingEmail]:
    """Enumeration-neutral: the same answer, and comparable timing, whether or not an active
    account has `email`. Rate limited per email (keyed hash) and per client IP, any outcome.

    Both branches generate and hash a token and query the user; only an existing active account
    gets a token row and an email (sent after the response). The answer is never faster than
    `PASSWORD_RESET_MIN_RESPONSE_SECONDS`."""
    started = clock()
    items = [(limiters.password_reset_email, f"email:{email}")]
    if client_ip is not None:
        items.append((limiters.password_reset_ip, f"ip:{client_ip}"))
    retry_after = consume_all(db, items)
    if retry_after is not None:
        logger.info("password reset rate limited")
        raise errors.email_rate_limited(retry_after)

    user = db.scalar(select(User).where(User.email == email))
    token = secrets.token_urlsafe(TOKEN_BYTES)
    token_hash = hash_token(token)
    messages: list[OutgoingEmail] = []
    if user is not None and user.is_active:
        db.add(
            AuthToken(
                user_id=user.id,
                purpose=TokenPurpose.RESET_PASSWORD.value,
                token_hash=token_hash,
                expires_at=now + RESET_PASSWORD_TTL,
                created_at=now,
                updated_at=now,
            )
        )
        db.commit()
        messages.append(password_reset_email(user.email, link(settings, RESET_PATH, token)))
        logger.info("password reset requested user_id=%s", user.id)
    else:
        db.rollback()
    remaining = settings.password_reset_min_response_seconds - (clock() - started)
    if remaining > 0:
        sleep(remaining)
    return messages


def confirm_password_reset(
    db: Session, payload: PasswordResetConfirm, settings: Settings, now: datetime
) -> list[OutgoingEmail]:
    """Set the new password, sign out everywhere (`token_version`), consume every outstanding
    reset and email-change token, and mark the email verified (the link proved control of the
    address; waiting sharing invitations are attached). Returns the "password changed"
    notice."""
    row = _valid_token(db, payload.token, TokenPurpose.RESET_PASSWORD, now)
    user = _locked_user(db, row.user_id)
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    if user.email_verified_at is None:
        user.email_verified_at = now
    consume_outstanding(db, user.id, (TokenPurpose.RESET_PASSWORD, TokenPurpose.CHANGE_EMAIL), now)
    attach_invitations(db, user, settings, now)
    attach_membership_invitations(db, user, settings, now)
    db.commit()
    db.refresh(user)
    logger.info("password reset user_id=%s token_version=%s", user.id, user.token_version)
    return [password_changed_email(user.email)]


def password_changed_notice(db: Session, user: User, now: datetime) -> list[OutgoingEmail]:
    """After `POST /auth/change-password`: a pending email change no longer stands (it was
    requested with the old password), and the owner is told. Commits."""
    consume_outstanding(db, user.id, (TokenPurpose.CHANGE_EMAIL,), now)
    db.commit()
    return [password_changed_email(user.email)]


# --- email change ------------------------------------------------------------------------------


def request_email_change(
    db: Session,
    user: User,
    payload: ChangeEmailRequest,
    limiters: RateLimiters,
    client_ip: str | None,
    settings: Settings,
    now: datetime,
) -> list[OutgoingEmail]:
    """Re-check the password (limited like a login), then send a confirmation link to the new
    address and a notice to the current one. Whether the new address belongs to another
    account is not revealed here (checked at confirmation). Only the newest request's link
    works."""
    if payload.new_email == user.email:
        raise errors.email_unchanged()
    keys = login_limiter_keys(user.email, client_ip)
    retry_after = limiters.login.consume(db, *keys)
    if retry_after is not None:
        raise errors.password_check_rate_limited(retry_after)
    if not verify_password(user.password_hash, payload.password):
        logger.info("email change refused (password) user_id=%s", user.id)
        raise errors.wrong_password()
    release_login_reservation(db, limiters.login, keys)
    retry_after = limiters.change_email.consume(db, f"user:{user.id}")
    if retry_after is not None:
        raise errors.email_rate_limited(retry_after)

    consume_outstanding(db, user.id, (TokenPurpose.CHANGE_EMAIL,), now)
    token = issue_token(db, user.id, TokenPurpose.CHANGE_EMAIL, now, new_email=payload.new_email)
    db.commit()
    logger.info("email change requested user_id=%s", user.id)
    return [
        email_change_confirm_email(payload.new_email, link(settings, CHANGE_EMAIL_PATH, token)),
        email_change_notice_email(user.email),
    ]


def confirm_email_change(db: Session, token: str, settings: Settings, now: datetime) -> User:
    """Apply a confirmed email change: the address must still be free (`409 email_taken`, the
    token stays unused, also when another account takes it concurrently), it becomes the
    account's verified email, every outstanding verification, email-change and password-reset
    token is consumed (a reset link sent to the old address stops working), and sharing
    invitations waiting for the new address are attached."""
    row = _valid_token(db, token, TokenPurpose.CHANGE_EMAIL, now)
    user = _locked_user(db, row.user_id)
    new_email = row.new_email
    if new_email is None:  # pragma: no cover - always set for this purpose
        raise errors.invalid_token()
    taken = db.scalar(
        select(User.id).where(func.lower(User.email) == new_email.lower(), User.id != user.id)
    )
    if taken is not None:
        db.rollback()
        raise errors.email_change_taken()
    try:
        user.email = new_email
        user.email_verified_at = now
        # A reset link already sent to the old address must not outlive the move (L6).
        consume_outstanding(
            db,
            user.id,
            (TokenPurpose.VERIFY_EMAIL, TokenPurpose.CHANGE_EMAIL, TokenPurpose.RESET_PASSWORD),
            now,
        )
        attach_invitations(db, user, settings, now)
        attach_membership_invitations(db, user, settings, now)
        db.commit()
    except IntegrityError:
        # Lost a race with a signup or another change to the same address: the unique index
        # fires at the first flush (an autoflush inside the updates above, or the commit).
        db.rollback()
        raise errors.email_change_taken() from None
    db.refresh(user)
    logger.info("email changed user_id=%s", user.id)
    return user
