"""Static safety notes (docs/API.md "Safety notes", docs/SAFETY_AND_LANGUAGE.md "Static safety
notes"). Two fixed texts, the same for everyone; auth-required like every `/api/v1` resource.
Nothing here reads or writes athlete data."""

from fastapi import APIRouter

from app.api.deps import CurrentAthlete
from app.api.errors import error_responses
from app.safety.notes import SAFETY_NOTE_SHOWN_WHEN, SAFETY_NOTE_TITLES, SAFETY_NOTES
from app.schemas.safety_notes import SafetyNoteOut, SafetyNotesResponse

router = APIRouter(prefix="/api/v1/safety-info", tags=["safety-info"])


@router.get("", response_model=SafetyNotesResponse, responses=error_responses(401))
def list_safety_notes(_athlete: CurrentAthlete) -> SafetyNotesResponse:
    """The two fixed safety notes, in display order. The text is the same for every athlete
    and is not chosen from anything the athlete logged."""
    return SafetyNotesResponse(
        items=[
            SafetyNoteOut.model_validate(
                {
                    "id": note_id,
                    "title": SAFETY_NOTE_TITLES[note_id],
                    "text": text,
                    "shown_when": SAFETY_NOTE_SHOWN_WHEN[note_id],
                }
            )
            for note_id, text in SAFETY_NOTES.items()
        ]
    )
