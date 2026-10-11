"""History retrieval for the parser (docs/API.md "POST /sessions/parse", Phase 3).

Two deterministic lookups over the calling athlete's own saved sessions; no model call, and
every query is filtered by the athlete's id:

- `recent_matching`: the athlete's activities from the last `RECENT_WINDOW_DAYS` days that the
  text refers to (a confirmed phrase found in the text, a knowledge-base alias / name / id
  spelled by 1-3 consecutive words of the text, or an earlier `name_raw` spelled the same way),
  newest first, at most `RECENT_LIMIT`. The parser renders them as facts for "same squats as
  last week but 5 kg heavier".
- `replay_session`: the saved session a repeat phrase ("same as last time", "same as
  yesterday", "the usual") refers to, as a draft with the same sport, activities and
  quantities; `parse_text` returns it without calling the model.

Log lines carry ids and counts only, never the athlete's text or activity names.
"""

import logging
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Activity, Athlete, TrainingSession
from app.knowledge.models import KnowledgeBase, normalize_alias
from app.parser.context import RecentActivity, VocabularyEntry
from app.parser.vocabulary import RepeatIntent, find_phrases
from app.schemas.common import Sport
from app.schemas.parsed_session import ParsedSession

logger = logging.getLogger(__name__)

RECENT_WINDOW_DAYS = 60
"""`recent_matching` looks at sessions dated `today - 60 .. today` (inclusive)."""
RECENT_LIMIT = 10
"""At most this many recent activities go to the model."""
MAX_WINDOW_WORDS = 3
"""Word windows of 1..3 consecutive words are looked up in the knowledge base."""
MIN_NAME_CHARS = 3
"""A normalised `name_raw` shorter than this never matches by name (avoids "a", "x")."""
REPLAY_ASSUMPTION = "Copied from your session on {date}"


# --- recent matching activities ----------------------------------------------------------------


def _word_windows(normalised: str) -> set[str]:
    words = normalised.split()
    return {
        " ".join(words[i : i + size])
        for size in range(1, MAX_WINDOW_WORDS + 1)
        for i in range(len(words) - size + 1)
    }


def referenced_ids(text: str, vocabulary: Sequence[VocabularyEntry], kb: KnowledgeBase) -> set[str]:
    """Knowledge-base ids the text names: confirmed phrases found in it, plus every 1-3 word
    window that is a KB id, name or alias (`kb.resolve`)."""
    ids = {
        m.canonical_id for m in find_phrases(text, vocabulary) if m.canonical_id in kb.activities
    }
    for window in _word_windows(normalize_alias(text)):
        activity = kb.resolve(window)
        if activity is not None:
            ids.add(activity.id)
    return ids


def _to_recent(activity: Activity, session_date: date) -> RecentActivity:
    return RecentActivity(
        name_raw=activity.name_raw,
        session_date=session_date,
        canonical_id=activity.canonical_id,
        sets=activity.sets,
        reps=activity.reps,
        load_kg=activity.load_kg,
        duration_min=activity.duration_min,
        count=activity.count,
        count_unit=activity.count_unit,
        intensity=activity.intensity,
        rpe=activity.rpe,
    )


def recent_matching(
    db: Session,
    athlete: Athlete,
    text: str,
    kb: KnowledgeBase,
    today: date,
    vocabulary: Sequence[VocabularyEntry] = (),
) -> list[RecentActivity]:
    """The athlete's activities dated `today - 60 .. today` that `text` refers to.

    An activity matches when its `canonical_id` is in `referenced_ids(text, vocabulary, kb)`
    or its normalised `name_raw` (>= 3 characters) equals a 1-3 word window of the text.
    Newest session first (then the later-created session, then activity position); at most
    `RECENT_LIMIT`.
    """
    ids = referenced_ids(text, vocabulary, kb)
    windows = _word_windows(normalize_alias(text))
    rows = db.execute(
        select(Activity, TrainingSession.session_date)
        .join(TrainingSession, Activity.session_id == TrainingSession.id)
        .where(
            TrainingSession.athlete_id == athlete.id,
            TrainingSession.session_date >= today - timedelta(days=RECENT_WINDOW_DAYS),
            TrainingSession.session_date <= today,
        )
        .order_by(
            TrainingSession.session_date.desc(),
            TrainingSession.created_at.desc(),
            TrainingSession.id,
            Activity.position,
        )
    ).all()
    found: list[RecentActivity] = []
    for activity, session_date in rows:
        name = normalize_alias(activity.name_raw)
        by_id = activity.canonical_id is not None and activity.canonical_id in ids
        by_name = len(name) >= MIN_NAME_CHARS and name in windows
        if by_id or by_name:
            found.append(_to_recent(activity, session_date))
            if len(found) >= RECENT_LIMIT:
                break
    logger.info(
        "history recent_matching athlete_id=%s scanned=%d matched=%d ids=%d",
        athlete.id,
        len(rows),
        len(found),
        len(ids),
    )
    return found


# --- repeat replay ---------------------------------------------------------------------------


def _sessions_query(athlete: Athlete) -> Select[TrainingSession]:
    return (
        select(TrainingSession)
        .where(TrainingSession.athlete_id == athlete.id)
        .options(selectinload(TrainingSession.activities))
        .order_by(
            TrainingSession.session_date.desc(),
            TrainingSession.created_at.desc(),
            TrainingSession.id,
        )
        .limit(1)
    )


def find_replay_source(
    db: Session, athlete: Athlete, intent: RepeatIntent, today: date
) -> TrainingSession | None:
    """The saved session a repeat phrase refers to, or None.

    - `last_session`: the most recent session dated on or before `today` (of `intent.sport`
      when one was named);
    - `yesterday`: the most recent session dated `today - 1` (of `intent.sport` if named);
    - `usual`: the most recent session of `intent.sport`, else of the athlete's primary sport.

    "Most recent" = latest `session_date`, then the later-created row.
    """
    query = _sessions_query(athlete).where(TrainingSession.session_date <= today)
    sport: Sport | None = intent.sport
    if intent.kind == "yesterday":
        query = query.where(TrainingSession.session_date == today - timedelta(days=1))
    elif intent.kind == "usual" and sport is None:
        sport = Sport(athlete.primary_sport)
    if sport is not None:
        query = query.where(TrainingSession.sport == sport.value)
    return db.scalar(query)


def _replay_activity(activity: Activity, kb: KnowledgeBase, note: str) -> dict[str, Any]:
    canonical_id = activity.canonical_id
    if canonical_id is not None and canonical_id not in kb.activities:
        canonical_id = None  # mapped against an older knowledge base: the athlete re-maps it
    return {
        "name_raw": activity.name_raw,
        "canonical_id": canonical_id,
        "kind": activity.kind,
        "duration_min": activity.duration_min,
        "sets": activity.sets,
        "reps": activity.reps,
        "load_kg": activity.load_kg,
        "count": activity.count,
        "count_unit": activity.count_unit,
        "intensity": activity.intensity,
        "side": activity.side,
        "confidence": activity.confidence,
        "source": activity.source,
        "assumptions": [note],
    }


def replay_draft(session: TrainingSession, kb: KnowledgeBase) -> ParsedSession | None:
    """`session` as a new draft: same sport, duration, surface, activities and quantities.

    Not copied: the date (the caller sets it), `notes`, and how it felt (`session_rpe` and each
    activity's `rpe`), which the athlete reports for the new session. Each activity's
    assumptions become just "Copied from your session on <date>". None if the stored rows no
    longer validate as a `ParsedSession`.
    """
    note = REPLAY_ASSUMPTION.format(date=session.session_date.isoformat())
    data: dict[str, Any] = {
        "sport": session.sport,
        "session_date": None,
        "duration_min": session.duration_min,
        "session_rpe": None,
        "surface": session.surface,
        "activities": [_replay_activity(a, kb, note) for a in session.activities],
        "clarification": None,
        "overall_confidence": session.overall_confidence,
        "notes": None,
    }
    try:
        return ParsedSession.model_validate(data)
    except ValidationError:
        return None


def replay_session(
    db: Session, athlete: Athlete, intent: RepeatIntent, today: date, kb: KnowledgeBase
) -> ParsedSession | None:
    """The draft for a repeat phrase (`find_replay_source` + `replay_draft`), or None when
    there is nothing to replay (the caller then takes the LLM path)."""
    source = find_replay_source(db, athlete, intent, today)
    draft = replay_draft(source, kb) if source is not None else None
    logger.info(
        "history replay athlete_id=%s kind=%s sport=%s source_session_id=%s replayed=%d",
        athlete.id,
        intent.kind,
        intent.sport.value if intent.sport is not None else None,
        source.id if source is not None else None,
        int(draft is not None),
    )
    return draft
