"""Ask Zamor (docs/API.md "Ask Zamor"; docs/COACH_QA.md; Phase 6 AC6.4).

Handlers validate, call `app.services.coach_qa` and return. `CoachQuestionIn` normalises the
question and rejects an empty or over-long one with a 422 that never echoes it.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import (
    CurrentAthlete,
    DbDep,
    KnowledgeBaseDep,
    NowDep,
    SettingsDep,
    UnavailableLLMClient,
    build_llm_client,
)
from app.api.errors import error_responses
from app.parser.client import LLMClient
from app.schemas.coach_qa import CoachQuestionIn
from app.schemas.coach_qa_api import CoachAskResponse, CoachQAOptIn, CoachQAStatus
from app.services import coach_qa as coach_qa_service

router = APIRouter(prefix="/api/v1/coach-qa", tags=["coach-qa"])


def get_coach_qa_client(settings: SettingsDep) -> LLMClient:
    """The configured provider's client (stub in dev and e2e). Without a key this is an
    `UnavailableLLMClient`: redirects still work and a model call is a 503. Tests override it."""
    client = build_llm_client(settings)
    return UnavailableLLMClient() if client is None else client


CoachQAClientDep = Annotated[LLMClient, Depends(get_coach_qa_client)]


@router.get("/status", response_model=CoachQAStatus, responses=error_responses(401))
def get_status(
    athlete: CurrentAthlete, db: DbDep, settings: SettingsDep, now: NowDep
) -> CoachQAStatus:
    return coach_qa_service.status(db, athlete, now, settings.coach_qa_daily_limit)


@router.put("/opt-in", response_model=CoachQAStatus, responses=error_responses(401))
def set_opt_in(
    payload: CoachQAOptIn,
    athlete: CurrentAthlete,
    db: DbDep,
    settings: SettingsDep,
    now: NowDep,
) -> CoachQAStatus:
    """Turn Ask Zamor on or off for the signed-in athlete (off by default)."""
    return coach_qa_service.set_opt_in(
        db, athlete, payload.enabled, now, settings.coach_qa_daily_limit
    )


@router.post("/ask", response_model=CoachAskResponse, responses=error_responses(401, 409, 429, 503))
def ask(
    payload: CoachQuestionIn,
    athlete: CurrentAthlete,
    db: DbDep,
    kb: KnowledgeBaseDep,
    client: CoachQAClientDep,
    settings: SettingsDep,
    now: NowDep,
) -> CoachAskResponse:
    """Answer a question about the athlete's own logged data, from engine facts only, with
    citations. Questions about pain, injury, illness or forecasts get a fixed redirect."""
    return coach_qa_service.ask(
        db, athlete, payload.question, client, kb, now, settings.coach_qa_daily_limit
    )
