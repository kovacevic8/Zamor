"""Phase 7b shared-record DTOs: practice notes, clinical notes, restriction summaries and (T2b)
nutrition notes and sport-psychology notes
(docs/API.md "Records (Phase 7b)"; docs/DATA_MODEL.md "Phase 7b: organizations, teams and the
shared record").

Rules these shapes encode:
- A record belongs to its subject athlete (P7-D1). Edits never overwrite: a revision is version
  n+1 of the same lineage, and version n stays readable to its author (P7-D2, AC7b.5).
- The client never sets the author, the approver, the status, the version number, the lineage,
  the category or sensitivity, `source` or `confidence`: none of these fields exists on a request
  model and an unknown field is a `422` (`extra="forbid"`). The server records human-written
  records as `source: reported`, `confidence: 1.0`.
- Status changes only through the dedicated actions (approve, archive); there is no status
  field to send.
- A restriction summary is fixed fields only (P7-D5): 1-5 lines of at most 120 characters,
  `effective_from`, `ends_at` (at most 90 days later) and the recipients. No attachments and no
  link to a clinical note. Its recipients see only `SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS`.
- Records are sport-agnostic: no sport-specific field anywhere.
- T2b: a `nutrition_note` (category `nutrition`) is written by a nutritionist; a `psych_note`
  (category `mental_health`, never grantable) by a sport psychologist and is read only by its
  author and the subject athlete. Both are text only, up to 8000 characters, like clinical notes.
  Who writes and reads each type: `app.core.sharing.WRITER_ROLES_FOR_RECORD_TYPE` /
  `READER_ROLES_FOR_RECORD_TYPE`; `psych_note` is behind `CLINICAL_NOTES_ENABLED` like
  `clinical_note` (`RECORD_TYPES_BEHIND_CLINICAL_NOTES_SETTING`).
- Clinician-written text is human-authored and is not passed through the AI language checker
  (P7-D11); nothing here is AI output.
"""

import datetime as dt
import unicodedata
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.sharing import DataCategory, RecordType
from app.schemas.common import Source
from app.schemas.sharing import GrantRole

__all__ = ["RecordType"]  # re-exported: defined in app.core.sharing next to its category map


class RecordStatus(StrEnum):
    """`records.status`. `draft` -> `approved` (approve); `approved` -> `superseded` when a
    later version of the lineage is approved; `approved` -> `archived` (archive); a draft
    replaced by a newer draft is `superseded` too. Drafts are visible to their author only."""

    DRAFT = "draft"
    APPROVED = "approved"
    SUPERSEDED = "superseded"
    ARCHIVED = "archived"


MAX_PRACTICE_NOTE_CHARS = 4000
MAX_CLINICAL_NOTE_CHARS = 8000
MAX_NUTRITION_NOTE_CHARS = 8000
MAX_PSYCH_NOTE_CHARS = 8000
MAX_RESTRICTION_LINES = 5
MAX_RESTRICTION_LINE_CHARS = 120
MAX_SUMMARY_DAYS = 90
MAX_SUMMARY_RECIPIENTS = 20


def _no_control_characters(value: str) -> str:
    """A single line: no newline, tab or other control / format character."""
    if any(unicodedata.category(ch) in {"Cc", "Cf"} for ch in value):
        raise ValueError("a restriction line is a single line of plain text")
    return value


def _text_without_hidden_characters(value: str) -> str:
    """Note text: newlines and tabs allowed, no other control or format character."""
    if any(unicodedata.category(ch) in {"Cc", "Cf"} and ch not in "\n\t" for ch in value):
        raise ValueError("the text contains characters that cannot be shown")
    return value


PracticeNoteText = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MAX_PRACTICE_NOTE_CHARS, strip_whitespace=True),
    AfterValidator(_text_without_hidden_characters),
]
ClinicalNoteText = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MAX_CLINICAL_NOTE_CHARS, strip_whitespace=True),
    AfterValidator(_text_without_hidden_characters),
]
NutritionNoteText = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MAX_NUTRITION_NOTE_CHARS, strip_whitespace=True),
    AfterValidator(_text_without_hidden_characters),
]
PsychNoteText = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MAX_PSYCH_NOTE_CHARS, strip_whitespace=True),
    AfterValidator(_text_without_hidden_characters),
]
RestrictionLine = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MAX_RESTRICTION_LINE_CHARS, strip_whitespace=True),
    AfterValidator(_no_control_characters),
]


# --- payloads -------------------------------------------------------------------------------


class PracticeNotePayload(BaseModel):
    """`practice_note` payload (category `training`)."""

    model_config = ConfigDict(extra="forbid")

    text: PracticeNoteText
    related_session_id: UUID | None = Field(
        default=None,
        description=(
            "Optional: one of the subject athlete's sessions this note is about. The author must "
            "be able to read that session (the athlete, or a live `training` grant)."
        ),
    )


class ClinicalNotePayload(BaseModel):
    """`clinical_note` payload (category `clinical`, sensitive). Text only."""

    model_config = ConfigDict(extra="forbid")

    text: ClinicalNoteText


class NutritionNotePayload(BaseModel):
    """`nutrition_note` payload (category `nutrition`, sensitive). Text only."""

    model_config = ConfigDict(extra="forbid")

    text: NutritionNoteText


class PsychNotePayload(BaseModel):
    """`psych_note` payload (category `mental_health`, highly sensitive). Text only; read by the
    author and the subject athlete only."""

    model_config = ConfigDict(extra="forbid")

    text: PsychNoteText


def _check_summary_period(effective_from: dt.date, ends_at: dt.date) -> None:
    if ends_at < effective_from:
        raise ValueError("ends_at must be on or after effective_from")
    if (ends_at - effective_from).days > MAX_SUMMARY_DAYS:
        raise ValueError(f"ends_at must be at most {MAX_SUMMARY_DAYS} days after effective_from")


def _check_recipients(value: list[UUID]) -> list[UUID]:
    if len(set(value)) != len(value):
        raise ValueError("each recipient may appear only once")
    return value


class RestrictionSummaryPayload(BaseModel):
    """`restriction_summary` payload as written (category `restriction_summary`). Dates are days
    in the subject athlete's timezone; `ends_at` is inclusive."""

    model_config = ConfigDict(extra="forbid")

    lines: list[RestrictionLine] = Field(min_length=1, max_length=MAX_RESTRICTION_LINES)
    effective_from: dt.date
    ends_at: dt.date = Field(description=f"At most {MAX_SUMMARY_DAYS} days after effective_from.")
    recipient_user_ids: list[UUID] = Field(
        min_length=1,
        max_length=MAX_SUMMARY_RECIPIENTS,
        description=(
            "From `GET /records/restriction-summaries/recipient-options`: people who hold a live "
            "`restriction_summary` grant from the athlete in the record's team scope."
        ),
    )

    @field_validator("recipient_user_ids")
    @classmethod
    def _unique_recipients(cls, value: list[UUID]) -> list[UUID]:
        return _check_recipients(value)

    @model_validator(mode="after")
    def _period(self) -> "RestrictionSummaryPayload":
        _check_summary_period(self.effective_from, self.ends_at)
        return self


# --- requests -------------------------------------------------------------------------------


class _CreateBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    team_id: UUID | None = Field(
        default=None,
        description=(
            "The team context. Set: readable by non-authors only through a live grant with this "
            "`team_id`. Null: only through a grant with no team (P7-D4)."
        ),
    )
    event_at: AwareDatetime = Field(description="When the documented event happened.")


class PracticeNoteCreate(_CreateBase):
    record_type: Literal[RecordType.PRACTICE_NOTE]
    athlete_id: UUID | None = Field(
        default=None, description="The subject athlete; null means the caller (their own note)."
    )
    payload: PracticeNotePayload


class ClinicalNoteCreate(_CreateBase):
    """Only while `CLINICAL_NOTES_ENABLED` (else `404 not_found`); never by the athlete."""

    record_type: Literal[RecordType.CLINICAL_NOTE]
    athlete_id: UUID
    payload: ClinicalNotePayload


class RestrictionSummaryCreate(_CreateBase):
    record_type: Literal[RecordType.RESTRICTION_SUMMARY]
    athlete_id: UUID
    payload: RestrictionSummaryPayload


class NutritionNoteCreate(_CreateBase):
    """A nutritionist with a live `nutrition` grant; never the athlete."""

    record_type: Literal[RecordType.NUTRITION_NOTE]
    athlete_id: UUID
    payload: NutritionNotePayload


class PsychNoteCreate(_CreateBase):
    """A sport psychologist with a live grant from the athlete; never the athlete. Only while
    `CLINICAL_NOTES_ENABLED` (else `404 not_found`)."""

    record_type: Literal[RecordType.PSYCH_NOTE]
    athlete_id: UUID
    payload: PsychNotePayload


RecordCreate = Annotated[
    PracticeNoteCreate
    | ClinicalNoteCreate
    | RestrictionSummaryCreate
    | NutritionNoteCreate
    | PsychNoteCreate,
    Field(discriminator="record_type"),
]
"""`POST /records`: a new lineage, stored as version 1 with status `draft`."""


class _RevisionBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_version: int = Field(
        ge=1,
        description=(
            "The latest version the author saw; anything else is `409 record_version_conflict`."
        ),
    )
    event_at: AwareDatetime


class PracticeNoteRevision(_RevisionBase):
    record_type: Literal[RecordType.PRACTICE_NOTE]
    payload: PracticeNotePayload


class ClinicalNoteRevision(_RevisionBase):
    record_type: Literal[RecordType.CLINICAL_NOTE]
    payload: ClinicalNotePayload


class RestrictionSummaryRevision(_RevisionBase):
    record_type: Literal[RecordType.RESTRICTION_SUMMARY]
    payload: RestrictionSummaryPayload


class NutritionNoteRevision(_RevisionBase):
    record_type: Literal[RecordType.NUTRITION_NOTE]
    payload: NutritionNotePayload


class PsychNoteRevision(_RevisionBase):
    """Only while `CLINICAL_NOTES_ENABLED` (else `404 not_found`)."""

    record_type: Literal[RecordType.PSYCH_NOTE]
    payload: PsychNotePayload


RecordRevision = Annotated[
    PracticeNoteRevision
    | ClinicalNoteRevision
    | RestrictionSummaryRevision
    | NutritionNoteRevision
    | PsychNoteRevision,
    Field(discriminator="record_type"),
]
"""`POST /records/{id}/revisions`: version n+1 (status `draft`) of the same lineage. The record
type must match the lineage (`422 record_type_mismatch`); athlete and team never change."""


class RestrictionShareConfirmation(BaseModel):
    """What the author saw in `GET /records/{id}/share-preview` when they confirmed. Approval
    goes ahead only when the recipients (as a set) and both dates still match and every
    recipient is still eligible; otherwise `409 summary_changed` and it stays a draft."""

    model_config = ConfigDict(extra="forbid")

    recipient_user_ids: list[UUID] = Field(min_length=1, max_length=MAX_SUMMARY_RECIPIENTS)
    effective_from: dt.date
    ends_at: dt.date

    @field_validator("recipient_user_ids")
    @classmethod
    def _unique_recipients(cls, value: list[UUID]) -> list[UUID]:
        return _check_recipients(value)


class RecordApproveRequest(BaseModel):
    """`POST /records/{id}/approve`. `share` is required for a restriction summary
    (`422 share_confirmation_required`) and refused for any other type (`422`)."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1, description="The version being approved, as seen.")
    share: RestrictionShareConfirmation | None = None


# --- responses ------------------------------------------------------------------------------


class RecipientOut(BaseModel):
    """A summary recipient (or a candidate): display name and the role of their grant."""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    display_name: str | None = Field(description="Null if that account is gone.")
    role: GrantRole | None


class RestrictionSummaryPayloadOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lines: list[str]
    effective_from: dt.date
    ends_at: dt.date
    recipients: list[RecipientOut] | None = Field(
        description=(
            "Who it is addressed to: shown to the subject athlete and the author only; null for "
            "a recipient (recipients never see each other)."
        )
    )


SummaryField = Literal[
    "id",
    "lineage_id",
    "version",
    "is_latest",
    "record_type",
    "category",
    "status",
    "athlete_id",
    "athlete_display_name",
    "team_id",
    "team_name",
    "event_at",
    "author_display_name",
    "is_author",
    "approved_by_display_name",
    "approved_at",
    "archived_at",
    "source",
    "confidence",
    "created_at",
    "updated_at",
    "lines",
    "effective_from",
    "ends_at",
]
SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS: tuple[SummaryField, ...] = (
    "id",
    "lineage_id",
    "version",
    "is_latest",
    "record_type",
    "category",
    "status",
    "athlete_id",
    "athlete_display_name",
    "team_id",
    "team_name",
    "event_at",
    "author_display_name",
    "is_author",
    "approved_by_display_name",
    "approved_at",
    "archived_at",
    "source",
    "confidence",
    "created_at",
    "updated_at",
    "lines",
    "effective_from",
    "ends_at",
)
"""Exactly every field a recipient receives of a restriction summary (`RestrictionSummaryOut`
top-level fields, then `payload.lines`, `payload.effective_from`, `payload.ends_at`).
`payload.recipients` is always null for a recipient and is not listed. For a recipient,
`event_at` is `effective_from` at 00:00 UTC: the time the author entered is never shown."""


class _RecordOutBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(description="This version's id.")
    lineage_id: UUID = Field(description="Shared by every version of the record.")
    version: int = Field(ge=1)
    is_latest: bool = Field(description="True for the newest version of the lineage.")
    category: DataCategory = Field(description="Derived from `record_type`; never client-set.")
    status: RecordStatus
    athlete_id: UUID
    athlete_display_name: str
    team_id: UUID | None
    team_name: str | None
    event_at: dt.datetime
    author_display_name: str | None = Field(description="Null if that account is gone.")
    is_author: bool
    approved_by_display_name: str | None
    approved_at: dt.datetime | None
    archived_at: dt.datetime | None
    source: Source = Field(description="`reported` for human-written records.")
    confidence: float = Field(ge=0.0, le=1.0)
    created_at: dt.datetime
    updated_at: dt.datetime


class PracticeNoteOut(_RecordOutBase):
    record_type: Literal[RecordType.PRACTICE_NOTE]
    payload: PracticeNotePayload


class ClinicalNoteOut(_RecordOutBase):
    record_type: Literal[RecordType.CLINICAL_NOTE]
    payload: ClinicalNotePayload


class RestrictionSummaryOut(_RecordOutBase):
    record_type: Literal[RecordType.RESTRICTION_SUMMARY]
    payload: RestrictionSummaryPayloadOut


class NutritionNoteOut(_RecordOutBase):
    record_type: Literal[RecordType.NUTRITION_NOTE]
    payload: NutritionNotePayload


class PsychNoteOut(_RecordOutBase):
    """Returned only to the author and the subject athlete."""

    record_type: Literal[RecordType.PSYCH_NOTE]
    payload: PsychNotePayload


RecordOut = Annotated[
    PracticeNoteOut | ClinicalNoteOut | RestrictionSummaryOut | NutritionNoteOut | PsychNoteOut,
    Field(discriminator="record_type"),
]


class RecordListResponse(BaseModel):
    """Only records the caller may read; `total` counts only those (hidden types leak no
    counts)."""

    model_config = ConfigDict(extra="forbid")

    items: list[RecordOut] = Field(description="Newest `event_at` first.")
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class RecordVersionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[RecordOut] = Field(description="Newest version first.")


class ReceivedSummaryListResponse(BaseModel):
    """`GET /records/restriction-summaries/received`: summaries addressed to the caller that
    they may read right now (each item's `payload.recipients` is null)."""

    model_config = ConfigDict(extra="forbid")

    items: list[RestrictionSummaryOut] = Field(description="Soonest `ends_at` first.")


class RecipientOptionsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[RecipientOut] = Field(description="Display name order.")


class RestrictionSharePreview(BaseModel):
    """`GET /records/{id}/share-preview`: exactly what approving this summary draft shares, with
    whom, and until when, before the author confirms."""

    model_config = ConfigDict(extra="forbid")

    record_id: UUID
    version: int = Field(ge=1)
    athlete_display_name: str
    team_name: str | None
    recipients: list[RecipientOut]
    all_recipients_eligible: bool = Field(
        description=(
            "False when a named recipient no longer holds a live `restriction_summary` grant in "
            "this scope; approval is then refused until the draft is revised."
        )
    )
    fields_shown: list[SummaryField] = Field(
        description="What recipients will see (`SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS`)."
    )
    lines: list[str]
    effective_from: dt.date
    ends_at: dt.date


class RecordCapabilities(BaseModel):
    """`GET /records/capabilities`: what this server allows (drives hiding the editor)."""

    model_config = ConfigDict(extra="forbid")

    clinical_notes_enabled: bool = Field(
        description=(
            "False hides the clinical-note and (T2b) sport-psychology-note editors: creating, "
            "revising or approving either type is then `404`."
        )
    )
