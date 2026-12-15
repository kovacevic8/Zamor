"""Signup, login, password change and token invalidation (docs/API.md "Auth endpoints").

Every function takes an injectable `now` so tests never depend on the wall clock. Log lines
carry ids only: never emails, passwords, hashes or tokens.
"""

import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.core.contact_filter import contains_contact_details
from app.core.legal import LegalDocuments
from app.core.permissions import is_minor_at
from app.core.rate_limit import (
    DatabaseRateLimiter,
    RateLimiters,
    RateLimitUnavailableError,
    consume_all,
)
from app.core.security import (
    dummy_password_hash,
    hash_password,
    needs_rehash,
    verify_password,
)
from app.core.sport_capabilities import check_sports
from app.db.base import utcnow
from app.db.models import Athlete, User
from app.schemas.auth import ChangePasswordRequest, LoginRequest, ProfilePatch, SignupRequest
from app.schemas.common import Sport

logger = logging.getLogger(__name__)

MIN_SIGNUP_AGE = 13
ADULT_AGE = 18


def compute_age(date_of_birth: date, today: date) -> int:
    """Completed years between `date_of_birth` and `today`; the birthday itself counts."""
    years = today.year - date_of_birth.year
    if (today.month, today.day) < (date_of_birth.month, date_of_birth.day):
        years -= 1
    return years


def today_in_timezone(timezone: str, now: datetime | None = None) -> date:
    instant = now if now is not None else utcnow()
    return instant.astimezone(ZoneInfo(timezone)).date()


def _email_key(email: str) -> str:
    return f"email:{email}"


def _ip_key(client_ip: str) -> str:
    return f"ip:{client_ip}"


def login_limiter_keys(email: str, client_ip: str | None) -> list[str]:
    """The login limiter's buckets for `email` (and `client_ip` when known). Shared with
    `POST /account/delete`, whose password re-entry is rate limited exactly like a login."""
    email_key = _email_key(email)
    return [email_key] if client_ip is None else [email_key, _ip_key(client_ip)]


def release_login_reservation(db: Session, limiter: DatabaseRateLimiter, keys: list[str]) -> None:
    """After a correct password: forget the email bucket's failures and give back the attempt
    reserved in the per-IP bucket (a success does not count against the address).

    Best effort: it runs after the password was verified (and, for account deletion, after the
    erasure was committed), so a rate-limit store that is momentarily unavailable
    (`RateLimitUnavailableError`) must not turn that success into a 503. The reservation then
    simply stays counted as one failed attempt until it leaves the window. The up-front
    `consume` stays fail closed."""
    try:
        limiter.reset(db, keys[0])
        for key in keys[1:]:
            limiter.release(db, key)
    except RateLimitUnavailableError:
        logger.warning("login reservation not released: rate-limit store unavailable")


def get_athlete_for_user(db: Session, user: User) -> Athlete:
    athlete = db.scalar(select(Athlete).where(Athlete.user_id == user.id))
    if athlete is None:  # every user is created with an athlete row; defensive default-deny
        raise errors.not_authenticated()
    return athlete


def check_signup_rate(
    db: Session, limiters: RateLimiters, email: str, client_ip: str | None
) -> None:
    """Count one signup attempt per email, and per client IP when it is known, or raise `429
    rate_limited` (nothing counted) when either bucket is full. Every attempt that passes body
    validation counts, whatever its outcome; the email bucket is a keyed hash, never the
    address (`app.core.rate_limit`)."""
    items = [(limiters.signup_email, _email_key(email))]
    if client_ip is not None:
        items.append((limiters.signup_ip, _ip_key(client_ip)))
    retry_after = consume_all(db, items)
    if retry_after is not None:
        logger.info("signup rate limited")
        raise errors.signup_rate_limited(retry_after)


def check_display_name(display_name: str) -> None:
    """`422 display_name_not_allowed` for a name carrying contact details (launch-final default
    5, `app.core.contact_filter`). The value is never echoed or logged."""
    if contains_contact_details(display_name):
        raise errors.display_name_not_allowed()


def check_legal_acceptance(payload: SignupRequest, legal: LegalDocuments) -> None:
    """`422 legal_not_accepted` unless both accepted versions are the current ones."""
    if (
        payload.accepted_terms_version != legal.terms.version
        or payload.accepted_privacy_version != legal.privacy.version
    ):
        raise errors.legal_not_accepted()


def signup(
    db: Session,
    payload: SignupRequest,
    settings: Settings,
    legal: LegalDocuments,
    now: datetime | None = None,
    *,
    limiters: RateLimiters | None = None,
    client_ip: str | None = None,
) -> tuple[User, Athlete]:
    """Create a user + athlete. Under-13 -> 403 and nothing stored; 13-17 -> `is_minor`.

    With `limiters` (the route always passes them) the signup limits are checked first
    (`check_signup_rate`); direct service callers (seeds, tests) may omit them. Then the
    accepted legal versions must be current (`422 legal_not_accepted`), the display name
    free of contact details (`422 display_name_not_allowed`) and the secondary sports free of
    the primary one (`422 sports_conflict`, Phase 7). After the under-13 check, a person under
    18 may only sign up with `primary_use` `athlete` (`403 adults_only`, Phase 7b; nothing is
    stored). The new account is unverified
    (`email_verified_at` null); the route sends the verification email after the commit."""
    if limiters is not None:
        check_signup_rate(db, limiters, payload.email, client_ip)
    check_legal_acceptance(payload, legal)
    check_display_name(payload.display_name)
    check_sports(payload.primary_sport, payload.secondary_sports)
    instant = now if now is not None else utcnow()
    today = today_in_timezone(payload.timezone, now)
    age = compute_age(payload.date_of_birth, today)
    if age < MIN_SIGNUP_AGE:
        raise errors.signup_under_13()
    if age < ADULT_AGE and payload.primary_use != "athlete":
        logger.info("signup refused: supporter use needs an adult")
        raise errors.adults_only()

    if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
        raise errors.email_taken()

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        terms_accepted_at=instant,
        terms_version=legal.terms.version,
        privacy_version=legal.privacy.version,
        primary_use=payload.primary_use,
    )
    athlete = Athlete(
        user=user,
        display_name=payload.display_name,
        date_of_birth=payload.date_of_birth,
        is_minor=age < ADULT_AGE,
        primary_sport=payload.primary_sport.value,
        secondary_sports=[sport.value for sport in payload.secondary_sports],
        handedness=payload.handedness.value if payload.handedness is not None else None,
        timezone=payload.timezone,
        units=payload.units.value,
    )
    db.add(user)
    db.add(athlete)
    try:
        db.commit()
    except IntegrityError:
        # Lost a race with a concurrent signup for the same email.
        db.rollback()
        raise errors.email_taken() from None
    db.refresh(user)
    db.refresh(athlete)
    logger.info("user signed up user_id=%s athlete_id=%s", user.id, athlete.id)
    return user, athlete


def login(
    db: Session,
    payload: LoginRequest,
    limiter: DatabaseRateLimiter,
    client_ip: str | None,
    settings: Settings,
) -> tuple[User, Athlete]:
    """Verify credentials. Rate limit is checked before credentials; unknown email and wrong
    password are indistinguishable (same response, comparable timing).

    The attempt is reserved atomically in every bucket before the password is verified
    (`consume`), so concurrent guesses cannot pass the limit together; a failure keeps the
    reservation, a success clears the email's bucket and gives back the per-IP reservation
    (`release_login_reservation`), so only failures count, as before.

    `client_ip` None means the address is unknown (`app.api.deps.get_client_ip`): only the
    per-email bucket applies. There is deliberately no shared "unknown" bucket, which any caller
    could fill to lock everyone out.
    """
    keys = login_limiter_keys(payload.email, client_ip)
    retry_after = limiter.consume(db, *keys)
    if retry_after is not None:
        raise errors.rate_limited(retry_after)

    user = db.scalar(select(User).where(User.email == payload.email))
    stored_hash = user.password_hash if user is not None else dummy_password_hash()
    password_ok = verify_password(stored_hash, payload.password)
    if user is None or not password_ok or not user.is_active:
        raise errors.invalid_credentials()

    release_login_reservation(db, limiter, keys)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
        db.commit()
        db.refresh(user)
    athlete = get_athlete_for_user(db, user)
    logger.info("user logged in user_id=%s", user.id)
    return user, athlete


def change_password(db: Session, user: User, payload: ChangePasswordRequest) -> User:
    """Store the new hash and bump `token_version` (invalidates every issued token)."""
    if not verify_password(user.password_hash, payload.current_password):
        raise errors.wrong_password()
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    db.commit()
    db.refresh(user)
    logger.info("password changed user_id=%s token_version=%s", user.id, user.token_version)
    return user


def logout_all(db: Session, user: User) -> User:
    """Bump `token_version` so every previously issued token stops working."""
    user.token_version += 1
    db.commit()
    db.refresh(user)
    logger.info("logout-all user_id=%s token_version=%s", user.id, user.token_version)
    return user


def check_profile_rate(db: Session, limiter: DatabaseRateLimiter, user: User) -> None:
    """Count one profile change for `user`, or raise `429 rate_limited` (every attempt counts,
    so the display-name filter cannot be probed at length)."""
    retry_after = limiter.consume(db, f"user:{user.id}")
    if retry_after is not None:
        logger.info("profile update rate limited user_id=%s", user.id)
        raise errors.profile_rate_limited(retry_after)


def update_profile(
    db: Session, user: User, payload: ProfilePatch, now: datetime | None = None
) -> Athlete:
    """Change the calling user's own `handedness`, `display_name`, `primary_sport`,
    `secondary_sports` and/or `primary_use` (fields absent from the body stay unchanged;
    `handedness: null` clears it; `secondary_sports` replaces the whole list), and since
    migration 0030 `backhand` and `max_heart_rate` (`null` clears either; neither is part of
    any stored load estimate).

    Handedness is not part of any stored load estimate (LOAD_MODEL.md section 8.1), so nothing
    becomes stale; the next weekly read and session explanation use the new value. A display
    name goes through the contact-detail filter first (nothing changes when it is refused).
    Sports: the resulting primary sport must not be in the resulting secondary list
    (`422 sports_conflict`, checked against the stored value for whichever field is absent);
    existing sessions keep their own `sport`, and tennis data stays readable (Phase 7).
    `primary_use` `staff` / `guardian` needs the caller to be 18 or over at `now`, from the date
    of birth in their own timezone (`403 adults_only`, Phase 7b; nothing changes); `athlete` is
    always allowed.
    """
    fields = payload.model_fields_set
    if "display_name" in fields and payload.display_name is not None:
        check_display_name(payload.display_name)
    athlete = get_athlete_for_user(db, user)
    primary = payload.primary_sport or Sport(athlete.primary_sport)
    secondary = (
        payload.secondary_sports
        if payload.secondary_sports is not None
        else [Sport(value) for value in athlete.secondary_sports]
    )
    check_sports(primary, secondary)
    if (
        payload.primary_use is not None
        and payload.primary_use != "athlete"
        and is_minor_at(athlete, now if now is not None else utcnow())
    ):
        logger.info("profile update refused: supporter use needs an adult user_id=%s", user.id)
        raise errors.adults_only()
    if "handedness" in fields:
        athlete.handedness = payload.handedness.value if payload.handedness is not None else None
    if "backhand" in fields:
        athlete.backhand = payload.backhand.value if payload.backhand is not None else None
    if "max_heart_rate" in fields:
        athlete.max_heart_rate = payload.max_heart_rate
    if "display_name" in fields and payload.display_name is not None:
        athlete.display_name = payload.display_name
    if payload.primary_sport is not None:
        athlete.primary_sport = payload.primary_sport.value
    if payload.secondary_sports is not None:
        athlete.secondary_sports = [sport.value for sport in payload.secondary_sports]
    if payload.primary_use is not None:
        user.primary_use = payload.primary_use
    db.commit()
    db.refresh(athlete)
    logger.info("profile updated user_id=%s athlete_id=%s", user.id, athlete.id)
    return athlete
