"""Weekly report DTOs (docs/API.md "Weekly report (Phase 3)").

The narrative is AI-written from structured weekly facts (`app.parser.narrative`); every
paragraph cites the ids of the athlete's own sessions it talks about. The numbers themselves
come from `GET /load/weekly`, never from this text.
"""

import datetime as dt
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ReportStatus = Literal["ok", "fallback", "unavailable"]

REPORT_LABEL = "Written by AI from your logged sessions and check-ins"
"""Label the UI shows above the narrative (docs/PROGRESS.md Phase 3 decisions)."""


class WeeklyReportParagraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    session_ids: list[UUID] = Field(
        min_length=1, description="The athlete's sessions of this week the paragraph describes."
    )


class WeeklyReportResponse(BaseModel):
    """`GET /reports/weekly` and `POST /reports/weekly/regenerate`.

    `status`: `ok` (the narrative passed validation, citation and safety checks), `fallback`
    (one `SAFE_FALLBACK` paragraph citing every session of the week; show the week's numbers
    under it) or `unavailable` (no paragraphs: an empty week, or no narrator configured or
    reachable).
    """

    model_config = ConfigDict(extra="forbid")

    week_start: dt.date
    status: ReportStatus
    paragraphs: list[WeeklyReportParagraph]
    model: str | None = Field(
        description="Model that wrote the paragraphs; null when `status` is `unavailable`."
    )
    prompt_version: str
    generated_at: dt.datetime | None = Field(
        description="When the stored narrative was written; null when `unavailable`."
    )
    errors: list[str] = Field(
        description=(
            "Why model attempts were rejected, as `<location>: <kind>` (`validation`, "
            "`citation` or `safety:<rule>`). Never quotes model text. Empty when the first "
            "attempt was accepted."
        )
    )
    label: str = Field(default=REPORT_LABEL, description="Copy shown with the narrative.")
    stale: bool = Field(
        default=False,
        description=(
            "True when the week's inputs changed since this narrative was written but the "
            "daily budget of automatic rewrites is spent: the stored narrative is shown as-is "
            "until the next UTC day or a manual regeneration. The numbers on `GET /load/weekly` "
            "are always current."
        ),
    )
