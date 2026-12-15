"""Phase 1 auth API DTOs (documented in docs/API.md).

Output models never include `password_hash` or `token_version`; a test guards this.
"""

from datetime import UTC, date, datetime
from functools import cache
from typing import Annotated, Literal, Self
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.common import Backhand, Handedness, NormalisedEmail, Sport, Units

Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
"""Raw password as submitted. Never stored, returned or logged; only its argon2id hash is kept."""
DisplayName = Annotated[str, StringConstraints(min_length=1, max_length=80, strip_whitespace=True)]
"""Also checked by `app.core.contact_filter` in the service (422 `display_name_not_allowed`)."""
LegalVersion = Annotated[str, StringConstraints(min_length=1, max_length=64)]
LinkToken = Annotated[str, StringConstraints(min_length=1, max_length=512)]
"""A token from an emailed link. Any malformed, unknown, expired or used value is the same
`400 invalid_token`; it is never logged or echoed."""

MAX_SECONDARY_SPORTS = 5

MaxHeartRate = Annotated[int, Field(ge=100, le=230, strict=True)]
"""The athlete's own entered or tested maximum heart rate, whole beats per minute (100-230).
Owner-only; never an input to a load number."""


def _unique_sports(value: list[Sport]) -> list[Sport]:
    if len(set(value)) != len(value):
        raise ValueError("secondary_sports must not repeat a sport")
    return value


SecondarySports = Annotated[
    list[Sport], Field(max_length=MAX_SECONDARY_SPORTS), AfterValidator(_unique_sports)
]
"""Phase 7: up to 5 distinct sports besides the primary one, in the athlete's order. Whether it
repeats the primary sport is checked by the service (`422 sports_conflict`)."""


PrimaryUse = Literal["athlete", "staff", "guardian"]
"""Phase 7b: how the account will mainly use Zamor (`users.primary_use`). `athlete` logs its own
training; `staff` (coach or staff) and `guardian` (parent or guardian) land on the supporter
home. Every account can still log its own training. `staff` and `guardian` are for people aged
18 or over (`403 adults_only`)."""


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
    primary_sport: Sport = Field(
        description="Required (Phase 7); there is no default sport for new accounts."
    )
    secondary_sports: SecondarySports = Field(
        default_factory=list,
        description="Up to 5 other sports the athlete trains, distinct and not the primary one.",
    )
    handedness: Handedness | None = None
    timezone: str = Field(default="UTC", description="IANA timezone name, e.g. Europe/Zagreb.")
    units: Units = Units.METRIC
    primary_use: PrimaryUse = Field(
        default="athlete",
        description=(
            "Phase 7b: `athlete` (default), `staff` (coach or staff) or `guardian` (parent or "
            "guardian). `staff` and `guardian` need an age of 18 or over (`403 adults_only`)."
        ),
    )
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
    """`PATCH /auth/profile` body: `handedness` (Phase 4), `display_name` (launch final),
    `primary_sport` and/or `secondary_sports` (Phase 7), `primary_use` (Phase 7b).

    At least one field must be present (`{}` is a 422). An absent field is left unchanged;
    `handedness: null` clears it; `display_name` cannot be null and goes through the
    contact-detail filter (422 `display_name_not_allowed`); `primary_sport` cannot be null;
    `secondary_sports` replaces the whole list (`[]` clears it) and must not contain the
    resulting primary sport (422 `sports_conflict`); `primary_use` cannot be null, and `staff` /
    `guardian` need the caller to be 18 or over (403 `adults_only`). `backhand` and
    `max_heart_rate` (2026-12-04) are optional and `null` clears them. Any other field is
    rejected (422); date of birth, minor status and email are not editable here.
    """

    model_config = ConfigDict(extra="forbid")

    handedness: Handedness | None = Field(
        default=None,
        description="`left`, `right`, or null to clear. Names the dominant side of the split.",
    )
    display_name: DisplayName | None = Field(
        default=None, description="1-80 characters, no contact details."
    )
    primary_sport: Sport | None = Field(default=None, description="The new primary sport.")
    secondary_sports: SecondarySports | None = Field(
        default=None, description="The full new list (up to 5, distinct, not the primary sport)."
    )
    primary_use: PrimaryUse | None = Field(
        default=None,
        description="Phase 7b: `athlete`, `staff` or `guardian` (the last two: 18 or over).",
    )
    backhand: Backhand | None = Field(
        default=None, description="`one_handed`, `two_handed`, or null to clear."
    )
    max_heart_rate: MaxHeartRate | None = Field(
        default=None,
        description="The athlete's own entered or tested maximum heart rate, whole beats per "
        "minute, 100-230; null to clear.",
    )

    @model_validator(mode="after")
    def _at_least_one_field(self) -> Self:
        if not self.model_fields_set:
            raise ValueError(
                "send at least one of handedness, display_name, primary_sport, "
                "secondary_sports, primary_use, backhand, max_heart_rate"
            )
        for name in ("display_name", "primary_sport", "secondary_sports", "primary_use"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class SportCapabilities(BaseModel):
    """Which sport-specific features apply to an athlete (Phase 7, docs/API.md "Sport
    capabilities"). Computed server-side by `app.core.sport_capabilities.capabilities_for` from
    the athlete's sports; the frontend shows tennis screens only when the flag is true."""

    model_config = ConfigDict(extra="forbid")

    matches: bool = Field(description="Tennis match logging (set scores, results).")
    tournaments: bool = Field(description="Tournament blocks and match grouping.")
    equipment: bool = Field(description="Racket and string tracking with restring events.")
    surface: bool = Field(description="Court surface on sessions and in load context.")
    serve_counts: bool = Field(description="Serve counts as an activity measure.")
    asymmetry: bool = Field(description="Dominant-side split from handedness.")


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
    primary_use: PrimaryUse = Field(
        description="Phase 7b: `athlete`, `staff` or `guardian`. Chooses the home screen only; "
        "every account can log its own training. Never grants access to anyone's data."
    )


class AthleteOut(BaseModel):
    """Built by `app.api.routes.auth.athlete_out` (`capabilities` is computed, not stored)."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    display_name: str
    date_of_birth: date
    is_minor: bool
    primary_sport: Sport
    secondary_sports: list[Sport] = Field(
        description="Phase 7: other sports the athlete trains, in their order; `[]` when none."
    )
    handedness: Handedness | None
    backhand: Backhand | None = Field(
        default=None, description="2026-12-04: `one_handed` | `two_handed`; null when not said."
    )
    max_heart_rate: int | None = Field(
        default=None,
        description="2026-12-04: the athlete's own entered maximum heart rate (beats per "
        "minute); null when not entered. Only ever returned to the account itself.",
    )
    timezone: str
    units: Units
    capabilities: SportCapabilities = Field(
        description="Phase 7: sport-specific features that apply, from the athlete's sports."
    )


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
