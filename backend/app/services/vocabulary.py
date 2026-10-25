"""Personal vocabulary (docs/API.md "Vocabulary", docs/DATA_MODEL.md "Phase 3").

A confirmed phrase maps the athlete's own words to one knowledge-base activity. Phrases are
normalised exactly like knowledge-base aliases (`normalize_phrase` is
`app.knowledge.models.normalize_alias`), so a later log whose normalised text equals a stored
phrase can skip the LLM (Phase 3 T4 reads `load_vocabulary`). Every query is filtered by the
calling athlete's id; another athlete's entry is a 404, never a 403. Log lines carry ids and
counts only, never the phrase.
"""

import logging
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import errors
from app.core.sport_capabilities import athlete_sports
from app.db.base import utcnow
from app.db.models import Athlete, VocabularyEntry
from app.knowledge.models import KnowledgeBase, normalize_alias
from app.parser.vocabulary import detect_repeat
from app.schemas.common import Sport
from app.schemas.vocabulary import VocabularyEntryIn, VocabularyEntryOut, VocabularyListResponse

logger = logging.getLogger(__name__)

normalize_phrase = normalize_alias
"""The one normalisation for vocabulary phrases: lowercase, letters and digits only, single
spaces. It is the knowledge base's alias normalisation so a phrase that equals a KB alias
simply confirms it, and the parse-time lookup can normalise the log text the same way."""


def activity_name(kb: KnowledgeBase, canonical_id: str) -> str:
    """The KB display name of `canonical_id`, or the id itself if the KB no longer has it
    (an entry confirmed against an older KB stays visible so the athlete can delete it)."""
    definition = kb.activities.get(canonical_id)
    return definition.name if definition is not None else canonical_id


def to_out(entry: VocabularyEntry, kb: KnowledgeBase) -> VocabularyEntryOut:
    return VocabularyEntryOut(
        id=entry.id,
        phrase_normalized=entry.phrase_normalized,
        canonical_id=entry.canonical_id,
        activity_name=activity_name(kb, entry.canonical_id),
        confirmed_at=entry.confirmed_at,
    )


def _owned(db: Session, athlete: Athlete, phrase_normalized: str) -> VocabularyEntry | None:
    return db.scalar(
        select(VocabularyEntry).where(
            VocabularyEntry.athlete_id == athlete.id,
            VocabularyEntry.phrase_normalized == phrase_normalized,
        )
    )


def upsert(
    db: Session,
    athlete: Athlete,
    payload: VocabularyEntryIn,
    kb: KnowledgeBase,
    *,
    now: datetime | None = None,
) -> tuple[VocabularyEntryOut, bool]:
    """Create or update the athlete's entry for the normalised phrase.

    Returns the entry and whether it was created (`True`, the route answers 201) or an
    existing row for the same normalised phrase was updated (`False`, 200). `canonical_id`
    must be a knowledge-base activity (422 `unknown_activity`); a phrase that normalises to
    nothing is a 422 `invalid_phrase` (the DTO rejects it first). A phrase that
    `detect_repeat` recognises ("the usual", "same as last time") is a 422 `reserved_phrase`:
    the parse service tries the repeat path before the vocabulary path, so such an entry could
    never be used. `confirmed_at` is set to `now` on both paths: an upsert is a re-confirmation.
    """
    if payload.canonical_id not in kb.activities:
        raise errors.unknown_activity()
    phrase = normalize_phrase(payload.phrase)
    if not phrase:
        raise errors.invalid_phrase()
    # Same sport list as the parse path, so an ambiguous word ("football" for a soccer athlete)
    # is reserved here exactly when the repeat path would claim it at parse time.
    sports = athlete_sports(
        Sport(athlete.primary_sport), [Sport(s) for s in athlete.secondary_sports]
    )
    if detect_repeat(phrase, sports=sports) is not None:
        raise errors.reserved_phrase()
    timestamp = now if now is not None else utcnow()

    existing = _owned(db, athlete, phrase)
    if existing is None:
        entry = VocabularyEntry(
            athlete_id=athlete.id,
            phrase_normalized=phrase,
            canonical_id=payload.canonical_id,
            confirmed_at=timestamp,
        )
        db.add(entry)
        try:
            db.commit()
        except IntegrityError:
            # Lost a race on the unique (athlete_id, phrase_normalized): treat as an update.
            db.rollback()
            existing = _owned(db, athlete, phrase)
            if existing is None:  # pragma: no cover - the row that won the race is gone again
                raise
        else:
            logger.info("vocabulary entry created athlete_id=%s entry_id=%s", athlete.id, entry.id)
            return to_out(entry, kb), True

    existing.canonical_id = payload.canonical_id
    existing.confirmed_at = timestamp
    existing.updated_at = timestamp
    db.commit()
    logger.info("vocabulary entry updated athlete_id=%s entry_id=%s", athlete.id, existing.id)
    return to_out(existing, kb), False


def _entries(db: Session, athlete: Athlete) -> list[VocabularyEntry]:
    return list(
        db.scalars(
            select(VocabularyEntry)
            .where(VocabularyEntry.athlete_id == athlete.id)
            .order_by(VocabularyEntry.phrase_normalized, VocabularyEntry.id)
        ).all()
    )


def list_entries(db: Session, athlete: Athlete, kb: KnowledgeBase) -> VocabularyListResponse:
    """The athlete's entries sorted by normalised phrase, with the KB activity names."""
    entries = _entries(db, athlete)
    logger.info("vocabulary listed athlete_id=%s entries=%d", athlete.id, len(entries))
    return VocabularyListResponse(
        items=[to_out(entry, kb) for entry in entries], kb_version=kb.version
    )


def delete_entry(db: Session, athlete: Athlete, entry_id: uuid.UUID) -> None:
    """Delete one owned entry; unknown or not owned -> 404."""
    entry = db.scalar(
        select(VocabularyEntry).where(
            VocabularyEntry.id == entry_id, VocabularyEntry.athlete_id == athlete.id
        )
    )
    if entry is None:
        raise errors.not_found()
    db.delete(entry)
    db.commit()
    logger.info("vocabulary entry deleted athlete_id=%s entry_id=%s", athlete.id, entry_id)


def load_vocabulary(db: Session, athlete: Athlete) -> list[tuple[str, str]]:
    """`(phrase_normalized, canonical_id)` pairs of the athlete, sorted by phrase.

    The parse service (Phase 3 T4) feeds these to `app.parser.vocabulary`: an exact match of
    the normalised log text resolves without an LLM call, and phrases found inside longer
    text are enforced after validation.
    """
    return [(entry.phrase_normalized, entry.canonical_id) for entry in _entries(db, athlete)]
