"""Phase 3 privacy and guidance edge cases (T6a): AC3.3 and AC3.4.

AC3.3: wellness, soreness, vocabulary and report endpoints are athlete-scoped (401 without a
cookie, 404 / empty for another athlete's rows); no Phase 1-2 response carries wellness or
soreness data; the `DataCategory` registry covers every table owned by an athlete; logs never
carry notes, phrases or ratings; a minor's data behaves exactly like an adult's.

AC3.4: the pain guidance rule at its boundaries (severity 6/7, runs across month and year
ends, same-day entries, deleting a middle day) and the guidance copy itself.

The Phase 3 services read a frozen clock (2026-10-10 12:00 UTC); no network, no real model.
"""

import logging
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import ForeignKey

from app.core.sharing import (
    ACCOUNT_METADATA_TABLES,
    CATEGORY_OF_TABLE,
    OWNER_ONLY_TABLES,
    ROW_CATEGORY_TABLES,
    SENSITIVE_CATEGORIES,
    DataCategory,
)
from app.db.base import Base
from app.safety.language import find_violations
from app.services.soreness import GUIDANCE_MESSAGE, REASON_TEXT
from tests.conftest import (
    KB_ACTIVITIES_URL,
    REPORTS_REGENERATE_URL,
    REPORTS_WEEKLY_URL,
    SESSIONS_URL,
    SORENESS_URL,
    VOCABULARY_URL,
    WELLNESS_URL,
    FakeLLMProvider,
    api_create_session,
    api_create_soreness,
    api_explain,
    api_get_soreness,
    api_get_wellness,
    api_parse,
    api_put_wellness,
    api_upsert_vocabulary,
    api_weekly,
    api_weekly_report,
    collect_keys,
    freeze_phase3_clock,
    make_activity,
    make_client,
    make_session,
    signup,
)

NOW = datetime(2026, 10, 10, 12, 0, tzinfo=UTC)
TODAY = date(2026, 10, 10)
WEEK = date(2026, 10, 5)  # Monday of the frozen week
WELLNESS_NOTE = "SENTINEL-WELLNESS slept in the car"
SORENESS_NOTE = "SENTINEL-SORENESS twinge after serves"
PHRASE = "zebra quokka drill"
NARRATIVE = "SENTINEL-NARRATIVE you logged two sessions."


def _guidance(*codes: str) -> dict[str, Any]:
    return {
        "show": bool(codes),
        "reasons": list(codes),
        "reason_details": [{"code": code, "text": REASON_TEXT[code]} for code in codes],
        "message": GUIDANCE_MESSAGE if codes else None,
    }


NO_GUIDANCE = _guidance()
# Medical and biomechanics review 2026-12-04 (package H): the reasons `severe` / `persistent`
# became `rated_high` (a pain rating of 7 or more in the week) and `several_days` (pain on 3 or
# more days of the week, consecutive or not). The constant names are kept.
SEVERE = _guidance("rated_high")
PERSISTENT = _guidance("several_days")
WELLNESS_KEYS = {"sleep_quality", "fatigue", "stress", "soreness", "wellness", "vs_usual"}
SORENESS_KEYS = {"severity", "guidance", "guidance_by_region", "region_name"}
NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}


@pytest.fixture(autouse=True)
def frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    freeze_phase3_clock(monkeypatch, NOW)


def _seed_self_report(client: TestClient) -> dict[str, Any]:
    """A session, a check-in, a pain entry and a phrase with distinctive values."""
    session = api_create_session(
        client, session_date=WEEK.isoformat(), duration_min=60, session_rpe=6
    )
    wellness = api_put_wellness(
        client, WEEK, sleep_quality=1, fatigue=7, stress=7, soreness=7, note=WELLNESS_NOTE
    )
    assert wellness.status_code == 200, wellness.text
    pain = api_create_soreness(
        client, date=WEEK.isoformat(), region_id="achilles", severity=9, kind="pain",
        note=SORENESS_NOTE,
    )  # fmt: skip
    assert pain.status_code == 201, pain.text
    phrase = api_upsert_vocabulary(client, PHRASE, "tennis_footwork_drill")
    assert phrase.status_code == 201, phrase.text
    return {
        "session_id": str(session["id"]),
        "soreness_id": pain.json()["id"],
        "vocabulary_id": phrase.json()["id"],
    }


# --- AC3.3: 401 / 404 matrix --------------------------------------------------------------------

PHASE3_ENDPOINTS: list[tuple[str, str, dict[str, str], dict[str, Any] | None]] = [
    ("GET", VOCABULARY_URL, {}, None),
    ("POST", VOCABULARY_URL, {}, {"phrase": "x", "canonical_id": "tennis_footwork_drill"}),
    ("DELETE", f"{VOCABULARY_URL}/{uuid.UUID(int=7)}", {}, None),
    ("PUT", f"{WELLNESS_URL}/2026-10-05", {}, {"sleep_quality": 5, "fatigue": 3, "stress": 2,
                                               "soreness": 4}),
    ("GET", WELLNESS_URL, {"start": "2026-10-01", "end": "2026-10-07"}, None),
    ("DELETE", f"{WELLNESS_URL}/2026-10-05", {}, None),
    ("POST", SORENESS_URL, {}, {"date": "2026-10-05", "region_id": "knee", "severity": 3,
                                "kind": "pain"}),
    ("GET", SORENESS_URL, {"start": "2026-10-01", "end": "2026-10-07"}, None),
    ("DELETE", f"{SORENESS_URL}/{uuid.UUID(int=7)}", {}, None),
    ("GET", REPORTS_WEEKLY_URL, {"start": "2026-10-05"}, None),
    ("POST", REPORTS_REGENERATE_URL, {"start": "2026-10-05"}, None),
]  # fmt: skip


@pytest.mark.parametrize(("method", "path", "params", "body"), PHASE3_ENDPOINTS)
def test_every_phase3_endpoint_is_401_without_a_cookie_and_stores_nothing(
    client: TestClient,
    auth_client: TestClient,
    method: str,
    path: str,
    params: dict[str, str],
    body: dict[str, Any] | None,
) -> None:
    client.cookies.clear()
    res = client.request(method, path, params=params, json=body)
    assert res.status_code == 401, res.text
    assert res.json()["detail"]["code"] == "not_authenticated"
    # nothing was written for anyone
    assert auth_client.get(VOCABULARY_URL).json()["items"] == []
    assert api_get_wellness(auth_client, "2026-10-01", "2026-10-07").json()["items"] == []
    assert api_get_soreness(auth_client, "2026-10-01", "2026-10-07").json()["items"] == []


def test_another_athletes_rows_are_404_or_invisible_everywhere(
    auth_client: TestClient, other_client: TestClient, fake_narrator: FakeLLMProvider
) -> None:
    mine = _seed_self_report(auth_client)
    # Bo cannot delete Ana's rows by id or by date.
    for path in (
        f"{VOCABULARY_URL}/{mine['vocabulary_id']}",
        f"{SORENESS_URL}/{mine['soreness_id']}",
        f"{WELLNESS_URL}/{WEEK.isoformat()}",
    ):
        res = other_client.delete(path)
        assert res.status_code == 404, path
        assert res.json() == NOT_FOUND
    # Bo's reads show nothing of Ana's.
    assert other_client.get(VOCABULARY_URL).json()["items"] == []
    wellness = api_get_wellness(other_client, WEEK - timedelta(days=30), TODAY).json()
    assert wellness["items"] == []
    assert all(b["mean_28d"] is None for b in wellness["baselines"])
    soreness = api_get_soreness(other_client, WEEK - timedelta(days=30), TODAY).json()
    assert soreness["items"] == [] and soreness["guidance_by_region"] == {}
    report = api_weekly_report(other_client, WEEK).json()
    assert report["status"] == "unavailable" and report["paragraphs"] == []
    assert (
        other_client.post(REPORTS_REGENERATE_URL, params={"start": str(WEEK)}).json()["status"]
        == "unavailable"
    )
    assert fake_narrator.client.calls == []
    # Bo's own upsert of the same phrase / day creates his own rows, never touching Ana's.
    assert (
        api_upsert_vocabulary(other_client, PHRASE, "tennis_groundstroke_rally").status_code == 201
    )
    assert api_put_wellness(other_client, WEEK, fatigue=1).status_code == 200
    [ana_phrase] = auth_client.get(VOCABULARY_URL).json()["items"]
    assert ana_phrase["canonical_id"] == "tennis_footwork_drill"
    [ana_day] = api_get_wellness(auth_client, WEEK, WEEK).json()["items"]
    assert (ana_day["fatigue"], ana_day["note"]) == (7, WELLNESS_NOTE)
    # and Ana's rows are all still there
    assert auth_client.delete(f"{SORENESS_URL}/{mine['soreness_id']}").status_code == 204
    assert auth_client.delete(f"{WELLNESS_URL}/{WEEK.isoformat()}").status_code == 204
    assert auth_client.delete(f"{VOCABULARY_URL}/{mine['vocabulary_id']}").status_code == 204


# --- AC3.3: no Phase 1-2 response carries wellness or soreness data ----------------------------


def _phase12_responses(client: TestClient, session_id: str) -> dict[str, Any]:
    responses = {
        "me": client.get("/api/v1/auth/me"),
        "sessions": client.get(SESSIONS_URL),
        "session": client.get(f"{SESSIONS_URL}/{session_id}"),
        "weekly": api_weekly(client, WEEK),
        "weekly_prev": api_weekly(client, WEEK - timedelta(days=7)),
        "explain": api_explain(client, session_id),
        "kb": client.get(KB_ACTIVITIES_URL),
        "recompute": client.post("/api/v1/load/recompute", params={"force": "true"}),
        "health": client.get("/health"),
    }
    for name, res in responses.items():
        assert res.status_code == 200, (name, res.text)
    return {name: res.json() for name, res in responses.items()}


def _assert_no_self_report(bodies: dict[str, Any], raw: list[str]) -> None:
    for name, body in bodies.items():
        keys: set[str] = set()
        collect_keys(body, keys)
        assert not keys & WELLNESS_KEYS, name
        assert not keys & SORENESS_KEYS, name
    for text in raw:
        for sentinel in ("SENTINEL-WELLNESS", "SENTINEL-SORENESS", PHRASE, "slept in the car"):
            assert sentinel not in text


def test_no_phase1_or_2_response_contains_wellness_or_soreness(auth_client: TestClient) -> None:
    seeded = _seed_self_report(auth_client)
    before = _phase12_responses(auth_client, seeded["session_id"])
    # Removing every self-report row changes none of the Phase 1-2 responses' load numbers.
    raw = [
        auth_client.get(SESSIONS_URL).text,
        auth_client.get(f"{SESSIONS_URL}/{seeded['session_id']}").text,
        api_weekly(auth_client, WEEK).text,
        api_explain(auth_client, seeded["session_id"]).text,
    ]
    _assert_no_self_report(before, raw)
    auth_client.delete(f"{WELLNESS_URL}/{WEEK.isoformat()}")
    auth_client.delete(f"{SORENESS_URL}/{seeded['soreness_id']}")
    after = api_weekly(auth_client, WEEK).json()
    assert after == before["weekly"]


# --- AC3.3: registry --------------------------------------------------------------------------


def _owned_through_fk(table: Any) -> bool:
    targets = {"athletes", "sessions", "activities"}
    return any(
        isinstance(fk, ForeignKey) and fk.column.table.name in targets
        for column in table.columns
        for fk in column.foreign_keys
    )


def test_every_table_with_a_foreign_key_to_athlete_data_has_a_category() -> None:
    """Stronger than the column-name check in test_sharing: any table whose rows point at an
    athlete, a session or an activity (whatever the column is called) needs a category.

    Phase 5: the sharing metadata tables (`grants`, `guardian_invites`, `guardian_links`,
    `access_log`) point at an athlete but are not data a grant can expose; they are registered
    explicitly in `ACCOUNT_METADATA_TABLES` instead (never in both registries), so a new table
    still cannot fall outside the model unnoticed."""
    tables = {t.name: t for t in Base.metadata.sorted_tables}
    owned = {name for name, table in tables.items() if _owned_through_fk(table)}
    assert ACCOUNT_METADATA_TABLES.isdisjoint(CATEGORY_OF_TABLE)
    assert OWNER_ONLY_TABLES.isdisjoint(CATEGORY_OF_TABLE)
    assert OWNER_ONLY_TABLES.isdisjoint(ACCOUNT_METADATA_TABLES)
    # Phase 7b T3: `records` takes its category per row (`ROW_CATEGORY_TABLES`, mapped through
    # `category_of_record_type` before `authorize`).
    assert set(ROW_CATEGORY_TABLES).isdisjoint(CATEGORY_OF_TABLE)
    missing = (
        owned
        - set(CATEGORY_OF_TABLE)
        - ACCOUNT_METADATA_TABLES
        - OWNER_ONLY_TABLES
        - set(ROW_CATEGORY_TABLES)
    )
    assert not missing, f"tables without a DataCategory: {sorted(missing)}"
    assert owned & ACCOUNT_METADATA_TABLES == ACCOUNT_METADATA_TABLES
    for name in ("wellness_checkins", "soreness_entries"):
        assert CATEGORY_OF_TABLE[name] in SENSITIVE_CATEGORIES
    assert CATEGORY_OF_TABLE["wellness_checkins"] is DataCategory.WELLNESS
    assert CATEGORY_OF_TABLE["soreness_entries"] is DataCategory.SORENESS


# --- AC3.3: logs ------------------------------------------------------------------------------


def test_logs_never_contain_self_report_text_or_ratings_across_a_full_flow(
    auth_client: TestClient,
    fake_llm: FakeLLMProvider,
    fake_narrator: FakeLLMProvider,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG):
        seeded = _seed_self_report(auth_client)
        api_put_wellness(auth_client, WEEK + timedelta(days=1), fatigue=6, note=WELLNESS_NOTE)
        api_get_wellness(auth_client, WEEK, TODAY)
        api_create_soreness(
            auth_client, date=str(WEEK + timedelta(days=1)), region_id="achilles", severity=8,
            kind="pain", note=SORENESS_NOTE,
        )  # fmt: skip
        api_get_soreness(auth_client, WEEK, TODAY)
        auth_client.get(VOCABULARY_URL)
        # parse: vocabulary path, phrase inside longer text, history and repeat paths
        api_parse(auth_client, fake_llm, PHRASE, [])
        api_parse(
            auth_client,
            fake_llm,
            f"20 min {PHRASE} like last time",
            [make_session([make_activity(name_raw=PHRASE, canonical_id=None)])],
        )
        api_parse(auth_client, fake_llm, "same as last time", [])
        # weekly report with wellness facts
        fake_narrator.set(
            [{"paragraphs": [{"text": NARRATIVE, "session_ids": [seeded["session_id"]]}]}]
        )
        assert api_weekly_report(auth_client, WEEK).json()["status"] == "ok"
        # deletes
        auth_client.delete(f"{SORENESS_URL}/{seeded['soreness_id']}")
        auth_client.delete(f"{WELLNESS_URL}/{WEEK.isoformat()}")
        auth_client.delete(f"{VOCABULARY_URL}/{seeded['vocabulary_id']}")
    text = caplog.text
    assert "parse completed" in text and "weekly report" in text
    for secret in (
        "SENTINEL", "slept in the car", "twinge", PHRASE, "zebra", "quokka", "achilles",
        "Achilles", "sleep_quality", "fatigue", "stress=", "severity", "kind=pain",
    ):  # fmt: skip
        assert secret not in text, secret
    for record in caplog.records:
        assert not re.search(r"\b(sleep|fatigue|stress|soreness)\w*[=:]\s*\d", record.getMessage())


# --- AC3.3: minors ----------------------------------------------------------------------------


def _shape(node: Any) -> Any:
    """The key structure of a JSON value (values dropped)."""
    if isinstance(node, dict):
        return {k: _shape(v) for k, v in sorted(node.items())}
    if isinstance(node, list):
        return [_shape(node[0])] if node else []
    return type(node).__name__


def test_a_minors_self_report_behaves_exactly_like_an_adults(
    fastapi_app: FastAPI, auth_client: TestClient, other_client: TestClient
) -> None:
    fifteen_years_ago = TODAY.replace(year=TODAY.year - 15).isoformat()
    with make_client(fastapi_app) as minor:
        res = signup(minor, email="kid@example.com", date_of_birth=fifteen_years_ago)
        assert res.status_code == 201, res.text
        assert res.json()["athlete"]["is_minor"] is True
        kid = _seed_self_report(minor)
        adult = _seed_self_report(auth_client)

        # same response shapes as an adult's: no extra fields, nothing exposed or hidden
        for path, params in (
            (VOCABULARY_URL, {}),
            (WELLNESS_URL, {"start": str(WEEK), "end": str(TODAY)}),
            (SORENESS_URL, {"start": str(WEEK), "end": str(TODAY)}),
        ):
            kid_body = minor.get(path, params=params).json()
            adult_body = auth_client.get(path, params=params).json()
            assert _shape(kid_body) == _shape(adult_body), path
        assert api_get_soreness(minor, WEEK, TODAY).json()["guidance_by_region"]["achilles"] == (
            SEVERE
        )

        # another adult sees nothing of the minor's
        for path in (
            f"{VOCABULARY_URL}/{kid['vocabulary_id']}",
            f"{SORENESS_URL}/{kid['soreness_id']}",
        ):
            assert other_client.delete(path).status_code == 404
        assert other_client.get(VOCABULARY_URL).json()["items"] == []
        assert api_get_wellness(other_client, WEEK, TODAY).json()["items"] == []
        assert api_get_soreness(other_client, WEEK, TODAY).json()["items"] == []
        assert other_client.get(f"{SESSIONS_URL}/{kid['session_id']}").status_code == 404

        # the minor's Phase 1-2 responses carry no self-report data either
        _assert_no_self_report(_phase12_responses(minor, kid["session_id"]), [])
        assert adult["session_id"] != kid["session_id"]


# --- AC3.4: guidance boundaries -----------------------------------------------------------------


def _pain(client: TestClient, day: date, severity: int = 3, region: str = "knee") -> Any:
    res = api_create_soreness(
        client, date=day.isoformat(), region_id=region, severity=severity, kind="pain"
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.mark.parametrize(("severity", "expected"), [(6, NO_GUIDANCE), (7, SEVERE), (10, SEVERE)])
def test_severity_boundary_on_create_and_in_the_range_read(
    auth_client: TestClient, severity: int, expected: dict[str, Any]
) -> None:
    assert _pain(auth_client, TODAY, severity)["guidance"] == expected
    body = api_get_soreness(auth_client, TODAY, TODAY).json()
    assert body["guidance_by_region"]["knee"] == expected
    assert body["items"][0]["guidance"] == expected


def test_severe_pain_older_than_the_window_no_longer_shows_on_a_later_read(
    auth_client: TestClient,
) -> None:
    _pain(auth_client, TODAY - timedelta(days=7), severity=9)  # 8 days ending today: outside
    # docs/API.md (changed by the review): every region with an entry in the range or in the
    # 42 days ending on `end` is listed; a rating outside the 7-day window shows nothing.
    assert api_get_soreness(auth_client, TODAY, TODAY).json()["guidance_by_region"] == {
        "knee": NO_GUIDANCE
    }
    week = api_get_soreness(auth_client, TODAY - timedelta(days=7), TODAY).json()
    assert week["guidance_by_region"] == {"knee": NO_GUIDANCE}  # in range, outside the window
    assert week["items"][0]["guidance"] == SEVERE  # as of its own date
    assert (
        api_get_soreness(auth_client, TODAY - timedelta(days=1), TODAY - timedelta(days=1)).json()[
            "guidance_by_region"
        ]["knee"]
        == SEVERE
    )


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        ((date(2026, 9, 30), date(2026, 10, 1), date(2026, 10, 2)), PERSISTENT),  # month end
        ((date(2025, 12, 31), date(2026, 1, 1), date(2026, 1, 2)), PERSISTENT),  # year end
        ((date(2026, 2, 27), date(2026, 2, 28), date(2026, 3, 1)), PERSISTENT),  # non-leap Feb
        # 29th missing. Changed by the review: 3 pain days in the week no longer need to be
        # consecutive, so this shows too (it did not under "3 consecutive days").
        ((date(2024, 2, 28), date(2024, 3, 1), date(2024, 3, 2)), PERSISTENT),
        ((date(2024, 2, 28), date(2024, 2, 29), date(2024, 3, 1)), PERSISTENT),  # leap day
    ],
)
def test_runs_across_month_and_year_boundaries(
    auth_client: TestClient, days: tuple[date, date, date], expected: dict[str, Any]
) -> None:
    for day in days:
        last = _pain(auth_client, day)
    assert last["guidance"] == expected
    body = api_get_soreness(auth_client, days[0], days[-1]).json()
    assert body["guidance_by_region"]["knee"] == expected


def test_three_entries_on_one_day_count_as_one_date(auth_client: TestClient) -> None:
    for _ in range(3):
        created = _pain(auth_client, TODAY)
    assert created["guidance"] == NO_GUIDANCE
    _pain(auth_client, TODAY - timedelta(days=1))
    _pain(auth_client, TODAY - timedelta(days=1))
    assert api_get_soreness(auth_client, TODAY, TODAY).json()["guidance_by_region"]["knee"] == (
        NO_GUIDANCE
    )  # two dates, five entries
    _pain(auth_client, TODAY - timedelta(days=2))
    assert api_get_soreness(auth_client, TODAY, TODAY).json()["guidance_by_region"]["knee"] == (
        PERSISTENT
    )


def test_deleting_the_middle_day_breaks_persistence_only_when_the_day_is_empty(
    auth_client: TestClient,
) -> None:
    d1, d2, d3 = (TODAY - timedelta(days=n) for n in (2, 1, 0))
    _pain(auth_client, d1)
    middle_a = _pain(auth_client, d2)
    middle_b = _pain(auth_client, d2)
    assert _pain(auth_client, d3)["guidance"] == PERSISTENT

    assert auth_client.delete(f"{SORENESS_URL}/{middle_a['id']}").status_code == 204
    body = api_get_soreness(auth_client, d1, d3).json()
    assert body["guidance_by_region"]["knee"] == PERSISTENT  # d2 still has an entry

    assert auth_client.delete(f"{SORENESS_URL}/{middle_b['id']}").status_code == 204
    body = api_get_soreness(auth_client, d1, d3).json()
    assert body["guidance_by_region"]["knee"] == NO_GUIDANCE
    assert [i["guidance"] for i in body["items"]] == [NO_GUIDANCE, NO_GUIDANCE]


def test_a_soreness_entry_never_bridges_a_pain_gap(auth_client: TestClient) -> None:
    _pain(auth_client, TODAY - timedelta(days=2))
    res = api_create_soreness(
        auth_client, date=(TODAY - timedelta(days=1)).isoformat(), severity=10, kind="soreness"
    )
    assert res.json()["guidance"] == NO_GUIDANCE
    assert _pain(auth_client, TODAY)["guidance"] == NO_GUIDANCE


FORBIDDEN_IN_GUIDANCE = [
    re.compile(r"diagnos", re.IGNORECASE),
    re.compile(r"tendin", re.IGNORECASE),
    re.compile(r"\btear", re.IGNORECASE),
    re.compile(r"\bstrains?\b", re.IGNORECASE),
    re.compile(r"fracture", re.IGNORECASE),
    re.compile(r"injur", re.IGNORECASE),
]


def test_every_guidance_message_served_is_the_safe_constant(auth_client: TestClient) -> None:
    created = _pain(auth_client, TODAY, severity=8)
    for day in (1, 2):
        _pain(auth_client, TODAY - timedelta(days=day), region="shoulder")
    body = api_get_soreness(auth_client, TODAY - timedelta(days=6), TODAY).json()
    messages = {created["guidance"]["message"]}
    messages |= {g["message"] for g in body["guidance_by_region"].values() if g["show"]}
    messages |= {i["guidance"]["message"] for i in body["items"] if i["guidance"]["show"]}
    assert messages == {GUIDANCE_MESSAGE}
    assert find_violations(GUIDANCE_MESSAGE) == []
    for pattern in FORBIDDEN_IN_GUIDANCE:
        assert not pattern.search(GUIDANCE_MESSAGE), pattern.pattern
    assert "qualified professional" in GUIDANCE_MESSAGE
