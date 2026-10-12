"""Auth endpoints (docs/API.md). Handlers validate, call `app.services.auth`, set cookies."""

from fastapi import APIRouter, Response

from app.api.deps import ClientIpDep, CurrentUser, DbDep, RateLimitersDep, SettingsDep
from app.api.errors import error_responses
from app.core.config import Settings
from app.core.security import clear_auth_cookie, create_access_token, set_auth_cookie
from app.db.models import Athlete, User
from app.schemas.auth import (
    AthleteOut,
    AuthResponse,
    ChangePasswordRequest,
    LoginRequest,
    ProfilePatch,
    SignupRequest,
    UserOut,
)
from app.services import auth as auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _auth_response(user: User, athlete: Athlete) -> AuthResponse:
    return AuthResponse(
        user=UserOut.model_validate(user), athlete=AthleteOut.model_validate(athlete)
    )


def _log_in(response: Response, user: User, settings: Settings) -> None:
    token = create_access_token(user.id, user.token_version, settings)
    set_auth_cookie(response, token, settings)


@router.post(
    "/signup",
    status_code=201,
    response_model=AuthResponse,
    responses=error_responses(403, 409, 429),
)
def signup(
    payload: SignupRequest,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    limiters: RateLimitersDep,
    client_ip: ClientIpDep,
) -> AuthResponse:
    """Rate limited per email and per client IP, any outcome (`429 rate_limited`)."""
    user, athlete = auth_service.signup(
        db, payload, settings, limiters=limiters, client_ip=client_ip
    )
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
    user: CurrentUser,
    db: DbDep,
    settings: SettingsDep,
) -> AuthResponse:
    updated = auth_service.change_password(db, user, payload)
    athlete = auth_service.get_athlete_for_user(db, updated)
    _log_in(response, updated, settings)
    return _auth_response(updated, athlete)


@router.get("/me", response_model=AuthResponse, responses=error_responses(401))
def me(user: CurrentUser, db: DbDep) -> AuthResponse:
    athlete = auth_service.get_athlete_for_user(db, user)
    return _auth_response(user, athlete)


@router.patch("/profile", response_model=AuthResponse, responses=error_responses(401))
def update_profile(payload: ProfilePatch, user: CurrentUser, db: DbDep) -> AuthResponse:
    """Set or clear the caller's own `handedness` (Phase 4). No other field is editable."""
    athlete = auth_service.update_profile(db, user, payload)
    return _auth_response(user, athlete)
