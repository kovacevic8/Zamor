"""Rest days and logging coverage (2026-12-02; docs/API.md "Rest days" and "GET /load/weekly",
docs/LOAD_MODEL.md section 6.16, docs/DATA_MODEL.md "Rest days";
docs/research/app-data-audit.md B2).

A day is in exactly one state: logged, rest, not logged, still to come. A rest mark is a stated
fact without a number: the last tests check that no total, comparison or rolling average
changes when days are marked.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_now
from app.core.sharing import CATEGORY_OF_TABLE, SENSITIVE_CATEGORIES, DataCategory
from app.db.models import RestDay
from app.load_engine.coverage import count_states, day_state, days_not_logged, week_coverage
from app.schemas.load import DayState
from tests.conftest import api_create_session

WEEKLY_URL = "/api/v1/load/weekly"
REST_URL = "/api/v1/rest-days"
MONDAY = date(2026, 10, 5)
D = timedelta
THURSDAY_NOON = datetime(2026, 10, 8, 12, 0, tzinfo=UTC)
"""The request clock of the API tests: Thursday of the week starting `MONDAY`."""


@pytest.fixture()
def thursday(fastapi_app: FastAPI) -> None:
    fastapi_app.dependency_overrides[get_now] = lambda: THURSDAY_NOON


def create_on(client: TestClient, day: date, **overrides: Any) -> dict[str, Any]:
    return api_create_session(client, session_date=day.isoformat(), **overrides)


def weekly(client: TestClient, start: date) -> dict[str, Any]:
    res = client.get(WEEKLY_URL, params={"start": start.isoformat()})
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def mark(client: TestClient, day: date) -> Any:
    return client.put(f"{REST_URL}/{day.isoformat()}")


# --- pure functions ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("has_session", "is_rest_day", "offset", "expected"),
    [
        (True, False, 0, DayState.LOGGED),
        (True, True, 0, DayState.LOGGED),  # the session wins over a rest mark
        (True, False, 2, DayState.LOGGED),  # a session dated ahead is still a logged day
        (False, True, -1, DayState.REST),
        (False, True, 0, DayState.REST),  # today can be a rest day
        (False, False, -1, DayState.NOT_LOGGED),
        (False, False, 0, DayState.NOT_LOGGED),
        (False, False, 1, DayState.UPCOMING),
        (False, True, 1, DayState.UPCOMING),  # a day ahead is still to come whatever is marked
    ],
)
def test_day_state(has_session: bool, is_rest_day: bool, offset: int, expected: DayState) -> None:
    today = MONDAY + D(days=3)
    state = day_state(
        today + D(days=offset), has_session=has_session, is_rest_day=is_rest_day, today=today
    )
    assert state is expected


def test_count_states_puts_every_day_in_exactly_one_state() -> None:
    counts = count_states(
        MONDAY,
        MONDAY + D(days=6),
        session_dates={MONDAY, MONDAY + D(days=2)},
        rest_dates={MONDAY + D(days=1), MONDAY + D(days=2), MONDAY + D(days=6)},
        today=MONDAY + D(days=3),
    )
    assert counts == {
        DayState.LOGGED: 2,
        DayState.REST: 1,  # Tuesday; Wednesday has a session, Sunday is still to come
        DayState.NOT_LOGGED: 1,  # Thursday (today)
        DayState.UPCOMING: 3,
    }
    assert sum(counts.values()) == 7


def test_count_states_of_an_empty_range_is_all_zero() -> None:
    counts = count_states(MONDAY, MONDAY - D(days=1), session_dates=(), rest_dates=(), today=MONDAY)
    assert set(counts.values()) == {0}


def test_days_not_logged_counts_from_the_first_session_and_up_to_today() -> None:
    first = MONDAY - D(days=7)
    last = MONDAY - D(days=1)
    kwargs: dict[str, Any] = {
        "session_dates": {first + D(days=2)},
        "rest_dates": {first + D(days=3)},
        "today": MONDAY + D(days=3),
    }
    # days before the first session are not "not logged": Wed has the session, Thu is rest,
    # Fri, Sat and Sun are not logged
    assert days_not_logged(first, last, since=first + D(days=2), **kwargs) == 3
    # an athlete with no session has nothing to count
    assert days_not_logged(first, last, since=None, **kwargs) is None
    # a window that ends before the first session has nothing to count
    assert days_not_logged(first, last, since=MONDAY, **kwargs) is None
    # days after today are not counted
    assert (
        days_not_logged(
            MONDAY,
            MONDAY + D(days=6),
            session_dates={MONDAY},
            rest_dates=(),
            today=MONDAY + D(days=2),
            since=MONDAY,
        )
        == 2
    )


def test_week_coverage_counts_and_completeness() -> None:
    coverage = week_coverage(
        MONDAY,
        session_dates={MONDAY - D(days=10), MONDAY, MONDAY + D(days=2)},
        rest_dates={MONDAY + D(days=1), MONDAY - D(days=9)},
        today=MONDAY + D(days=3),
        since=MONDAY - D(days=10),
    )
    assert coverage.days_elapsed == 4
    assert coverage.days_logged == 2
    assert coverage.rest_days == 1
    assert coverage.days_not_logged == 1
    assert coverage.days_upcoming == 3
    assert coverage.completeness == pytest.approx(3 / 4)
    # previous week: no session or rest mark in it, all 7 days after the first session
    assert coverage.previous_week_days_not_logged == 7
    # the 28 days before: counted from the first session (10 days), less the session day and
    # the rest day
    assert coverage.four_week_days_not_logged == 8
    # 7 days ending Sunday, up to Thursday: Mon logged, Tue rest, Wed logged, Thu not logged
    assert coverage.ewma_7_days_not_logged == 1
    # 28 days ending Sunday, from the first session and up to today: 14 days, 3 logged, 2 rest
    assert coverage.ewma_28_days_not_logged == 9


def test_week_coverage_of_a_week_still_to_come_has_no_completeness() -> None:
    coverage = week_coverage(
        MONDAY, session_dates=(), rest_dates=(), today=MONDAY - D(days=1), since=None
    )
    assert coverage.days_elapsed == 0
    assert coverage.days_upcoming == 7
    assert coverage.completeness is None
    assert coverage.previous_week_days_not_logged is None
    assert coverage.ewma_7_days_not_logged is None


def test_week_coverage_of_a_completed_week_never_exceeds_one() -> None:
    days = {MONDAY + D(days=k) for k in range(7)}
    coverage = week_coverage(
        MONDAY, session_dates=days, rest_dates=days, today=MONDAY + D(days=30), since=MONDAY
    )
    assert coverage.completeness == 1.0
    assert coverage.rest_days == 0  # every day has a session: the marks are ignored


# --- endpoints --------------------------------------------------------------------------------


def test_rest_day_endpoints_need_a_signed_in_athlete(client: TestClient) -> None:
    day = MONDAY.isoformat()
    assert client.put(f"{REST_URL}/{day}").status_code == 401
    assert client.delete(f"{REST_URL}/{day}").status_code == 401
    assert client.get(REST_URL, params={"start": day, "end": day}).status_code == 401


@pytest.mark.usefixtures("thursday")
def test_mark_list_and_unmark(auth_client: TestClient, db_session: Session) -> None:
    res = mark(auth_client, MONDAY + D(days=1))
    assert res.status_code == 200, res.text
    assert res.json() == {"date": "2026-10-06"}
    # idempotent: marking again keeps one row
    assert mark(auth_client, MONDAY + D(days=1)).status_code == 200
    assert len(db_session.scalars(select(RestDay)).all()) == 1
    assert mark(auth_client, MONDAY).status_code == 200

    listed = auth_client.get(REST_URL, params={"start": "2026-10-01", "end": "2026-10-31"})
    assert listed.status_code == 200
    assert listed.json() == {
        "items": [{"date": "2026-10-05"}, {"date": "2026-10-06"}],
        "start": "2026-10-01",
        "end": "2026-10-31",
    }

    assert auth_client.delete(f"{REST_URL}/2026-10-06").status_code == 204
    assert auth_client.delete(f"{REST_URL}/2026-10-06").status_code == 404
    listed = auth_client.get(REST_URL, params={"start": "2026-10-01", "end": "2026-10-31"})
    assert listed.json()["items"] == [{"date": "2026-10-05"}]


@pytest.mark.usefixtures("thursday")
def test_a_day_still_to_come_cannot_be_marked(auth_client: TestClient) -> None:
    assert mark(auth_client, MONDAY + D(days=3)).status_code == 200  # today
    res = mark(auth_client, MONDAY + D(days=4))
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "date_in_future"


def test_range_is_validated(auth_client: TestClient) -> None:
    backwards = auth_client.get(REST_URL, params={"start": "2026-10-06", "end": "2026-10-05"})
    assert backwards.status_code == 422
    assert backwards.json()["detail"]["code"] == "invalid_range"
    too_long = auth_client.get(REST_URL, params={"start": "2026-01-01", "end": "2026-10-05"})
    assert too_long.status_code == 422
    assert auth_client.put(f"{REST_URL}/not-a-date").status_code == 422


@pytest.mark.usefixtures("thursday")
def test_rest_days_are_private_to_their_athlete(
    auth_client: TestClient, other_client: TestClient
) -> None:
    assert mark(auth_client, MONDAY).status_code == 200
    window = {"start": "2026-10-01", "end": "2026-10-31"}
    assert other_client.get(REST_URL, params=window).json()["items"] == []
    # another athlete cannot remove it, and learns nothing: 404 as for a day never marked
    assert other_client.delete(f"{REST_URL}/{MONDAY.isoformat()}").status_code == 404
    assert auth_client.get(REST_URL, params=window).json()["items"] == [{"date": "2026-10-05"}]
    assert weekly(other_client, MONDAY)["coverage"]["rest_days"] == 0


def test_rest_days_share_the_training_category_and_are_not_sensitive() -> None:
    """Shared only where training sessions are shared (the brief's most conservative option)."""
    assert CATEGORY_OF_TABLE["rest_days"] is DataCategory.TRAINING
    assert CATEGORY_OF_TABLE["rest_days"] is CATEGORY_OF_TABLE["sessions"]
    assert DataCategory.TRAINING not in SENSITIVE_CATEGORIES


# --- GET /load/weekly: states and coverage ----------------------------------------------------


@pytest.mark.usefixtures("thursday")
def test_weekly_reports_one_state_per_day(auth_client: TestClient) -> None:
    create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)
    create_on(auth_client, MONDAY + D(days=2))  # no duration or RPE: still a logged day
    assert mark(auth_client, MONDAY + D(days=1)).status_code == 200
    body = weekly(auth_client, MONDAY)
    assert [day["state"] for day in body["days"]] == [
        "logged",
        "rest",
        "logged",
        "not_logged",  # Thursday: today, nothing yet
        "upcoming",
        "upcoming",
        "upcoming",
    ]
    coverage = body["coverage"]
    assert coverage["today"] == "2026-10-08"
    assert coverage["days_elapsed"] == 4
    assert coverage["days_logged"] == 2
    assert coverage["rest_days"] == 1
    assert coverage["days_not_logged"] == 1
    assert coverage["days_upcoming"] == 3
    assert coverage["completeness"] == pytest.approx(0.75)
    # the first session is this Monday: nothing before it is "not logged"
    assert coverage["previous_week_days_not_logged"] is None
    assert coverage["four_week_days_not_logged"] is None
    assert coverage["ewma_7_days_not_logged"] == 1
    assert coverage["ewma_28_days_not_logged"] == 1


@pytest.mark.usefixtures("thursday")
def test_a_rest_mark_on_a_day_with_a_session_is_ignored(auth_client: TestClient) -> None:
    create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)
    assert mark(auth_client, MONDAY).status_code == 200
    body = weekly(auth_client, MONDAY)
    assert body["days"][0]["state"] == "logged"
    assert body["coverage"]["rest_days"] == 0
    assert body["coverage"]["days_logged"] == 1


@pytest.mark.usefixtures("thursday")
def test_earlier_windows_count_their_not_logged_days(auth_client: TestClient) -> None:
    """A completed earlier week with 2 sessions and 2 rest days has 3 days not logged; the 28
    days before the shown week start at the first session."""
    previous = MONDAY - D(days=7)
    create_on(auth_client, previous, duration_min=60, session_rpe=5)
    create_on(auth_client, previous + D(days=3), duration_min=60, session_rpe=5)
    for offset in (1, 5):
        assert mark(auth_client, previous + D(days=offset)).status_code == 200
    create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)
    coverage = weekly(auth_client, MONDAY)["coverage"]
    assert coverage["previous_week_days_not_logged"] == 3
    assert coverage["four_week_days_not_logged"] == 3
    # the 7 days ending at the week's end, counted up to today: Mon logged; Tue, Wed, Thu not
    assert coverage["ewma_7_days_not_logged"] == 3
    # the 28 days ending at the week's end, from the first session: the 3 of last week plus 3
    assert coverage["ewma_28_days_not_logged"] == 6
    # the completed week itself, seen from Thursday: all 7 days elapsed
    earlier = weekly(auth_client, previous)["coverage"]
    assert earlier["days_elapsed"] == 7
    assert earlier["days_upcoming"] == 0
    assert earlier["completeness"] == pytest.approx(4 / 7)
    assert earlier["days_not_logged"] == 3


@pytest.mark.usefixtures("thursday")
def test_marking_rest_days_changes_no_load_value(auth_client: TestClient) -> None:
    """No imputation: totals, comparisons, monotony and the engine's own `completeness` are
    identical before and after. From engine 0.8.0 the rolling averages are the one exception
    (LOAD_MODEL.md section 6.6): a rest day is fed as 0 where a not-logged day is skipped, so
    marking rest days moves `ewma_7` / `ewma_28` (and the plain counts `rest_days` and
    `ewma_days_fed`). Until 0.8.0 both kinds of day were read as 0 and nothing moved."""
    create_on(auth_client, MONDAY - D(days=7), duration_min=60, session_rpe=7)
    create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)
    before = weekly(auth_client, MONDAY)
    for day in (MONDAY - D(days=6), MONDAY - D(days=5), MONDAY + D(days=1)):
        assert mark(auth_client, day).status_code == 200
    after = weekly(auth_client, MONDAY)

    assert after["coverage"]["rest_days"] == 1
    assert after["coverage"]["previous_week_days_not_logged"] == 4
    assert before["coverage"]["previous_week_days_not_logged"] == 6
    assert after["days"][1]["state"] == "rest"
    assert after["days"][1]["session_rpe_load"] == 0  # a rest day still adds 0 AU

    rolling = {"ewma_7", "ewma_28", "ewma_days_fed", "rest_days"}

    def without_coverage(body: dict[str, Any]) -> dict[str, Any]:
        rest = {k: v for k, v in body.items() if k != "coverage" and k not in rolling}
        rest["days"] = [{k: v for k, v in day.items() if k != "state"} for day in body["days"]]
        return rest

    assert without_coverage(after) == without_coverage(before)
    # Before: fed 420 (last Monday) and 300 (this Monday); every other day is not logged.
    # lambda_7 = 0.25: 420 -> 0.25 x 300 + 0.75 x 420 = 390
    assert before["ewma_7"] == pytest.approx(390.0)
    assert (before["ewma_days_fed"], before["rest_days"]) == (2, 0)
    # After: fed 420, 0, 0 (two rest days last week), 300, 0 (Tuesday's rest day).
    # 420 -> 315 -> 236.25 -> 0.25 x 300 + 0.75 x 236.25 = 252.1875 -> 189.140625
    assert after["ewma_7"] == pytest.approx(189.140625)
    # lambda_28 = 2/29: ((420 x (27/29)^2) x 27/29 + 300 x 2/29) x 27/29 = 334.8449
    assert after["ewma_28"] == pytest.approx(
        ((420 * (27 / 29) ** 2) * 27 / 29 + 300 * 2 / 29) * 27 / 29
    )
    assert (after["ewma_days_fed"], after["rest_days"]) == (5, 1)
    assert after["completeness"] == before["completeness"] == pytest.approx(1 / 7)


def test_the_engines_own_output_has_no_states_or_coverage() -> None:
    """They are set by the endpoint for the athlete's own view; the engine's output is unchanged,
    so `ENGINE_VERSION` is not bumped and no stored estimate becomes stale."""
    from app.knowledge.loader import load_knowledge_base
    from app.load_engine.aggregate import weekly_summary

    kb = load_knowledge_base()
    summary = weekly_summary([], MONDAY, kb=kb, kb_version=kb.version, engine_version="x")
    assert summary.coverage is None
    assert all(day.state is None for day in summary.days)
