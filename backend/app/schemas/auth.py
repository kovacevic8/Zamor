"""Phase 1 auth API DTOs (documented in docs/API.md).

Output models never include `password_hash` or `token_version`; a test guards this.
"""

from datetime import UTC, date, datetime
from functools import cache
from typing import Annotated
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from app.schemas.common import Handedness, Sport, Units

Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
"""Raw password as submitted. Never stored, returned or logged; only its argon2id hash is kept."""
DisplayName = Annotated[str, StringConstraints(min_length=1, max_length=80, strip_whitespace=True)]


@cache
def _known_timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def _validate_timezone(value: str) -> str:
    if value not in _known_timezones():
        raise ValueError("unknown timezone")
    return value


class SignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: Password
    display_name: DisplayName
    date_of_birth: date = Field(
        description=(
            "Required; must not be in the future (UTC date). "
            "Under-13 signups are rejected; 13-17 are stored as minors."
        )
    )
    primary_sport: Sport = Sport.TENNIS
    handedness: Handedness | None = None
    timezone: str = Field(default="UTC", description="IANA timezone name, e.g. Europe/Zagreb.")
    units: Units = Units.METRIC

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("timezone")
    @classmethod
    def _timezone_must_exist(cls, value: str) -> str:
        return _validate_timezone(value)

    @field_validator("date_of_birth")
    @classmethod
    def _date_of_birth_not_in_future(cls, value: date) -> date:
        """A future date is a 422, not `signup_under_13` (age is computed later, per timezone)."""
        if value > datetime.now(UTC).date():
            raise ValueError("date_of_birth cannot be in the future")
        return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, value: str) -> str:
        return value.lower()


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    new_password: Password


class ProfilePatch(BaseModel):
    """`PATCH /auth/profile` body (Phase 4): only `handedness` can change after signup.

    The field is required so "absent" and "clear" are never confused: `null` clears it. Any
    other field is rejected (422); date of birth, minor status and email are not editable here.
    """

    model_config = ConfigDict(extra="forbid")

    handedness: Handedness | None = Field(
        description="`left`, `right`, or null to clear. Names the dominant side of the split."
    )


class UserOut(BaseModel):
    """Public view of a user. NEVER add password_hash or token_version here."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    email: str
    created_at: datetime


class AthleteOut(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    display_name: str
    date_of_birth: date
    is_minor: bool
    primary_sport: Sport
    handedness: Handedness | None
    timezone: str
    units: Units


class AuthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user: UserOut
    athlete: AthleteOut


class ErrorDetail(BaseModel):
    """Business-error payload, returned as `{"detail": ErrorDetail}` (see docs/API.md)."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
