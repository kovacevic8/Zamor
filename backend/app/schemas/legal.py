"""Legal document DTOs (launch final; docs/API.md "Legal")."""

from pydantic import BaseModel, ConfigDict, Field


class LegalDocumentOut(BaseModel):
    """`GET /legal/{privacy|terms}`."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(
        description="First 12 hex characters of the SHA-256 of the file. Signup must send the "
        "current value as `accepted_privacy_version` / `accepted_terms_version`."
    )
    content_markdown: str = Field(description="The document as Markdown, owner-written.")
    is_template: bool = Field(
        description="True while the file is still the unfilled template: show a placeholder "
        "banner. Production never serves a template (it refuses to start)."
    )


class LegalVersionsOut(BaseModel):
    """`GET /legal`: the current versions only (for the signup form)."""

    model_config = ConfigDict(extra="forbid")

    terms_version: str
    privacy_version: str
    is_template: bool = Field(description="True while either document is still a template.")
    signups_open: bool = Field(
        description="False while new accounts are closed (`SIGNUPS_OPEN`): show a notice with "
        "the waitlist instead of the signup form; `POST /auth/signup` answers "
        "`403 signups_closed`."
    )
