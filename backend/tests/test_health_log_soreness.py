"""Health log, package H1 and H2 (medical and biomechanics review 2026-12-04; docs/API.md
"Soreness and pain", docs/SAFETY_AND_LANGUAGE.md "Always"): the 18 body areas, the side, the
training answer and the ticks on a soreness or pain entry, and the guidance rules with their
reasons. The count and rating rules shared with the older suite are in `test_soreness.py`.

Every expected reason is derived by hand from the entries written in the test. Old clients
keep working: an entry with only `region_id` is valid and groups under the area its region
maps to. Shared viewers see the reasons and the structured fields, never the note; a minor's
entries need the guardian-approved grant like every other shared read.
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.db.models import SorenessEntry
from app.knowledge.models import KnowledgeBase
from app.safety.language import find_violations
from app.schemas.soreness import FLAG_LABELS, PARTICIPATION_LABELS, SIDE_LABELS, SORENESS_FLAGS
from app.services import soreness as soreness_service
from app.services.soreness import (
    GUIDANCE_MESSAGE,
    REASON_ORDER,
    REASON_TEXT,
    evaluate_guidance,
    reason_codes,
)
from tests.conftest import SORENESS_URL, api_create_soreness, api_get_soreness
from tests.test_permissions import MINOR_DOB, NOT_FOUND, NOW, SHARED, Clock, World

AREAS_URL = f"{SORENESS_URL}/areas"
DAY1 = date(2026, 10, 1)
SECRET_NOTE = "XYZZY-4411 pickled kumquat woke me twice"
EIGHTEEN_AREAS = [
    "head", "neck", "shoulder", "upper_arm", "elbow", "forearm", "wrist", "hand", "chest",
    "thoracic_spine", "lumbosacral", "abdomen", "hip_groin", "thigh", "knee", "lower_leg",
    "ankle", "foot",
]  # fmt: skip
REGION_TO_AREA = {
    "neck": "neck", "shoulder": "shoulder", "upper_arm": "upper_arm", "elbow": "elbow",
    "forearm_wrist": "forearm", "hand": "hand", "upper_back": "thoracic_spine",
    "chest": "chest", "trunk_obliques": "abdomen", "lumbar": "lumbosacral",
    "hip_glutes": "hip_groin", "hip_adductors": "hip_groin", "hip_flexors": "hip_groin",
    "quadriceps": "thigh", "hamstrings": "thigh", "knee": "knee", "calves": "lower_leg",
    "shin": "lower_leg", "achilles": "lower_leg", "ankle_foot": "ankle", "foot": "foot",
}  # fmt: skip


def day(n: int) -> date:
    return DAY1 + timedelta(days=n - 1)


def guidance(*codes: str) -> dict[str, Any]:
    return {
        "show": bool(codes),
        "reasons": list(codes),
        "reason_details": [{"code": code, "text": REASON_TEXT[code]} for code in codes],
        "message": GUIDANCE_MESSAGE if codes else None,
    }


NO_GUIDANCE = guidance()


@pytest.fixture()
def clock(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """The soreness service's "now": 2026-12-01, so every `day(n)` used here is in the past."""
    holder = [datetime(2026, 12, 1, 12, 0, tzinfo=UTC)]
    monkeypatch.setattr("app.services.soreness.utcnow", lambda: holder[0])
    return holder


@dataclass(frozen=True)
class Entry:
    date: date
    severity: int = 3
    kind: str = "pain"
    participation: str | None = None
    flags: list[str] | None = field(default=None)


# --- fixed copy --------------------------------------------------------------------------------


def test_every_reason_has_fixed_safe_text_in_the_athletes_own_terms() -> None:
    assert REASON_TEXT == {
        "changed_training": "You said it stopped or changed your training.",
        "several_days": "Logged on 3 or more days this week.",
        "over_three_weeks": "Logged for more than 3 weeks.",
        "rated_high": "You rated it 7 or more.",
        "flag:night_pain": "You ticked: woke me at night.",
        "flag:hurts_to_walk": "You ticked: hurts to walk on.",
        "flag:swelling": "You ticked: swollen.",
        "flag:locking_giving_way": "You ticked: locks, catches or gives way.",
        "flag:numbness_weakness": "You ticked: numbness, tingling or weakness.",
        "flag:sudden_onset": "You ticked: started with a specific moment.",
    }
    assert set(REASON_ORDER) == set(REASON_TEXT) and len(REASON_ORDER) == len(REASON_TEXT)
    assert {code for code in REASON_ORDER if code.startswith("flag:")} == {
        f"flag:{flag}" for flag in SORENESS_FLAGS
    }
    for text in (*REASON_TEXT.values(), GUIDANCE_MESSAGE):
        assert find_violations(text) == [], text
        lowered = text.lower()
        for word in ("diagnos", "injur", "risk", "should", "must", "danger", "urgent", "warning"):
            assert word not in lowered, (word, text)
    labels = (*FLAG_LABELS.values(), *PARTICIPATION_LABELS.values(), *SIDE_LABELS.values())
    assert all(find_violations(label) == [] for label in labels)
    assert PARTICIPATION_LABELS == {
        "none": "No",
        "full_with_symptoms": "Trained fully but felt it",
        "reduced": "Did less or changed it",
        "could_not_train": "Could not train",
    }


# --- the pure rules ----------------------------------------------------------------------------


def test_changed_training_needs_two_limited_entries_or_one_could_not_train() -> None:
    one_reduced = [Entry(day(1), participation="reduced")]
    assert reason_codes(one_reduced, day(1)) == []
    two_reduced = [*one_reduced, Entry(day(3), participation="reduced")]
    assert reason_codes(two_reduced, day(2)) == []  # the second one is later than day 2
    assert reason_codes(two_reduced, day(3)) == ["changed_training"]
    assert reason_codes([Entry(day(1), participation="could_not_train")], day(1)) == [
        "changed_training"
    ]
    # "No" and "trained fully but felt it" never count, however often.
    easy = [Entry(day(n), participation="full_with_symptoms") for n in (1, 2)]
    easy += [Entry(day(n), participation="none") for n in (1, 2)]
    assert reason_codes(easy, day(2)) == []
    # Two limited entries on the same day are two entries.
    same_day = [Entry(day(1), participation="reduced"), Entry(day(1), participation="reduced")]
    assert reason_codes(same_day, day(1)) == ["changed_training"]


def test_statements_count_for_14_days_and_for_soreness_entries_too() -> None:
    stopped = [Entry(day(1), kind="soreness", participation="could_not_train")]
    assert reason_codes(stopped, day(14)) == ["changed_training"]  # window days 1..14
    assert reason_codes(stopped, day(15)) == []  # window days 2..15
    ticked = [Entry(day(1), kind="soreness", flags=["swelling"])]
    assert reason_codes(ticked, day(14)) == ["flag:swelling"]
    assert reason_codes(ticked, day(15)) == []
    # Two limited answers 13 days apart are inside one window; 14 apart are not.
    apart = [Entry(day(1), participation="reduced"), Entry(day(14), participation="reduced")]
    assert reason_codes(apart, day(14)) == ["changed_training"]
    further = [Entry(day(1), participation="reduced"), Entry(day(15), participation="reduced")]
    assert reason_codes(further, day(15)) == []


@pytest.mark.parametrize("flag", SORENESS_FLAGS)
def test_any_single_tick_is_a_reason(flag: str) -> None:
    assert reason_codes([Entry(day(1), severity=0, kind="soreness", flags=[flag])], day(1)) == [
        f"flag:{flag}"
    ]


def test_soreness_entries_trigger_only_through_ticks_and_the_training_answer() -> None:
    """Ten out of ten soreness on every day for six weeks: no count, span or rating reason."""
    daily = [Entry(day(n), severity=10, kind="soreness") for n in range(1, 43)]
    assert evaluate_guidance(daily, day(42)).model_dump() == NO_GUIDANCE


def test_several_days_is_three_pain_days_of_seven_not_necessarily_consecutive() -> None:
    entries = [Entry(day(n)) for n in (1, 4, 7)]
    assert reason_codes(entries, day(6)) == []
    assert reason_codes(entries, day(7)) == ["several_days"]  # window days 1..7
    assert reason_codes(entries, day(8)) == []  # window days 2..8: days 4 and 7
    # Three entries on two days are two days.
    assert reason_codes([Entry(day(1)), Entry(day(1)), Entry(day(2))], day(2)) == []


def test_over_three_weeks_needs_three_pain_entries_spanning_more_than_21_days() -> None:
    # Days 1, 10 and 22 span exactly 21 days: not more than 3 weeks.
    assert reason_codes([Entry(day(n)) for n in (1, 10, 22)], day(22)) == []
    # Days 1, 10 and 23 span 22 days.
    span = [Entry(day(n)) for n in (1, 10, 23)]
    assert reason_codes(span, day(22)) == []  # day 23 is later than the reference date
    assert reason_codes(span, day(23)) == ["over_three_weeks"]
    # Two entries are not enough, however far apart; soreness entries do not count.
    assert reason_codes([Entry(day(1)), Entry(day(30))], day(30)) == []
    mixed = [Entry(day(1)), Entry(day(10), kind="soreness"), Entry(day(23))]
    assert reason_codes(mixed, day(23)) == []
    # It stays while the latest entry is in the 14 days ending on the reference date ...
    assert reason_codes(span, day(36)) == ["over_three_weeks"]  # window days 23..36
    assert reason_codes(span, day(37)) == []  # latest entry is 15 days back
    # ... and only the 42 days ending on the reference date are read.
    long_ago = [Entry(day(n)) for n in (1, 2, 44)]
    assert reason_codes(long_ago, day(44)) == []  # days 1 and 2 are 43 and 42 days back
    inside = [Entry(day(n)) for n in (3, 4, 44)]
    assert reason_codes(inside, day(44)) == ["over_three_weeks"]  # day 3 is 41 days back


def test_rated_high_is_a_pain_rating_of_7_or_more_in_the_week() -> None:
    assert reason_codes([Entry(day(1), severity=6)], day(1)) == []
    assert reason_codes([Entry(day(1), severity=7)], day(7)) == ["rated_high"]
    assert reason_codes([Entry(day(1), severity=7)], day(8)) == []
    assert reason_codes([Entry(day(1), severity=9, kind="soreness")], day(1)) == []


def test_reasons_come_in_rule_order_once_each() -> None:
    entries = [
        Entry(day(1), severity=8, participation="could_not_train", flags=["sudden_onset"]),
        Entry(day(2), severity=8, flags=["night_pain", "sudden_onset"]),
        Entry(day(3), severity=2, participation="reduced", flags=["swelling"]),
        Entry(day(-25), severity=2),
    ]
    expected = [
        "changed_training",
        "flag:night_pain",
        "flag:swelling",
        "flag:sudden_onset",
        "several_days",
        "over_three_weeks",
        "rated_high",
    ]
    assert reason_codes(entries, day(3)) == expected
    assert evaluate_guidance(entries, day(3)).model_dump() == guidance(*expected)
    assert evaluate_guidance([], day(3)).model_dump() == NO_GUIDANCE
    # Dates near the calendar's start do not overflow.
    assert reason_codes([Entry(date.min, severity=9)], date.min) == ["rated_high"]


# --- the area list -----------------------------------------------------------------------------


def test_knowledge_base_has_the_18_areas_and_maps_every_region_but_whole_body(
    kb: KnowledgeBase,
) -> None:
    assert list(kb.body_areas) == EIGHTEEN_AREAS
    assert kb.region_to_area == REGION_TO_AREA
    assert set(kb.body_regions) - set(kb.region_to_area) == {"whole_body"}
    assert kb.area_of_region("forearm_wrist") == "forearm"
    assert kb.area_of_region("whole_body") is None and kb.area_of_region(None) is None
    # The areas are not load regions: none was added to the 21 regions plus whole_body.
    assert len(kb.body_regions) == 22
    assert {"head", "wrist", "thoracic_spine", "abdomen", "hip_groin"}.isdisjoint(kb.body_regions)
    assert all(find_violations(area.name) == [] for area in kb.body_areas.values())


def test_areas_endpoint_serves_the_lists_with_display_names(
    auth_client: TestClient, client: TestClient, kb: KnowledgeBase
) -> None:
    assert client.get(AREAS_URL).status_code == 401
    res = auth_client.get(AREAS_URL)
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"kb_version", "areas", "region_to_area", "sides", "participation", "flags"}
    assert body["kb_version"] == kb.version
    assert [area["id"] for area in body["areas"]] == EIGHTEEN_AREAS
    assert body["areas"][0] == {"id": "head", "name": "Head"}
    assert {area["id"]: area["name"] for area in body["areas"]}["hip_groin"] == "Hip and groin"
    assert body["region_to_area"] == REGION_TO_AREA
    assert body["sides"] == [
        {"id": "left", "label": "Left"},
        {"id": "right", "label": "Right"},
        {"id": "both", "label": "Both sides"},
        {"id": "centre", "label": "Centre"},
    ]
    assert body["participation"] == [
        {"id": "none", "label": "No"},
        {"id": "full_with_symptoms", "label": "Trained fully but felt it"},
        {"id": "reduced", "label": "Did less or changed it"},
        {"id": "could_not_train", "label": "Could not train"},
    ]
    assert [flag["id"] for flag in body["flags"]] == list(SORENESS_FLAGS)
    assert body["flags"][0] == {"id": "night_pain", "label": "Woke me at night"}


# --- create ------------------------------------------------------------------------------------


def test_old_client_entry_with_only_region_id_is_valid_and_shows_under_its_area(
    auth_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    res = auth_client.post(
        SORENESS_URL,
        json={"date": day(1).isoformat(), "region_id": "forearm_wrist", "severity": 4,
              "kind": "soreness"},
    )  # fmt: skip
    assert res.status_code == 201, res.text
    body = res.json()
    assert (body["region_id"], body["region_name"]) == ("forearm_wrist", "Forearm and wrist")
    assert (body["area"], body["area_name"]) == ("forearm", "Forearm")
    assert (body["side"], body["participation"], body["flags"]) == (None, None, [])
    assert body["guidance"] == NO_GUIDANCE == body["guidance_today"]
    (row,) = db_session.scalars(select(SorenessEntry)).all()
    assert (row.region_id, row.area, row.side, row.participation, row.flags) == (
        "forearm_wrist",
        None,
        None,
        None,
        None,
    )


def test_new_entry_stores_area_side_participation_and_flags(
    auth_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    res = auth_client.post(
        SORENESS_URL,
        json={
            "date": day(1).isoformat(),
            "area": "abdomen",
            "side": "left",
            "severity": 4,
            "kind": "pain",
            "participation": "full_with_symptoms",
            "flags": ["sudden_onset", "night_pain", "sudden_onset"],
            "note": SECRET_NOTE,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert (body["region_id"], body["region_name"]) == (None, "Abdomen")
    assert (body["area"], body["area_name"], body["side"]) == ("abdomen", "Abdomen", "left")
    assert body["participation"] == "full_with_symptoms"
    assert body["flags"] == ["night_pain", "sudden_onset"]  # fixed order, no duplicate
    assert body["guidance"] == guidance("flag:night_pain", "flag:sudden_onset")
    (row,) = db_session.scalars(select(SorenessEntry)).all()
    assert (row.region_id, row.area, row.side, row.participation, row.flags, row.note) == (
        None,
        "abdomen",
        "left",
        "full_with_symptoms",
        ["night_pain", "sudden_onset"],
        SECRET_NOTE,
    )


def test_every_area_is_accepted_and_head_has_no_region(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    for area in EIGHTEEN_AREAS:
        res = api_create_soreness(auth_client, region_id=None, area=area)
        assert res.status_code == 201, res.text
        assert (res.json()["area"], res.json()["region_id"]) == (area, None)


def test_area_and_region_may_both_be_sent_and_the_area_sent_wins(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    body = api_create_soreness(auth_client, region_id="forearm_wrist", area="wrist").json()
    assert (body["region_id"], body["area"], body["area_name"]) == (
        "forearm_wrist",
        "wrist",
        "Wrist",
    )
    assert body["region_name"] == "Forearm and wrist"


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"region_id": None, "area": "nose"}, "unknown_area"),
        ({"area": "forearm_wrist"}, "unknown_area"),  # a region id is not an area id
        ({"region_id": "head", "area": "head"}, "unknown_region"),  # an area id is not a region
    ],
)
def test_unknown_area_or_region_is_422(
    auth_client: TestClient,
    db_session: Session,
    clock: list[datetime],
    overrides: dict[str, Any],
    code: str,
) -> None:
    res = api_create_soreness(auth_client, **overrides)
    assert res.status_code == 422, res.text
    assert res.json()["detail"]["code"] == code
    assert db_session.scalars(select(SorenessEntry)).all() == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"region_id": None},  # neither area nor region
        {"side": "middle"},
        {"side": "LEFT"},
        {"participation": "a_bit"},
        {"flags": ["bleeding"]},
        {"flags": "night_pain"},
        {"area": "Not Valid"},
    ],
)
def test_invalid_new_fields_are_422(
    auth_client: TestClient, db_session: Session, clock: list[datetime], overrides: dict[str, Any]
) -> None:
    res = api_create_soreness(auth_client, **overrides)
    assert res.status_code == 422, res.text
    assert isinstance(res.json()["detail"], list)
    assert db_session.scalars(select(SorenessEntry)).all() == []


# --- guidance through the API ------------------------------------------------------------------


def _log(client: TestClient, n: int, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"date": day(n), "region_id": None, "area": "knee", "kind": "pain"}
    body.update(overrides)
    res = api_create_soreness(client, **body)
    assert res.status_code == 201, res.text
    return dict(res.json())


def test_guidance_is_per_area_and_side(auth_client: TestClient, clock: list[datetime]) -> None:
    """Right knee on days 1 and 2, left knee on day 3: three knee days, but no side has three."""
    _log(auth_client, 1, side="right")
    _log(auth_client, 2, side="right")
    assert _log(auth_client, 3, side="left")["guidance"] == NO_GUIDANCE
    assert _log(auth_client, 3)["guidance"] == NO_GUIDANCE  # side not stated: its own group
    assert _log(auth_client, 3, area="ankle", side="right")["guidance"] == NO_GUIDANCE
    assert _log(auth_client, 3, side="right")["guidance"] == guidance("several_days")

    body = api_get_soreness(auth_client, day(1), day(3)).json()
    rows = [(g["area"], g["area_name"], g["side"], g["reasons"]) for g in body["guidance_by_area"]]
    assert rows == [
        ("knee", "Knee", "left", []),
        ("knee", "Knee", "right", ["several_days"]),
        ("knee", "Knee", None, []),
        ("ankle", "Ankle", "right", []),
    ]
    shown = body["guidance_by_area"][1]
    assert {k: shown[k] for k in ("show", "reasons", "reason_details", "message")} == guidance(
        "several_days"
    )
    assert set(shown) == {
        "area", "area_name", "side", "show", "reasons", "reason_details", "message",
    }  # fmt: skip
    assert body["guidance_by_region"] == {}  # no entry named a load region


def test_region_entries_and_area_entries_for_the_same_place_count_together(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    """An old client logs `hip_flexors` and `hip_adductors`, a new one logs `hip_groin`: all
    three are the hip-and-groin area (no side), so the third pain day shows the reason, and
    the older per-region view reports it for both regions."""
    api_create_soreness(auth_client, date=day(1), region_id="hip_flexors", kind="pain")
    api_create_soreness(auth_client, date=day(2), region_id="hip_adductors", kind="pain")
    third = _log(auth_client, 3, area="hip_groin")
    assert third["guidance"] == guidance("several_days")
    body = api_get_soreness(auth_client, day(1), day(3)).json()
    assert [(g["area"], g["side"], g["reasons"]) for g in body["guidance_by_area"]] == [
        ("hip_groin", None, ["several_days"])
    ]
    assert body["guidance_by_region"] == {
        "hip_adductors": guidance("several_days"),
        "hip_flexors": guidance("several_days"),
    }


def test_whole_body_region_entries_have_no_area_and_their_own_row(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    body = api_create_soreness(
        auth_client, date=day(1), region_id="whole_body", kind="pain", severity=8
    ).json()
    assert (body["area"], body["area_name"]) == (None, None)
    assert body["guidance"] == guidance("rated_high")
    listed = api_get_soreness(auth_client, day(1), day(1)).json()
    assert [(g["area"], g["area_name"], g["side"]) for g in listed["guidance_by_area"]] == [
        ("whole_body", "Whole body (systemic)", None)
    ]
    assert listed["guidance_by_region"] == {"whole_body": guidance("rated_high")}


def test_could_not_train_once_and_a_tick_show_at_once_for_soreness(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    stopped = _log(auth_client, 1, kind="soreness", severity=2, participation="could_not_train")
    assert stopped["guidance"] == guidance("changed_training")
    ticked = _log(auth_client, 1, area="foot", kind="soreness", severity=1, flags=["hurts_to_walk"])
    assert ticked["guidance"] == guidance("flag:hurts_to_walk")
    once = _log(auth_client, 1, area="elbow", participation="reduced")
    assert once["guidance"] == NO_GUIDANCE
    twice = _log(auth_client, 5, area="elbow", participation="reduced")
    assert twice["guidance"] == guidance("changed_training")


def test_over_three_weeks_through_the_api_and_back_filled_guidance_today(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    clock[0] = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)  # today is day 23
    _log(auth_client, 10)
    assert _log(auth_client, 23)["guidance"] == NO_GUIDANCE
    back_filled = _log(auth_client, 1)
    assert back_filled["guidance"] == NO_GUIDANCE  # as of day 1: one entry
    assert back_filled["guidance_today"] == guidance("over_three_weeks")  # days 1, 10, 23
    body = api_get_soreness(auth_client, day(23), day(23)).json()
    assert [item["guidance"] for item in body["items"]] == [guidance("over_three_weeks")]
    assert [g["reasons"] for g in body["guidance_by_area"]] == [["over_three_weeks"]]


def test_deleting_the_entry_with_the_tick_removes_the_reason(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    ticked = _log(auth_client, 1, flags=["locking_giving_way"])
    _log(auth_client, 2)
    assert api_get_soreness(auth_client, day(1), day(2)).json()["guidance_by_area"][0][
        "reasons"
    ] == ["flag:locking_giving_way"]
    assert auth_client.delete(f"{SORENESS_URL}/{ticked['id']}").status_code == 204
    assert api_get_soreness(auth_client, day(1), day(2)).json()["guidance_by_area"][0] == {
        **NO_GUIDANCE,
        "area": "knee",
        "area_name": "Knee",
        "side": None,
    }


def test_another_athletes_ticks_never_feed_my_guidance(
    auth_client: TestClient, other_client: TestClient, clock: list[datetime]
) -> None:
    _log(other_client, 1, side="right", participation="could_not_train", flags=["swelling"])
    mine = _log(auth_client, 1, side="right")
    assert mine["guidance"] == NO_GUIDANCE
    assert api_get_soreness(auth_client, day(1), day(1)).json()["guidance_by_area"] == [
        {**NO_GUIDANCE, "area": "knee", "area_name": "Knee", "side": "right"}
    ]


def test_logs_never_contain_the_area_side_ticks_or_answer(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture, clock: list[datetime]
) -> None:
    with caplog.at_level(logging.DEBUG):
        _log(
            auth_client,
            1,
            area="lumbosacral",
            side="left",
            severity=9,
            participation="could_not_train",
            flags=["numbness_weakness"],
            note=SECRET_NOTE,
        )
        assert api_get_soreness(auth_client, day(1), day(2)).status_code == 200
        assert auth_client.get(AREAS_URL).status_code == 200
    assert any("soreness entry created" in r.getMessage() for r in caplog.records)
    for secret in (SECRET_NOTE, "kumquat", "lumbosacral", "Lower back", "numbness",
                   "could_not_train", "side=", "changed_training", GUIDANCE_MESSAGE):  # fmt: skip
        assert secret not in caplog.text, secret


def test_guidance_window_constants_are_the_documented_ones() -> None:
    assert soreness_service.GUIDANCE_WINDOW_DAYS == 7
    assert soreness_service.STATEMENT_WINDOW_DAYS == 14
    assert soreness_service.LOOKBACK_DAYS == 42
    assert soreness_service.LONG_SPAN_DAYS == 21 and soreness_service.LONG_SPAN_ENTRIES == 3
    assert soreness_service.CHANGED_TRAINING_ENTRIES == 2


# --- shared reads and minors -------------------------------------------------------------------


@pytest.fixture()
def world(fastapi_app: FastAPI, session_factory: sessionmaker[Session]) -> Iterator[World]:
    fastapi_app.dependency_overrides[get_now] = Clock(NOW)
    instance = World(fastapi_app, session_factory)
    try:
        yield instance
    finally:
        instance.close()


SHARED_DAY = date(2026, 10, 6)
SHARED_RANGE = {"start": "2026-10-05", "end": "2026-10-11"}


def _shared_entry(owner: Any) -> None:
    res = owner.client.post(
        SORENESS_URL,
        json={
            "date": SHARED_DAY.isoformat(),
            "area": "shoulder",
            "side": "right",
            "severity": 5,
            "kind": "pain",
            "participation": "could_not_train",
            "flags": ["night_pain"],
            "note": SECRET_NOTE,
        },
    )
    assert res.status_code == 201, res.text


def test_shared_viewer_with_the_soreness_grant_sees_the_reasons_never_the_note(
    world: World,
) -> None:
    owner, coach, other = world.person("Owner"), world.person("Coach"), world.person("Other")
    world.grant(owner, coach, "coach", ["soreness"])
    world.grant(owner, other, "coach", ["training", "load", "wellness", "matches"])
    _shared_entry(owner)
    res = coach.client.get(f"{SHARED}/{owner.athlete_id}/soreness", params=SHARED_RANGE)
    assert res.status_code == 200, res.text
    assert SECRET_NOTE not in res.text and "kumquat" not in res.text
    body = res.json()
    (item,) = body["items"]
    assert item["note"] is None
    assert (item["area"], item["side"], item["flags"], item["participation"]) == (
        "shoulder",
        "right",
        ["night_pain"],
        "could_not_train",
    )
    expected = guidance("changed_training", "flag:night_pain")
    assert item["guidance"] == expected
    assert body["guidance_by_area"] == [
        {**expected, "area": "shoulder", "area_name": "Shoulder", "side": "right"}
    ]
    # Every other category together does not open soreness.
    denied = other.client.get(f"{SHARED}/{owner.athlete_id}/soreness", params=SHARED_RANGE)
    assert denied.status_code == 404 and denied.json() == NOT_FOUND


def test_a_minors_pain_log_needs_the_guardian_approved_grant(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    guardian, coach = world.person("Guardian"), world.person("Coach")
    world.link(guardian, teen)
    _shared_entry(teen)
    url = f"{SHARED}/{teen.athlete_id}/soreness"
    # A guardian link alone exposes nothing; a grant the guardian has not approved, nothing.
    assert guardian.client.get(url, params=SHARED_RANGE).json() == NOT_FOUND
    world.grant(teen, coach, "coach", ["soreness"], status="pending_guardian")
    assert coach.client.get(url, params=SHARED_RANGE).json() == NOT_FOUND


def test_a_minors_pain_log_is_shared_once_a_guardian_approved_it(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    guardian, coach = world.person("Guardian"), world.person("Coach")
    world.link(guardian, teen)
    _shared_entry(teen)
    world.grant(teen, coach, "coach", ["soreness"], approver=guardian)
    res = coach.client.get(f"{SHARED}/{teen.athlete_id}/soreness", params=SHARED_RANGE)
    assert res.status_code == 200, res.text
    assert SECRET_NOTE not in res.text
    assert res.json()["items"][0]["guidance"]["reasons"] == ["changed_training", "flag:night_pain"]
