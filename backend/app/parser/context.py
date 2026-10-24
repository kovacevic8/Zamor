"""Athlete context passed to the parser (never the athlete's identity, only what helps parsing)."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Handedness, Intensity, Sport


class VocabularyEntry(BaseModel):
    """An athlete-confirmed phrase -> knowledge-base id (Phase 3).

    `phrase` is stored normalised by the backend (`app.knowledge.models.normalize_alias`);
    `app.parser.vocabulary` normalises it again defensively before matching.
    """

    model_config = ConfigDict(extra="forbid")

    phrase: str
    canonical_id: str


class RecentActivity(BaseModel):
    """One activity from the athlete's recent history, retrieved by the backend (Phase 3).

    Facts only: the parser renders these so the model can resolve "same as last week but 5 kg
    heavier" against the actual earlier workout. The backend fills them only when the text
    contains a reference phrase (`app.parser.vocabulary.wants_history`).
    """

    model_config = ConfigDict(extra="forbid")

    name_raw: str
    session_date: date
    canonical_id: str | None = None
    sets: int | None = None
    reps: int | None = None
    load_kg: float | None = None
    duration_min: float | None = None
    count: int | None = None
    count_unit: str | None = None
    intensity: Intensity | None = None
    rpe: float | None = None


class AthleteContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primary_sport: Sport
    secondary_sports: list[Sport] = Field(default_factory=list)
    """Other sports the athlete plays (Phase 7). Listed in the prompt with the primary sport
    and used to put those sports' knowledge-base ids first. Empty for a single-sport athlete."""
    handedness: Handedness | None = None
    today: date
    timezone: str = "UTC"
    vocabulary: list[VocabularyEntry] = Field(default_factory=list)
    """Athlete-confirmed phrases. Rendered as a hard mapping constraint and enforced after
    validation (`app.parser.vocabulary.enforce`). Empty until Phase 3."""
    recent_activities: list[RecentActivity] = Field(default_factory=list)
    """Recent matching activities (newest first), rendered as facts for reference phrases such
    as "same as last week". Empty unless the backend retrieved history for this text."""

    @property
    def sports(self) -> list[Sport]:
        """Primary sport first, then the secondary sports in order, without duplicates."""
        ordered: list[Sport] = [self.primary_sport]
        for sport in self.secondary_sports:
            if sport not in ordered:
                ordered.append(sport)
        return ordered
