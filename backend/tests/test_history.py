"""History retrieval for the parser (Phase 3 T4, AC3.2): `recent_matching` window, limit,
order, matching rules and owner scoping; `replay_session` filters for repeat phrases."""

import uuid
from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import Athlete
from app.knowledge.models import KnowledgeBase
from app.parser.context import VocabularyEntry
from app.parser.vocabulary import RepeatIntent
from app.schemas.common import Sport
from app.services import history
from tests.conftest import api_create_session, athlete_id_of, make_activity

TODAY = date(2026, 10, 10)
SQUAT: dict[str, Any] = {
    "name_raw": "back squat",
    "canonical_id": "back_squat",
    "kind": "strength",
    "duration_min": None,
    "intensity": None,
    "sets": 5,
    "reps": 5,
    "load_kg": 120,
}
TEXT = "same squats as last week but 5 kg heavier"


def _athlete(db: Session, client: TestClient) -> Athlete:
    athlete = db.get(Athlete, uuid.UUID(athlete_id_of(client)))
    assert athlete is not None
    return athlete


def _save(client: TestClient, day: date, sport: str = "tennis", **activity: Any) -> str:
    body = api_create_session(
        client, activities=[make_activity(**activity)], sport=sport, session_date=day.isoformat()
    )
    return str(body["id"])


# --- recent_matching ---------------------------------------------------------------------------


def test_recent_matching_window_is_the_last_60_days_including_today(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    for days_ago, load in ((61, 100), (60, 110), (0, 130), (-1, 140)):
        _save(
            auth_client, TODAY - timedelta(days=days_ago), "strength", **{**SQUAT, "load_kg": load}
        )
    found = history.recent_matching(db_session, _athlete(db_session, auth_client), TEXT, kb, TODAY)
    assert [(a.session_date, a.load_kg) for a in found] == [
        (TODAY, 130),
        (TODAY - timedelta(days=60), 110),
    ]
    assert found[0].canonical_id == "back_squat" and (found[0].sets, found[0].reps) == (5, 5)


def test_recent_matching_is_newest_first_and_capped_at_10(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    for i in range(12):
        _save(auth_client, TODAY - timedelta(days=i), "strength", **{**SQUAT, "load_kg": 100 + i})
    found = history.recent_matching(db_session, _athlete(db_session, auth_client), TEXT, kb, TODAY)
    assert len(found) == history.RECENT_LIMIT == 10
    assert [a.load_kg for a in found] == [100 + i for i in range(10)]


def test_recent_matching_skips_unrelated_activities(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    _save(auth_client, TODAY - timedelta(days=3))  # side to side hitting
    _save(auth_client, TODAY - timedelta(days=2), "strength", **SQUAT)
    found = history.recent_matching(db_session, _athlete(db_session, auth_client), TEXT, kb, TODAY)
    assert [a.canonical_id for a in found] == ["back_squat"]


def test_recent_matching_by_normalised_name(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    _save(
        auth_client,
        TODAY - timedelta(days=5),
        name_raw="Monster-walks",
        canonical_id=None,
        kind="other",
    )
    found = history.recent_matching(
        db_session, _athlete(db_session, auth_client), "same monster walks as last time", kb, TODAY
    )
    assert [a.name_raw for a in found] == ["Monster-walks"]
    assert found[0].canonical_id is None


def test_recent_matching_by_confirmed_phrase(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    _save(auth_client, TODAY - timedelta(days=5))  # tennis_side_to_side_drill
    athlete = _athlete(db_session, auth_client)
    text = "same spanish drill as last week but longer"
    assert history.recent_matching(db_session, athlete, text, kb, TODAY) == []
    vocabulary = [VocabularyEntry(phrase="spanish drill", canonical_id="tennis_side_to_side_drill")]
    found = history.recent_matching(db_session, athlete, text, kb, TODAY, vocabulary)
    assert [a.canonical_id for a in found] == ["tennis_side_to_side_drill"]


def test_recent_matching_is_scoped_to_the_athlete(
    auth_client: TestClient, other_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    _save(other_client, TODAY - timedelta(days=1), "strength", **SQUAT)
    found = history.recent_matching(db_session, _athlete(db_session, auth_client), TEXT, kb, TODAY)
    assert found == []


# --- replay_session ----------------------------------------------------------------------------


def test_replay_last_session_is_the_most_recent_up_to_today(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    _save(auth_client, TODAY - timedelta(days=4), duration_min=10)
    _save(auth_client, TODAY - timedelta(days=2), duration_min=20)
    _save(auth_client, TODAY + timedelta(days=1), duration_min=30)  # future: ignored
    draft = history.replay_session(
        db_session, _athlete(db_session, auth_client), RepeatIntent("last_session"), TODAY, kb
    )
    assert draft is not None
    assert draft.activities[0].duration_min == 20
    assert draft.session_date is None and draft.notes is None and draft.clarification is None
    day = (TODAY - timedelta(days=2)).isoformat()
    assert draft.activities[0].assumptions == [f"Copied from your session on {day}"]


def test_replay_filters_by_sport(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    _save(auth_client, TODAY - timedelta(days=4), "strength", **SQUAT)
    _save(auth_client, TODAY - timedelta(days=1))
    athlete = _athlete(db_session, auth_client)
    draft = history.replay_session(
        db_session, athlete, RepeatIntent("last_session", Sport.STRENGTH), TODAY, kb
    )
    assert draft is not None and draft.sport == Sport.STRENGTH
    assert draft.activities[0].load_kg == 120
    assert (
        history.replay_session(
            db_session, athlete, RepeatIntent("last_session", Sport.RUNNING), TODAY, kb
        )
        is None
    )


def test_replay_yesterday_needs_a_session_dated_yesterday(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    athlete = _athlete(db_session, auth_client)
    _save(auth_client, TODAY - timedelta(days=2))
    assert history.replay_session(db_session, athlete, RepeatIntent("yesterday"), TODAY, kb) is None
    _save(auth_client, TODAY - timedelta(days=1), duration_min=25)
    _save(auth_client, TODAY, duration_min=35)
    draft = history.replay_session(db_session, athlete, RepeatIntent("yesterday"), TODAY, kb)
    assert draft is not None and draft.activities[0].duration_min == 25


def test_replay_usual_defaults_to_the_primary_sport(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    athlete = _athlete(db_session, auth_client)
    assert athlete.primary_sport == "tennis"
    _save(auth_client, TODAY - timedelta(days=3), duration_min=45)
    _save(auth_client, TODAY - timedelta(days=1), "strength", **SQUAT)
    draft = history.replay_session(db_session, athlete, RepeatIntent("usual"), TODAY, kb)
    assert draft is not None and draft.sport == Sport.TENNIS
    assert draft.activities[0].duration_min == 45
    draft = history.replay_session(
        db_session, athlete, RepeatIntent("usual", Sport.STRENGTH), TODAY, kb
    )
    assert draft is not None and draft.sport == Sport.STRENGTH


def test_replay_with_nothing_to_replay_is_none(
    auth_client: TestClient, other_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    _save(other_client, TODAY - timedelta(days=1))  # someone else's session never replays
    athlete = _athlete(db_session, auth_client)
    for kind in ("last_session", "yesterday", "usual"):
        assert history.replay_session(db_session, athlete, RepeatIntent(kind), TODAY, kb) is None  # type: ignore[arg-type]
