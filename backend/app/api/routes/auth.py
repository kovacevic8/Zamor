"""Auth endpoints (docs/API.md). Handlers validate, call `app.services.auth` /
`app.services.account_email`, set cookies, and hand emails to the sender after the response
(`app.core.email.deliver` as a background task: a mail-server failure never breaks the request)."""

from typing import cast

from fastapi import APIRouter, BackgroundTasks, Response

from app.api.deps import (
    ClientIpDep,
    CurrentUser,
    DbDep,
    EmailSenderDep,
    LegalDep,
    NowDep,
    RateLimitersDep,
    SettingsDep,
)
from app.api.errors import error_responses, signups_closed
from app.core.config import Settings
from app.core.email import EmailSender, OutgoingEmail, deliver
from app.core.security import clear_auth_cookie, create_access_token, set_auth_cookie
from app.core.sport_capabilities import athlete_sports, capabilities_for
from app.db.models import Athlete, User
from app.schemas.auth import (
    AthleteOut,
    AuthResponse,
    ChangeEmailRequest,
    ChangePasswordRequest,
    ConfirmEmailChangeRequest,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    PrimaryUse,
    ProfilePatch,
    RequestAccepted,
    SignupRequest,
    UserOut,
    VerifyEmailRequest,
)
from app.schemas.common import Backhand, Handedness, Sport, Units
from app.services import account_email
from app.services import auth as auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        created_at=user.created_at,
        email_verified=user.email_verified_at is not None,
        primary_use=cast(PrimaryUse, user.primary_use),
    )


def athlete_out(athlete: Athlete) -> AthleteOut:
    """The profile view with its Phase 7 `capabilities`, computed from the athlete's sports."""
    primary = Sport(athlete.primary_sport)
    secondary = [Sport(value) for value in athlete.secondary_sports]
    return AthleteOut(
        id=athlete.id,
        display_name=athlete.display_name,
        date_of_birth=athlete.date_of_birth,
        is_minor=athlete.is_minor,
        primary_sport=primary,
        secondary_sports=secondary,
        handedness=Handedness(athlete.handedness) if athlete.handedness is not None else None,
        backhand=Backhand(athlete.backhand) if athlete.backhand is not None else None,
        max_heart_rate=athlete.max_heart_rate,
        timezone=athlete.timezone,
        units=Units(athlete.units),
        capabilities=capabilities_for(athlete_sports(primary, secondary)),
    )


def _auth_response(user: User, athlete: Athlete) -> AuthResponse:
    return AuthResponse(user=user_out(user), athlete=athlete_out(athlete))


def _log_in(response: Response, user: User, settings: Settings) -> None:
    token = create_access_token(user.id, user.token_version, settings)
    set_auth_cookie(response, token, settings)


def _send_later(
    background: BackgroundTasks, sender: EmailSender, messages: list[OutgoingEmail]
) -> None:
    if messages:
        background.add_task(deliver, sender, messages)


@router.post(
    "/signup",
    status_code=201,
    response_model=AuthResponse,
    responses=error_responses(403, 409, 422, 429),
)
def signup(
    payload: SignupRequest,
    response: Response,
    background: BackgroundTasks,
    db: DbDep,
    settings: SettingsDep,
    limiters: RateLimitersDep,
    client_ip: ClientIpDep,
    legal: LegalDep,
    sender: EmailSenderDep,
    now: NowDep,
) -> AuthResponse:
    """Rate limited per email and per client IP, any outcome (`429 rate_limited`). Needs the
    current legal versions (`422 legal_not_accepted`) and a display name without contact details
    (`422 display_name_not_allowed`). Sends a verification email; the account starts
    unverified. While `SIGNUPS_OPEN` is false every request answers `403 signups_closed` first:
    nothing is stored and no rate-limit bucket is touched."""
    if not settings.signups_open:
        raise signups_closed()
    # The age check keeps the service's own clock (`app.services.auth.utcnow`).
    user, athlete = auth_service.signup(
        db, payload, settings, legal, limiters=limiters, client_ip=client_ip
    )
    message = account_email.issue_verification(db, user, settings, now)
    _send_later(background, sender, [message])
    _log_in(response, user, settings)
    return _auth_response(user, athlete)


@router.post("/login", response_model=AuthResponse, responses=error_responses(401, 429))
def login(
    payload: LoginRequest,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    limiters: RateLimitersDep,
    client_ip: ClientIpDep,
) -> AuthResponse:
    user, athlete = auth_service.login(db, payload, limiters.login, client_ip, settings)
    _log_in(response, user, settings)
    return _auth_response(user, athlete)


@router.post("/logout", status_code=204, response_class=Response)
def logout(response: Response, settings: SettingsDep) -> None:
    """Clears the cookie. Idempotent: 204 even without a valid cookie."""
    clear_auth_cookie(response, settings)


@router.post(
    "/logout-all", status_code=204, response_class=Response, responses=error_responses(401)
)
def logout_all(response: Response, user: CurrentUser, db: DbDep, settings: SettingsDep) -> None:
    """Invalidates every issued token (all devices) and clears this cookie."""
    auth_service.logout_all(db, user)
    clear_auth_cookie(response, settings)


@router.post("/change-password", response_model=AuthResponse, responses=error_responses(400, 401))
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    background: BackgroundTasks,
    user: CurrentUser,
    db: DbDep,
    settings: SettingsDep,
    sender: EmailSenderDep,
    now: NowDep,
) -> AuthResponse:
    """Signs out other devices and emails a "password changed" notice; a pending email change
    is cancelled."""
    updated = auth_service.change_password(db, user, payload)
    messages = account_email.password_changed_notice(db, updated, now)
    athlete = auth_service.get_athlete_for_user(db, updated)
    _send_later(background, sender, messages)
    _log_in(response, updated, settings)
    return _auth_response(updated, athlete)


@router.get("/me", response_model=AuthResponse, responses=error_responses(401))
def me(user: CurrentUser, db: DbDep) -> AuthResponse:
    athlete = auth_service.get_athlete_for_user(db, user)
    return _auth_response(user, athlete)


@router.patch(
    "/profile", response_model=AuthResponse, responses=error_responses(401, 403, 422, 429)
)
def update_profile(
    payload: ProfilePatch, user: CurrentUser, db: DbDep, limiters: RateLimitersDep, now: NowDep
) -> AuthResponse:
    """Change the caller's own `handedness`, `display_name` (no contact details:
    `422 display_name_not_allowed`), sports and/or `primary_use` (`staff` / `guardian` need an
    age of 18 or over: `403 adults_only`). No other field is editable. At most 30 changes per
    hour, refused ones included (`429 rate_limited`)."""
    auth_service.check_profile_rate(db, limiters.profile, user)
    athlete = auth_service.update_profile(db, user, payload, now)
    return _auth_response(user, athlete)


# --- launch final: verification, password reset, email change ---------------------------------


@router.post(
    "/verify-email", status_code=204, response_class=Response, responses=error_responses(400)
)
def verify_email(
    payload: VerifyEmailRequest, db: DbDep, settings: SettingsDep, now: NowDep
) -> None:
    """Confirm the address from the emailed link (no sign-in needed). Unknown, expired, used
    tokens: `400 invalid_token`, one message."""
    account_email.verify_email(db, payload.token, settings, now)


@router.post(
    "/resend-verification",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 429, 503),
)
def resend_verification(
    user: CurrentUser,
    db: DbDep,
    settings: SettingsDep,
    limiters: RateLimitersDep,
    sender: EmailSenderDep,
    now: NowDep,
) -> None:
    """Send a new verification link (3 per hour). Already verified: 204, nothing sent. The mail
    server failed: `503 email_unavailable`."""
    account_email.resend_verification(db, user, limiters, sender, settings, now)


@router.post(
    "/password-reset/request",
    status_code=202,
    response_model=RequestAccepted,
    responses=error_responses(429),
)
def request_password_reset(
    payload: PasswordResetRequest,
    background: BackgroundTasks,
    db: DbDep,
    settings: SettingsDep,
    limiters: RateLimitersDep,
    client_ip: ClientIpDep,
    sender: EmailSenderDep,
    now: NowDep,
) -> RequestAccepted:
    """Always `202 {"status": "accepted"}`, whether or not an account has this email. An
    existing active account gets a 30-minute single-use link."""
    messages = account_email.request_password_reset(
        db, payload.email, limiters, client_ip, settings, now
    )
    _send_later(background, sender, messages)
    return RequestAccepted()


@router.post(
    "/password-reset/confirm",
    status_code=204,
    response_class=Response,
    responses=error_responses(400),
)
def confirm_password_reset(
    payload: PasswordResetConfirm,
    response: Response,
    background: BackgroundTasks,
    db: DbDep,
    settings: SettingsDep,
    sender: EmailSenderDep,
    now: NowDep,
) -> None:
    """Set a new password from the emailed link. Signs out every device (and clears this
    browser's cookie); sign in again with the new password."""
    messages = account_email.confirm_password_reset(db, payload, settings, now)
    _send_later(background, sender, messages)
    clear_auth_cookie(response, settings)


@router.post(
    "/change-email",
    status_code=202,
    response_model=RequestAccepted,
    responses=error_responses(400, 401, 422, 429),
)
def change_email(
    payload: ChangeEmailRequest,
    background: BackgroundTasks,
    user: CurrentUser,
    db: DbDep,
    settings: SettingsDep,
    limiters: RateLimitersDep,
    client_ip: ClientIpDep,
    sender: EmailSenderDep,
    now: NowDep,
) -> RequestAccepted:
    """Re-enter the password; a confirmation link goes to the new address and a notice to the
    current one. The email changes only when the link is opened."""
    messages = account_email.request_email_change(
        db, user, payload, limiters, client_ip, settings, now
    )
    _send_later(background, sender, messages)
    return RequestAccepted()


@router.post(
    "/confirm-email-change",
    status_code=204,
    response_class=Response,
    responses=error_responses(400, 409),
)
def confirm_email_change(
    payload: ConfirmEmailChangeRequest, db: DbDep, settings: SettingsDep, now: NowDep
) -> None:
    """Apply the change from the emailed link (no sign-in needed); the new address counts as
    verified. Another account uses it by now: `409 email_taken`."""
    account_email.confirm_email_change(db, payload.token, settings, now)
