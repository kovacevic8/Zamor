"""`POST /sessions/parse`: athlete text -> parser -> one `parse_runs` row -> `ParseResponse`.

Nothing is saved except the `parse_runs` row (docs/API.md "POST /sessions/parse"). Three
paths, in this order:
1. `repeat`: a repeat phrase ("same as last time", `vocabulary.detect_repeat`) replays the
   matching saved session (`history.replay_session`); no model call, run model `none:repeat`.
   Nothing to replay -> the LLM path.
2. `vocabulary`: the whole text is one confirmed phrase (`parse_or_resolve`); no model call,
   run model `none:vocabulary`.
3. `llm`: one model call (two on a validation retry) with the athlete's confirmed phrases
   enforced afterwards and, when the text refers to an earlier workout
   (`vocabulary.wants_history`), the recent matching activities as facts.

Rules:
- a provider failure before any output (`LLMClientError`) -> 503 and no row;
- every completed parse, success or failure, writes exactly one row;
- `draft.session_date` is filled from the request, else the parser, else today in the
  athlete's timezone. No other parser field is touched here, and no load number is computed.

Log lines carry ids, status, counts and latencies only: never the athlete's text or the raw
model output.
"""

import logging
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.api import errors
from app.core.config import Settings
from app.core.rate_limit import DatabaseRateLimiter
from app.db.base import utcnow
from app.db.models import Athlete, ParseRun
from app.knowledge.models import KnowledgeBase
from app.parser.client import LLMClient, LLMClientError
from app.parser.context import AthleteContext, VocabularyEntry
from app.parser.service import PROMPT_VERSION, ParseOutcome, parse_or_resolve
from app.parser.vocabulary import detect_repeat, wants_history
from app.safety.language import SAFE_FALLBACK, find_violations
from app.schemas.common import Handedness, Sport
from app.schemas.parsed_session import ParsedSession, ParseFailure
from app.schemas.session import ParsePath, ParseRequest, ParseResponse
from app.services import history
from app.services.auth import today_in_timezone
from app.services.vocabulary import load_vocabulary

logger = logging.getLogger(__name__)

REPEAT_MODEL = "none:repeat"
"""`parse_runs.model` when a repeat phrase replayed a saved session (no model was called)."""


def safe_failure(failure: ParseFailure) -> tuple[ParseFailure, bool]:
    """`raw_text` is unvalidated model output that the browser shows; it goes through the
    language checker like every other AI text. On a violation the response carries
    `SAFE_FALLBACK` instead (the `parse_runs.raw_output` row keeps the full output for parser
    review; `errors` are untouched). Returns the failure and whether it was replaced."""
    if find_violations(failure.raw_text):
        return failure.model_copy(update={"raw_text": SAFE_FALLBACK}), True
    return failure, False


def build_athlete_context(
    athlete: Athlete,
    now: datetime | None = None,
    vocabulary: list[VocabularyEntry] | None = None,
) -> AthleteContext:
    """Prompt context from the athlete row: sport, handedness, today in their timezone and
    the confirmed vocabulary. Never the athlete's identity."""
    # `secondary_sports` lands with the Phase 7 athlete model; read defensively until then.
    secondary = [Sport(s) for s in (getattr(athlete, "secondary_sports", None) or [])]
    return AthleteContext(
        primary_sport=Sport(athlete.primary_sport),
        secondary_sports=secondary,
        handedness=Handedness(athlete.handedness) if athlete.handedness is not None else None,
        today=today_in_timezone(athlete.timezone, now),
        timezone=athlete.timezone,
        vocabulary=list(vocabulary or []),
    )


def athlete_vocabulary(db: Session, athlete: Athlete, kb: KnowledgeBase) -> list[VocabularyEntry]:
    """The athlete's confirmed phrases whose activity the current knowledge base still has."""
    return [
        VocabularyEntry(phrase=phrase, canonical_id=canonical_id)
        for phrase, canonical_id in load_vocabulary(db, athlete)
        if canonical_id in kb.activities
    ]


def _record_run(
    db: Session,
    athlete: Athlete,
    text: str,
    *,
    model: str,
    prompt_version: str,
    kb_version: str,
    raw_output: dict[str, object] | None,
    status: str,
    errors: list[str] | None,
    latency_ms: int,
    attempts: int,
) -> ParseRun:
    run = ParseRun(
        athlete_id=athlete.id,
        input_text=text,
        model=model,
        prompt_version=prompt_version,
        kb_version=kb_version,
        raw_output=raw_output,
        status=status,
        errors=errors,
        latency_ms=latency_ms,
        attempts=attempts,
    )
    db.add(run)
    db.commit()
    return run


def _record_parse_run(db: Session, athlete: Athlete, text: str, outcome: ParseOutcome) -> ParseRun:
    """One row per completed parse. `raw_output`/`errors` come from the last attempt (none on
    the vocabulary path: `raw_output`/`errors` null, `attempts` 0, `latency_ms` 0)."""
    last = outcome.attempts[-1] if outcome.attempts else None
    return _record_run(
        db,
        athlete,
        text,
        model=outcome.model,
        prompt_version=outcome.prompt_version,
        kb_version=outcome.kb_version,
        raw_output=last.raw_output if last is not None else None,
        status=outcome.status,
        errors=list(last.errors) if last is not None and last.errors else None,
        latency_ms=outcome.latency_ms,
        attempts=len(outcome.attempts),
    )


def _with_date(draft: ParsedSession, payload: ParseRequest, today: date) -> ParsedSession:
    """Precedence: request date, then the parser's date, then today in the athlete's tz."""
    session_date = payload.session_date
    if session_date is None:
        session_date = draft.session_date
    if session_date is None:
        session_date = today
    return draft.model_copy(update={"session_date": session_date})


def _replay(
    db: Session,
    athlete: Athlete,
    payload: ParseRequest,
    context: AthleteContext,
    kb: KnowledgeBase,
    settings: Settings,
) -> tuple[ParseResponse | None, bool]:
    """The `repeat` path. Returns `(response, attempted)`: `response` None means the text is
    not a repeat phrase (`attempted` False) or there was nothing to replay (`attempted` True;
    the caller falls back to the LLM)."""
    intent = detect_repeat(payload.text, sports=context.sports)
    if intent is None:
        return None, False
    draft = history.replay_session(db, athlete, intent, context.today, kb)
    if draft is None:
        return None, True
    draft = _with_date(draft, payload, context.today)
    run = _record_run(
        db,
        athlete,
        payload.text,
        model=REPEAT_MODEL,
        prompt_version=PROMPT_VERSION,
        kb_version=kb.version,
        raw_output=None,
        status="success",
        errors=None,
        latency_ms=0,
        attempts=0,
    )
    logger.info(
        "parse completed athlete_id=%s parse_run_id=%s status=success path=repeat attempts=0 "
        "activities=%d provider=%s",
        athlete.id,
        run.id,
        len(draft.activities),
        settings.llm_provider,
    )
    return (
        ParseResponse(
            parse_run_id=run.id,
            status="success",
            draft=draft,
            failure=None,
            attempts=0,
            prompt_version=PROMPT_VERSION,
            kb_version=kb.version,
            path="repeat",
        ),
        True,
    )


def parse_text(
    db: Session,
    athlete: Athlete,
    payload: ParseRequest,
    client: LLMClient,
    kb: KnowledgeBase,
    settings: Settings,
    *,
    now: datetime | None = None,
    limiter: DatabaseRateLimiter | None = None,
) -> ParseResponse:
    """Parse the athlete's text into a draft and persist the parse run.

    With `limiter` (the route always passes the parse limiter) every request counts against
    the athlete's hourly and daily parses first, whatever path or outcome follows, and a full
    window is `429 rate_limited` before anything else runs. Raises `503 parser_unavailable`
    (no row) when the provider fails before producing output.
    """
    if limiter is not None:
        retry_after = limiter.consume(db, f"athlete:{athlete.id}")
        if retry_after is not None:
            logger.info("parse rate limited athlete_id=%s", athlete.id)
            raise errors.parse_rate_limited(retry_after)
    instant = now if now is not None else utcnow()
    context = build_athlete_context(athlete, instant, athlete_vocabulary(db, athlete, kb))

    replayed, repeat_attempted = _replay(db, athlete, payload, context, kb, settings)
    if replayed is not None:
        return replayed

    if wants_history(payload.text):
        recent = history.recent_matching(
            db, athlete, payload.text, kb, context.today, context.vocabulary
        )
        context = context.model_copy(update={"recent_activities": recent})

    try:
        outcome = parse_or_resolve(payload.text, context, client, kb)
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
        draft = _with_date(outcome.result, payload, context.today)
    else:
        failure, failure_scrubbed = safe_failure(outcome.result)

    path: ParsePath = outcome.path
    run = _record_parse_run(db, athlete, payload.text, outcome)
    logger.info(
        "parse completed athlete_id=%s parse_run_id=%s status=%s path=%s attempts=%d "
        "latency_ms=%d scrubbed=%d enforced=%d recent=%d repeat_fallback=%d "
        "failure_text_scrubbed=%d provider=%s",
        athlete.id,
        run.id,
        outcome.status,
        path,
        len(outcome.attempts),
        outcome.latency_ms,
        len(outcome.safety_scrubbed),
        len(outcome.vocabulary_enforced),
        len(context.recent_activities),
        int(repeat_attempted),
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
        path=path,
        extras=outcome.extras,
    )
