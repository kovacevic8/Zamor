"""Phase 5 sharing DTOs: grants, guardian links, the access log and shared reads
(docs/API.md "Sharing (Phase 5)", "Guardian links", "Shared reads", "Access log";
docs/DATA_MODEL.md "Phase 5").

Rules these shapes encode:
- Nothing is shared by default; a grant names each data category explicitly (no "all" value)
  and only `GRANTABLE_CATEGORIES` (`app.core.sharing`) are accepted.
- Grantees are identified to the owner by display name only, and only once they accepted
  (launch final L3); emails are accepted on create and never returned or stored (the owner sees
  a masked hint of what they typed). Invite codes are returned once, on creation, and never again.
- Shared session and match payloads withhold free text (session notes, original text, parse
  runs, corrections, a match's opponent level); wellness and soreness notes are returned as
  null. Free text belongs to the `journal` category, which Phase 5 does not share.
- No response carries a date of birth; `is_minor` reaches only a verified guardian of that
  minor.
"""

import datetime as dt
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.sharing import GRANTABLE_CATEGORIES, ROLES_FOR_CATEGORY, DataCategory, role_may_hold
from app.schemas.common import NormalisedEmail, Source, Sport, Surface
from app.schemas.session import ActivityOut
from app.schemas.tennis import HumidityBand, MatchOut, TemperatureBand


class GrantRole(StrEnum):
    """The grantee's role. Roles are distinct: a physio grant implies no coach visibility."""

    COACH = "coach"
    S_AND_C = "s_and_c"
    PHYSIO = "physio"
    GUARDIAN = "guardian"
    FAMILY = "family"
    """An adult owner's parent or other family member: any adult account, no guardian link.
    Not available to minors (they use `guardian`)."""
    CLINICIAN = "clinician"
    """Phase 7b: a clinician (team doctor or other licensed health professional) who may hold
    `clinical` and `restriction_summary` grants. Adult owners only (P7-D9, enforced by the
    service)."""
    NUTRITIONIST = "nutritionist"
    """Phase 7b T2b: may hold `training`, `load`, `wellness`, `matches` and `nutrition`
    (`app.core.sharing.ROLES_FOR_CATEGORY`); writes `nutrition_note` records. Adult owners only."""
    SPORT_PSYCHOLOGIST = "sport_psychologist"
    """Phase 7b T2b: may hold `wellness` only; writes `psych_note` records, which only the author
    and the athlete read. Adult owners only."""
    ATHLETIC_TRAINER = "athletic_trainer"
    """Phase 7b T2b: the physio's rights everywhere (categories, record writes, team staff).
    Adult owners only (unlike physio, which a minor may grant with a guardian's approval)."""


ADULTS_ONLY_GRANT_ROLES: frozenset[GrantRole] = frozenset(
    {
        GrantRole.CLINICIAN,
        GrantRole.NUTRITIONIST,
        GrantRole.SPORT_PSYCHOLOGIST,
        GrantRole.ATHLETIC_TRAINER,
    }
)
"""Phase 7b (P7-D9, T2b): grant roles an owner under 18 can never grant (`403 adults_only` on
create; a stored row is a 404 to its grantee and allows nothing)."""

ADULT_GRANTEE_ROLES: frozenset[GrantRole] = frozenset(
    {GrantRole.COACH, GrantRole.S_AND_C, GrantRole.PHYSIO} | ADULTS_ONLY_GRANT_ROLES
)
"""Roles that need guardian co-approval when the owner is a minor. The `ADULTS_ONLY_GRANT_ROLES`
are listed for defence in depth only: Phase 7b refuses them for a minor outright (P7-D9)."""


TEAM_GRANT_ROLES: frozenset[GrantRole] = frozenset(
    {GrantRole.COACH, GrantRole.S_AND_C, GrantRole.PHYSIO} | ADULTS_ONLY_GRANT_ROLES
)
"""Phase 7b: grant roles a team-scoped grant may carry (its grantee must be active staff of the
team: `app.schemas.teams.GRANTEE_STAFF_ROLES`). Never `guardian` or `family`."""

RESTRICTED_FOR_MINOR_CATEGORIES: frozenset[DataCategory] = frozenset(
    {
        DataCategory.CLINICAL,
        DataCategory.RESTRICTION_SUMMARY,
        DataCategory.NUTRITION,
        DataCategory.MENTAL_HEALTH,
    }
)
"""Phase 7b (P7-D9, T2b): categories no grant from an owner under 18 may name."""


class GrantStatus(StrEnum):
    """Effective status. `expired` is derived (`now > ends_at`, or a guardian-role grant once
    the athlete is 18); a minor's grant whose guardian approval is no longer backed by an active
    guardian link reads as `pending_guardian`. Launch final: every new grant starts
    `pending_acceptance` until the grantee accepts (then `active`, or `pending_guardian` for a
    minor's coach / S&C / physio grant) or declines (`declined`, terminal)."""

    ACTIVE = "active"
    PENDING_GUARDIAN = "pending_guardian"
    REVOKED = "revoked"
    EXPIRED = "expired"
    PENDING_ACCEPTANCE = "pending_acceptance"
    DECLINED = "declined"


class GuardianLinkStatus(StrEnum):
    """Effective status. `active` is derived (`now >= active_from` after acceptance); `ended`
    with reason `turned_18` is derived from the minor's date of birth and timezone."""

    PENDING_ACCEPTANCE = "pending_acceptance"
    COOLING_OFF = "cooling_off"
    ACTIVE = "active"
    CANCELLED = "cancelled"
    ENDED = "ended"


Purpose = Annotated[str, StringConstraints(min_length=1, max_length=120, strip_whitespace=True)]


def _check_categories(value: list[DataCategory]) -> list[DataCategory]:
    if len(set(value)) != len(value):
        raise ValueError("each category may appear only once")
    not_grantable = [category for category in value if category not in GRANTABLE_CATEGORIES]
    if not_grantable:
        raise ValueError(
            "categories must be among "
            + ", ".join(sorted(category.value for category in GRANTABLE_CATEGORIES))
        )
    return value


def _check_role_categories(role: "GrantRole", categories: list[DataCategory]) -> None:
    """Phase 7b P7-D3 / T2b: each category only for the roles listed in
    `app.core.sharing.ROLES_FOR_CATEGORY` (e.g. `clinical` only for physio / athletic trainer /
    clinician, `nutrition` never for a coach)."""
    refused = sorted(c.value for c in categories if not role_may_hold(role.value, c))
    if refused:
        allowed = "; ".join(
            f"{c.value}: {', '.join(sorted(ROLES_FOR_CATEGORY[c]))}"
            for c in sorted(ROLES_FOR_CATEGORY, key=lambda c: c.value)
            if c.value in refused
        )
        raise ValueError(f"these categories need another role ({allowed})")


GrantCategories = Annotated[
    list[DataCategory], Field(min_length=1, max_length=len(GRANTABLE_CATEGORIES))
]


class GrantCreate(BaseModel):
    """`POST /sharing/grants`. The owner is always the caller; there is no owner field."""

    model_config = ConfigDict(extra="forbid")

    grantee_email: NormalisedEmail = Field(
        description=(
            "The person's email. The answer is the same whether or not it has an account. Never "
            "returned, logged or stored (only a keyed hash and a masked hint)."
        )
    )
    role: GrantRole = Field(
        description=(
            "What the grantee is to the athlete; it limits which categories the grant may name. "
            "A `sport_psychologist` grant (it may name `wellness` only) also lets that person "
            "write sport-psychology notes about the athlete, which only the athlete and that "
            "person can read."
        )
    )
    categories: GrantCategories = Field(
        description="Each category named explicitly; health-adjacent ones are separate opt-ins."
    )
    purpose: Purpose
    ends_at: AwareDatetime = Field(
        description="After now and at most 365 days after the grant starts (now)."
    )
    digest: bool = Field(
        default=False, description="Include this athlete in the grantee's exception digest."
    )
    team_id: UUID | None = Field(
        default=None,
        description=(
            "Phase 7b: scope the grant to one team. The caller must be an active member of that "
            "team (else 404); the grantee accepts only as an active staff member of it "
            "(`409 team_membership_required`). Only for roles coach, s_and_c, physio, "
            "clinician, nutritionist, sport_psychologist and athletic_trainer (never guardian or "
            "family). Refused for an athlete under 18 (`403 adults_only`). Null: a personal "
            "grant, exactly as before Phase 7b."
        ),
    )

    @field_validator("grantee_email")
    @classmethod
    def _lowercase_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("categories")
    @classmethod
    def _categories(cls, value: list[DataCategory]) -> list[DataCategory]:
        return _check_categories(value)

    @model_validator(mode="after")
    def _role_may_hold_categories(self) -> "GrantCreate":
        _check_role_categories(self.role, self.categories)
        if self.team_id is not None and self.role not in TEAM_GRANT_ROLES:
            raise ValueError("a team-scoped grant is for team staff, never guardian or family")
        return self


class GrantPatch(BaseModel):
    """`PATCH /sharing/grants/{id}`. Every field optional; none may be null. Any PATCH (even
    `{}`) records that the owner reviewed the grant. The role is stored, not sent, so the
    Phase 7b role/category rule (`ROLES_FOR_CATEGORY`) is checked by the service
    (`422 category_not_allowed_for_role`)."""

    model_config = ConfigDict(extra="forbid")

    categories: GrantCategories | None = None
    ends_at: AwareDatetime | None = None
    purpose: Purpose | None = None
    digest: bool | None = None

    @field_validator("categories")
    @classmethod
    def _categories(cls, value: list[DataCategory] | None) -> list[DataCategory]:
        if value is None:
            raise ValueError("categories cannot be null")
        return _check_categories(value)

    @field_validator("ends_at", "purpose", "digest", mode="before")
    @classmethod
    def _not_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("this field cannot be null")
        return value


class GrantOut(BaseModel):
    """One of the owner's grants (owner view)."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    role: GrantRole | None = Field(
        description=(
            "Null only for a stored row whose role is not a known value; such a row is inactive "
            "everywhere and listed with status `revoked` (Phase 5 T5 decision 4)."
        )
    )
    categories: list[DataCategory]
    purpose: str
    grantee_display_name: str | None = Field(
        description=(
            "The grantee's display name once they accepted; null before (pending acceptance, "
            "declined, or revoked / expired before acceptance) and when the account was deleted."
        )
    )
    grantee_email_hint: str | None = Field(
        description=(
            "The email the owner typed, masked (`b•••@example.com`). Null for grants made before "
            "launch final."
        )
    )
    starts_at: dt.datetime
    ends_at: dt.datetime
    status: GrantStatus
    digest: bool
    needs_review: bool = Field(
        description=(
            "True when the grant was made while the athlete was under 18 and they have not "
            "reviewed it since turning 18."
        )
    )
    guardian_approved_at: dt.datetime | None
    revoked_at: dt.datetime | None
    revoked_by: Literal["athlete", "guardian", "team"] | None = Field(
        description=(
            "Who ended it: `athlete`, `guardian`, or (Phase 7b) `team` when it ended because a "
            "team membership ended (the athlete's own or the grantee's) or a team admin ended "
            "it; null while not revoked."
        )
    )
    ended_reason: Literal["turned_18"] | None = Field(
        default=None,
        description=(
            "`turned_18` when a guardian-role grant ended (status `expired`) because the athlete "
            "turned 18; null otherwise."
        ),
    )
    accepted_at: dt.datetime | None = Field(description="When the grantee accepted.")
    declined_at: dt.datetime | None = Field(description="When the grantee declined.")
    team_id: UUID | None = Field(
        default=None, description="Phase 7b: the team the grant is scoped to; null if personal."
    )
    created_at: dt.datetime
    updated_at: dt.datetime


class GrantListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[GrantOut] = Field(description="Newest first.")


class SharingSummary(BaseModel):
    """`GET /sharing/summary`: the "Shared with N people" indicator."""

    model_config = ConfigDict(extra="forbid")

    shared_with_count: int = Field(ge=0, description="People with at least one active grant.")
    pending_guardian_count: int = Field(ge=0)
    needs_review_count: int = Field(ge=0)
    pending_acceptance_count: int = Field(
        ge=0, description="Grants still waiting for the person to accept (not expired)."
    )


class InvitationOut(BaseModel):
    """A grant addressed to the caller that waits for their answer (grantee view,
    `GET /sharing/invitations`). No purpose text, no email, nothing of the owner's data."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    owner_display_name: str
    role: GrantRole
    categories: list[DataCategory]
    digest: bool
    ends_at: dt.datetime
    team_id: UUID | None = Field(
        default=None, description="Phase 7b: the team the grant is scoped to; null if personal."
    )
    created_at: dt.datetime


class InvitationListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[InvitationOut] = Field(description="Newest first.")


class InvitationAcceptRequest(BaseModel):
    """`POST /sharing/invitations/{id}/accept`: what the grantee saw when they decided. The
    invitation is accepted only when its role, categories (as a set), `digest` and `ends_at`
    still match; otherwise 409 `invalid_grant_state` and it stays pending (the athlete changed
    it since)."""

    model_config = ConfigDict(extra="forbid")

    role: GrantRole
    categories: list[DataCategory] = Field(
        min_length=1,
        max_length=len(DataCategory),
        description="The categories shown in the invitation (order does not matter).",
    )
    digest: bool
    ends_at: AwareDatetime


class InvitationDecision(BaseModel):
    """The answer to accept / decline. Deliberately minimal: whether the grant is now active or
    waits for a guardian's approval is not returned (it would tell an adult the athlete is under
    18); the athlete appears under `GET /shared/athletes` once sharing is active."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    decision: Literal["accepted", "declined"]


class AccessLogItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    viewer_display_name: str | None = Field(description="Null if that account no longer exists.")
    role: GrantRole | None
    category: DataCategory
    viewed_at: dt.datetime


class AccessLogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AccessLogItem] = Field(description="Newest first.")
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


# --- guardian links -------------------------------------------------------------------------


class GuardianInviteCreated(BaseModel):
    """`POST /sharing/guardian-invites`: the code is shown once and never stored."""

    model_config = ConfigDict(extra="forbid")

    code: str
    expires_at: dt.datetime


class GuardianRedeemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Annotated[str, StringConstraints(min_length=1, max_length=32)]


class GuardianLinkOut(BaseModel):
    """A guardian link as the minor sees it."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    guardian_display_name: str
    status: GuardianLinkStatus
    accepted_at: dt.datetime | None
    active_from: dt.datetime | None
    ended_at: dt.datetime | None
    ended_reason: str | None
    created_at: dt.datetime


class GuardianLinkListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[GuardianLinkOut]


class GuardianGrantView(BaseModel):
    """A minor's grant to a coach, S&C or physio as a verified guardian sees it: role,
    categories and the grantee's display name (no purpose text)."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    role: GrantRole
    categories: list[DataCategory]
    grantee_display_name: str
    status: GrantStatus
    digest: bool
    ends_at: dt.datetime
    is_you: bool = Field(
        description=(
            "True when the grantee is the caller (e.g. a parent who is also the coach). The "
            "caller can never approve such a grant (409); another active guardian must."
        )
    )


class GuardianApproveRequest(BaseModel):
    """`POST /guardian/grants/{id}/approve`: what the guardian saw when they decided. The grant
    is approved only when its categories (as a set), `digest` and `ends_at` still match;
    otherwise 409 `invalid_grant_state` and it stays pending (the minor changed it since)."""

    model_config = ConfigDict(extra="forbid")

    categories: list[DataCategory] = Field(
        min_length=1,
        max_length=len(DataCategory),
        description="The categories shown in the grant view (order does not matter).",
    )
    digest: bool
    ends_at: AwareDatetime


class GuardianMinorOut(BaseModel):
    """One link as the guardian sees it. `grants` is filled only while the link is active."""

    model_config = ConfigDict(extra="forbid")

    link_id: UUID
    minor_athlete_id: UUID
    minor_display_name: str
    status: GuardianLinkStatus
    active_from: dt.datetime | None
    grants: list[GuardianGrantView]


class GuardianMinorsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[GuardianMinorOut]


# --- shared reads ---------------------------------------------------------------------------


class SharedAthleteOut(BaseModel):
    """An athlete who granted the caller something active."""

    model_config = ConfigDict(extra="forbid")

    athlete_id: UUID
    display_name: str
    grant_id: UUID
    role: GrantRole
    categories: list[DataCategory]
    ends_at: dt.datetime
    is_minor: bool | None = Field(
        description="Set only for the athlete's verified guardian; null for everyone else."
    )
    team_id: UUID | None = Field(
        default=None, description="Phase 7b: the team the grant is scoped to; null if personal."
    )


class SharedAthletesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SharedAthleteOut]


class SharedSessionOut(BaseModel):
    """A session as a `training` grantee sees it: the owner's `SessionDetail` without free text
    (`notes`, `original_text`), parse-run and correction history, and matches (`matches` is a
    separate category). Each activity's `name_raw` is the knowledge-base name of a mapped
    activity, else "Unrecognised activity"; `assumptions` is always empty."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    session_date: dt.date
    sport: Sport
    duration_min: float | None
    session_rpe: float | None
    surface: Surface | None
    activity_count: int = Field(ge=0)
    overall_confidence: float = Field(ge=0.0, le=1.0)
    source: Source
    temperature_band: TemperatureBand | None
    humidity_band: HumidityBand | None
    indoor: bool | None
    start_time: dt.time | None = Field(
        default=None,
        description="2026-12-04: local time of day the session started; null when not entered.",
    )
    activities: list[ActivityOut]
    created_at: dt.datetime
    updated_at: dt.datetime


class SharedSessionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SharedSessionOut] = Field(description="Newest `session_date` first.")
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class SharedMatchListResponse(BaseModel):
    """Matches as a `matches` grantee sees them (`opponent_level` is always null)."""

    model_config = ConfigDict(extra="forbid")

    items: list[MatchOut] = Field(description="Newest session first, then position.")
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
