"""The AI load estimator's place in a request (ADR 0003, decision D6: the athlete never waits).

A session write or Recompute only *schedules* estimates (pending rows, written by
`app.services.load`). Routes that can schedule one declare `RunsAiEstimates`; it queues a
background task that runs after the response is sent, calls the estimator for the athlete's
pending rows and recomputes the sessions they belong to. With `AI_ESTIMATE_POLICY=off` (the
default) nothing is queued and no client is ever called.
"""

import logging
import uuid

from fastapi import BackgroundTasks, Depends, FastAPI, Request

from app.api.deps import CurrentAthlete, SettingsDep, background_db
from app.core.config import Settings
from app.knowledge.loader import get_knowledge_base
from app.parser.estimator.client import (
    AnthropicEstimatorClient,
    EstimatorClient,
    StubEstimatorClient,
    UnavailableEstimatorClient,
)
from app.services import ai_estimates
from app.services import load as load_service

logger = logging.getLogger(__name__)


def build_estimator_client(settings: Settings) -> EstimatorClient:
    """The configured provider's estimator client. `stub`: deterministic, no network.
    `anthropic` without a key: every estimate fails as `provider_failed` (D6). Constructing a
    client never contacts the network."""
    if settings.llm_provider == "stub":
        return StubEstimatorClient(test_profile=settings.estimator_stub_profile)
    if settings.anthropic_api_key is None:
        return UnavailableEstimatorClient()
    return AnthropicEstimatorClient(
        api_key=settings.anthropic_api_key.get_secret_value(),
        workspace_id=settings.anthropic_workspace_id,
        model=settings.estimator_model,
        effort=settings.estimator_effort,
        max_tokens=settings.estimator_max_output_tokens,
        timeout_s=settings.estimator_timeout_seconds,
    )


def get_estimator_client(settings: SettingsDep) -> EstimatorClient:
    """Tests override this dependency with a `FakeEstimatorClient`."""
    return build_estimator_client(settings)


def run_ai_estimates_task(app: FastAPI, athlete_id: uuid.UUID, client: EstimatorClient) -> None:
    """Background task: never raises (the response has already been sent). Logs ids and the
    exception class only."""
    try:
        with background_db(app) as db:
            load_service.run_ai_estimates(db, athlete_id, get_knowledge_base(), client)
    except Exception as exc:
        logger.warning(
            "ai estimate run failed athlete_id=%s error=%s", athlete_id, type(exc).__name__
        )


def queue_ai_estimates(
    request: Request,
    background: BackgroundTasks,
    athlete: CurrentAthlete,
    settings: SettingsDep,
    client: EstimatorClient = Depends(get_estimator_client),  # noqa: B008
) -> None:
    if ai_estimates.policy_enabled(settings):
        background.add_task(run_ai_estimates_task, request.app, athlete.id, client)


RunsAiEstimates = Depends(queue_ai_estimates)
"""Route dependency (`dependencies=[RunsAiEstimates]`) for handlers that write a session or
recompute estimates."""
