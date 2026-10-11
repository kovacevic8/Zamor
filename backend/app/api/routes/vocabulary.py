"""Personal-vocabulary endpoints (docs/API.md "Vocabulary").

Every handler depends on `CurrentAthlete` first, so an unauthenticated call is a 401 before
any validation or service runs; the service filters every query by that athlete, and another
athlete's entry is a 404, never a 403.
"""

import uuid

from fastapi import APIRouter, Response

from app.api.deps import CurrentAthlete, DbDep, KnowledgeBaseDep
from app.api.errors import error_responses
from app.schemas.vocabulary import VocabularyEntryIn, VocabularyEntryOut, VocabularyListResponse
from app.services import vocabulary as vocabulary_service

router = APIRouter(prefix="/api/v1/vocabulary", tags=["vocabulary"])


@router.get("", response_model=VocabularyListResponse, responses=error_responses(401))
def list_vocabulary(
    athlete: CurrentAthlete, db: DbDep, kb: KnowledgeBaseDep
) -> VocabularyListResponse:
    """The athlete's confirmed phrases, sorted by normalised phrase, with the activity names."""
    return vocabulary_service.list_entries(db, athlete, kb)


@router.post(
    "",
    status_code=201,
    response_model=VocabularyEntryOut,
    responses={
        200: {
            "model": VocabularyEntryOut,
            "description": "An entry for the same normalised phrase existed and was updated.",
        },
        **error_responses(401, 422),
    },
)
def upsert_vocabulary(
    payload: VocabularyEntryIn,
    response: Response,
    athlete: CurrentAthlete,
    db: DbDep,
    kb: KnowledgeBaseDep,
) -> VocabularyEntryOut:
    """Confirm a phrase -> activity mapping. 201 when created, 200 when the athlete already had
    the (normalised) phrase and its mapping was replaced."""
    entry, created = vocabulary_service.upsert(db, athlete, payload, kb)
    if not created:
        response.status_code = 200
    return entry


@router.delete(
    "/{entry_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_vocabulary(entry_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Forget one phrase. Unknown or not owned -> 404."""
    vocabulary_service.delete_entry(db, athlete, entry_id)
