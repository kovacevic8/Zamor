"""Static safety note DTOs (docs/API.md "Safety notes")."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.safety.notes import SafetyNoteId


class SafetyNoteOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: SafetyNoteId
    title: str
    text: str = Field(description="Fixed text; render it verbatim.")
    shown_when: Literal["area_head", "always"] = Field(
        description="`area_head`: show when an entry's body area is `head`. `always`: a "
        "standing note on the log sheet."
    )


class SafetyNotesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SafetyNoteOut]
