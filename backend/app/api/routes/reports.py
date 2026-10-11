"""Weekly report endpoints (docs/API.md "Weekly report (Phase 3)").

Both handlers depend on `CurrentAthlete` first (401 before anything else runs); the service
builds facts from the calling athlete's own sessions only. A missing narrator is never a 503
here: the report is `unavailable` and the week's numbers stay on `GET /load/weekly`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import (
    CurrentAthlete,
    DbDep,
    KnowledgeBaseDep,
    RateLimitersDep,
    SettingsDep,
    build_llm_client,
)
from app.api.errors import error_responses
from app.api.routes.load import WeeklyStart
from app.parser.client import LLMClient
from app.schemas.reports import WeeklyReportResponse
from app.services import reports as report_service

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


def get_narrative_client(settings: SettingsDep) -> LLMClient | None:
    """The configured provider's client (`build_llm_client`), or None when none is configured
    (`LLM_PROVIDER=anthropic` without a key). Tests override this dependency."""
    return build_llm_client(settings)


NarrativeClientDep = Annotated[LLMClient | None, Depends(get_narrative_client)]


@router.get("/weekly", response_model=WeeklyReportResponse, responses=error_responses(401))
def get_weekly_report(
    athlete: CurrentAthlete,
    start: WeeklyStart,
    db: DbDep,
    client: NarrativeClientDep,
    kb: KnowledgeBaseDep,
    limiters: RateLimitersDep,
) -> WeeklyReportResponse:
    """The week's narrative: cached while its facts are unchanged, written on first view and
    whenever they change (rewrites of a stored week: at most 10 per athlete per UTC day, then
    the stored narrative with `stale: true`). At most `NARRATIVE_DAILY_LIMIT` (default 20)
    narrative model calls per athlete per UTC day in total; after that the stored narrative
    (`stale: true`) or `unavailable`. `unavailable` for an empty week or without a narrator."""
    return report_service.get_report(
        db,
        athlete,
        start,
        client,
        kb,
        auto_quota=limiters.narrative_auto,
        total_quota=limiters.narrative_total,
    )


@router.post(
    "/weekly/regenerate",
    response_model=WeeklyReportResponse,
    responses=error_responses(401, 429),
)
def regenerate_weekly_report(
    athlete: CurrentAthlete,
    start: WeeklyStart,
    db: DbDep,
    client: NarrativeClientDep,
    kb: KnowledgeBaseDep,
    limiters: RateLimitersDep,
) -> WeeklyReportResponse:
    """Write a new narrative for the week, at most 3 times per athlete per UTC day
    (`429 regenerate_limit`). Also counts against the daily narrative model calls per athlete
    (default 20); once those are spent, the stored narrative (or `unavailable`) without a model
    call."""
    return report_service.regenerate(
        db,
        athlete,
        start,
        client,
        kb,
        limiters.narrative_regenerate,
        total_quota=limiters.narrative_total,
    )
