"""`POST /sessions/parse`: athlete text -> parser -> one `parse_runs` row -> `ParseResponse`.

Nothing is saved except the `parse_runs` row (docs/API.md "POST /sessions/parse"):
- a provider failure before any output (`LLMClientError`) -> 503 and no row;
- every completed parse, success or failure, writes exactly one row;
- `draft.session_date` is filled from the request, else the parser, else today in the
  athlete's timezone. No other parser field is touched here, and no load number is computed.

Log lines carry ids, status, counts and latencies only: never the athlete's text or the raw
model output.
"""

import logging
from datetime import datetime

from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.db.base import utcnow
from app.db.models import Athlete, ParseRun
from app.knowledge.models import KnowledgeBase
from app.parser.client import LLMClient, LLMClientError
from app.parser.context import AthleteContext
from app.parser.service import ParseOutcome, parse_session
from app.safety.language import SAFE_FALLBACK, find_violations
from app.schemas.common import Handedness, Sport
from app.schemas.parsed_session import ParsedSession, ParseFailure
from app.schemas.session import ParseRequest, ParseResponse
from app.services.auth import today_in_timezone

logger = logging.getLogger(__name__)


def safe_failure(failure: ParseFailure) -> tuple[ParseFailure, bool]:
    """`raw_text` is unvalidated model output that the browser shows; it goes through the
    language checker like every other AI text. On a violation the response carries
    `SAFE_FALLBACK` instead (the `parse_runs.raw_output` row keeps the full output for parser
    review; `errors` are untouched). Returns the failure and whether it was replaced."""
    if find_violations(failure.raw_text):
        return failure.model_copy(update={"raw_text": SAFE_FALLBACK}), True
    return failure, False


def build_athlete_context(athlete: Athlete, now: datetime | None = None) -> AthleteContext:
    """Prompt context from the athlete row: sport, handedness and today in their timezone.

    Never the athlete's identity. `vocabulary` stays empty until Phase 3.
    """
    return AthleteContext(
        primary_sport=Sport(athlete.primary_sport),
        handedness=Handedness(athlete.handedness) if athlete.handedness is not None else None,
        today=today_in_timezone(athlete.timezone, now),
        timezone=athlete.timezone,
        vocabulary=[],
    )


def _record_parse_run(db: Session, athlete: Athlete, text: str, outcome: ParseOutcome) -> ParseRun:
    """One row per completed parse. `raw_output`/`errors` come from the last attempt."""
    last = outcome.attempts[-1]
    run = ParseRun(
        athlete_id=athlete.id,
        input_text=text,
        model=outcome.model,
        prompt_version=outcome.prompt_version,
        kb_version=outcome.kb_version,
        raw_output=last.raw_output,
        status=outcome.status,
        errors=list(last.errors) if last.errors else None,
        latency_ms=outcome.latency_ms,
        attempts=len(outcome.attempts),
    )
    db.add(run)
    db.commit()
    return run


def parse_text(
    db: Session,
    athlete: Athlete,
    payload: ParseRequest,
    client: LLMClient,
    kb: KnowledgeBase,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> ParseResponse:
    """Parse the athlete's text into a draft and persist the parse run.

    Raises `503 parser_unavailable` (no row) when the provider fails before producing output.
    """
    instant = now if now is not None else utcnow()
    context = build_athlete_context(athlete, instant)
    try:
        outcome = parse_session(payload.text, context, client, kb)
    except LLMClientError as exc:
        # `LLMClientError` messages are built by our client code (status codes / error class
        # names); they never contain the athlete's text.
        logger.warning(
            "parse unavailable athlete_id=%s provider=%s reason=%s",
            athlete.id,
            settings.llm_provider,
            exc,
        )
        raise errors.parser_unavailable() from exc

    draft: ParsedSession | None = None
    failure: ParseFailure | None = None
    failure_scrubbed = False
    if isinstance(outcome.result, ParsedSession):
        # Precedence: request date, then the parser's date, then today in the athlete's tz.
        session_date = payload.session_date
        if session_date is None:
            session_date = outcome.result.session_date
        if session_date is None:
            session_date = context.today
        draft = outcome.result.model_copy(update={"session_date": session_date})
    else:
        failure, failure_scrubbed = safe_failure(outcome.result)

    run = _record_parse_run(db, athlete, payload.text, outcome)
    logger.info(
        "parse completed athlete_id=%s parse_run_id=%s status=%s attempts=%d latency_ms=%d "
        "scrubbed=%d failure_text_scrubbed=%d provider=%s",
        athlete.id,
        run.id,
        outcome.status,
        len(outcome.attempts),
        outcome.latency_ms,
        len(outcome.safety_scrubbed),
        int(failure_scrubbed),
        settings.llm_provider,
    )
    return ParseResponse(
        parse_run_id=run.id,
        status=outcome.status,
        draft=draft,
        failure=failure,
        attempts=len(outcome.attempts),
        prompt_version=outcome.prompt_version,
        kb_version=outcome.kb_version,
    )
