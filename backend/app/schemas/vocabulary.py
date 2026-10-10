"""Personal-vocabulary DTOs (docs/API.md "Vocabulary"): a confirmed phrase -> knowledge-base
activity mapping. The phrase is stored normalised like a knowledge-base alias
(`app.knowledge.models.normalize_alias`), so the athlete's exact wording is never kept and
never logged.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.knowledge.models import normalize_alias
from app.schemas.parsed_session import CanonicalId

Phrase = Annotated[str, StringConstraints(min_length=1, max_length=120, strip_whitespace=True)]
"""The athlete's phrase as typed (trimmed). Stored only in its normalised form."""


class VocabularyEntryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phrase: Phrase = Field(
        description=(
            "The words the athlete uses for this activity. Normalised before storage "
            "(lowercase, letters and digits only, single spaces), so 'X-Drill!' and "
            "'x drill' are the same entry. Must contain at least one letter or digit."
        )
    )
    canonical_id: CanonicalId = Field(
        description="A knowledge-base activity id (`GET /kb/activities`); unknown ids are a 422."
    )

    @field_validator("phrase")
    @classmethod
    def _phrase_has_content(cls, value: str) -> str:
        if not normalize_alias(value):
            raise ValueError("phrase needs at least one letter or number")
        return value


class VocabularyEntryOut(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    phrase_normalized: str = Field(description="The stored, normalised phrase.")
    canonical_id: str
    activity_name: str = Field(
        description="The knowledge-base display name of `canonical_id` (the id itself if the "
        "knowledge base no longer has it)."
    )
    confirmed_at: datetime = Field(
        description="When the athlete last confirmed this mapping (refreshed on every upsert)."
    )


class VocabularyListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[VocabularyEntryOut] = Field(description="Sorted by `phrase_normalized`.")
    kb_version: str
