"""Business errors: `{"detail": {"code": ..., "message": ...}}` exactly as in docs/API.md.

Clients switch on `code`; `message` may be shown verbatim (safety-reviewed copy).
"""

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict

from app.schemas.auth import ErrorDetail


class ErrorResponse(BaseModel):
    """OpenAPI documentation model for business-error responses."""

    model_config = ConfigDict(extra="forbid")

    detail: ErrorDetail


class ApiError(HTTPException):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(
            status_code=status_code,
            detail={"code": code, "message": message},
            headers=headers,
        )
        self.code = code
        self.message = message


NOT_AUTHENTICATED = "not_authenticated"
INVALID_CREDENTIALS = "invalid_credentials"
RATE_LIMITED = "rate_limited"
EMAIL_TAKEN = "email_taken"
SIGNUP_UNDER_13 = "signup_under_13"
NOT_FOUND = "not_found"
PARSER_UNAVAILABLE = "parser_unavailable"
PARSE_RUN_NOT_FOUND = "parse_run_not_found"
INVALID_ACTIVITY = "invalid_activity"
WRONG_PASSWORD = "wrong_password"


def not_authenticated() -> ApiError:
    return ApiError(401, NOT_AUTHENTICATED, "Please log in to continue.")


def invalid_credentials() -> ApiError:
    return ApiError(401, INVALID_CREDENTIALS, "Email or password is incorrect.")


def rate_limited(retry_after_seconds: int) -> ApiError:
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many login attempts. Please try again in a few minutes.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def email_taken() -> ApiError:
    return ApiError(409, EMAIL_TAKEN, "An account with this email already exists.")


def signup_under_13() -> ApiError:
    return ApiError(
        403,
        SIGNUP_UNDER_13,
        "AthleteOS isn't available for athletes under 13 yet. "
        "We're building a guardian-approved way to join.",
    )


def not_found() -> ApiError:
    return ApiError(404, NOT_FOUND, "Not found.")


def parser_unavailable() -> ApiError:
    return ApiError(
        503,
        PARSER_UNAVAILABLE,
        "The session parser is temporarily unavailable. "
        "Your text was not saved; please try again shortly.",
    )


def parse_run_not_found() -> ApiError:
    return ApiError(404, PARSE_RUN_NOT_FOUND, "Not found.")


def invalid_activity(message: str) -> ApiError:
    return ApiError(422, INVALID_ACTIVITY, message)


def wrong_password() -> ApiError:
    return ApiError(400, WRONG_PASSWORD, "Current password is incorrect.")


def error_responses(*status_codes: int) -> dict[int | str, dict[str, object]]:
    """OpenAPI `responses` entries for the given business-error status codes."""
    return {code: {"model": ErrorResponse} for code in status_codes}
