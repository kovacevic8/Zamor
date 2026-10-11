"""Phase 5 planning DTOs: planned sessions, group-session proposals, planned vs actual and the
coach exception digest (docs/API.md "Planning (Phase 5)", "Coach digest";
docs/DATA_MODEL.md "Phase 5 planning").

Rules these shapes encode:
- A plan is a `ParsedSession` (structure only). Its free-text fields (`notes`,
  `clarification`, activity `assumptions`) are cleared before it is stored, and each
  activity's `name_raw` is replaced by the knowledge-base activity name (or "Activity" when
  unmapped), so planning is never a free-text channel between accounts (decision 5:
  proposals, not messages; safeguarding follow-up). A proposal's title is one of the fixed
  `PROPOSAL_TITLES` (never the coach's own words); a stored proposal with any other title is
  shown to its recipient and their guardians as `REDACTED_PROPOSAL_TITLE`. Only an athlete's
  own plan has a free title (1-60 characters, checked by
  `app.safety.language.find_violations`).
- An athlete never sees the other recipients of a group proposal. A coach sees a recipient's
  status only while that athlete grants them `training` (`status` null otherwise).
- Every number comes from the deterministic engine (`PlannedVsActual`, `DigestEntry`), labelled
  "Estimated", with confidence and source.
"""

import datetime as dt
from enum import StrEnum
from typing import Annotated, Literal, get_args
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.schemas.load import DigestEntry
from app.schemas.parsed_session import ParsedSession
from app.schemas.session import LogText, SessionDetail


class PlanStatus(StrEnum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    WITHDRAWN = "withdrawn"


MAX_PLAN_TITLE = 60

PlanTitle = Annotated[
    str, StringConstraints(min_length=1, max_length=MAX_PLAN_TITLE, strip_whitespace=True)
]

ProposalTitle = Literal[
    "Match preparation",
    "Technique session",
    "Serve practice",
    "Footwork and movement",
    "Fitness session",
    "Strength session",
    "Recovery session",
    "Mixed session",
    "Practice match",
    "Tournament week",
]
"""The only titles a group proposal can carry (no free-text channel from adults to athletes)."""

PROPOSAL_TITLES: frozenset[str] = frozenset(get_args(ProposalTitle))

REDACTED_PROPOSAL_TITLE = "Planned session"
"""Shown to a recipient or guardian instead of a stored proposal title outside `PROPOSAL_TITLES`
(rows created before the fixed list)."""


def proposal_title_for_display(title: str) -> str:
    """`title` when it is a fixed proposal title, else `REDACTED_PROPOSAL_TITLE`."""
    return title if title in PROPOSAL_TITLES else REDACTED_PROPOSAL_TITLE


MAX_GROUP_ATHLETES = 50


class PlanCreate(BaseModel):
    """`POST /planning/plans`: the caller's own planned session."""

    model_config = ConfigDict(extra="forbid")

    title: PlanTitle
    planned_date: dt.date
    plan: ParsedSession = Field(
        description=(
            "Structure only: notes, clarification and assumptions are not stored, and each "
            'activity name is replaced by the knowledge-base name ("Activity" when unmapped).'
        )
    )


class GroupPlanCreate(BaseModel):
    """`POST /planning/groups`: one proposal per athlete. Each athlete must grant the caller
    `training` (for a minor: guardian-approved), else the whole request is a 404."""

    model_config = ConfigDict(extra="forbid")

    title: ProposalTitle = Field(
        description="One of the fixed proposal titles; anything else is a 422."
    )
    planned_date: dt.date
    plan: ParsedSession = Field(
        description=(
            "Structure only: notes, clarification and assumptions are not stored, and each "
            'activity name is replaced by the knowledge-base name ("Activity" when unmapped).'
        )
    )
    athlete_ids: list[UUID] = Field(min_length=1, max_length=MAX_GROUP_ATHLETES)

    @field_validator("athlete_ids")
    @classmethod
    def _unique(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("each athlete may appear only once")
        return value


class PlanAcceptRequest(BaseModel):
    """`POST /planning/proposals/{id}/accept`: log the planned session as the caller's own."""

    model_config = ConfigDict(extra="forbid")

    session_date: dt.date | None = Field(default=None, description="Defaults to the planned date.")
    adjustments: ParsedSession | None = Field(
        default=None,
        description=(
            "The full edited session (the athlete's individual adjustments); the stored plan "
            "when omitted. Its notes stay on the athlete's own session and are never shared."
        ),
    )
    original_text: LogText | None = Field(
        default=None, description='Defaults to "Planned session: <title>".'
    )


class PlannedSessionOut(BaseModel):
    """A planned session as its athlete sees it."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    title: str = Field(
        description=(
            "The athlete's own title for an own plan; for a proposal one of the fixed proposal "
            'titles, or "Planned session".'
        )
    )
    planned_date: dt.date
    plan: ParsedSession
    status: PlanStatus
    is_own: bool = Field(description="True for the athlete's own plan, false for a proposal.")
    proposed_by_display_name: str | None = Field(
        description="The proposing account's display name; null for the athlete's own plans."
    )
    accepted_session_id: UUID | None = Field(
        description="The athlete's session created on acceptance (null if since deleted)."
    )
    decided_at: dt.datetime | None
    created_at: dt.datetime
    updated_at: dt.datetime


class PlannedSessionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[PlannedSessionOut] = Field(description="By planned date, then creation.")


class PlanAcceptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: PlannedSessionOut
    session: SessionDetail


class GroupRecipientOut(BaseModel):
    """One recipient of a group proposal as the coach sees it. `display_name`, `status` and
    `decided_at` are null while the athlete does not grant the coach `training`."""

    model_config = ConfigDict(extra="forbid")

    planned_session_id: UUID
    athlete_id: UUID
    display_name: str | None
    status: PlanStatus | None
    decided_at: dt.datetime | None


class GroupPlanOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    title: str
    planned_date: dt.date
    plan: ParsedSession
    withdrawn_at: dt.datetime | None
    recipients: list[GroupRecipientOut]
    created_at: dt.datetime
    updated_at: dt.datetime


class GroupPlanListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[GroupPlanOut] = Field(description="Newest planned date first.")


class GuardianProposalOut(BaseModel):
    """A proposal sent to a minor, as the minor's active guardian sees it (the "copy the
    guardian" transparency rule). Only what the proposing account sent, plus its status: never
    the minor's own data (no accepted session, no adjustments)."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    proposed_by_display_name: str | None = Field(
        description="The proposing account's display name; null if that account was deleted."
    )
    title: str = Field(description='One of the fixed proposal titles, or "Planned session".')
    planned_date: dt.date
    plan: ParsedSession = Field(description="The plan structure as sent (structure only).")
    status: PlanStatus
    created_at: dt.datetime = Field(description="When the proposal was sent.")


class GuardianProposalListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[GuardianProposalOut] = Field(
        description="Every proposal sent to the minor, any status, newest planned date first."
    )


class CoachDigestItem(BaseModel):
    """One athlete of the coach exception digest: the engine's `DigestEntry` (fixed templates,
    descriptive, relative to the athlete's own history; never risk) and the display name."""

    model_config = ConfigDict(extra="forbid")

    athlete_id: UUID
    display_name: str
    entry: DigestEntry


class CoachDigestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: dt.date
    end: dt.date
    threshold_pct: float = Field(
        description=(
            'Presentation threshold for "worth reviewing" changes (LOAD_MODEL.md section 10.3); '
            "never a risk threshold."
        )
    )
    items: list[CoachDigestItem] = Field(
        description=(
            "Athletes with at least one observation, in the engine's order (by athlete id, "
            "never by size of change)."
        )
    )
