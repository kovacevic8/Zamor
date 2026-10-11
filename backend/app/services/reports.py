"""Weekly narrative report (docs/API.md "Weekly report (Phase 3)", AC3.5).

`get_report` builds structured facts for the athlete's week from the deterministic load engine
(`app.services.load.weekly`) and their wellness check-ins, then returns the cached narrative
when the facts are unchanged, or asks `app.parser.narrative.write_narrative` for a new one and
stores it (one `weekly_reports` row per athlete and week). The model never computes a number:
every figure it may mention is in the facts.

- Empty week -> `unavailable`, no model call, nothing stored.
- No narrator configured (`LLM_PROVIDER=anthropic` without a key) or a provider failure ->
  `unavailable`, nothing stored. Reports never answer 503.
- Every paragraph cites session ids of this athlete's week; a defensive check before
  returning replaces anything else (or any text the safety checker rejects) with the
  `SAFE_FALLBACK` paragraph.
- `regenerate` forces a new narrative, at most `REGENERATE_PER_DAY` times per athlete per UTC
  day (an in-memory, per-process counter, like the login limiter; it resets on restart).
- Automatic rewrites on `GET` of a week that already has a stored narrative are limited to
  `AUTO_REGENERATE_PER_DAY` per athlete per UTC day (same kind of counter); once spent, the
  stored narrative is served with `stale: true` and the model is not called.
- Every narrative model call (first narrative of a week, automatic rewrite, manual
  regeneration) also draws on `TOTAL_NARRATIVE_CALLS_PER_DAY` per athlete per UTC day; once
  spent, no model call: a stored row is served `stale: true` (guarded), else `unavailable`.

Log lines carry ids, dates, statuses and counts only, never the narrative text or the facts.
"""

import hashlib
import logging
import re
import threading
import uuid
from collections.abc import Iterable
from datetime import date, datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import errors
from app.db.base import utcnow
from app.db.models import Athlete, WeeklyReport
from app.knowledge.models import KnowledgeBase
from app.parser.client import LLMClient, LLMClientError
from app.parser.narrative import (
    MAX_TOP_REGIONS,
    NARRATIVE_PROMPT_VERSION,
    NarrativeFacts,
    NarrativeRegionFact,
    NarrativeReport,
    NarrativeSessionFact,
    NarrativeWellness,
    ReportParagraph,
    WellnessMeans,
    WellnessVsUsual,
    write_narrative,
)
from app.safety.language import SAFE_FALLBACK, find_violations
from app.schemas.reports import WeeklyReportParagraph, WeeklyReportResponse
from app.schemas.wellness import WELLNESS_METRICS, VsUsual
from app.services import load as load_service
from app.services import wellness as wellness_service

logger = logging.getLogger(__name__)

WEEK_DAYS = 7
REGENERATE_PER_DAY = 3
"""Manual regenerations allowed per athlete per UTC day."""
AUTO_REGENERATE_PER_DAY = 10
"""Automatic rewrites (on `GET`, after the inputs changed) of an already stored week allowed per
athlete per UTC day; the first narrative of a week does not count."""
TOTAL_NARRATIVE_CALLS_PER_DAY = 30
"""All narrative model calls (first narratives, automatic rewrites and manual regenerations
together) allowed per athlete per UTC day: varying `start` or deleting and re-adding a check-in
cannot buy unlimited "first" narratives."""
WELLNESS_ROUND = 2


# --- regeneration quota ------------------------------------------------------------------------


class DailyQuota:
    """Per-key counter that resets at each UTC day (in memory, per process).

    Limitation: a restart or a second instance resets / splits the count; replace with a
    shared store with the other in-memory limiters (docs/PROGRESS.md).
    """

    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        self.limit = limit
        self._counts: dict[tuple[str, date], int] = {}
        self._lock = threading.Lock()

    def _purge(self, day: date) -> None:
        for key in [k for k in self._counts if k[1] != day]:
            del self._counts[key]

    def remaining(self, key: str, day: date) -> int:
        with self._lock:
            self._purge(day)
            return max(0, self.limit - self._counts.get((key, day), 0))

    def consume(self, key: str, day: date) -> bool:
        """Count one use; False (and nothing counted) when the day's quota is spent."""
        with self._lock:
            self._purge(day)
            used = self._counts.get((key, day), 0)
            if used >= self.limit:
                return False
            self._counts[(key, day)] = used + 1
            return True

    def release(self, key: str, day: date) -> None:
        """Give back one use taken by `consume` (a provider failure does not count)."""
        with self._lock:
            self._purge(day)
            used = self._counts.get((key, day), 0)
            if used > 0:
                self._counts[(key, day)] = used - 1


def seconds_until_next_utc_day(now: datetime) -> int:
    tomorrow = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), now.tzinfo)
    return max(1, int((tomorrow - now).total_seconds()))


# --- facts -----------------------------------------------------------------------------------


def _mean(values: Iterable[int]) -> float | None:
    items = list(values)
    return sum(items) / len(items) if items else None


def build_wellness(db: Session, athlete: Athlete, start: date) -> NarrativeWellness | None:
    """Week means of the athlete's check-ins (start..start+6) and, per metric, the week mean
    against the 28-day mean before `start` as the API's descriptor
    (`wellness.describe_vs_usual`: "about your usual" within +-0.5, else "above" / "below your
    usual"; null under 3 logged baseline days). None when the week has no check-in."""
    end = start + timedelta(days=WEEK_DAYS - 1)
    rows = wellness_service.fetch_checkins(db, athlete, wellness_service.window_start(start), end)
    week = [row for row in rows if row.date >= start]
    if not week:
        return None
    window = wellness_service.baseline_window(rows, start)
    means: dict[str, float] = {}
    vs_usual: dict[str, VsUsual | None] = {}
    for metric in WELLNESS_METRICS:
        week_mean = _mean(int(getattr(row, metric)) for row in week)
        assert week_mean is not None  # `week` is not empty
        means[metric] = round(week_mean, WELLNESS_ROUND)
        base, _ = wellness_service.baseline(window, metric)
        vs_usual[metric] = wellness_service.describe_vs_usual(week_mean, base)
    has_baseline = any(value is not None for value in vs_usual.values())
    return NarrativeWellness(
        days_logged=len(week),
        means=WellnessMeans.model_validate(means),
        vs_usual=WellnessVsUsual.model_validate(vs_usual) if has_baseline else None,
    )


def build_facts(
    db: Session, athlete: Athlete, start: date, kb: KnowledgeBase
) -> NarrativeFacts | None:
    """The structured facts the narrative may use, or None for a week without sessions.

    Load numbers are the engine's (`load_service.weekly`); nothing is computed here beyond
    picking the top regions (only those with `total > 0`: a region dropped to zero never
    reaches the narrative) and the wellness means.
    """
    summary = load_service.weekly(db, athlete, start, kb)
    if not summary.sessions:
        return None
    return NarrativeFacts(
        week_start=summary.start,
        week_end=summary.end,
        total_session_rpe_load=summary.total_session_rpe_load,
        days_logged=summary.days_logged,
        completeness=summary.completeness,
        change_vs_previous_week_pct=summary.change_vs_previous_week_pct,
        change_vs_4_week_average_pct=summary.change_vs_4_week_average_pct,
        sessions=[
            NarrativeSessionFact(
                session_id=ref.session_id,
                session_date=ref.session_date,
                sport=ref.sport,
                session_rpe_load=ref.session_rpe_load,
                confidence=ref.confidence,
                unmapped=ref.unmapped,
            )
            for ref in summary.sessions
        ],
        top_regions=[
            NarrativeRegionFact(
                region_id=region.region_id,
                name=region.name,
                total=region.total,
                change_vs_previous_week_pct=region.change_vs_previous_week_pct,
            )
            for region in [r for r in summary.regions if r.total > 0][:MAX_TOP_REGIONS]
        ],
        sport_mix=list(summary.sport_mix),
        stale_estimates=summary.stale_estimates,
        unmapped_count=len(summary.unmapped),
        wellness=build_wellness(db, athlete, start),
        kb_version=summary.kb_version,
        engine_version=summary.engine_version,
    )


def inputs_hash(facts: NarrativeFacts) -> str:
    """sha256 of the facts JSON: any change to the inputs regenerates the narrative."""
    return hashlib.sha256(facts.model_dump_json().encode("utf-8")).hexdigest()


# --- sanitising --------------------------------------------------------------------------------

_SAFE_LOC = re.compile(r"^[A-Za-z0-9_.<>]{1,80}$")
_SAFETY_RULE = re.compile(r"^([a-z][a-z0-9_]*): '")
_CITATION = " is not a session of this week"


def public_error(error: str) -> str:
    """`<location>: <kind>` for an attempt error, never quoting model text or ids."""
    loc, _, rest = error.partition(": ")
    if not _SAFE_LOC.fullmatch(loc):
        loc = "<root>"
    if rest.endswith(_CITATION):
        return f"{loc}: citation"
    rule = _SAFETY_RULE.match(rest)
    if loc.endswith(".text") and rule is not None:
        return f"{loc}: safety:{rule.group(1)}"
    return f"{loc}: validation"


def _fallback_paragraphs(facts: NarrativeFacts) -> list[ReportParagraph]:
    return [ReportParagraph(text=SAFE_FALLBACK, session_ids=facts.session_ids)]


def _guarded(report: NarrativeReport, facts: NarrativeFacts) -> NarrativeReport:
    """Defensive check: every cited id is one of this athlete's sessions of the week and every
    paragraph passes the safety checker; otherwise the whole report becomes the fallback."""
    allowed = set(facts.session_ids)
    cited_ok = all(set(p.session_ids) <= allowed for p in report.paragraphs)
    safe = all(not find_violations(p.text) for p in report.paragraphs)
    if cited_ok and safe:
        return report
    reason = "<root>: citation" if not cited_ok else "<root>: safety:checker"
    logger.warning(
        "weekly report guard replaced paragraphs week_start=%s cited_ok=%d safe=%d",
        report.week_start,
        int(cited_ok),
        int(safe),
    )
    return report.model_copy(
        update={
            "status": "fallback",
            "paragraphs": _fallback_paragraphs(facts),
            "errors": [*report.errors, reason],
        }
    )


# --- responses ---------------------------------------------------------------------------------


def unavailable(start: date) -> WeeklyReportResponse:
    return WeeklyReportResponse(
        week_start=start,
        status="unavailable",
        paragraphs=[],
        model=None,
        prompt_version=NARRATIVE_PROMPT_VERSION,
        generated_at=None,
        errors=[],
    )


def _to_response(report: NarrativeReport) -> WeeklyReportResponse:
    return WeeklyReportResponse(
        week_start=report.week_start,
        status=report.status,
        paragraphs=[
            WeeklyReportParagraph(text=p.text, session_ids=list(p.session_ids))
            for p in report.paragraphs
        ],
        model=report.model,
        prompt_version=report.prompt_version,
        generated_at=report.generated_at,
        errors=list(report.errors),
    )


# --- persistence -------------------------------------------------------------------------------


def _owned_row(db: Session, athlete: Athlete, start: date) -> WeeklyReport | None:
    return db.scalar(
        select(WeeklyReport).where(
            WeeklyReport.athlete_id == athlete.id, WeeklyReport.week_start == start
        )
    )


def _cached(row: WeeklyReport | None, digest: str) -> NarrativeReport | None:
    if row is None or row.inputs_hash != digest or row.prompt_version != NARRATIVE_PROMPT_VERSION:
        return None
    try:
        return NarrativeReport.model_validate(row.content)
    except ValidationError:
        return None  # unreadable row: write a new one


def _store(
    db: Session,
    athlete: Athlete,
    start: date,
    digest: str,
    report: NarrativeReport,
    now: datetime,
) -> None:
    content = report.model_dump(mode="json")
    row = _owned_row(db, athlete, start)
    if row is None:
        row = WeeklyReport(
            athlete_id=athlete.id,
            week_start=start,
            inputs_hash=digest,
            content=content,
            model=report.model,
            prompt_version=report.prompt_version,
            status=report.status,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        try:
            db.commit()
            return
        except IntegrityError:
            # Lost a race on (athlete_id, week_start): update the row that won.
            db.rollback()
            row = _owned_row(db, athlete, start)
            if row is None:  # pragma: no cover - the winning row is gone again
                raise
    row.inputs_hash = digest
    row.content = content
    row.model = report.model
    row.prompt_version = report.prompt_version
    row.status = report.status
    row.updated_at = now
    db.commit()


# --- service -----------------------------------------------------------------------------------


def _stale(row: WeeklyReport, facts: NarrativeFacts, start: date) -> WeeklyReportResponse:
    """The stored narrative served as-is (`stale: true`) when the automatic-regeneration
    budget is spent. It still passes the defensive guard against the current facts, so a
    paragraph citing a session that is no longer in the week becomes the fallback."""
    try:
        stored = NarrativeReport.model_validate(row.content)
    except ValidationError:
        return unavailable(start)  # unreadable row and no budget to write a new one
    return _to_response(_guarded(stored, facts)).model_copy(update={"stale": True})


def _report(
    db: Session,
    athlete: Athlete,
    start: date,
    client: LLMClient | None,
    kb: KnowledgeBase,
    *,
    now: datetime,
    force: bool,
    quota: DailyQuota | None,
    total_quota: DailyQuota | None,
) -> WeeklyReportResponse:
    """Shared by `get_report` (`force=False`, `quota` = the automatic budget) and `regenerate`
    (`force=True`, `quota` = the manual one); `total_quota` caps every model call of both.

    Uses of `quota` and `total_quota` are reserved just before the model call and released
    again if the narrator raises anything (a provider failure answers `unavailable`, any other
    exception propagates). Manual: a spent `quota` is `429 regenerate_limit`. Automatic: only
    rewriting a week that already has a stored row counts against `quota` (the first narrative
    of a week does not); a spent budget serves the stored row with `stale: true` and makes no
    model call. A spent `total_quota` makes no model call either: the stored row `stale: true`
    (or as-is when its inputs are unchanged), else `unavailable`.
    """
    facts = build_facts(db, athlete, start, kb)
    if facts is None:
        logger.info(
            "weekly report athlete_id=%s start=%s status=unavailable reason=empty",
            athlete.id,
            start,
        )
        return unavailable(start)
    digest = inputs_hash(facts)
    row = _owned_row(db, athlete, start)
    if not force:
        cached = _cached(row, digest)
        if cached is not None:
            report = _guarded(cached, facts)
            logger.info(
                "weekly report athlete_id=%s start=%s status=%s cached=1 paragraphs=%d",
                athlete.id,
                start,
                report.status,
                len(report.paragraphs),
            )
            return _to_response(report)
    if client is None:
        logger.info(
            "weekly report athlete_id=%s start=%s status=unavailable reason=no_client",
            athlete.id,
            start,
        )
        return unavailable(start)

    key, day = str(athlete.id), now.date()
    reserved: list[DailyQuota] = []

    def release_all() -> None:
        for used in reserved:
            used.release(key, day)

    if force:
        if quota is not None:
            if not quota.consume(key, day):  # spent by a concurrent request since the check
                raise errors.regenerate_limit(seconds_until_next_utc_day(now))
            reserved.append(quota)
    elif row is not None and quota is not None:
        if not quota.consume(key, day):
            logger.info(
                "weekly report athlete_id=%s start=%s stale=1 reason=auto_limit",
                athlete.id,
                start,
            )
            return _stale(row, facts, start)
        reserved.append(quota)
    if total_quota is not None:
        if not total_quota.consume(key, day):
            release_all()  # no model call: nothing counts
            logger.info(
                "weekly report athlete_id=%s start=%s reason=total_limit stored=%d",
                athlete.id,
                start,
                int(row is not None),
            )
            if row is None:
                return unavailable(start)
            current = _cached(row, digest)
            if current is not None:  # forced, but the stored narrative is still current
                return _to_response(_guarded(current, facts))
            return _stale(row, facts, start)
        reserved.append(total_quota)

    try:
        written = write_narrative(facts, client)
    except LLMClientError as exc:
        # Client error messages are built by our client code; they never carry facts or text.
        logger.warning(
            "weekly report athlete_id=%s start=%s status=unavailable reason=%s",
            athlete.id,
            start,
            exc,
        )
        release_all()
        return unavailable(start)
    except Exception:
        # Any other failure must not spend a use either; the error itself propagates (500).
        release_all()
        raise
    report = _guarded(
        written.model_copy(
            update={"generated_at": now, "errors": [public_error(e) for e in written.errors]}
        ),
        facts,
    )
    _store(db, athlete, start, digest, report, now)
    logger.info(
        "weekly report athlete_id=%s start=%s status=%s cached=0 forced=%d paragraphs=%d "
        "sessions=%d errors=%d",
        athlete.id,
        start,
        report.status,
        int(force),
        len(report.paragraphs),
        len(facts.sessions),
        len(report.errors),
    )
    return _to_response(report)


def get_report(
    db: Session,
    athlete: Athlete,
    start: date,
    client: LLMClient | None,
    kb: KnowledgeBase,
    *,
    auto_quota: DailyQuota | None = None,
    total_quota: DailyQuota | None = None,
    now: datetime | None = None,
) -> WeeklyReportResponse:
    """`GET /reports/weekly`: the cached narrative when the facts are unchanged, else a new
    one (generated on first view and whenever the inputs change).

    Rewriting a week that already has a stored narrative uses one of `auto_quota`'s daily uses
    (`AUTO_REGENERATE_PER_DAY`); once spent, the stored narrative is served with `stale: true`
    until the next UTC day. Every model call (first narrative included) also uses one of
    `total_quota`'s (`TOTAL_NARRATIVE_CALLS_PER_DAY`); once spent, the stored narrative is
    served `stale: true`, or `unavailable` without one. `None` disables a budget (direct
    service callers).
    """
    instant = now if now is not None else utcnow()
    return _report(
        db,
        athlete,
        start,
        client,
        kb,
        now=instant,
        force=False,
        quota=auto_quota,
        total_quota=total_quota,
    )


def regenerate(
    db: Session,
    athlete: Athlete,
    start: date,
    client: LLMClient | None,
    kb: KnowledgeBase,
    quota: DailyQuota,
    *,
    total_quota: DailyQuota | None = None,
    now: datetime | None = None,
) -> WeeklyReportResponse:
    """`POST /reports/weekly/regenerate`: a new narrative even when the inputs are unchanged.

    Only a regeneration where the narrator returned (status `ok` or `fallback`) counts against
    the quota; an empty week, a missing narrator, a provider failure (`LLMClientError`) or any
    other exception from the narrator does not. A use is reserved just before the model call (so
    concurrent requests cannot overspend) and released again if the narrator fails. The quota is
    checked first: a spent quota is a `429 regenerate_limit` with `Retry-After` until the next
    UTC midnight. The call also draws on `total_quota` (all narrative model calls); when that
    is spent there is no model call and no manual use is counted: the stored narrative is
    returned (`stale: true` when its inputs changed), else `unavailable`.
    """
    instant = now if now is not None else utcnow()
    if quota.remaining(str(athlete.id), instant.date()) == 0:
        logger.info("weekly report regenerate limited athlete_id=%s start=%s", athlete.id, start)
        raise errors.regenerate_limit(seconds_until_next_utc_day(instant))
    return _report(
        db,
        athlete,
        start,
        client,
        kb,
        now=instant,
        force=True,
        quota=quota,
        total_quota=total_quota,
    )


def cited_ids(response: WeeklyReportResponse) -> set[uuid.UUID]:
    """Every session id the response cites (tests and callers use it for ownership checks)."""
    return {sid for p in response.paragraphs for sid in p.session_ids}
