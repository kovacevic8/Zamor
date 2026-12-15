"""Rest-day DTOs (docs/API.md "Rest days").

A rest day is a day the athlete says they did not train. It carries no number and no rating:
it only tells a known rest day from a day that was simply not logged (docs/LOAD_MODEL.md
section 6.16). Data category `training`: private by default.
"""

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class RestDayOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date


class RestDayListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[RestDayOut] = Field(description="Rest days in `start..end`, oldest first.")
    start: dt.date
    end: dt.date
