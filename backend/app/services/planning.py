"""Planning (Phase 5 T3): the athlete's own planned sessions, group-session proposals from a
coach, accepting (with individual adjustments) or declining them, planned vs actual, and the
coach exception digest (docs/API.md "Planning (Phase 5)", "Coach digest"; docs/PROGRESS.md
Decisions 2026-10-11 Phase 5 defaults items 5, 8, 9).

Permission rules (all through `app.core.permissions`; every denial is a 404, never a 403):
- A coach proposes to an athlete only through `authorize_proposal`: an effective grant from that
  athlete naming `training` with role coach or s_and_c (for a minor: guardian-approved). One
  athlete failing makes the whole request a 404 and nothing is stored (no proposal, no
  access-log row).
- A coach sees a recipient's name and status only while the athlete grants them `training`
  (each such view is an `access_log` row); a proposal's planned-vs-actual comparison only
  through `load` (logged), and only for proposals the coach made.
- An open proposal whose proposer no longer holds an effective `training` grant is hidden from
  the athlete (lists, accept, decline): revoking a coach, or a guardian blocking one, also
  removes their pending proposals.
- An open proposal is also hidden once the proposer's effective `training` grant has a role
  outside `PROPOSER_ROLES` (a revoked coach later granted as a physio).
- The digest includes an athlete only through an effective `load` grant with role coach,
  s_and_c or physio that has the `digest` option on, for adults and minors alike (a minor's
  grant is guardian-approved, like any minor's grant).

Plans are structure only: `notes`, `clarification` and activity `assumptions` are cleared before
storage, every activity's `name_raw` becomes the knowledge-base activity name ("Activity"
when unmapped), a `canonical_id` that is not a knowledge-base entry is stored null and
`count_unit` is kept only when it is an allowed unit, else "count" (`app.core.redaction`), so
planning is not a free-text channel (decision 5). A proposal's title is one of the fixed
`PROPOSAL_TITLES` (422 at request validation otherwise); a stored proposal whose title is not
on the list (rows from before it) is shown to its recipient and guardians as "Planned
session". Only an athlete's own plan has a free title (1-60 characters, must pass
`app.safety.language.find_violations`: 422 `invalid_plan`).

Transparency for minors (SafeSport MAAPP / NSPCC CPSU: communication with a minor is open and
copies a parent): a minor's active guardian reads every proposal sent to that minor
(`guardian_proposals`) without any grant from the minor. That is the proposing account's own
message, not the minor's data, so it is not an `access_log` read (the access log records reads
of the athlete's data); it never includes the minor's answer beyond the status, nor the session
created on acceptance. An accepted proposal becomes a
normal session owned by the athlete (`app.services.sessions.create_session`, source `reported`,
estimate computed as usual). Every number comes from `app.load_engine`. Logs carry ids only.
"""

import logging
import uuid
from datetime import date, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, or_, select, update
from sqlalchemy.orm import Session

from app.api import errors
from app.core.permissions import (
    DIGEST_ROLES,
    PROPOSER_ROLES,
    STORED_GRANT_ACTIVE,
    active_guardian_ids,
    authorize,
    authorize_proposal,
    find_effective_grant,
    owner_or_404,
)
from app.core.redaction import allowed_count_unit, known_canonical_id, unmapped_reason_text
from app.core.sharing import DataCategory
from app.db.models import Athlete, Grant, GroupPlan, PlannedSession, TrainingSession, User
from app.knowledge.models import KnowledgeBase
from app.load_engine.planning import (
    DEFAULT_DIGEST_THRESHOLD_PCT,
    digest_entries,
    planned_vs_actual,
)
from app.safety.language import find_violations
from app.schemas.load import PlannedVsActual, WeeklySummary
from app.schemas.parsed_session import ParsedSession
from app.schemas.planning import (
    REDACTED_PROPOSAL_TITLE,
    CoachDigestItem,
    CoachDigestResponse,
    GroupPlanCreate,
    GroupPlanListResponse,
    GroupPlanOut,
    GroupRecipientOut,
    GuardianProposalListResponse,
    GuardianProposalOut,
    PlanAcceptRequest,
    PlanAcceptResponse,
    PlanCreate,
    PlannedSessionListResponse,
    PlannedSessionOut,
    PlanStatus,
    proposal_title_for_display,
)
from app.schemas.session import SessionCreateRequest
from app.services import load as load_service
from app.services import sessions as session_service
from app.services.sharing import display_names

logger = logging.getLogger(__name__)

ENDPOINT_GROUPS = "planning.groups"
"""`access_log.endpoint` when a coach views recipients' statuses (`GET /planning/groups`, and
the withdraw response)."""
ENDPOINT_COMPARISON = "planning.comparison"
ENDPOINT_DIGEST = "coach.digest"

MAX_PLAN_RANGE_DAYS = 92
"""`GET /planning/plans`: at most this many days between `start` and `end`."""

WEEK_DAYS = 7


def _execute_update(db: Session, statement: Any) -> CursorResult[Any]:
    """`db.execute` of an UPDATE, typed so `rowcount` is available."""
    return cast(CursorResult[Any], db.execute(statement))


# --- helpers ----------------------------------------------------------------------------------


UNMAPPED_ACTIVITY_NAME = "Activity"
"""Stored `name_raw` of a planned activity without a knowledge-base activity."""


def stored_activity_name(canonical_id: str | None, kb: KnowledgeBase) -> str:
    """The knowledge-base name of `canonical_id`, else "Activity" (never the sender's words)."""
    definition = None if canonical_id is None else kb.activities.get(canonical_id)
    return UNMAPPED_ACTIVITY_NAME if definition is None else definition.name


def plan_for_storage(plan: ParsedSession, planned_date: date, kb: KnowledgeBase) -> ParsedSession:
    """The plan as stored: `session_date` = `planned_date`; `notes`, `clarification` and every
    activity's `assumptions` cleared, and every activity's `name_raw` replaced by its
    knowledge-base name ("Activity" when unmapped), a `canonical_id` that is not a
    knowledge-base entry set to null and `count_unit` restricted to the allowed units ("count"
    otherwise). Quantities, kind, intensity, RPE, side, confidence and source are kept:
    structure only, never a free-text channel."""
    return plan.model_copy(
        update={
            "session_date": planned_date,
            "notes": None,
            "clarification": None,
            "activities": [
                activity.model_copy(
                    update={
                        "assumptions": [],
                        "name_raw": stored_activity_name(activity.canonical_id, kb),
                        "canonical_id": known_canonical_id(activity.canonical_id, kb),
                        "count_unit": allowed_count_unit(activity.count_unit),
                    }
                )
                for activity in plan.activities
            ],
        }
    )


def _plan_json(plan: ParsedSession, planned_date: date, kb: KnowledgeBase) -> dict[str, object]:
    return plan_for_storage(plan, planned_date, kb).model_dump(mode="json")


def check_title(title: str) -> None:
    """422 `invalid_plan` when an own plan's title fails the language checker (proposals use
    the fixed `PROPOSAL_TITLES` instead)."""
    if find_violations(title):
        raise errors.invalid_plan()


def _is_own(row: PlannedSession, athlete: Athlete) -> bool:
    return row.created_by_user_id == athlete.user_id


def _visible_to_owner(db: Session, row: PlannedSession, athlete: Athlete, now: datetime) -> bool:
    """Own plans and decided proposals are always visible to their athlete; an open proposal
    only while its proposer holds an effective `training` grant from the athlete whose role is
    in `PROPOSER_ROLES` (pure lookup, no log row: nothing of the athlete's is shown to anyone
    else here). A revoked coach later granted `training` as a physio stays hidden."""
    if _is_own(row, athlete) or row.status != PlanStatus.PROPOSED.value:
        return True
    if row.created_by_user_id is None:
        return False
    proposer = db.get(User, row.created_by_user_id)
    if proposer is None:
        return False
    grant = find_effective_grant(
        db, proposer, athlete, DataCategory.TRAINING, now=now, roles=PROPOSER_ROLES
    )
    return grant is not None


def _title_for_athlete(row: PlannedSession, athlete: Athlete) -> str:
    """An own plan's title as written; a proposal's only when it is a fixed proposal title."""
    return row.title if _is_own(row, athlete) else proposal_title_for_display(row.title)


def _default_session_text(row: PlannedSession, athlete: Athlete) -> str:
    title = _title_for_athlete(row, athlete)
    if not _is_own(row, athlete) and title == REDACTED_PROPOSAL_TITLE:
        return REDACTED_PROPOSAL_TITLE
    return f"Planned session: {title}"


def _to_out(
    row: PlannedSession, athlete: Athlete, names: dict[uuid.UUID, str]
) -> PlannedSessionOut:
    own = _is_own(row, athlete)
    return PlannedSessionOut(
        id=row.id,
        title=_title_for_athlete(row, athlete),
        planned_date=row.planned_date,
        plan=ParsedSession.model_validate(row.plan),
        status=PlanStatus(row.status),
        is_own=own,
        proposed_by_display_name=(
            None if own or row.created_by_user_id is None else names.get(row.created_by_user_id, "")
        ),
        accepted_session_id=row.accepted_session_id,
        decided_at=row.decided_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _list_out(
    db: Session, rows: list[PlannedSession], athlete: Athlete
) -> PlannedSessionListResponse:
    names = display_names(db, [row.created_by_user_id for row in rows])
    return PlannedSessionListResponse(items=[_to_out(row, athlete, names) for row in rows])


def _owned_visible(
    db: Session, athlete: Athlete, plan_id: uuid.UUID, now: datetime
) -> PlannedSession:
    row = db.scalar(
        select(PlannedSession).where(
            PlannedSession.id == plan_id, PlannedSession.athlete_id == athlete.id
        )
    )
    if row is None or not _visible_to_owner(db, row, athlete, now):
        raise errors.not_found()
    return row


# --- the athlete's side -------------------------------------------------------------------------


def create_own_plan(
    db: Session, athlete: Athlete, payload: PlanCreate, kb: KnowledgeBase, now: datetime
) -> PlannedSessionOut:
    check_title(payload.title)
    row = PlannedSession(
        athlete_id=athlete.id,
        created_by_user_id=athlete.user_id,
        group_id=None,
        planned_date=payload.planned_date,
        title=payload.title,
        plan=_plan_json(payload.plan, payload.planned_date, kb),
        status=PlanStatus.PROPOSED.value,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    logger.info("plan created athlete_id=%s planned_session_id=%s", athlete.id, row.id)
    return _to_out(row, athlete, {})


def list_plans(
    db: Session, athlete: Athlete, start: date, end: date, now: datetime
) -> PlannedSessionListResponse:
    """Every planned session of the athlete dated `start..end` (own plans and proposals, any
    status), except open proposals whose proposer no longer has access."""
    if start > end or (end - start).days > MAX_PLAN_RANGE_DAYS:
        raise errors.invalid_range(MAX_PLAN_RANGE_DAYS)
    rows = db.scalars(
        select(PlannedSession)
        .where(
            PlannedSession.athlete_id == athlete.id,
            PlannedSession.planned_date >= start,
            PlannedSession.planned_date <= end,
        )
        .order_by(PlannedSession.planned_date, PlannedSession.created_at, PlannedSession.id)
    ).all()
    return _list_out(db, [row for row in rows if _visible_to_owner(db, row, athlete, now)], athlete)


def list_proposals(db: Session, athlete: Athlete, now: datetime) -> PlannedSessionListResponse:
    """Open proposals from other accounts that still have access, by planned date."""
    rows = db.scalars(
        select(PlannedSession)
        .where(
            PlannedSession.athlete_id == athlete.id,
            PlannedSession.status == PlanStatus.PROPOSED.value,
        )
        .order_by(PlannedSession.planned_date, PlannedSession.created_at, PlannedSession.id)
    ).all()
    visible = [
        row
        for row in rows
        if not _is_own(row, athlete) and _visible_to_owner(db, row, athlete, now)
    ]
    return _list_out(db, visible, athlete)


def _claim(db: Session, row: PlannedSession, status: PlanStatus, now: datetime) -> None:
    """Move an open planned session to `status`, atomically (the conditional UPDATE locks the
    row on Postgres, so a concurrent second answer finds it no longer open): 409 otherwise."""
    result = _execute_update(
        db,
        update(PlannedSession)
        .where(
            PlannedSession.id == row.id,
            PlannedSession.status == PlanStatus.PROPOSED.value,
        )
        .values(status=status.value, decided_at=now, updated_at=now),
    )
    if result.rowcount != 1:
        db.rollback()
        raise errors.invalid_plan_state()


def accept(
    db: Session,
    athlete: Athlete,
    plan_id: uuid.UUID,
    payload: PlanAcceptRequest,
    now: datetime,
) -> PlanAcceptResponse:
    """Log an open planned session as the athlete's own session.

    The session is `adjustments` (the athlete's full edited version) or the stored plan, dated
    `session_date` or the planned date, with `original_text` or "Planned session: <title>"
    (just "Planned session" for a redacted proposal title). It
    is created by `create_session` like any logged session (source `reported`, estimate
    computed as usual) in the same transaction that marks the plan `accepted` and links it.
    """
    row = _owned_visible(db, athlete, plan_id, now)
    if row.status != PlanStatus.PROPOSED.value:
        raise errors.invalid_plan_state()
    base = (
        payload.adjustments
        if payload.adjustments is not None
        else ParsedSession.model_validate(row.plan)
    )
    session_date = payload.session_date if payload.session_date is not None else row.planned_date
    parsed = base.model_copy(update={"session_date": session_date, "clarification": None})
    request = SessionCreateRequest(
        session=parsed,
        original_text=payload.original_text or _default_session_text(row, athlete),
        parse_run_id=None,
        extras=None,
    )
    _claim(db, row, PlanStatus.ACCEPTED, now)

    def link(session: TrainingSession) -> None:
        row.accepted_session_id = session.id

    session = session_service.create_session(db, athlete, request, now=now, before_commit=link)
    db.refresh(row)
    logger.info(
        "plan accepted athlete_id=%s planned_session_id=%s session_id=%s adjusted=%s",
        athlete.id,
        row.id,
        session.id,
        payload.adjustments is not None,
    )
    names = display_names(db, [row.created_by_user_id])
    return PlanAcceptResponse(
        plan=_to_out(row, athlete, names), session=session_service.to_detail(db, athlete, session)
    )


def decline(db: Session, athlete: Athlete, plan_id: uuid.UUID, now: datetime) -> PlannedSessionOut:
    row = _owned_visible(db, athlete, plan_id, now)
    if row.status != PlanStatus.PROPOSED.value:
        raise errors.invalid_plan_state()
    _claim(db, row, PlanStatus.DECLINED, now)
    db.commit()
    db.refresh(row)
    logger.info("plan declined athlete_id=%s planned_session_id=%s", athlete.id, row.id)
    return _to_out(row, athlete, display_names(db, [row.created_by_user_id]))


# --- the coach's side ---------------------------------------------------------------------------


def _recipient(db: Session, coach: User, row: PlannedSession, now: datetime) -> GroupRecipientOut:
    """A recipient's name and status only while they grant the coach `training` (logged)."""
    owner = db.get(Athlete, row.athlete_id)
    if (
        owner is not None
        and find_effective_grant(
            db, coach, owner, DataCategory.TRAINING, now=now, roles=PROPOSER_ROLES
        )
        is not None
    ):
        authorize(
            db,
            coach,
            owner,
            DataCategory.TRAINING,
            now=now,
            endpoint=ENDPOINT_GROUPS,
            roles=PROPOSER_ROLES,
        )
        return GroupRecipientOut(
            planned_session_id=row.id,
            athlete_id=row.athlete_id,
            display_name=owner.display_name,
            status=PlanStatus(row.status),
            decided_at=row.decided_at,
        )
    return GroupRecipientOut(
        planned_session_id=row.id,
        athlete_id=row.athlete_id,
        display_name=None,
        status=None,
        decided_at=None,
    )


def _group_out(group: GroupPlan, recipients: list[GroupRecipientOut]) -> GroupPlanOut:
    recipients.sort(key=lambda item: ((item.display_name or "").lower(), str(item.athlete_id)))
    return GroupPlanOut(
        id=group.id,
        title=group.title,
        planned_date=group.planned_date,
        plan=ParsedSession.model_validate(group.plan),
        withdrawn_at=group.withdrawn_at,
        recipients=recipients,
        created_at=group.created_at,
        updated_at=group.updated_at,
    )


def _group_rows(db: Session, group: GroupPlan) -> list[PlannedSession]:
    return list(
        db.scalars(
            select(PlannedSession)
            .where(
                PlannedSession.group_id == group.id,
                PlannedSession.created_by_user_id == group.coach_user_id,
            )
            .order_by(PlannedSession.id)
        )
    )


def create_group(
    db: Session, coach: User, payload: GroupPlanCreate, kb: KnowledgeBase, now: datetime
) -> GroupPlanOut:
    """One `proposed` planned session per athlete, all or nothing: every athlete must pass
    `authorize_proposal` (logged, category `training`), else 404 and nothing is stored. The
    title is one of the fixed `PROPOSAL_TITLES` (checked at request validation)."""
    owners: list[Athlete] = []
    for athlete_id in payload.athlete_ids:
        owner = owner_or_404(db, athlete_id)
        authorize_proposal(db, coach, owner, now=now)
        owners.append(owner)
    plan = _plan_json(payload.plan, payload.planned_date, kb)
    group = GroupPlan(
        coach_user_id=coach.id,
        title=payload.title,
        planned_date=payload.planned_date,
        plan=plan,
        created_at=now,
        updated_at=now,
    )
    db.add(group)
    db.flush()
    rows = [
        PlannedSession(
            athlete_id=owner.id,
            created_by_user_id=coach.id,
            group_id=group.id,
            planned_date=payload.planned_date,
            title=payload.title,
            plan=plan,
            status=PlanStatus.PROPOSED.value,
            created_at=now,
            updated_at=now,
        )
        for owner in owners
    ]
    db.add_all(rows)
    db.commit()
    logger.info(
        "group plan created coach_user_id=%s group_id=%s recipients=%d",
        coach.id,
        group.id,
        len(rows),
    )
    by_id = {owner.id: owner for owner in owners}
    return _group_out(
        group,
        [
            GroupRecipientOut(
                planned_session_id=row.id,
                athlete_id=row.athlete_id,
                display_name=by_id[row.athlete_id].display_name,
                status=PlanStatus.PROPOSED,
                decided_at=None,
            )
            for row in rows
        ],
    )


def list_groups(db: Session, coach: User, now: datetime) -> GroupPlanListResponse:
    groups = db.scalars(
        select(GroupPlan)
        .where(GroupPlan.coach_user_id == coach.id)
        .order_by(GroupPlan.planned_date.desc(), GroupPlan.created_at.desc(), GroupPlan.id)
    ).all()
    items = [
        _group_out(group, [_recipient(db, coach, row, now) for row in _group_rows(db, group)])
        for group in groups
    ]
    db.commit()  # the access-log rows of the recipients shown
    return GroupPlanListResponse(items=items)


def withdraw_group(db: Session, coach: User, group_id: uuid.UUID, now: datetime) -> GroupPlanOut:
    """Withdraw the coach's group: every still-open proposal becomes `withdrawn`; accepted and
    declined ones are the athletes' answers and stay. Idempotent."""
    group = db.scalar(
        select(GroupPlan).where(GroupPlan.id == group_id, GroupPlan.coach_user_id == coach.id)
    )
    if group is None:
        raise errors.not_found()
    if group.withdrawn_at is None:
        group.withdrawn_at = now
        group.updated_at = now
    result = _execute_update(
        db,
        update(PlannedSession)
        .where(
            PlannedSession.group_id == group.id,
            PlannedSession.created_by_user_id == coach.id,
            PlannedSession.status == PlanStatus.PROPOSED.value,
        )
        .values(status=PlanStatus.WITHDRAWN.value, decided_at=now, updated_at=now),
    )
    db.flush()
    logger.info(
        "group plan withdrawn coach_user_id=%s group_id=%s withdrawn=%d",
        coach.id,
        group.id,
        result.rowcount,
    )
    out = _group_out(group, [_recipient(db, coach, row, now) for row in _group_rows(db, group)])
    db.commit()
    return out


# --- the guardian's side (transparency for minors) ----------------------------------------------


def guardian_proposals(
    db: Session, guardian: User, minor_athlete_id: uuid.UUID, now: datetime
) -> GuardianProposalListResponse:
    """Every proposal sent to `minor_athlete_id` (any status, any proposer), for a caller holding
    an ACTIVE guardian link to that minor right now; 404 otherwise (unknown athlete, not their
    guardian, link pending / cooling off / cancelled / ended, athlete 18 or older).

    Needs no grant from the minor: this is the proposer's message, copied to the guardian, not
    the minor's data. Own plans are excluded; nothing the minor created (the accepted session,
    adjustments) is returned. Not written to `access_log` (it records reads of athlete data).
    """
    minor = db.get(Athlete, minor_athlete_id)
    if minor is None or guardian.id not in active_guardian_ids(db, minor, now):
        raise errors.not_found()
    rows = db.scalars(
        select(PlannedSession)
        .where(
            PlannedSession.athlete_id == minor.id,
            # Own plans are created by the minor; NULL is a proposer whose account was deleted.
            or_(
                PlannedSession.created_by_user_id.is_(None),
                PlannedSession.created_by_user_id != minor.user_id,
            ),
        )
        .order_by(
            PlannedSession.planned_date.desc(),
            PlannedSession.created_at.desc(),
            PlannedSession.id,
        )
    ).all()
    proposals = list(rows)
    names = display_names(db, [row.created_by_user_id for row in proposals])
    logger.info(
        "guardian read proposals guardian_user_id=%s minor_athlete_id=%s count=%d",
        guardian.id,
        minor.id,
        len(proposals),
    )
    return GuardianProposalListResponse(
        items=[
            GuardianProposalOut(
                id=row.id,
                proposed_by_display_name=(
                    None if row.created_by_user_id is None else names.get(row.created_by_user_id)
                ),
                title=proposal_title_for_display(row.title),
                planned_date=row.planned_date,
                plan=ParsedSession.model_validate(row.plan),
                status=PlanStatus(row.status),
                created_at=row.created_at,
            )
            for row in proposals
        ]
    )


# --- planned vs actual --------------------------------------------------------------------------


def comparison(
    db: Session, viewer: User, plan_id: uuid.UUID, kb: KnowledgeBase, now: datetime
) -> PlannedVsActual:
    """The engine's planned-vs-actual of an accepted planned session (LOAD_MODEL.md 10.2).

    The owner athlete sees any of their accepted plans; the proposing coach sees their own
    proposal's comparison only through an effective `load` grant (logged). Everything else,
    and a plan that is not accepted or whose session was deleted, is a 404.
    """
    row = db.get(PlannedSession, plan_id)
    if row is None:
        raise errors.not_found()
    owner = db.get(Athlete, row.athlete_id)
    if owner is None:
        raise errors.not_found()
    if owner.user_id != viewer.id:
        if row.created_by_user_id != viewer.id:
            raise errors.not_found()
        authorize(db, viewer, owner, DataCategory.LOAD, now=now, endpoint=ENDPOINT_COMPARISON)
    if row.status != PlanStatus.ACCEPTED.value or row.accepted_session_id is None:
        raise errors.not_found()
    actual = load_service.session_estimate(db, owner, row.accepted_session_id, kb)
    result = planned_vs_actual(ParsedSession.model_validate(row.plan), actual, kb)
    if owner.user_id != viewer.id:
        result = _without_unmapped_text(result)
    db.commit()
    return result


def _without_unmapped_text(result: PlannedVsActual) -> PlannedVsActual:
    """Defence in depth for a non-owner: every `planned_regional.unmapped[]` item carries the
    fixed reason of its code and the stored-plan name ("Activity"), never quoted ids."""
    regional = result.planned_regional
    unmapped = [
        item.model_copy(
            update={
                "name_raw": UNMAPPED_ACTIVITY_NAME,
                "reason": unmapped_reason_text(item.reason_code),
            }
        )
        for item in regional.unmapped
    ]
    return result.model_copy(
        update={"planned_regional": regional.model_copy(update={"unmapped": unmapped})}
    )


# --- coach exception digest ---------------------------------------------------------------------


def _digest_on(grant: Grant) -> bool:
    """A grant that puts its owner in the grantee's digest (`digest` option on)."""
    return bool(grant.digest)


def coach_digest(
    db: Session, viewer: User, start: date, kb: KnowledgeBase, now: datetime
) -> CoachDigestResponse:
    """The coach exception digest for the week `start..start+6` (LOAD_MODEL.md 10.3).

    Included: every athlete with an effective `load` grant to the caller whose role is coach,
    s_and_c or physio (`DIGEST_ROLES`; never guardian or family) and has `digest` on, for
    adults and minors alike (a minor's grant only once guardian-approved). Each included
    athlete's weekly summary is read through `authorize` (logged, category `load`) exactly as
    `GET /shared/.../load/weekly` computes it; `digest_entries` keeps only athletes with an
    observation. Text comes from the engine's fixed templates; no athlete free text is involved.
    """
    owner_ids = list(
        dict.fromkeys(
            db.scalars(
                select(Grant.owner_athlete_id)
                .where(Grant.grantee_user_id == viewer.id, Grant.status == STORED_GRANT_ACTIVE)
                .order_by(Grant.created_at, Grant.id)
            ).all()
        )
    )
    weeks: dict[str, WeeklySummary] = {}
    owners: dict[str, Athlete] = {}
    for owner_id in owner_ids:
        owner = db.get(Athlete, owner_id)
        if owner is None:
            continue
        grant = find_effective_grant(
            db,
            viewer,
            owner,
            DataCategory.LOAD,
            now=now,
            roles=DIGEST_ROLES,
            predicate=_digest_on,
        )
        if grant is None:
            continue
        authorize(
            db,
            viewer,
            owner,
            DataCategory.LOAD,
            now=now,
            endpoint=ENDPOINT_DIGEST,
            roles=DIGEST_ROLES,
            predicate=_digest_on,
        )
        weeks[str(owner.id)] = load_service.weekly(db, owner, start, kb)
        owners[str(owner.id)] = owner
    entries = digest_entries(weeks, threshold_pct=DEFAULT_DIGEST_THRESHOLD_PCT)
    db.commit()
    logger.info(
        "coach digest viewer_user_id=%s start=%s athletes=%d entries=%d",
        viewer.id,
        start,
        len(weeks),
        len(entries),
    )
    return CoachDigestResponse(
        start=start,
        end=start + timedelta(days=WEEK_DAYS - 1),
        threshold_pct=DEFAULT_DIGEST_THRESHOLD_PCT,
        items=[
            CoachDigestItem(
                athlete_id=owners[entry.athlete_ref].id,
                display_name=owners[entry.athlete_ref].display_name,
                entry=entry,
            )
            for entry in entries
        ],
    )
