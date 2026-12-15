"""`/api/v1/illness-log` (health log, package H5; docs/API.md "Illness notes").

A note is the symptoms the athlete ticked on one day, whether they trained and an optional
private note: symptoms present, never a cause. The fixed sentence is shown when `fever`,
`chest_symptoms` or `breathless_at_rest` is ticked, with the tick as the reason. Owner-only:
401 without a cookie, 404 for another athlete's note, and no shared route reads the table.
"""

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.sharing import CATEGORY_OF_TABLE, OWNER_ONLY_TABLES
from app.db.models import IllnessNote
from app.safety.language import find_violations
from app.schemas.illness import ILLNESS_SYMPTOMS, SYMPTOM_LABELS, TRAINED_LABELS
from app.services import illness as illness_service
from app.services.soreness import GUIDANCE_MESSAGE
from tests.conftest import make_client, signup

URL = "/api/v1/illness-log"
DAY = date(2026, 10, 10)
SECRET_NOTE = "XYZZY-7733 pickled kumquat shivering"
NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}
NO_GUIDANCE = {"show": False, "reasons": [], "reason_details": [], "message": None}


def guidance(*symptoms: str) -> dict[str, Any]:
    text = {
        "fever": "You ticked: fever.",
        "chest_symptoms": "You ticked: chest symptoms.",
        "breathless_at_rest": "You ticked: breathless at rest.",
    }
    return {
        "show": True,
        "reasons": [f"symptom:{s}" for s in symptoms],
        "reason_details": [{"code": f"symptom:{s}", "text": text[s]} for s in symptoms],
        "message": GUIDANCE_MESSAGE,
    }


def body_of(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"date": DAY.isoformat(), "symptoms": ["cough"], "trained": "yes"}
    body.update(overrides)
    return body


def _count(db: Session) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(IllnessNote)) or 0)


@pytest.fixture()
def clock(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    holder = [datetime(2026, 10, 10, 12, 0, tzinfo=UTC)]
    monkeypatch.setattr("app.services.illness.utcnow", lambda: holder[0])
    return holder


def test_fixed_copy_is_safe_and_names_symptoms_only() -> None:
    assert ILLNESS_SYMPTOMS == (
        "fever", "sore_throat", "cough", "blocked_nose", "chest_symptoms", "breathless_at_rest",
        "stomach", "aches", "fatigue", "other",
    )  # fmt: skip
    assert illness_service.GUIDANCE_SYMPTOMS == ("fever", "chest_symptoms", "breathless_at_rest")
    texts = (
        *SYMPTOM_LABELS.values(),
        *TRAINED_LABELS.values(),
        *illness_service.SYMPTOM_REASON_TEXT.values(),
    )
    for text in texts:
        assert find_violations(text) == [], text
        for word in ("flu", "covid", "infection", "virus", "diagnos", "should", "risk"):
            assert word not in text.lower(), (word, text)


def test_create_stores_the_note_in_fixed_symptom_order(
    auth_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    res = auth_client.post(
        URL,
        json=body_of(symptoms=["cough", "sore_throat", "cough"], trained="reduced", note=" hm "),
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert set(body) == {"id", "date", "symptoms", "trained", "note", "guidance"}
    assert uuid.UUID(body["id"])
    assert (body["date"], body["symptoms"], body["trained"], body["note"]) == (
        "2026-10-10",
        ["sore_throat", "cough"],
        "reduced",
        "hm",
    )
    assert body["guidance"] == NO_GUIDANCE
    (row,) = db_session.scalars(select(IllnessNote)).all()
    assert (row.date, row.symptoms, row.trained, row.note) == (
        DAY,
        ["sore_throat", "cough"],
        "reduced",
        "hm",
    )


@pytest.mark.parametrize(
    ("symptoms", "expected"),
    [
        (["fever"], guidance("fever")),
        (["chest_symptoms"], guidance("chest_symptoms")),
        (["breathless_at_rest"], guidance("breathless_at_rest")),
        (
            ["breathless_at_rest", "cough", "fever", "chest_symptoms"],
            guidance("fever", "chest_symptoms", "breathless_at_rest"),
        ),
        (
            ["sore_throat", "cough", "blocked_nose", "stomach", "aches", "fatigue", "other"],
            NO_GUIDANCE,
        ),
    ],
)
def test_guidance_only_for_fever_chest_symptoms_or_breathless_at_rest(
    auth_client: TestClient, clock: list[datetime], symptoms: list[str], expected: dict[str, Any]
) -> None:
    res = auth_client.post(URL, json=body_of(symptoms=symptoms))
    assert res.status_code == 201, res.text
    assert res.json()["guidance"] == expected


@pytest.mark.parametrize(
    "overrides",
    [
        {"symptoms": []},
        {"symptoms": ["flu"]},
        {"symptoms": "fever"},
        {"trained": "maybe"},
        {"note": "n" * 501},
        {"date": "not-a-date"},
        {"diagnosis": "a cold"},  # no such field: unknown keys are rejected
    ],
)
def test_invalid_bodies_are_422(
    auth_client: TestClient, db_session: Session, clock: list[datetime], overrides: dict[str, Any]
) -> None:
    res = auth_client.post(URL, json=body_of(**overrides))
    assert res.status_code == 422, res.text
    assert _count(db_session) == 0


def test_missing_fields_are_422_and_a_future_date_is_date_in_future(
    auth_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    for missing in ("date", "symptoms", "trained"):
        body = body_of()
        del body[missing]
        assert auth_client.post(URL, json=body).status_code == 422
    res = auth_client.post(URL, json=body_of(date="2026-10-11"))
    assert res.status_code == 422 and res.json()["detail"]["code"] == "date_in_future"
    assert _count(db_session) == 0
    assert auth_client.post(URL, json=body_of(note="   ")).json()["note"] is None


def test_list_by_date_range_returns_notes_and_the_days_that_have_one(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    for offset, symptoms in ((0, ["fever"]), (2, ["cough"]), (2, ["aches"]), (9, ["other"])):
        day = (DAY - timedelta(days=offset)).isoformat()
        assert auth_client.post(URL, json=body_of(date=day, symptoms=symptoms)).status_code == 201
    res = auth_client.get(URL, params={"start": "2026-10-04", "end": "2026-10-10"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"items", "dates", "start", "end"}
    assert [(item["date"], item["symptoms"]) for item in body["items"]] == [
        ("2026-10-08", ["cough"]),
        ("2026-10-08", ["aches"]),
        ("2026-10-10", ["fever"]),
    ]
    assert body["dates"] == ["2026-10-08", "2026-10-10"]
    assert body["items"][2]["guidance"] == guidance("fever")
    empty = auth_client.get(URL, params={"start": "2026-09-01", "end": "2026-09-30"}).json()
    assert empty["items"] == [] and empty["dates"] == []


def test_range_bounds(auth_client: TestClient) -> None:
    ok = auth_client.get(URL, params={"start": "2026-07-12", "end": "2026-10-10"})
    assert ok.status_code == 200
    too_long = auth_client.get(URL, params={"start": "2026-07-11", "end": "2026-10-10"})
    assert too_long.status_code == 422
    assert too_long.json()["detail"]["code"] == "invalid_range"
    backwards = auth_client.get(URL, params={"start": "2026-10-10", "end": "2026-10-09"})
    assert backwards.json()["detail"]["code"] == "invalid_range"
    assert auth_client.get(URL).status_code == 422


def test_replace_and_delete(
    auth_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    created = auth_client.post(URL, json=body_of(symptoms=["fever"], note="first")).json()
    res = auth_client.put(
        f"{URL}/{created['id']}", json=body_of(date="2026-10-09", symptoms=["cough"], trained="no")
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["id"], body["date"], body["symptoms"], body["trained"], body["note"]) == (
        created["id"],
        "2026-10-09",
        ["cough"],
        "no",
        None,
    )
    assert body["guidance"] == NO_GUIDANCE  # the fever tick is gone
    assert _count(db_session) == 1
    future = auth_client.put(f"{URL}/{created['id']}", json=body_of(date="2026-10-11"))
    assert future.json()["detail"]["code"] == "date_in_future"
    assert auth_client.put(f"{URL}/{uuid.uuid4()}", json=body_of()).json() == NOT_FOUND

    assert auth_client.delete(f"{URL}/{created['id']}").status_code == 204
    assert _count(db_session) == 0
    assert auth_client.delete(f"{URL}/{created['id']}").json() == NOT_FOUND
    assert auth_client.delete(f"{URL}/not-a-uuid").status_code == 422


def test_options_lists_symptoms_and_training_answers(
    auth_client: TestClient, client: TestClient
) -> None:
    assert client.get(f"{URL}/options").status_code == 401
    body = auth_client.get(f"{URL}/options").json()
    assert [option["id"] for option in body["symptoms"]] == list(ILLNESS_SYMPTOMS)
    assert body["symptoms"][0] == {"id": "fever", "label": "Fever"}
    assert body["trained"] == [
        {"id": "yes", "label": "Trained as planned"},
        {"id": "reduced", "label": "Did less or changed it"},
        {"id": "no", "label": "Did not train"},
    ]


@pytest.mark.parametrize(
    ("method", "path", "params", "body"),
    [
        ("POST", URL, {}, body_of()),
        ("POST", URL, {}, {"symptoms": []}),  # 401 before 422
        ("GET", URL, {"start": "2026-10-01", "end": "2026-10-10"}, None),
        ("GET", URL, {}, None),
        ("PUT", f"{URL}/{uuid.UUID(int=1)}", {}, body_of()),
        ("DELETE", f"{URL}/{uuid.UUID(int=1)}", {}, None),
        ("DELETE", f"{URL}/not-a-uuid", {}, None),
    ],
)
def test_401_without_cookie(
    client: TestClient, method: str, path: str, params: dict[str, str], body: dict[str, Any] | None
) -> None:
    res = client.request(method, path, params=params, json=body)
    assert res.status_code == 401, res.text


def test_notes_are_private_to_their_athlete_adult_or_minor(
    fastapi_app: FastAPI, other_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    with make_client(fastapi_app) as minor:
        res = signup(minor, email="kid@example.com", date_of_birth="2011-06-01")
        assert res.status_code == 201 and res.json()["athlete"]["is_minor"] is True
        created = minor.post(URL, json=body_of(symptoms=["fever"], note=SECRET_NOTE)).json()
        assert created["guidance"] == guidance("fever")
        window = {"start": "2026-10-01", "end": "2026-10-10"}
        seen = other_client.get(URL, params=window)
        assert seen.json()["items"] == [] and SECRET_NOTE not in seen.text
        assert other_client.put(f"{URL}/{created['id']}", json=body_of()).json() == NOT_FOUND
        assert other_client.delete(f"{URL}/{created['id']}").json() == NOT_FOUND
        assert len(minor.get(URL, params=window).json()["items"]) == 1
    assert _count(db_session) == 1


def test_illness_notes_are_owner_only_and_no_shared_route_reads_them(client: TestClient) -> None:
    assert "illness_notes" in OWNER_ONLY_TABLES and "illness_notes" not in CATEGORY_OF_TABLE
    paths = client.get("/openapi.json").json()["paths"]
    assert not [path for path in paths if "shared" in path and "illness" in path]
    assert not [path for path in paths if "guardian" in path and "illness" in path]


def test_logs_never_contain_the_symptoms_or_the_note(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture, clock: list[datetime]
) -> None:
    with caplog.at_level(logging.DEBUG):
        created = auth_client.post(
            URL, json=body_of(symptoms=["breathless_at_rest"], note=SECRET_NOTE)
        ).json()
        auth_client.get(URL, params={"start": "2026-10-01", "end": "2026-10-10"})
        auth_client.put(f"{URL}/{created['id']}", json=body_of(note=SECRET_NOTE))
        auth_client.delete(f"{URL}/{created['id']}")
    assert any("illness note created" in r.getMessage() for r in caplog.records)
    for secret in (SECRET_NOTE, "kumquat", "breathless", "cough", GUIDANCE_MESSAGE):
        assert secret not in caplog.text, secret
