"""Phase 1 auth API DTOs (documented in docs/API.md).

Output models never include `password_hash` or `token_version`; a test guards this.
"""

from datetime import UTC, date, datetime
from functools import cache
from typing import Annotated, Literal, Self
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.common import Handedness, NormalisedEmail, Sport, Units

Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
"""Raw password as submitted. Never stored, returned or logged; only its argon2id hash is kept."""
DisplayName = Annotated[str, StringConstraints(min_length=1, max_length=80, strip_whitespace=True)]
"""Also checked by `app.core.contact_filter` in the service (422 `display_name_not_allowed`)."""
LegalVersion = Annotated[str, StringConstraints(min_length=1, max_length=64)]
LinkToken = Annotated[str, StringConstraints(min_length=1, max_length=512)]
"""A token from an emailed link. Any malformed, unknown, expired or used value is the same
`400 invalid_token`; it is never logged or echoed."""


@cache
def _known_timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def _validate_timezone(value: str) -> str:
    if value not in _known_timezones():
        raise ValueError("unknown timezone")
    return value


class SignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalisedEmail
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
    accepted_terms_version: LegalVersion = Field(
        description="The `version` of `GET /legal/terms` the person accepted; must be current."
    )
    accepted_privacy_version: LegalVersion = Field(
        description="The `version` of `GET /legal/privacy` the person accepted; must be current."
    )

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

    email: NormalisedEmail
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
    """`PATCH /auth/profile` body: `handedness` (Phase 4) and/or `display_name` (launch final).

    At least one field must be present (`{}` is a 422). An absent field is left unchanged;
    `handedness: null` clears it; `display_name` cannot be null and goes through the
    contact-detail filter (422 `display_name_not_allowed`). Any other field is rejected (422);
    date of birth, minor status and email are not editable here.
    """

    model_config = ConfigDict(extra="forbid")

    handedness: Handedness | None = Field(
        default=None,
        description="`left`, `right`, or null to clear. Names the dominant side of the split.",
    )
    display_name: DisplayName | None = Field(
        default=None, description="1-80 characters, no contact details."
    )

    @model_validator(mode="after")
    def _at_least_one_field(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("send handedness and/or display_name")
        if "display_name" in self.model_fields_set and self.display_name is None:
            raise ValueError("display_name cannot be null")
        return self


class UserOut(BaseModel):
    """Public view of a user. NEVER add password_hash or token_version here."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    email: str
    created_at: datetime
    email_verified: bool = Field(
        description="The current email address was confirmed through an emailed link. Sharing, "
        "guardian invites and connecting apps need it (`403 email_not_verified`)."
    )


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


class VerifyEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: LinkToken


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalisedEmail

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, value: str) -> str:
        return value.lower()


class PasswordResetConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: LinkToken
    new_password: Password


class ChangeEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_email: NormalisedEmail
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]

    @field_validator("new_email")
    @classmethod
    def _lowercase_email(cls, value: str) -> str:
        return value.lower()


class ConfirmEmailChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: LinkToken


class RequestAccepted(BaseModel):
    """`202` body of requests whose outcome is deliberately not revealed (password reset) or
    happens later (email change): always exactly `{"status": "accepted"}`."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["accepted"] = "accepted"


class ErrorDetail(BaseModel):
    """Business-error payload, returned as `{"detail": ErrorDetail}` (see docs/API.md)."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
