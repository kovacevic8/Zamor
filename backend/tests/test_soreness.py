"""`/api/v1/soreness` and the pain-guidance rule (docs/API.md "Soreness and pain",
docs/SAFETY_AND_LANGUAGE.md; AC3.3, AC3.4).

Since the medical and biomechanics review (2026-12-04, package H) the rule "pain >= 7 or 3
consecutive days" is replaced: this file keeps the count and rating rules over `pain` entries
(`several_days`: 3 or more days of the 7 ending on the reference date, consecutive or not;
`rated_high`: a rating of 7 or more in that window) per body area and side; the ticks, the
training answer and the 3-week rule are in `test_health_log_soreness.py`. The message is one
backend constant that passes the safety checker. Clocks are
injected through `app.services.soreness.utcnow`. Athlete-scoped: 401 without a cookie, 404 for
another athlete's entry. Notes, regions and severities are never logged.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import SorenessEntry
from app.knowledge.models import KnowledgeBase
from app.safety.language import find_violations
from app.services import soreness as soreness_service
from app.services.soreness import GUIDANCE_MESSAGE, REASON_TEXT, evaluate_guidance
from tests.conftest import (
    SORENESS_URL,
    api_create_soreness,
    api_get_soreness,
    athlete_id_of,
    make_client,
    make_soreness,
    signup,
)

NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}
NOT_AUTHENTICATED = {
    "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
}
OUT_KEYS = {
    "id", "date", "region_id", "region_name", "area", "area_name", "side", "severity", "kind",
    "participation", "flags", "note", "guidance",
}  # fmt: skip
CREATE_KEYS = OUT_KEYS | {"guidance_today"}  # POST also answers the guidance as of today


def guidance(*codes: str) -> dict[str, Any]:
    """The API's guidance object for `codes` (already in rule order)."""
    return {
        "show": bool(codes),
        "reasons": list(codes),
        "reason_details": [{"code": code, "text": REASON_TEXT[code]} for code in codes],
        "message": GUIDANCE_MESSAGE if codes else None,
    }


NO_GUIDANCE = guidance()
# The names of the rule this replaced are kept so each test reads as before: "severe" is now
# `rated_high`, "persistent" is now `several_days` (3 days of 7, consecutive or not).
SEVERE = guidance("rated_high")
PERSISTENT = guidance("several_days")
BOTH = guidance("several_days", "rated_high")
DAY1 = date(2026, 10, 1)  # "day n" below is DAY1 + (n - 1)
SECRET_NOTE = "XYZZY-9977 pickled kumquat twinge"
D = timedelta


def day(n: int) -> date:
    return DAY1 + D(days=n - 1)


def _count(db: Session) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(SorenessEntry)) or 0)


@pytest.fixture()
def clock(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """`clock[0]` is the soreness service's "now"; defaults to late October so every `day(n)`
    used here is in the past."""
    holder = [datetime(2026, 10, 31, 12, 0, tzinfo=UTC)]
    monkeypatch.setattr("app.services.soreness.utcnow", lambda: holder[0])
    return holder


# --- the pure rule -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    date: date
    severity: int
    kind: str = "pain"
    participation: str | None = None
    flags: list[str] | None = None


def test_guidance_message_passes_the_safety_checker_and_names_no_condition() -> None:
    """AC3.4: the message suggests a qualified professional and nothing else (CLAUDE.md rule 2)."""
    assert GUIDANCE_MESSAGE == (
        "This may be worth having checked by a qualified professional, such as a physio or "
        "doctor. Zamor can't tell you what is causing it."
    )
    assert find_violations(GUIDANCE_MESSAGE) == []
    lowered = GUIDANCE_MESSAGE.lower()
    for word in ("diagnos", "injur", "tendin", "tear", "fracture", "sprain", "strain", "risk",
                 "prevent", "danger", "medication", "ibuprofen", "treat"):  # fmt: skip
        assert word not in lowered, word
    assert "qualified professional" in GUIDANCE_MESSAGE


def test_soreness_entries_never_trigger_guidance() -> None:
    entries = [Entry(day(n), 10, kind="soreness") for n in range(1, 8)]
    assert evaluate_guidance(entries, day(7)).model_dump() == NO_GUIDANCE


@pytest.mark.parametrize(("severity", "expected"), [(6, NO_GUIDANCE), (7, SEVERE), (10, SEVERE)])
def test_severe_threshold_is_7(severity: int, expected: dict[str, Any]) -> None:
    assert evaluate_guidance([Entry(day(1), severity)], day(1)).model_dump() == expected


def test_several_days_needs_three_pain_dates_in_the_week_consecutive_or_not() -> None:
    assert (
        evaluate_guidance([Entry(day(1), 6), Entry(day(2), 6)], day(2)).model_dump() == NO_GUIDANCE
    )
    three = [Entry(day(1), 6), Entry(day(2), 6), Entry(day(3), 6)]
    assert evaluate_guidance(three, day(3)).model_dump() == PERSISTENT
    # Changed by the review: a gap no longer matters, 3 days of the 7 are enough.
    gap = [Entry(day(1), 6), Entry(day(2), 6), Entry(day(4), 6)]
    assert evaluate_guidance(gap, day(4)).model_dump() == PERSISTENT
    # Two entries on one day are one date, not two.
    doubled = [Entry(day(1), 6), Entry(day(1), 5), Entry(day(2), 6)]
    assert evaluate_guidance(doubled, day(2)).model_dump() == NO_GUIDANCE
    # A soreness day is not a pain day: two pain dates only.
    bridged = [Entry(day(1), 6), Entry(day(2), 6, kind="soreness"), Entry(day(3), 6)]
    assert evaluate_guidance(bridged, day(3)).model_dump() == NO_GUIDANCE


def test_days_1_2_then_4_5_6_show_from_the_third_pain_date() -> None:
    """Changed by the review: under the old rule (3 consecutive dates) this showed from day 6;
    now the third pain date inside the week (day 4) is enough."""
    entries = [Entry(day(n), 6) for n in (1, 2, 4, 5, 6)]
    assert evaluate_guidance(entries, day(2)).model_dump() == NO_GUIDANCE
    assert evaluate_guidance(entries, day(3)).model_dump() == NO_GUIDANCE
    assert evaluate_guidance(entries, day(4)).model_dump() == PERSISTENT
    assert evaluate_guidance(entries, day(5)).model_dump() == PERSISTENT
    assert evaluate_guidance(entries, day(7)).model_dump() == PERSISTENT  # 4..6 still in window
    assert evaluate_guidance(entries, day(12)).model_dump() == NO_GUIDANCE  # window 6..12


def test_window_is_the_seven_days_ending_on_the_reference_date() -> None:
    three = [Entry(day(n), 6) for n in (1, 2, 3)]
    assert evaluate_guidance(three, day(7)).model_dump() == PERSISTENT  # window 1..7
    assert evaluate_guidance(three, day(8)).model_dump() == NO_GUIDANCE  # window 2..8: days 2, 3
    assert evaluate_guidance(three, day(9)).model_dump() == NO_GUIDANCE  # window 3..9: day 3
    assert evaluate_guidance(three, day(10)).model_dump() == NO_GUIDANCE  # window 4..10: none
    severe = [Entry(day(1), 9)]
    assert evaluate_guidance(severe, day(7)).model_dump() == SEVERE
    assert evaluate_guidance(severe, day(8)).model_dump() == NO_GUIDANCE
    # Entries after the reference date never count (an entry evaluated as of its own day).
    assert evaluate_guidance([Entry(day(5), 9)], day(4)).model_dump() == NO_GUIDANCE
    # Dates near the calendar's start do not overflow.
    assert evaluate_guidance([Entry(date.min, 9)], date.min).model_dump() == SEVERE


def test_both_reasons_in_order() -> None:
    entries = [Entry(day(1), 6), Entry(day(2), 8), Entry(day(3), 6)]
    assert evaluate_guidance(entries, day(3)).model_dump() == BOTH


# --- create -----------------------------------------------------------------------------------


def test_create_returns_201_with_region_name_and_guidance(
    auth_client: TestClient, db_session: Session, clock: list[datetime], kb: KnowledgeBase
) -> None:
    res = api_create_soreness(auth_client, date=day(5), region_id="knee", severity=9, note=" ok ")
    assert res.status_code == 201, res.text
    body = res.json()
    assert set(body) == CREATE_KEYS
    assert uuid.UUID(body["id"])
    assert body["date"] == day(5).isoformat()
    assert (body["region_id"], body["region_name"]) == ("knee", kb.body_regions["knee"].name)
    assert (body["severity"], body["kind"], body["note"]) == (9, "soreness", "ok")
    assert body["guidance"] == NO_GUIDANCE  # soreness 9/10: no guidance
    assert body["guidance_today"] == NO_GUIDANCE
    (row,) = db_session.scalars(select(SorenessEntry)).all()
    assert str(row.athlete_id) == athlete_id_of(auth_client)
    assert (row.date, row.region_id, row.severity, row.kind, row.note) == (
        day(5),
        "knee",
        9,
        "soreness",
        "ok",
    )


def test_back_filled_pain_day_reports_guidance_as_of_today(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    """Pain on D-2 and D (today), then the athlete back-fills D-1: as of D-1 there are only
    two consecutive pain days (no guidance), but as of today D-2..D is a 3-day run."""
    today = clock[0].date()  # UTC athlete: today in their timezone is the clock's date
    first = api_create_soreness(
        auth_client, date=(today - D(days=2)).isoformat(), kind="pain", severity=3
    ).json()
    assert first["guidance"] == NO_GUIDANCE and first["guidance_today"] == NO_GUIDANCE
    same_day = api_create_soreness(auth_client, date=today.isoformat(), kind="pain", severity=3)
    assert same_day.json()["guidance"] == same_day.json()["guidance_today"] == NO_GUIDANCE
    back_fill = api_create_soreness(
        auth_client, date=(today - D(days=1)).isoformat(), kind="pain", severity=3
    )
    assert back_fill.status_code == 201, back_fill.text
    body = back_fill.json()
    assert body["guidance"] == NO_GUIDANCE  # as of D-1: D-2, D-1 only (D is later)
    assert body["guidance_today"] == PERSISTENT  # as of D: D-2, D-1, D


def test_pain_7_is_severe_and_pain_6_is_not(auth_client: TestClient, clock: list[datetime]) -> None:
    assert (
        api_create_soreness(auth_client, kind="pain", severity=6).json()["guidance"] == NO_GUIDANCE
    )
    assert api_create_soreness(auth_client, kind="pain", severity=7).json()["guidance"] == SEVERE


def test_pain_on_three_consecutive_days_is_persistent_on_the_third_only(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    first = api_create_soreness(auth_client, date=day(1), kind="pain", severity=6).json()
    second = api_create_soreness(auth_client, date=day(2), kind="pain", severity=6).json()
    third = api_create_soreness(auth_client, date=day(3), kind="pain", severity=6).json()
    assert (first["guidance"], second["guidance"], third["guidance"]) == (
        NO_GUIDANCE,
        NO_GUIDANCE,
        PERSISTENT,
    )
    # Day 5 (a gap on day 4) still shows it: days 1..3 are inside day 5's 7-day window.
    assert (
        api_create_soreness(auth_client, date=day(5), kind="pain", severity=6).json()["guidance"]
        == PERSISTENT
    )
    # Day 10's window is days 4..10: pain dates 5 and 10 only.
    assert (
        api_create_soreness(auth_client, date=day(10), kind="pain", severity=6).json()["guidance"]
        == NO_GUIDANCE
    )


def test_a_different_region_does_not_count(auth_client: TestClient, clock: list[datetime]) -> None:
    for n in (1, 2):
        assert (
            api_create_soreness(
                auth_client, date=day(n), region_id="knee", kind="pain", severity=6
            ).status_code
            == 201
        )
    other = api_create_soreness(
        auth_client, date=day(3), region_id="shoulder", kind="pain", severity=6
    )
    assert other.json()["guidance"] == NO_GUIDANCE
    knee = api_create_soreness(auth_client, date=day(3), region_id="knee", kind="pain", severity=6)
    assert knee.json()["guidance"] == PERSISTENT


def test_create_guidance_is_as_of_the_entrys_date_not_today(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    """Back-filling day 1 after day 2 and 3 exist: day 1's own window (days -5..1) holds one pain
    date, so no guidance; the range view as of day 3 shows the run."""
    for n in (2, 3):
        assert (
            api_create_soreness(auth_client, date=day(n), kind="pain", severity=6).status_code
            == 201
        )
    assert (
        api_create_soreness(auth_client, date=day(1), kind="pain", severity=6).json()["guidance"]
        == NO_GUIDANCE
    )
    assert api_get_soreness(auth_client, day(1), day(3)).json()["guidance_by_region"] == {
        "knee": PERSISTENT
    }


@pytest.mark.parametrize("region_id", ["nose", "left_knee", "whole_bodyx"])
def test_unknown_region_is_422_and_stores_nothing(
    auth_client: TestClient, db_session: Session, clock: list[datetime], region_id: str
) -> None:
    res = api_create_soreness(auth_client, region_id=region_id)
    assert res.status_code == 422, res.text
    assert res.json()["detail"]["code"] == "unknown_region"
    assert _count(db_session) == 0


def test_every_kb_body_region_is_accepted(
    auth_client: TestClient, clock: list[datetime], kb: KnowledgeBase
) -> None:
    for region_id, region in kb.body_regions.items():
        res = api_create_soreness(auth_client, region_id=region_id)
        assert res.status_code == 201, res.text
        assert res.json()["region_name"] == region.name


@pytest.mark.parametrize(
    "overrides",
    [
        {"severity": 11},
        {"severity": -1},
        {"severity": 5.5},
        {"kind": "ache"},
        {"kind": "PAIN"},
        {"note": "n" * 501},
        {"region_id": "Not Valid"},
        {"date": "not-a-date"},
        {"extra": True},
    ],
)
def test_invalid_bodies_are_422(
    auth_client: TestClient, db_session: Session, clock: list[datetime], overrides: dict[str, Any]
) -> None:
    res = api_create_soreness(auth_client, **overrides)
    assert res.status_code == 422, res.text
    assert isinstance(res.json()["detail"], list)
    assert _count(db_session) == 0


def test_severity_bounds_and_blank_note(auth_client: TestClient, clock: list[datetime]) -> None:
    assert api_create_soreness(auth_client, severity=0).json()["severity"] == 0
    assert api_create_soreness(auth_client, severity=10).json()["severity"] == 10
    assert api_create_soreness(auth_client, note="   ").json()["note"] is None
    assert api_create_soreness(auth_client, note="n" * 500).json()["note"] == "n" * 500


def test_future_date_is_422_in_the_athletes_timezone(
    fastapi_app: FastAPI, db_session: Session, clock: list[datetime]
) -> None:
    clock[0] = datetime(2026, 10, 10, 23, 30, tzinfo=UTC)
    with make_client(fastapi_app) as auckland, make_client(fastapi_app) as utc:
        assert (
            signup(auckland, email="nz@example.com", timezone="Pacific/Auckland").status_code == 201
        )
        assert signup(utc, email="utc@example.com", timezone="UTC").status_code == 201
        assert api_create_soreness(auckland, date="2026-10-11").status_code == 201
        res = api_create_soreness(utc, date="2026-10-11")
        assert res.status_code == 422, res.text
        assert res.json()["detail"]["code"] == "date_in_future"
        assert api_create_soreness(utc, date="2026-10-10").status_code == 201
        assert api_create_soreness(auckland, date="2026-10-12").status_code == 422
    assert _count(db_session) == 2


# --- range ------------------------------------------------------------------------------------


def test_range_lists_entries_with_guidance_by_region_as_of_end(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    for n in (1, 2, 3):
        assert (
            api_create_soreness(
                auth_client, date=day(n), region_id="knee", kind="pain", severity=6
            ).status_code
            == 201
        )
    assert (
        api_create_soreness(
            auth_client, date=day(2), region_id="shoulder", kind="pain", severity=8
        ).status_code
        == 201
    )
    assert (
        api_create_soreness(auth_client, date=day(4), region_id="calves", severity=9).status_code
        == 201
    )

    res = api_get_soreness(auth_client, day(1), day(4))
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"items", "start", "end", "guidance_by_area", "guidance_by_region"}
    assert (body["start"], body["end"]) == (day(1).isoformat(), day(4).isoformat())
    assert [(i["date"], i["region_id"]) for i in body["items"]] == [
        (day(1).isoformat(), "knee"),
        (day(2).isoformat(), "knee"),
        (day(2).isoformat(), "shoulder"),
        (day(3).isoformat(), "knee"),
        (day(4).isoformat(), "calves"),
    ]
    assert all(set(i) == OUT_KEYS for i in body["items"])
    # Each item carries its own as-of-date guidance ...
    assert [i["guidance"] for i in body["items"]] == [
        NO_GUIDANCE,
        NO_GUIDANCE,
        SEVERE,
        PERSISTENT,
        NO_GUIDANCE,
    ]
    # ... and the per-region view is as of `end` (day 4: window days -2..4).
    assert body["guidance_by_region"] == {
        "calves": NO_GUIDANCE,
        "knee": PERSISTENT,
        "shoulder": SEVERE,
    }

    # As of day 9 the window is days 3..9: knee has one pain date, shoulder's day 2 is out.
    # Changed by the review: the per-region view now lists everything logged in the 42 days
    # ending on `end`, so the shoulder is listed (with nothing to show), not left out.
    later = api_get_soreness(auth_client, day(3), day(9)).json()
    assert [i["region_id"] for i in later["items"]] == ["knee", "calves"]
    assert later["items"][0]["guidance"] == PERSISTENT  # day 3 itself, as of day 3
    assert later["guidance_by_region"] == {
        "calves": NO_GUIDANCE,
        "knee": NO_GUIDANCE,
        "shoulder": NO_GUIDANCE,
    }

    # A short range still evaluates `end` against the days before it, even outside the range.
    short = api_get_soreness(auth_client, day(4), day(4)).json()
    assert [i["region_id"] for i in short["items"]] == ["calves"]
    assert short["guidance_by_region"] == {
        "calves": NO_GUIDANCE,
        "knee": PERSISTENT,
        "shoulder": SEVERE,
    }


def test_range_bounds(auth_client: TestClient) -> None:
    assert api_get_soreness(auth_client, day(1) - D(days=90), day(1)).status_code == 200
    assert api_get_soreness(auth_client, day(1), day(1)).json()["items"] == []
    too_long = api_get_soreness(auth_client, day(1) - D(days=91), day(1))
    assert too_long.status_code == 422
    assert too_long.json()["detail"]["code"] == "invalid_range"
    assert api_get_soreness(auth_client, day(2), day(1)).json()["detail"]["code"] == "invalid_range"
    assert auth_client.get(SORENESS_URL).status_code == 422
    assert api_get_soreness(auth_client, "0001-01-01", "0001-01-03").status_code == 200


# --- delete -----------------------------------------------------------------------------------


def test_delete_is_204_then_404(
    auth_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    created = api_create_soreness(auth_client).json()
    res = auth_client.delete(f"{SORENESS_URL}/{created['id']}")
    assert res.status_code == 204
    assert res.content == b""
    assert _count(db_session) == 0
    assert auth_client.delete(f"{SORENESS_URL}/{created['id']}").json() == NOT_FOUND
    assert auth_client.delete(f"{SORENESS_URL}/{uuid.uuid4()}").status_code == 404
    assert auth_client.delete(f"{SORENESS_URL}/not-a-uuid").status_code == 422


def test_deleting_a_pain_day_leaves_two_dates_and_no_guidance(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    ids = [
        api_create_soreness(auth_client, date=day(n), kind="pain", severity=6).json()["id"]
        for n in (1, 2, 3)
    ]
    assert api_get_soreness(auth_client, day(1), day(3)).json()["guidance_by_region"] == {
        "knee": PERSISTENT
    }
    assert auth_client.delete(f"{SORENESS_URL}/{ids[1]}").status_code == 204
    assert api_get_soreness(auth_client, day(1), day(3)).json()["guidance_by_region"] == {
        "knee": NO_GUIDANCE
    }


# --- authorization ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "params", "body"),
    [
        ("POST", SORENESS_URL, {}, make_soreness()),
        ("POST", SORENESS_URL, {}, {"severity": 99}),  # 401 before 422
        ("GET", SORENESS_URL, {"start": "2026-10-01", "end": "2026-10-10"}, None),
        ("GET", SORENESS_URL, {}, None),  # 401 before the missing-params 422
        ("DELETE", f"{SORENESS_URL}/{uuid.UUID(int=1)}", {}, None),
        ("DELETE", f"{SORENESS_URL}/not-a-uuid", {}, None),  # 401 before 422
    ],
)
def test_401_without_cookie(
    client: TestClient, method: str, path: str, params: dict[str, str], body: dict[str, Any] | None
) -> None:
    res = client.request(method, path, params=params, json=body)
    assert res.status_code == 401, res.text
    assert res.json() == NOT_AUTHENTICATED


def test_entries_are_scoped_to_the_owner(
    auth_client: TestClient, other_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    """Another athlete cannot see or delete an entry, and their pain never feeds my guidance."""
    for n in (1, 2, 3):
        assert (
            api_create_soreness(
                other_client, date=day(n), kind="pain", severity=9, note=SECRET_NOTE
            ).status_code
            == 201
        )
    mine = api_create_soreness(auth_client, date=day(3), kind="pain", severity=6)
    assert mine.json()["guidance"] == NO_GUIDANCE
    body = api_get_soreness(auth_client, day(1), day(3)).json()
    assert [i["id"] for i in body["items"]] == [mine.json()["id"]]
    assert body["guidance_by_region"] == {"knee": NO_GUIDANCE}
    assert SECRET_NOTE not in api_get_soreness(auth_client, day(1), day(3)).text

    theirs = api_get_soreness(other_client, day(1), day(3)).json()
    assert len(theirs["items"]) == 3 and theirs["guidance_by_region"] == {"knee": BOTH}
    res = auth_client.delete(f"{SORENESS_URL}/{theirs['items'][0]['id']}")
    assert res.status_code == 404
    assert res.json() == NOT_FOUND
    assert _count(db_session) == 4


def test_minor_entries_are_scoped_the_same_way(
    fastapi_app: FastAPI, other_client: TestClient, clock: list[datetime]
) -> None:
    with make_client(fastapi_app) as minor:
        res = signup(minor, email="kid@example.com", date_of_birth="2011-06-01")
        assert res.status_code == 201 and res.json()["athlete"]["is_minor"] is True
        created = api_create_soreness(minor, kind="pain", severity=8, note=SECRET_NOTE).json()
        assert created["guidance"] == SEVERE
        assert api_get_soreness(other_client, day(1), day(10)).json()["items"] == []
        assert other_client.delete(f"{SORENESS_URL}/{created['id']}").status_code == 404


# --- logging ----------------------------------------------------------------------------------


def test_logs_never_contain_the_note_region_or_severity(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture, clock: list[datetime]
) -> None:
    with caplog.at_level(logging.DEBUG):
        created = api_create_soreness(
            auth_client, region_id="hip_adductors", kind="pain", severity=9, note=SECRET_NOTE
        )
        assert created.status_code == 201
        assert api_get_soreness(auth_client, day(1), day(9)).status_code == 200
        assert auth_client.delete(f"{SORENESS_URL}/{created.json()['id']}").status_code == 204
        assert (
            api_create_soreness(auth_client, region_id="nose", note=SECRET_NOTE).status_code == 422
        )
        assert (
            api_create_soreness(auth_client, date="2999-01-01", note=SECRET_NOTE).status_code == 422
        )
    assert any("soreness entry created" in r.getMessage() for r in caplog.records)
    assert any("soreness range" in r.getMessage() for r in caplog.records)
    assert any("soreness entry deleted" in r.getMessage() for r in caplog.records)
    assert SECRET_NOTE not in caplog.text
    assert "kumquat" not in caplog.text
    assert "hip_adductors" not in caplog.text
    assert "Adductors" not in caplog.text
    assert "nose" not in caplog.text
    assert "severity=" not in caplog.text and "kind=" not in caplog.text
    assert GUIDANCE_MESSAGE not in caplog.text


def test_openapi_documents_the_soreness_endpoints_and_guidance_shape(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    post = spec["paths"][SORENESS_URL]["post"]
    assert post["responses"]["201"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/SorenessCreateResponse"
    )
    create = spec["components"]["schemas"]["SorenessCreateResponse"]
    assert {"guidance", "guidance_today"} <= set(create["required"])
    assert create["properties"]["guidance_today"]["$ref"].endswith("/Guidance")
    assert {"401", "422"} <= set(post["responses"])
    get = spec["paths"][SORENESS_URL]["get"]
    assert {p["name"] for p in get["parameters"] if p["required"]} == {"start", "end"}
    assert "204" in spec["paths"][f"{SORENESS_URL}/{{entry_id}}"]["delete"]["responses"]
    shape = spec["components"]["schemas"]["Guidance"]
    assert set(shape["required"]) == {"show", "reasons", "message"}
    # Changed by the review: reasons are open string codes (`flag:<name>` among them), each
    # with its fixed text in `reason_details`; the enum `severe` / `persistent` is gone.
    assert shape["properties"]["reasons"]["items"] == {"type": "string"}
    assert shape["properties"]["reason_details"]["items"]["$ref"].endswith("/GuidanceReasonOut")
    assert set(spec["components"]["schemas"]["GuidanceReasonOut"]["required"]) == {"code", "text"}
    assert spec["components"]["schemas"]["SorenessIn"]["properties"]["kind"]["enum"] == [
        "soreness",
        "pain",
    ]
    severity = spec["components"]["schemas"]["SorenessIn"]["properties"]["severity"]
    assert (severity["minimum"], severity["maximum"]) == (0, 10)
    assert soreness_service.RATED_HIGH_THRESHOLD == 7 and soreness_service.SEVERAL_DAYS == 3
