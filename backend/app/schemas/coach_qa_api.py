"""Ask Zamor endpoint contracts (docs/API.md "Ask Zamor"; docs/COACH_QA.md).

The answer itself is `app.schemas.coach_qa.CoachAnswer`; `citations` resolves each cited fact id
to what the UI shows on its chip and where it links. Nothing here carries the question.
"""

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.coach_qa import CoachAnswer, FactKind


class CoachQAOptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class CoachQAStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    enabled_at: dt.datetime | None = Field(description="When Ask Zamor was last turned on.")
    daily_limit: int
    used_today: int = Field(description="Questions counted today (UTC day); redirects excluded.")
    remaining_today: int
    prompt_version: str


class CitationOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: FactKind
    label: str
    date: dt.date | None
    week_start: dt.date | None
    ref: str | None = Field(
        description="Link target: a session id for session and match facts, the week start "
        "(YYYY-MM-DD) for week facts, null otherwise."
    )


class CoachAskResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: CoachAnswer
    citations: dict[str, CitationOut] = Field(
        description="Every fact id cited in `answer`, resolved for the UI chips."
    )
    remaining_today: int
