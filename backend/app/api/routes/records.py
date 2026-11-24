"""The shared record (docs/API.md "Records (Phase 7b)").

Every handler depends on `AdultActor` (401, then `403 adults_only` for a caller under 18, before
the body is read) or, for writes, `VerifiedAdultActor` (then `403 email_not_verified`). The
service (`app.services.records`) decides everything else; anything the caller may not read is
a 404, the same answer as an unknown id. Static paths are declared before `/records/{id}` so
they are never read as an id.
"""

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Body, Query, Response

from app.api.deps import AdultActor, DbDep, NowDep, SettingsDep, VerifiedAdultActor
from app.api.errors import error_responses
from app.core.sharing import RecordType
from app.schemas.records import (
    ReceivedSummaryListResponse,
    RecipientOptionsResponse,
    RecordApproveRequest,
    RecordCapabilities,
    RecordCreate,
    RecordListResponse,
    RecordOut,
    RecordRevision,
    RecordStatus,
    RecordVersionListResponse,
    RestrictionSharePreview,
)
from app.services import records as records_service

router = APIRouter(prefix="/api/v1/records", tags=["records"])

READ = error_responses(401, 403, 404)
WRITE = error_responses(401, 403, 404, 409, 422)


@router.get("/capabilities", response_model=RecordCapabilities, responses=error_responses(401, 403))
def capabilities(actor: AdultActor, settings: SettingsDep) -> RecordCapabilities:
    """What this server allows: `clinical_notes_enabled` false hides the clinical-note and
    sport-psychology-note editors."""
    return records_service.capabilities(settings)


@router.get(
    "/restriction-summaries/received",
    response_model=ReceivedSummaryListResponse,
    responses=error_responses(401, 403),
)
def received_summaries(actor: AdultActor, db: DbDep, now: NowDep) -> ReceivedSummaryListResponse:
    """Restriction summaries addressed to the caller that they may read right now."""
    return records_service.received_summaries(db, actor, now)


@router.get(
    "/restriction-summaries/recipient-options",
    response_model=RecipientOptionsResponse,
    responses=READ,
)
def recipient_options(
    actor: AdultActor,
    db: DbDep,
    now: NowDep,
    athlete_id: uuid.UUID,
    team_id: uuid.UUID | None = None,
) -> RecipientOptionsResponse:
    """Who a restriction summary about this athlete in this scope can be addressed to."""
    return records_service.list_recipient_options(db, actor, athlete_id, team_id, now)


@router.post("", status_code=201, response_model=RecordOut, responses=WRITE)
def create_record(
    payload: Annotated[RecordCreate, Body()],
    actor: VerifiedAdultActor,
    db: DbDep,
    settings: SettingsDep,
    now: NowDep,
) -> Any:
    """A new record (version 1, draft). Author, approver, status, version, category,
    sensitivity, source and confidence are never client-set."""
    return records_service.create_record(db, actor, payload, settings, now)


@router.get("", response_model=RecordListResponse, responses=error_responses(401, 403, 404, 422))
def list_records(
    actor: AdultActor,
    db: DbDep,
    now: NowDep,
    athlete_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
    record_type: RecordType | None = None,
    status: RecordStatus | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RecordListResponse:
    """Readable records about one athlete (default: the caller), one per lineage: the list,
    timeline (`from` / `to`) and search (`q`)."""
    return records_service.list_records(
        db,
        actor,
        now,
        athlete_id=athlete_id,
        team_id=team_id,
        record_type=record_type,
        status=status,
        date_from=date_from,
        date_to=date_to,
        q=q,
        limit=limit,
        offset=offset,
    )


@router.get("/{record_id}", response_model=RecordOut, responses=READ)
def get_record(record_id: uuid.UUID, actor: AdultActor, db: DbDep, now: NowDep) -> Any:
    return records_service.get_record(db, actor, record_id, now)


@router.get("/{record_id}/versions", response_model=RecordVersionListResponse, responses=READ)
def list_versions(
    record_id: uuid.UUID, actor: AdultActor, db: DbDep, now: NowDep
) -> RecordVersionListResponse:
    return records_service.list_versions(db, actor, record_id, now)


@router.post("/{record_id}/revisions", status_code=201, response_model=RecordOut, responses=WRITE)
def revise_record(
    record_id: uuid.UUID,
    payload: Annotated[RecordRevision, Body()],
    actor: VerifiedAdultActor,
    db: DbDep,
    settings: SettingsDep,
    now: NowDep,
) -> Any:
    """Version n+1 as a draft (the lineage's author only)."""
    return records_service.revise_record(db, actor, record_id, payload, settings, now)


@router.get(
    "/{record_id}/share-preview",
    response_model=RestrictionSharePreview,
    responses=error_responses(401, 403, 404, 409),
)
def share_preview(
    record_id: uuid.UUID, actor: AdultActor, db: DbDep, now: NowDep
) -> RestrictionSharePreview:
    """Exactly what approving this summary draft shares, with whom and until when."""
    return records_service.share_preview(db, actor, record_id, now)


@router.post("/{record_id}/approve", response_model=RecordOut, responses=WRITE)
def approve_record(
    record_id: uuid.UUID,
    payload: RecordApproveRequest,
    actor: VerifiedAdultActor,
    db: DbDep,
    settings: SettingsDep,
    now: NowDep,
) -> Any:
    return records_service.approve_record(db, actor, record_id, payload, settings, now)


@router.post(
    "/{record_id}/archive", response_model=RecordOut, responses=error_responses(401, 403, 404, 409)
)
def archive_record(record_id: uuid.UUID, actor: VerifiedAdultActor, db: DbDep, now: NowDep) -> Any:
    return records_service.archive_record(db, actor, record_id, now)


@router.delete(
    "/{record_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 403, 404, 409),
)
def delete_draft(
    record_id: uuid.UUID, actor: VerifiedAdultActor, db: DbDep, now: NowDep
) -> Response:
    """Delete one of the caller's own drafts."""
    records_service.delete_draft(db, actor, record_id, now)
    return Response(status_code=204)


@router.delete(
    "/{record_id}/lineage",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 403, 404),
)
def delete_lineage(record_id: uuid.UUID, actor: AdultActor, db: DbDep, now: NowDep) -> Response:
    """P7-D15: the athlete deletes a record about them, every version, for everyone. Like
    account deletion, removing data about oneself never waits for email verification."""
    records_service.delete_lineage(db, actor, record_id, now)
    return Response(status_code=204)
