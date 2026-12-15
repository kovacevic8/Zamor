"""Illness note DTOs (docs/API.md "Illness notes").

One note is the symptoms an athlete ticked on one day, whether they trained, and an optional
private note. Symptoms present and nothing else: there is no field for a cause or a condition
name. The server attaches `guidance` (the same fixed sentence as the pain log) when `fever`,
`chest_symptoms` or `breathless_at_rest` is ticked, with the tick as the reason. Owner-only:
no grant exposes an illness note (`app.core.sharing.OWNER_ONLY_TABLES`).
"""

import datetime as dt
from typing import Annotated, Literal, get_args
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.schemas.soreness import Guidance, OptionOut

IllnessSymptom = Literal[
    "fever",
    "sore_throat",
    "cough",
    "blocked_nose",
    "chest_symptoms",
    "breathless_at_rest",
    "stomach",
    "aches",
    "fatigue",
    "other",
]
ILLNESS_SYMPTOMS: tuple[IllnessSymptom, ...] = get_args(IllnessSymptom)
"""The symptoms an athlete can tick, in the order they are stored and reported."""

Trained = Literal["yes", "reduced", "no"]
TRAINED_VALUES: tuple[Trained, ...] = get_args(Trained)

SYMPTOM_LABELS: dict[IllnessSymptom, str] = {
    "fever": "Fever",
    "sore_throat": "Sore throat",
    "cough": "Cough",
    "blocked_nose": "Blocked or runny nose",
    "chest_symptoms": "Chest symptoms",
    "breathless_at_rest": "Breathless at rest",
    "stomach": "Stomach upset",
    "aches": "Aches",
    "fatigue": "Unusually tired",
    "other": "Something else",
}
TRAINED_LABELS: dict[Trained, str] = {
    "yes": "Trained as planned",
    "reduced": "Did less or changed it",
    "no": "Did not train",
}

Note = Annotated[str, StringConstraints(max_length=500, strip_whitespace=True)]
"""Private free text, at most 500 characters; never logged, never shared."""


class IllnessNoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date = Field(description="Not after today in the athlete's timezone.")
    symptoms: list[IllnessSymptom] = Field(
        min_length=1,
        description="One or more symptoms; duplicates are dropped and the stored order is fixed.",
    )
    trained: Trained
    note: Note | None = Field(
        default=None, description="Optional private note (<= 500 characters). Blank stores null."
    )

    @field_validator("note")
    @classmethod
    def _blank_note_is_null(cls, value: str | None) -> str | None:
        return value or None

    @field_validator("symptoms")
    @classmethod
    def _unique_symptoms_in_order(cls, value: list[IllnessSymptom]) -> list[IllnessSymptom]:
        return [symptom for symptom in ILLNESS_SYMPTOMS if symptom in value]


class IllnessNoteOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    date: dt.date
    symptoms: list[IllnessSymptom]
    trained: Trained
    note: str | None
    guidance: Guidance = Field(
        description="From this note's own ticks only: shown when `fever`, `chest_symptoms` or "
        "`breathless_at_rest` is ticked, with reason codes `symptom:<id>`."
    )


class IllnessNoteListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[IllnessNoteOut] = Field(description="Notes in `start..end`, oldest first.")
    dates: list[dt.date] = Field(
        description="The distinct days in `start..end` with a note, oldest first."
    )
    start: dt.date
    end: dt.date


class IllnessOptionsResponse(BaseModel):
    """`GET /illness-log/options`: the fixed lists an illness note is entered from."""

    model_config = ConfigDict(extra="forbid")

    symptoms: list[OptionOut]
    trained: list[OptionOut]
