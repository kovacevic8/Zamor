"""Weekly report endpoints (docs/API.md "Weekly report (Phase 3)").

Both handlers depend on `CurrentAthlete` first (401 before anything else runs); the service
builds facts from the calling athlete's own sessions only. A missing narrator is never a 503
here: the report is `unavailable` and the week's numbers stay on `GET /load/weekly`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import CurrentAthlete, DbDep, KnowledgeBaseDep, SettingsDep, get_llm_client
from app.api.errors import ApiError, error_responses
from app.api.routes.load import WeeklyStart
from app.parser.client import LLMClient
from app.schemas.reports import WeeklyReportResponse
from app.services import reports as report_service

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


def get_narrative_client(settings: SettingsDep) -> LLMClient | None:
    """The parser's client (`get_llm_client`), or None when none is configured
    (`LLM_PROVIDER=anthropic` without a key). Tests override this dependency."""
    try:
        return get_llm_client(settings)
    except ApiError:
        return None


NarrativeClientDep = Annotated[LLMClient | None, Depends(get_narrative_client)]


def get_regenerate_quota(request: Request) -> report_service.DailyQuota:
    quota: report_service.DailyQuota = request.app.state.report_regenerate_quota
    return quota


RegenerateQuotaDep = Annotated[report_service.DailyQuota, Depends(get_regenerate_quota)]


def get_auto_quota(request: Request) -> report_service.DailyQuota:
    quota: report_service.DailyQuota = request.app.state.report_auto_quota
    return quota


AutoQuotaDep = Annotated[report_service.DailyQuota, Depends(get_auto_quota)]


def get_total_quota(request: Request) -> report_service.DailyQuota:
    quota: report_service.DailyQuota = request.app.state.report_total_quota
    return quota


TotalQuotaDep = Annotated[report_service.DailyQuota, Depends(get_total_quota)]


@router.get("/weekly", response_model=WeeklyReportResponse, responses=error_responses(401))
def get_weekly_report(
    athlete: CurrentAthlete,
    start: WeeklyStart,
    db: DbDep,
    client: NarrativeClientDep,
    kb: KnowledgeBaseDep,
    auto_quota: AutoQuotaDep,
    total_quota: TotalQuotaDep,
) -> WeeklyReportResponse:
    """The week's narrative: cached while its facts are unchanged, written on first view and
    whenever they change (rewrites of a stored week: at most 10 per athlete per UTC day, then
    the stored narrative with `stale: true`). At most 30 narrative model calls per athlete per
    UTC day in total; after that the stored narrative (`stale: true`) or `unavailable`.
    `unavailable` for an empty week or without a narrator."""
    return report_service.get_report(
        db, athlete, start, client, kb, auto_quota=auto_quota, total_quota=total_quota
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
    quota: RegenerateQuotaDep,
    total_quota: TotalQuotaDep,
) -> WeeklyReportResponse:
    """Write a new narrative for the week, at most 3 times per athlete per UTC day
    (`429 regenerate_limit`). Also counts against the 30 narrative model calls per athlete per
    UTC day; once those are spent, the stored narrative (or `unavailable`) without a model call."""
    return report_service.regenerate(db, athlete, start, client, kb, quota, total_quota=total_quota)
