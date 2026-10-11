"""`/api/v1/vocabulary` (docs/API.md "Vocabulary", docs/DATA_MODEL.md "Phase 3").

Phrases are normalised like knowledge-base aliases, must map to a knowledge-base activity,
and are athlete-scoped (401 without a cookie, 404 for another athlete's entry). The phrase
itself is never logged.
"""

import logging
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.db.models import Athlete, VocabularyEntry
from app.knowledge.models import KnowledgeBase, normalize_alias
from app.schemas.vocabulary import VocabularyEntryIn
from app.services import vocabulary as vocabulary_service
from tests.conftest import VOCABULARY_URL, api_upsert_vocabulary, athlete_id_of

NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}
NOT_AUTHENTICATED = {
    "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
}
ENTRY_KEYS = {"id", "phrase_normalized", "canonical_id", "activity_name", "confirmed_at"}
T0 = datetime(2026, 10, 10, 8, 0, tzinfo=UTC)
T1 = datetime(2026, 10, 10, 9, 30, tzinfo=UTC)
SECRET_PHRASE = "XYZZY-8841 pickled kumquat drill"


def _count(db: Session) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(VocabularyEntry)) or 0)


# --- upsert -----------------------------------------------------------------------------------


def test_create_returns_201_with_the_normalised_phrase_and_kb_name(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.vocabulary.utcnow", lambda: T0)
    res = api_upsert_vocabulary(auth_client, "  X-Drill!  ", "tennis_side_to_side_drill")
    assert res.status_code == 201, res.text
    body = res.json()
    assert set(body) == ENTRY_KEYS
    assert uuid.UUID(body["id"])
    assert body["phrase_normalized"] == "x drill"
    assert body["canonical_id"] == "tennis_side_to_side_drill"
    assert body["activity_name"] == "Side-to-side groundstroke drill"
    assert body["confirmed_at"] == "2026-10-10T08:00:00Z"

    (row,) = db_session.scalars(select(VocabularyEntry)).all()
    assert str(row.athlete_id) == athlete_id_of(auth_client)
    assert row.phrase_normalized == "x drill"
    assert row.confirmed_at == T0


def test_same_normalised_phrase_updates_the_row_with_200(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ "X-Drill!" and "x drill" are one entry: the second POST replaces the mapping, refreshes
    `confirmed_at`, keeps the id and answers 200 instead of 201."""
    monkeypatch.setattr("app.services.vocabulary.utcnow", lambda: T0)
    first = api_upsert_vocabulary(auth_client, "X-Drill!", "tennis_side_to_side_drill").json()
    monkeypatch.setattr("app.services.vocabulary.utcnow", lambda: T1)
    res = api_upsert_vocabulary(auth_client, "x drill", "back_squat")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["id"] == first["id"]
    assert body["phrase_normalized"] == "x drill"
    assert body["canonical_id"] == "back_squat"
    assert body["activity_name"] == "Back squat"
    assert body["confirmed_at"] == "2026-10-10T09:30:00Z"
    assert _count(db_session) == 1
    assert auth_client.get(VOCABULARY_URL).json()["items"] == [body]


@pytest.mark.parametrize("phrase", ["X-Drill!", "x   DRILL", "x_drill", "X.drill", "(x) drill"])
def test_normalisation_matches_the_kb_alias_rule(auth_client: TestClient, phrase: str) -> None:
    res = api_upsert_vocabulary(auth_client, phrase, "back_squat")
    assert res.status_code == 201, res.text
    assert res.json()["phrase_normalized"] == normalize_alias(phrase) == "x drill"
    assert vocabulary_service.normalize_phrase is normalize_alias


def test_unknown_canonical_id_is_422_and_stores_nothing(
    auth_client: TestClient, db_session: Session
) -> None:
    res = api_upsert_vocabulary(auth_client, "my drill", "not_an_activity")
    assert res.status_code == 422, res.text
    assert res.json()["detail"]["code"] == "unknown_activity"
    assert _count(db_session) == 0
    # An id in the right shape but unknown is the business error; a malformed id is a
    # request-validation error (`CanonicalId` pattern), both 422 and nothing stored.
    res = api_upsert_vocabulary(auth_client, "my drill", "Not Valid")
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)
    assert _count(db_session) == 0


@pytest.mark.parametrize("phrase", ["", "   ", "!!!", "---", "\u00a0\u00a0"])
def test_empty_or_symbol_only_phrase_is_422(
    auth_client: TestClient, db_session: Session, phrase: str
) -> None:
    res = api_upsert_vocabulary(auth_client, phrase, "back_squat")
    assert res.status_code == 422, res.text
    detail = res.json()["detail"]
    assert isinstance(detail, list)
    assert detail[0]["loc"] == ["body", "phrase"]
    assert all(set(entry) == {"loc", "msg", "type"} for entry in detail)
    assert _count(db_session) == 0


def test_service_rejects_a_phrase_that_normalises_to_nothing(
    db_session: Session, kb: KnowledgeBase
) -> None:
    """The DTO catches it first; the service still refuses (422 `invalid_phrase`) when called
    with a model that bypassed validation."""
    athlete = Athlete(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        display_name="A",
        date_of_birth=datetime(2000, 1, 1, tzinfo=UTC).date(),
        is_minor=False,
        primary_sport="tennis",
        timezone="UTC",
        units="metric",
    )
    payload = VocabularyEntryIn.model_construct(phrase="!!!", canonical_id="back_squat")
    with pytest.raises(ApiError) as excinfo:
        vocabulary_service.upsert(db_session, athlete, payload, kb)
    assert excinfo.value.status_code == 422
    assert excinfo.value.code == "invalid_phrase"


@pytest.mark.parametrize(
    "phrase",
    ["the usual", "Same as last time!", "same as usual", "the usual tennis session"],
)
def test_a_repeat_phrase_is_reserved_and_not_saved(
    auth_client: TestClient, db_session: Session, phrase: str
) -> None:
    """The parse service tries the repeat path before the vocabulary path, so a phrase that
    `detect_repeat` recognises could never be used: 422 `reserved_phrase`, nothing stored."""
    res = api_upsert_vocabulary(auth_client, phrase, "tennis_side_to_side_drill")
    assert res.status_code == 422, res.text
    assert res.json() == {
        "detail": {
            "code": "reserved_phrase",
            "message": "That phrase is used for repeating a session, so it can't be saved.",
        }
    }
    assert _count(db_session) == 0


def test_a_phrase_that_only_contains_a_repeat_word_is_allowed(auth_client: TestClient) -> None:
    """Only whole repeat phrases are reserved; "usual drill" is an ordinary phrase."""
    res = api_upsert_vocabulary(auth_client, "my usual drill warmup", "tennis_side_to_side_drill")
    assert res.status_code == 201, res.text


def test_phrase_longer_than_120_is_422_and_120_is_accepted(auth_client: TestClient) -> None:
    assert api_upsert_vocabulary(auth_client, "a" * 121, "back_squat").status_code == 422
    res = api_upsert_vocabulary(auth_client, "a" * 120, "back_squat")
    assert res.status_code == 201, res.text
    assert res.json()["phrase_normalized"] == "a" * 120


def test_a_phrase_equal_to_a_kb_alias_is_allowed(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    """Confirming an alias the knowledge base already knows is fine: it just confirms it."""
    definition = kb.activities["back_squat"]
    res = api_upsert_vocabulary(auth_client, definition.name, "back_squat")
    assert res.status_code == 201, res.text
    assert res.json()["phrase_normalized"] == normalize_alias(definition.name)


def test_unknown_body_keys_are_422(auth_client: TestClient) -> None:
    res = auth_client.post(
        VOCABULARY_URL, json={"phrase": "x", "canonical_id": "back_squat", "extra": 1}
    )
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)


# --- list / delete -----------------------------------------------------------------------------


def test_list_is_sorted_by_phrase_and_carries_kb_names_and_version(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    assert auth_client.get(VOCABULARY_URL).json() == {"items": [], "kb_version": kb.version}
    for phrase, canonical_id in (
        ("Zig zag", "tennis_side_to_side_drill"),
        ("alpha", "back_squat"),
        ("Mid drill", "tennis_side_to_side_drill"),
    ):
        assert api_upsert_vocabulary(auth_client, phrase, canonical_id).status_code == 201
    body = auth_client.get(VOCABULARY_URL).json()
    assert body["kb_version"] == kb.version
    assert [item["phrase_normalized"] for item in body["items"]] == [
        "alpha",
        "mid drill",
        "zig zag",
    ]
    assert [item["activity_name"] for item in body["items"]] == [
        "Back squat",
        "Side-to-side groundstroke drill",
        "Side-to-side groundstroke drill",
    ]
    assert all(set(item) == ENTRY_KEYS for item in body["items"])


def test_delete_is_204_then_404(auth_client: TestClient, db_session: Session) -> None:
    created = api_upsert_vocabulary(auth_client, "x drill", "back_squat").json()
    res = auth_client.delete(f"{VOCABULARY_URL}/{created['id']}")
    assert res.status_code == 204
    assert res.content == b""
    assert _count(db_session) == 0
    assert auth_client.get(VOCABULARY_URL).json()["items"] == []
    res = auth_client.delete(f"{VOCABULARY_URL}/{created['id']}")
    assert res.status_code == 404
    assert res.json() == NOT_FOUND


def test_delete_unknown_or_malformed_id(auth_client: TestClient) -> None:
    assert auth_client.delete(f"{VOCABULARY_URL}/{uuid.uuid4()}").status_code == 404
    res = auth_client.delete(f"{VOCABULARY_URL}/not-a-uuid")
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)


# --- authorization -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", VOCABULARY_URL, None),
        ("POST", VOCABULARY_URL, {"phrase": "x drill", "canonical_id": "back_squat"}),
        ("POST", VOCABULARY_URL, {"phrase": "", "canonical_id": "nope"}),  # 401 before 422
        ("DELETE", f"{VOCABULARY_URL}/{uuid.UUID(int=1)}", None),
        ("DELETE", f"{VOCABULARY_URL}/not-a-uuid", None),  # 401 before 422
    ],
)
def test_401_without_cookie(
    client: TestClient, method: str, path: str, body: dict[str, str] | None
) -> None:
    res = client.request(method, path, json=body)
    assert res.status_code == 401, res.text
    assert res.json() == NOT_AUTHENTICATED


def test_entries_are_scoped_to_the_owner(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    """Another athlete cannot see, update or delete an entry; the same phrase confirmed by two
    athletes is two independent rows."""
    mine = api_upsert_vocabulary(auth_client, "x drill", "back_squat").json()
    assert other_client.get(VOCABULARY_URL).json()["items"] == []

    res = other_client.delete(f"{VOCABULARY_URL}/{mine['id']}")
    assert res.status_code == 404
    assert res.json() == NOT_FOUND
    assert _count(db_session) == 1

    theirs = api_upsert_vocabulary(other_client, "X Drill", "tennis_side_to_side_drill")
    assert theirs.status_code == 201  # created, not an update of mine
    assert theirs.json()["id"] != mine["id"]
    assert _count(db_session) == 2
    assert auth_client.get(VOCABULARY_URL).json()["items"] == [mine]
    assert [i["canonical_id"] for i in other_client.get(VOCABULARY_URL).json()["items"]] == [
        "tennis_side_to_side_drill"
    ]


# --- helper for the parse service (Phase 3 T4) --------------------------------------------------


def test_load_vocabulary_returns_sorted_pairs_for_the_athlete_only(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    for phrase, canonical_id in (
        ("zig zag", "back_squat"),
        ("Alpha!", "tennis_side_to_side_drill"),
    ):
        assert api_upsert_vocabulary(auth_client, phrase, canonical_id).status_code == 201
    assert api_upsert_vocabulary(other_client, "beta", "back_squat").status_code == 201
    athlete = db_session.get(Athlete, uuid.UUID(athlete_id_of(auth_client)))
    assert athlete is not None
    assert vocabulary_service.load_vocabulary(db_session, athlete) == [
        ("alpha", "tennis_side_to_side_drill"),
        ("zig zag", "back_squat"),
    ]
    other = db_session.get(Athlete, uuid.UUID(athlete_id_of(other_client)))
    assert other is not None
    assert vocabulary_service.load_vocabulary(db_session, other) == [("beta", "back_squat")]


# --- logging -----------------------------------------------------------------------------------


def test_logs_never_contain_the_phrase(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        created = api_upsert_vocabulary(auth_client, SECRET_PHRASE, "back_squat")
        assert created.status_code == 201
        assert api_upsert_vocabulary(auth_client, SECRET_PHRASE, "back_squat").status_code == 200
        assert auth_client.get(VOCABULARY_URL).status_code == 200
        assert auth_client.delete(f"{VOCABULARY_URL}/{created.json()['id']}").status_code == 204
        assert api_upsert_vocabulary(auth_client, "!!!", "back_squat").status_code == 422
        assert api_upsert_vocabulary(auth_client, SECRET_PHRASE, "nope_x").status_code == 422
    assert any("vocabulary entry created" in r.getMessage() for r in caplog.records)
    assert any("vocabulary entry updated" in r.getMessage() for r in caplog.records)
    assert any("vocabulary entry deleted" in r.getMessage() for r in caplog.records)
    assert "kumquat" not in caplog.text
    assert normalize_alias(SECRET_PHRASE) not in caplog.text
    assert "XYZZY" not in caplog.text
