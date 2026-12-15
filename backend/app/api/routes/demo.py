"""Development preview: sign in as the shared demo athlete without the log in screen.

Registered only while `DEMO_LOGIN_ENABLED` is true (`app.main.create_app`), which production
configuration refuses (`app.core.config`). The normal sign up, log in and every permission
check are untouched: this route only creates one ordinary adult account the first time and
sets the same auth cookie a log in would.
"""

import secrets

from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.api.deps import DbDep, LegalDep, NowDep, SettingsDep
from app.core.security import create_access_token, set_auth_cookie
from app.db.models import User
from app.schemas.auth import SignupRequest
from app.services import auth as auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

DEMO_EMAIL = "demo@demo.example.com"
DEMO_DISPLAY_NAME = "Demo"
DEFAULT_NEXT = "/today"


def safe_next(target: str | None) -> str:
    """Only a path on this site: never another host (`//evil`, `/\\evil`) and never the API."""
    if (
        not target
        or not target.startswith("/")
        or target.startswith(("//", "/\\"))
        or target.startswith("/api/")
    ):
        return DEFAULT_NEXT
    return target


@router.get("/demo", include_in_schema=False)
def demo_login(
    db: DbDep,
    settings: SettingsDep,
    legal: LegalDep,
    now: NowDep,
    next: str | None = None,
) -> RedirectResponse:
    if not settings.demo_login_enabled:
        raise HTTPException(status_code=404)
    user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user is None:
        payload = SignupRequest.model_validate(
            {
                "email": DEMO_EMAIL,
                # Never used to sign in: the demo account is only entered through this route.
                "password": secrets.token_urlsafe(48),
                "display_name": DEMO_DISPLAY_NAME,
                "date_of_birth": "1995-05-05",
                "primary_sport": "tennis",
                "handedness": "right",
                "accepted_terms_version": legal.terms.version,
                "accepted_privacy_version": legal.privacy.version,
            }
        )
        user, _athlete = auth_service.signup(db, payload, settings, legal)
        # Verified from the start, so sharing and teams can be tried without an email inbox.
        user.email_verified_at = now
        db.commit()
    response = RedirectResponse(safe_next(next), status_code=303)
    set_auth_cookie(response, create_access_token(user.id, user.token_version, settings), settings)
    return response
