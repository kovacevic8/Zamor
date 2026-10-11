"""Ask Zamor endpoints' service (Phase 6 AC6.4; docs/API.md "Ask Zamor"; docs/COACH_QA.md).

- Opt-in: off by default; the athlete turns it on (the UI discloses that structured summaries
  of their logged data go to the model provider). Asking while off is `409`.
- A question the classifier redirects (crisis, health, injury prediction) gets its fixed text
  without a model call and without building the fact pack; it is always answered, even past
  the daily limit, and never counted.
- Anything else is refused with `429` once `coach_qa_daily_limit` questions that reached the
  model were asked this UTC day;
  builds the fact pack (`app.services.coach_facts`) and calls `run_coach_qa`. Model output is
  validated there (citations, number grounding, safety rules) with a fixed fallback; this
  service checks every returned paragraph with the shared safety checker once more and falls
  back on any finding. A provider error is `503 coach_qa_unavailable`.
- Only a `coach_qa_audit` row is stored: status, redirect kind (health or injury prediction
  only: crisis and wellbeing redirects are stored as `redirected` with no kind), prompt version,
  model, counts, latency and attempts. If anything fails after the daily-limit reservation, the
  reserved row is marked `unavailable` and the answer is `503 coach_qa_unavailable`. Never the
  question, the answer, the facts or a model error; logs carry ids, status and counts only.
"""

import datetime as dt
import logging
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import errors
from app.db.models import Athlete, CoachQAAudit
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.parser.client import LLMClient, LLMClientError
from app.parser.coach_qa import (
    COACH_QA_PROMPT_VERSION,
    FALLBACK_TEXT,
    classify_question,
    run_coach_qa,
)
from app.safety.language import find_violations
from app.schemas.coach_qa import AnswerParagraph, CoachAnswer, FactPack
from app.schemas.coach_qa_api import CitationOut, CoachAskResponse, CoachQAStatus
from app.services import coach_facts
from app.services.auth import today_in_timezone
from app.services.reports import seconds_until_next_utc_day

logger = logging.getLogger(__name__)

STATUS_UNAVAILABLE = "unavailable"
STATUS_PENDING = "pending"
"""A reserved question whose outcome is not written yet (counts toward the limit)."""
AUDITED_REDIRECT_KINDS = frozenset({"health", "injury_prediction"})
"""Redirect kinds the audit row may record. Any other kind (crisis, wellbeing, and any kind
added later) is stored as NULL: the audit never records that an athlete triggered a crisis or
wellbeing redirect (docs/DATA_MODEL.md "coach_qa_audit")."""


def audited_redirect_kind(kind: str | None) -> str | None:
    """The redirect kind as stored and logged: only health / injury prediction, else None."""
    return kind if kind in AUDITED_REDIRECT_KINDS else None


def _day_start(now: dt.datetime) -> dt.datetime:
    utc = now.astimezone(dt.UTC)
    return dt.datetime.combine(utc.date(), dt.time.min, dt.UTC)


def used_today(db: Session, athlete: Athlete, now: dt.datetime) -> int:
    """Questions counted today (UTC day): audit rows that reached the model (attempts > 0;
    a provider error counts as one attempt). Fixed redirects and empty packs never count."""
    return (
        db.scalar(
            select(func.count())
            .select_from(CoachQAAudit)
            .where(
                CoachQAAudit.athlete_id == athlete.id,
                CoachQAAudit.created_at >= _day_start(now),
                CoachQAAudit.attempts > 0,
            )
        )
        or 0
    )


def status(db: Session, athlete: Athlete, now: dt.datetime, daily_limit: int) -> CoachQAStatus:
    used = used_today(db, athlete, now)
    return CoachQAStatus(
        enabled=athlete.ai_coach_opt_in,
        enabled_at=athlete.ai_coach_opt_in_at,
        daily_limit=daily_limit,
        used_today=used,
        remaining_today=max(0, daily_limit - used),
        prompt_version=COACH_QA_PROMPT_VERSION,
    )


def set_opt_in(
    db: Session, athlete: Athlete, enabled: bool, now: dt.datetime, daily_limit: int
) -> CoachQAStatus:
    if enabled and not athlete.ai_coach_opt_in:
        athlete.ai_coach_opt_in_at = now
    athlete.ai_coach_opt_in = enabled
    athlete.updated_at = now
    db.commit()
    logger.info("coach qa opt-in athlete_id=%s enabled=%s", athlete.id, enabled)
    return status(db, athlete, now, daily_limit)


def _empty_pack(athlete: Athlete, kb: KnowledgeBase, now: dt.datetime) -> FactPack:
    return FactPack(
        generated_at=now,
        today=today_in_timezone(athlete.timezone, now),
        facts=[],
        engine_version=ENGINE_VERSION,
        kb_version=kb.version,
    )


def _checked(answer: CoachAnswer) -> CoachAnswer:
    """The shared safety checker on every paragraph that reaches the athlete (defence in depth
    behind the Q&A validator); any finding replaces the answer with the fixed fallback."""
    if all(not find_violations(p.text) for p in answer.paragraphs):
        return answer
    logger.warning("coach qa answer failed the final safety check; fallback served")
    return CoachAnswer(
        status="fallback",
        paragraphs=[AnswerParagraph(text=FALLBACK_TEXT, citations=[])],
        prompt_version=COACH_QA_PROMPT_VERSION,
    )


def citations_for(answer: CoachAnswer, pack: FactPack) -> dict[str, CitationOut]:
    by_id = pack.by_id()
    out: dict[str, CitationOut] = {}
    for paragraph in answer.paragraphs:
        for fact_id in paragraph.citations:
            fact = by_id.get(fact_id)
            if fact is None or fact_id in out:
                continue
            out[fact_id] = CitationOut(
                kind=fact.kind,
                label=fact.label,
                date=fact.date,
                week_start=fact.week_start,
                ref=fact.ref,
            )
    return out


def _reserve(db: Session, athlete: Athlete, now: dt.datetime, daily_limit: int) -> CoachQAAudit:
    """Count today's questions and reserve one under a lock on the athlete row, so concurrent
    asks cannot pass the daily limit together. The reservation is an audit row (`pending`,
    one attempt, so it counts) committed before the model call, which releases the lock; the
    outcome then fills it in."""
    db.execute(select(Athlete.id).where(Athlete.id == athlete.id).with_for_update())
    if used_today(db, athlete, now) >= daily_limit:
        db.rollback()
        raise errors.coach_qa_limit(daily_limit, seconds_until_next_utc_day(now))
    row = CoachQAAudit(
        athlete_id=athlete.id,
        status=STATUS_PENDING,
        redirect_kind=None,
        prompt_version=COACH_QA_PROMPT_VERSION,
        model=None,
        n_facts=0,
        n_citations=0,
        latency_ms=0,
        attempts=1,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    return row


def _audit(
    db: Session,
    athlete: Athlete,
    now: dt.datetime,
    *,
    reserved: CoachQAAudit | None,
    status_value: str,
    redirect_kind: str | None,
    model: str | None,
    n_facts: int,
    n_citations: int,
    latency_ms: int,
    attempts: int,
) -> None:
    row = reserved
    if row is None:
        row = CoachQAAudit(athlete_id=athlete.id, created_at=now)
        db.add(row)
    redirect_kind = audited_redirect_kind(redirect_kind)
    row.status = status_value
    row.redirect_kind = redirect_kind
    row.prompt_version = COACH_QA_PROMPT_VERSION
    row.model = model
    row.n_facts = n_facts
    row.n_citations = n_citations
    row.latency_ms = latency_ms
    row.attempts = attempts
    row.updated_at = now
    db.commit()
    logger.info(
        "coach qa audit athlete_id=%s status=%s redirect=%s facts=%d citations=%d attempts=%d "
        "latency_ms=%d",
        athlete.id,
        status_value,
        redirect_kind,
        n_facts,
        n_citations,
        attempts,
        latency_ms,
    )


def ask(
    db: Session,
    athlete: Athlete,
    question: str,
    client: LLMClient,
    kb: KnowledgeBase,
    now: dt.datetime,
    daily_limit: int,
) -> CoachAskResponse:
    """Answer one (already normalised) question. See the module docstring."""
    if not athlete.ai_coach_opt_in:
        raise errors.coach_qa_not_enabled()
    redirect = classify_question(question)
    reserved: CoachQAAudit | None = None
    if redirect is None:
        reserved = _reserve(db, athlete, now, daily_limit)
    try:
        return _answer(db, athlete, question, client, kb, now, daily_limit, reserved)
    except errors.ApiError:
        raise
    except Exception as exc:
        # Anything failing after the reservation (building the fact pack, the safety check,
        # writing the outcome) must not leave a `pending` row behind: mark it unavailable and
        # answer 503 like a provider error. Only the exception type is logged (its message
        # could carry data).
        if reserved is None:
            raise
        _release_failed(db, reserved, now)
        logger.error(
            "coach qa failed after reservation audit_id=%s error=%s",
            reserved.id,
            type(exc).__name__,
        )
        raise errors.coach_qa_unavailable() from exc


def _release_failed(db: Session, reserved: CoachQAAudit, now: dt.datetime) -> None:
    """Mark a reserved row `unavailable` after an unexpected error (best effort). It keeps its
    one attempt, so it counts toward the daily limit like a provider error."""
    try:
        db.rollback()
        reserved.status = STATUS_UNAVAILABLE
        reserved.redirect_kind = None
        reserved.updated_at = now
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.error("coach qa could not mark the reserved audit row error=%s", type(exc).__name__)


def _answer(
    db: Session,
    athlete: Athlete,
    question: str,
    client: LLMClient,
    kb: KnowledgeBase,
    now: dt.datetime,
    daily_limit: int,
    reserved: CoachQAAudit | None,
) -> CoachAskResponse:
    pack = (
        coach_facts.build_pack(db, athlete, kb, now)
        if reserved is not None
        else _empty_pack(athlete, kb, now)
    )
    started = time.perf_counter()
    try:
        outcome = run_coach_qa(question, pack, client)
    except LLMClientError:
        _audit(
            db,
            athlete,
            now,
            reserved=reserved,
            status_value=STATUS_UNAVAILABLE,
            redirect_kind=None,
            model=None,
            n_facts=len(pack.facts),
            n_citations=0,
            latency_ms=int((time.perf_counter() - started) * 1000),
            attempts=1,
        )
        raise errors.coach_qa_unavailable() from None
    latency_ms = int((time.perf_counter() - started) * 1000)

    answer = _checked(outcome.answer)
    citations = citations_for(answer, pack)
    _audit(
        db,
        athlete,
        now,
        reserved=reserved,
        status_value=answer.status,
        redirect_kind=answer.redirect_kind,
        model=outcome.model,
        n_facts=len(pack.facts),
        n_citations=sum(len(p.citations) for p in answer.paragraphs),
        latency_ms=latency_ms,
        attempts=outcome.attempts,
    )
    remaining = max(0, daily_limit - used_today(db, athlete, now))
    return CoachAskResponse(answer=answer, citations=citations, remaining_today=remaining)
