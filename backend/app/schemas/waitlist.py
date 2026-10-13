"""Pre-launch waitlist DTOs (docs/API.md "Waitlist"). Request and response for
`POST /api/v1/waitlist`; nothing here is athlete data."""

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import NormalisedEmail

WaitlistSource = Literal["landing", "instagram"]
"""Which entry point showed the form. A fixed allowlist, never free text: anything else
(including an empty string) is a validation error."""

WAITLIST_SOURCES: tuple[str, ...] = get_args(WaitlistSource)
"""The allowed `source` values, in order, for docs and the frontend to reference."""


class WaitlistRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalisedEmail = Field(description="Trimmed and lowercased before storage.")
    age_confirmed: bool = Field(
        strict=True,
        description=(
            "The 'I'm 13 or older' box. Must be the JSON boolean true (strings and numbers "
            "are validation errors); false is rejected with `422 age_confirmation_required` "
            "and nothing is stored."
        ),
    )
    source: WaitlistSource | None = Field(
        default=None,
        description=(
            "Which entry point showed the form, one of the fixed values; null or omitted "
            "stores null. Any other value is a validation error."
        ),
    )

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, value: str) -> str:
        """`EmailStr` has already trimmed the value and lowercased the domain; the local part
        is lowercased too so one address is one row (same rule as `SignupRequest`)."""
        return value.strip().lower()


class WaitlistResponse(BaseModel):
    """The same body for a new email and for one already on the list (no enumeration)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["accepted"] = "accepted"
