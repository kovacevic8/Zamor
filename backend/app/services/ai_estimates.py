"""Stored AI activity profiles: keys, lookup, scheduling and the background run
(ADR 0003, docs/LOAD_MODEL.md section 14, docs/DATA_MODEL.md "AI activity profiles").

This module never computes a load value. It decides, for each activity of a session that the
knowledge base does not know, which stored profile (if any) the engine receives, and it runs
the estimator for profiles that were scheduled.

- `attach` is called whenever an estimate is computed. It looks up stored profiles for the
  session's unmatched activities and, only when the caller asks (`request=True`: session writes
  and Recompute), schedules the missing ones as `pending` rows within the athlete's daily cap.
  It never calls a model. Reads (`request=False`) only attach what is stored.
- `run_pending` runs in a background task after the response (D6): it claims the athlete's
  pending rows, calls the estimator and stores the outcome. The caller then recomputes the
  affected sessions (`app.services.load.refresh_ai_estimates`).

With `AI_ESTIMATE_POLICY=off` (the default) `attach` returns nothing and no row is ever read or
written, so estimates are exactly what the table gives.

Every query is filtered by the athlete's id. Log lines carry ids, counts and codes only.
"""

import hashlib
import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.base import utcnow
from app.db.models import AiActivityProfileRow
from app.knowledge.models import KnowledgeBase
from app.load_engine.ai_profile import RULEBOOK_VERSION, validate_profile
from app.load_engine.regional import base_units_for as engine_base_units
from app.load_engine.regional import resolve_intensity, stated_base_unit
from app.parser.estimator.client import EstimatorClient
from app.parser.estimator.prompt import (
    ESTIMATOR_PROMPT_VERSION,
    ESTIMATOR_SCHEMA_VERSION,
    ActivityDescriptor,
    clean_name,
    normalised_name,
)
from app.parser.estimator.service import EstimateOutcome, estimate_activity
from app.schemas.ai_estimate import (
    AiActivityProfile,
    AiReasonCode,
    AttachedAiProfile,
    IntensitySource,
    SampleAgreement,
    UnmatchedAiState,
)
from app.schemas.load import AI_REF_PREFIX
from app.schemas.parsed_session import ParsedActivity, ParsedSession

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_RUNNING = "running"
STATUS_READY = "ready"
STATUS_CANNOT_ESTIMATE = "cannot_estimate"
STATUS_FAILED = "failed"
IN_FLIGHT = (STATUS_PENDING, STATUS_RUNNING)

_FAILURE_REASONS: dict[str, AiReasonCode] = {
    "provider_failed": "provider_failed",
    "check_failed": "check_failed",
    "daily_cap": "daily_cap",
}


def estimator_version() -> str:
    """The estimator identity stored on `load_estimates.estimator_version` for rows with AI
    parts: rulebook, prompt and schema versions. A change of any makes such rows stale."""
    return (
        f"rules-{RULEBOOK_VERSION}+prompt-{ESTIMATOR_PROMPT_VERSION}"
        f"+schema-{ESTIMATOR_SCHEMA_VERSION}"
    )


def policy_enabled(settings: Settings | None = None) -> bool:
    return (settings or get_settings()).ai_estimate_policy in ("unmatched", "always")


def covers_table_activities(settings: Settings | None = None) -> bool:
    """Policy `always`: activities the knowledge base knows are sent to the estimator too."""
    return (settings or get_settings()).ai_estimate_policy == "always"


def profile_ref(row_id: uuid.UUID) -> str:
    """The opaque reference an AI contribution carries as its `canonical_id`: the stored
    profile's random id, never its key (a hash of the athlete's words could be guessed)."""
    return f"{AI_REF_PREFIX}{row_id.hex}"


# --- descriptor and key ----------------------------------------------------------------------


def descriptor_for(
    session: ParsedSession, activity: ParsedActivity, kb: KnowledgeBase | None = None
) -> ActivityDescriptor | None:
    """What would be sent to the estimator for one activity (D11), or None when the athlete
    stated no minutes, sets x reps or count for it (D7: nothing is invented, no call is made)
    or its name holds no words.

    With `kb`, an activity the knowledge base knows is described in its entry's base unit and
    carries the entry's id as `table_id` (policy `always`); without the quantity that entry
    needs there is no descriptor."""
    definition = (
        kb.activities.get(activity.canonical_id)
        if kb is not None and activity.canonical_id is not None
        else None
    )
    base_unit = definition.base_unit if definition is not None else stated_base_unit(activity)
    if base_unit is None or not normalised_name(activity.name_raw):
        return None
    if engine_base_units(activity, base_unit) is None:
        return None
    base_units = engine_base_units(activity, base_unit)
    assert base_units is not None
    intensity, defaulted = resolve_intensity(activity, session.session_rpe)
    source: IntensitySource
    if defaulted:
        source = "assumed"
    elif activity.intensity is not None:
        source = "stated"
    else:
        source = "from_rpe"
    return ActivityDescriptor(
        name=clean_name(activity.name_raw),
        sport=session.sport,
        kind=activity.kind,
        base_unit=base_unit,
        base_units=base_units,
        minutes=activity.duration_min,
        sets=activity.sets,
        reps=activity.reps,
        count=activity.count,
        count_unit=clean_name(activity.count_unit) if activity.count_unit is not None else None,
        load_kg=activity.load_kg,
        effort_rpe=activity.rpe if activity.rpe is not None else session.session_rpe,
        intensity=intensity,
        intensity_source=source,
        table_id=definition.id if definition is not None else None,
    )


def profile_key(descriptor: ActivityDescriptor, kb_version: str, settings: Settings) -> str:
    """SHA-256 over the normalised activity descriptor (name, sport, kind, base unit: never the
    dose, so editing minutes or effort reuses the profile, D7) with every version, the model,
    the effort and the sample counts. Any of them changing is a new key."""
    material: dict[str, object] = {
        "name": normalised_name(descriptor.name),
        "sport": descriptor.sport.value,
        "kind": descriptor.kind.value,
        "base_unit": descriptor.base_unit,
        "kb_version": kb_version,
        "rulebook_version": RULEBOOK_VERSION,
        "prompt_version": ESTIMATOR_PROMPT_VERSION,
        "schema_version": ESTIMATOR_SCHEMA_VERSION,
        "model": settings.estimator_model,
        "effort": settings.estimator_effort,
        "samples": settings.estimator_samples,
        "extra_samples": settings.estimator_extra_samples,
    }
    if descriptor.table_id is not None:
        # A table activity: what the athlete wrote about this session's version is part of the
        # question, so the stated sets, reps and kilograms are part of the key (minutes, counts
        # and effort still only rescale).
        material["table_id"] = descriptor.table_id
        material["sets"] = descriptor.sets
        material["reps"] = descriptor.reps
        material["load_kg"] = descriptor.load_kg
    encoded = json.dumps(material, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def is_unmatched(activity: ParsedActivity, kb: KnowledgeBase) -> bool:
    """True for an activity the table does not know: no `canonical_id`, or one the current
    knowledge base lacks. A known activity with a missing quantity is the table's, not the
    estimator's (D2)."""
    return activity.canonical_id is None or activity.canonical_id not in kb.activities


def _descriptor_under_policy(
    session: ParsedSession, activity: ParsedActivity, kb: KnowledgeBase, settings: Settings
) -> tuple[bool, ActivityDescriptor | None]:
    """(is the activity the estimator's under the current policy, its descriptor if it can be
    described). Unmatched activities always are; table activities only under `always`."""
    if is_unmatched(activity, kb):
        return True, descriptor_for(session, activity)
    if covers_table_activities(settings):
        return True, descriptor_for(session, activity, kb)
    return False, None


def activity_keys(session: ParsedSession, kb: KnowledgeBase, settings: Settings) -> dict[int, str]:
    """activity index -> profile key, for the session's activities that are the estimator's
    under the current policy and can be described to it."""
    keys: dict[int, str] = {}
    for index, activity in enumerate(session.activities):
        _, descriptor = _descriptor_under_policy(session, activity, kb, settings)
        if descriptor is not None:
            keys[index] = profile_key(descriptor, kb.version, settings)
    return keys


# --- lookup and scheduling -------------------------------------------------------------------


@dataclass
class AiAttachment:
    """What `attach` found for one session."""

    profiles: dict[int, AttachedAiProfile] = field(default_factory=dict)
    states: dict[int, UnmatchedAiState] = field(default_factory=dict)
    scheduled: set[str] = field(default_factory=set)
    """Profile keys newly scheduled (pending rows created or re-armed) by this call."""
    deferred: set[str] = field(default_factory=set)
    """Profile keys that could not be scheduled because of the daily cap."""
    models: set[str] = field(default_factory=set)


def _day_start(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def calls_reserved_today(
    db: Session, athlete_id: uuid.UUID, settings: Settings, now: datetime
) -> int:
    """Estimator calls the athlete has used or reserved today (UTC): the calls made by rows
    requested today, and for every row still in flight the full allowance of one estimate."""
    per_estimate = settings.estimator_samples + settings.estimator_extra_samples
    stale_before = now - timedelta(seconds=settings.estimator_pending_timeout_seconds)
    total = 0
    rows = db.execute(
        select(
            AiActivityProfileRow.status, AiActivityProfileRow.calls,
            AiActivityProfileRow.requested_at,
        ).where(
            AiActivityProfileRow.athlete_id == athlete_id,
            AiActivityProfileRow.requested_at >= _day_start(now),
        )
    )  # fmt: skip
    for status, calls, requested_at in rows:
        in_flight = status in IN_FLIGHT and requested_at >= stale_before
        total += max(calls, per_estimate) if in_flight else calls
    return total


def _attached(row: AiActivityProfileRow, kb: KnowledgeBase) -> AttachedAiProfile | None:
    """A `ready` row as engine input; None when its stored profile does not validate against
    the loaded knowledge base (it is then treated as a failed check)."""
    try:
        profile = AiActivityProfile.model_validate(row.profile)
        agreement = SampleAgreement.model_validate(row.agreement)
    except ValidationError:
        return None
    if validate_profile(profile, kb) or row.confidence is None:
        return None
    # Only the answers that took part in the merge count, as for the confidence.
    merged = {
        sample.get("index")
        for sample in (row.samples if isinstance(row.samples, list) else [])
        if isinstance(sample, dict) and sample.get("status") == "ok"
    }
    events = [
        event
        for event in (row.checks if isinstance(row.checks, list) else [])
        if isinstance(event, dict) and event.get("sample") in merged
    ]
    return AttachedAiProfile(
        profile_ref=profile_ref(row.id),
        profile=profile,
        profile_confidence=min(max(row.confidence, 0.0), 1.0),
        model=row.model,
        rulebook_version=row.rulebook_version,
        prompt_version=row.prompt_version,
        schema_version=row.schema_version,
        sample_count=agreement.samples,
        agreement=agreement.identical_share,
        arithmetic_mismatches=sum(
            1 for e in events if isinstance(e, dict) and e.get("check") == "arithmetic"
        ),
        clamps=sum(
            1 for e in events if isinstance(e, dict) and e.get("check") in ("range", "anchor_bound")
        ),
    )


def _not_estimated(reason: AiReasonCode) -> UnmatchedAiState:
    return UnmatchedAiState(ai_state="not_estimated", ai_reason_code=reason)


_PENDING = UnmatchedAiState(ai_state="pending")


def attach(
    db: Session,
    athlete_id: uuid.UUID,
    session: ParsedSession,
    kb: KnowledgeBase,
    *,
    request: bool,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> AiAttachment:
    """Stored profiles and AI states for the session's unmatched activities.

    Policy off: an empty attachment (no query). Otherwise, per unmatched activity: a `ready`
    row is attached; `cannot_estimate` and `failed` rows give a not-estimated state with their
    reason; a row in flight gives `pending`. A missing row (or a failed one whose retry wait is
    over, or one stuck in flight past the pending timeout) is scheduled when `request` is true
    and the daily cap allows it, and is `not_requested` / `daily_cap` otherwise. Rows are added
    to the caller's transaction; the caller commits. No model call is made here.
    """
    settings = settings or get_settings()
    result = AiAttachment()
    if not policy_enabled(settings):
        return result
    now = now or utcnow()
    descriptors: dict[int, ActivityDescriptor] = {}
    keys: dict[int, str] = {}
    table_indexes: set[int] = set()
    for index, activity in enumerate(session.activities):
        ours, descriptor = _descriptor_under_policy(session, activity, kb, settings)
        if not ours:
            continue
        if descriptor is not None and descriptor.table_id is not None:
            table_indexes.add(index)
        if descriptor is None:
            if is_unmatched(activity, kb):
                result.states[index] = _not_estimated("missing_quantity")
            continue
        descriptors[index] = descriptor
        keys[index] = profile_key(descriptor, kb.version, settings)
    if not keys:
        return result

    rows = {
        row.profile_key: row
        for row in db.scalars(
            select(AiActivityProfileRow).where(
                AiActivityProfileRow.athlete_id == athlete_id,
                AiActivityProfileRow.profile_key.in_(set(keys.values())),
            )
        )
    }
    per_estimate = settings.estimator_samples + settings.estimator_extra_samples
    used: int | None = None
    stale_before = now - timedelta(seconds=settings.estimator_pending_timeout_seconds)
    retry_before = now - timedelta(seconds=settings.estimator_retry_after_seconds)

    def schedule(index: int, key: str, existing: AiActivityProfileRow | None) -> bool:
        """Create or re-arm the pending row for `key` if the cap allows it."""
        nonlocal used
        if used is None:
            used = calls_reserved_today(db, athlete_id, settings, now)
        if used + per_estimate > settings.estimator_daily_call_cap:
            result.deferred.add(key)
            return False
        request_payload = descriptors[index].model_dump(mode="json")
        if existing is None:
            row = AiActivityProfileRow(
                athlete_id=athlete_id,
                profile_key=key,
                status=STATUS_PENDING,
                request=request_payload,
                samples=[],
                checks=[],
                usage={},
                model=settings.estimator_model,
                effort=settings.estimator_effort,
                rulebook_version=RULEBOOK_VERSION,
                prompt_version=ESTIMATOR_PROMPT_VERSION,
                schema_version=ESTIMATOR_SCHEMA_VERSION,
                kb_version=kb.version,
                calls=0,
                requested_at=now,
            )
            try:
                with db.begin_nested():
                    db.add(row)
                    db.flush()
            except IntegrityError:
                # A concurrent write scheduled the same activity first: it is in flight.
                return True
            rows[key] = row
        else:
            existing.status = STATUS_PENDING
            existing.failure_code = None
            existing.request = request_payload
            existing.calls = 0 if existing.requested_at < _day_start(now) else existing.calls
            existing.requested_at = now
            existing.completed_at = None
        used += per_estimate
        result.scheduled.add(key)
        return True

    for index, key in keys.items():
        row = rows.get(key)
        if row is not None and row.status == STATUS_READY:
            attached = _attached(row, kb)
            if attached is not None:
                result.profiles[index] = attached
                result.models.add(row.model)
            else:
                result.states[index] = _not_estimated("check_failed")
            continue
        if row is not None and row.status == STATUS_CANNOT_ESTIMATE:
            result.states[index] = _not_estimated("cannot_estimate")
            continue
        if row is not None and row.status in IN_FLIGHT and row.requested_at >= stale_before:
            result.states[index] = _PENDING
            continue
        if key in result.deferred:
            result.states[index] = _not_estimated("daily_cap")
            continue
        failed_recently = (
            row is not None and row.status == STATUS_FAILED and row.requested_at > retry_before
        )
        if request and not failed_recently:
            scheduled = schedule(index, key, row)
            result.states[index] = _PENDING if scheduled else _not_estimated("daily_cap")
            continue
        if row is not None and row.status == STATUS_FAILED:
            result.states[index] = _not_estimated(
                _FAILURE_REASONS.get(row.failure_code or "", "provider_failed")
            )
        elif row is not None:  # in flight past the timeout: the worker is gone
            result.states[index] = _not_estimated("provider_failed")
        else:
            # Nothing stored and nothing asked for (a read). Say so, or say that the daily cap
            # is what stands in the way of the next request.
            if used is None:
                used = calls_reserved_today(db, athlete_id, settings, now)
            capped = used + per_estimate > settings.estimator_daily_call_cap
            result.states[index] = _not_estimated("daily_cap" if capped else "not_requested")
    # A table activity is never "unmapped": without a usable profile it is simply the table's.
    for index in table_indexes:
        result.states.pop(index, None)
    return result


def has_pending(db: Session, athlete_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(AiActivityProfileRow.id)
            .where(
                AiActivityProfileRow.athlete_id == athlete_id,
                AiActivityProfileRow.status == STATUS_PENDING,
            )
            .limit(1)
        )
        is not None
    )


# --- background run --------------------------------------------------------------------------


def _store_outcome(row: AiActivityProfileRow, outcome: EstimateOutcome, now: datetime) -> None:
    row.status = {
        "ready": STATUS_READY,
        "cannot_estimate": STATUS_CANNOT_ESTIMATE,
    }.get(outcome.status, STATUS_FAILED)
    row.failure_code = outcome.failure_code if row.status == STATUS_FAILED else None
    row.profile = outcome.profile.model_dump(mode="json") if outcome.profile is not None else None
    row.samples = outcome.samples
    row.checks = [event.model_dump(mode="json", exclude_none=True) for event in outcome.events]
    row.usage = dict(outcome.usage)
    row.agreement = (
        outcome.agreement.model_dump(mode="json") if outcome.agreement is not None else None
    )
    row.confidence = outcome.confidence
    row.calls = row.calls + outcome.calls
    row.completed_at = now


def run_pending(
    db: Session,
    athlete_id: uuid.UUID,
    kb: KnowledgeBase,
    client: EstimatorClient,
    *,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> set[str]:
    """Run the estimator for the athlete's pending rows, oldest request first. Returns the
    profile keys that were processed (whatever the outcome).

    Each row is claimed with a conditional update (`pending` -> `running`), so two workers
    never run the same one. Any failure, including an unexpected error, is recorded on the row
    as `failed` and never raised: the activity then stays not estimated (D6). Each row is
    committed on its own.
    """
    settings = settings or get_settings()
    processed: set[str] = set()
    if not policy_enabled(settings):
        return processed
    ids = list(
        db.scalars(
            select(AiActivityProfileRow.id)
            .where(
                AiActivityProfileRow.athlete_id == athlete_id,
                AiActivityProfileRow.status == STATUS_PENDING,
            )
            .order_by(AiActivityProfileRow.requested_at, AiActivityProfileRow.id)
        )
    )
    per_estimate = settings.estimator_samples + settings.estimator_extra_samples
    for row_id in ids:
        claimed = db.execute(
            update(AiActivityProfileRow)
            .where(
                AiActivityProfileRow.id == row_id,
                AiActivityProfileRow.athlete_id == athlete_id,
                AiActivityProfileRow.status == STATUS_PENDING,
            )
            .values(status=STATUS_RUNNING)
            .execution_options(synchronize_session=False)
        )
        db.commit()
        if getattr(claimed, "rowcount", 0) != 1:
            continue
        row = db.get(AiActivityProfileRow, row_id)
        if row is None:
            continue
        db.refresh(row)
        moment = now or utcnow()
        # This row's own reservation is part of the reserved total: give it back as budget.
        budget = (
            settings.estimator_daily_call_cap
            - calls_reserved_today(db, athlete_id, settings, moment)
            + max(per_estimate, row.calls)
        )
        try:
            descriptor = ActivityDescriptor.model_validate(row.request)
            outcome = estimate_activity(
                descriptor,
                kb,
                client,
                samples=settings.estimator_samples,
                extra_samples=settings.estimator_extra_samples,
                call_budget=max(budget, 0),
            )
        except Exception as exc:  # never raised to the caller: the row records the failure
            logger.warning(
                "ai estimate failed athlete_id=%s profile_id=%s error=%s",
                athlete_id,
                row_id,
                type(exc).__name__,
            )
            outcome = EstimateOutcome(status="failed", failure_code="provider_failed")
        _store_outcome(row, outcome, now or utcnow())
        processed.add(row.profile_key)
        db.commit()
        logger.info(
            "ai estimate stored athlete_id=%s profile_id=%s status=%s failure=%s calls=%d",
            athlete_id,
            row_id,
            row.status,
            row.failure_code,
            row.calls,
        )
    return processed
