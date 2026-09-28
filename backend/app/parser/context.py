"""Athlete context passed to the parser (never the athlete's identity, only what helps parsing)."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Handedness, Sport


class VocabularyEntry(BaseModel):
    """An athlete-confirmed phrase -> knowledge-base id (Phase 3). Prompt context only."""

    model_config = ConfigDict(extra="forbid")

    phrase: str
    canonical_id: str


class AthleteContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primary_sport: Sport
    handedness: Handedness | None = None
    today: date
    timezone: str = "UTC"
    vocabulary: list[VocabularyEntry] = Field(default_factory=list)
    """Always empty in Phase 1. Non-empty entries are rendered as prompt context only."""
