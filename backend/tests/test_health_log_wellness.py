"""Health log, package H4 (medical and biomechanics review 2026-12-04; docs/API.md "Wellness"):
self-reported `sleep_hours` on the check-in and the "different from your usual" comparison.

The comparison is with the athlete's own 28 days before the date: `above` / `below` only at
one sample standard deviation or more from their mean and with at least 14 logged days;
closer is `about`; fewer days is `not_enough_days`. Every expected value is worked out by
hand in the test. Old clients keep working: `sleep_hours` is optional and `vs_usual` keeps its
shape.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import WellnessCheckin
from app.safety.language import find_violations
from app.schemas.wellness import COMPARISON_LABELS, COMPARISON_METRICS, WELLNESS_METRICS
from app.services import wellness as wellness_service
from app.services.wellness import compare_with_usual, sleep_summary
from tests.conftest import WELLNESS_URL, api_get_wellness, api_put_wellness
from tests.test_permissions import NOW, SHARED, Clock, World

DAY = date(2026, 10, 30)
D = timedelta
NOT_ENOUGH = {
    "status": "not_enough_days",
    "label": "not enough days yet",
    "mean_28d": None,
    "sd_28d": None,
}


@pytest.fixture()
def clock(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    holder = [datetime(2026, 10, 30, 12, 0, tzinfo=UTC)]
    monkeypatch.setattr("app.services.wellness.utcnow", lambda: holder[0])
    return holder


# --- the pure comparison -----------------------------------------------------------------------


def test_comparison_labels_are_fixed_and_safe() -> None:
    assert COMPARISON_LABELS == {
        "above": "above your usual",
        "below": "below your usual",
        "about": "about your usual",
        "not_enough_days": "not enough days yet",
    }
    assert all(find_violations(label) == [] for label in COMPARISON_LABELS.values())
    assert (*WELLNESS_METRICS, "sleep_hours") == COMPARISON_METRICS
    assert wellness_service.MIN_COMPARISON_DAYS == 14 and wellness_service.BASELINE_DAYS == 28


@pytest.mark.parametrize("days", [0, 1, 13])
def test_fewer_than_14_days_is_not_enough_days_with_the_count(days: int) -> None:
    result = compare_with_usual(7, [1.0] * days)
    assert result.model_dump() == {**NOT_ENOUGH, "days_used": days}


def test_one_standard_deviation_is_the_line() -> None:
    """Seven 6.5s and seven 8.5s: mean 7.5, sample SD sqrt(14 / 13) = 1.0377."""
    usual = [6.5] * 7 + [8.5] * 7
    about = compare_with_usual(8.5, usual)
    assert about.model_dump() == {
        "status": "about",
        "label": "about your usual",
        "days_used": 14,
        "mean_28d": 7.5,
        "sd_28d": 1.04,
    }
    assert compare_with_usual(6.5, usual).status == "about"
    assert compare_with_usual(9.0, usual).status == "above"  # 1.5 away
    assert compare_with_usual(6.0, usual).status == "below"
    assert compare_with_usual(7.5, usual).status == "about"


def test_a_standard_deviation_of_zero_makes_any_different_value_count() -> None:
    usual = [8.0] * 20
    assert compare_with_usual(8.0, usual).model_dump() == {
        "status": "about",
        "label": "about your usual",
        "days_used": 20,
        "mean_28d": 8.0,
        "sd_28d": 0.0,
    }
    assert compare_with_usual(8.5, usual).status == "above"
    assert compare_with_usual(7.5, usual).status == "below"


@dataclass(frozen=True)
class Night:
    date: date
    sleep_hours: float | None = None
    sleep_quality: int = 4
    fatigue: int = 4
    stress: int = 4
    soreness: int = 4


def test_sleep_summary_is_a_7_day_mean_ending_on_the_date_and_the_28_days_before() -> None:
    nights = [
        Night(DAY, 6.0),  # in the 7-day mean, never in its own 28-day baseline
        Night(DAY - D(days=1), 8.0),
        Night(DAY - D(days=3), None),  # a check-in without hours: not a logged night
        Night(DAY - D(days=6), 7.0),  # first day of the 7-day window
        Night(DAY - D(days=7), 10.0),  # outside the 7 days, inside the 28
        Night(DAY - D(days=28), 5.0),  # inside the 28
        Night(DAY - D(days=29), 1.0),  # outside both
    ]
    summary = sleep_summary(nights, DAY)
    assert summary.model_dump() == {
        "mean_7d": 7.0,  # (6 + 8 + 7) / 3
        "days_7d": 3,
        "mean_28d": 7.5,  # (8 + 7 + 10 + 5) / 4
        "sd_28d": None,  # fewer than 14 nights
        "days_logged": 4,
    }
    empty = sleep_summary([Night(DAY)], DAY)
    assert empty.model_dump() == {
        "mean_7d": None,
        "days_7d": 0,
        "mean_28d": None,
        "sd_28d": None,
        "days_logged": 0,
    }
    assert sleep_summary([Night(date.min, 8.0)], date.min).days_7d == 1  # no overflow


# --- the API -----------------------------------------------------------------------------------


def test_old_client_without_sleep_hours_still_works(
    auth_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    res = auth_client.put(
        f"{WELLNESS_URL}/{DAY}",
        json={"sleep_quality": 5, "fatigue": 3, "stress": 2, "soreness": 4},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["sleep_hours"] is None
    assert body["vs_usual"] == dict.fromkeys(WELLNESS_METRICS)
    assert body["comparison"] == {
        **{metric: {**NOT_ENOUGH, "days_used": 0} for metric in WELLNESS_METRICS},
        "sleep_hours": None,  # nothing to compare: no hours this day
    }
    assert body["sleep"] == {
        "mean_7d": None,
        "days_7d": 0,
        "mean_28d": None,
        "sd_28d": None,
        "days_logged": 0,
    }
    (row,) = db_session.scalars(select(WellnessCheckin)).all()
    assert row.sleep_hours is None


@pytest.mark.parametrize("hours", [0, 0.5, 7, 7.5, 16])
def test_sleep_hours_accepts_half_hour_steps_from_0_to_16(
    auth_client: TestClient, db_session: Session, clock: list[datetime], hours: float
) -> None:
    res = api_put_wellness(auth_client, DAY, sleep_hours=hours)
    assert res.status_code == 200, res.text
    assert res.json()["sleep_hours"] == hours
    (row,) = db_session.scalars(select(WellnessCheckin)).all()
    assert row.sleep_hours == hours


@pytest.mark.parametrize("hours", [-0.5, 16.5, 7.25, 7.1, "eight", 24])
def test_sleep_hours_outside_the_scale_is_422(
    auth_client: TestClient, db_session: Session, clock: list[datetime], hours: Any
) -> None:
    res = api_put_wellness(auth_client, DAY, sleep_hours=hours)
    assert res.status_code == 422, res.text
    assert res.json()["detail"][0]["loc"] == ["body", "sleep_hours"]
    assert db_session.scalars(select(WellnessCheckin)).all() == []


def test_replacing_a_check_in_without_hours_clears_them(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    assert api_put_wellness(auth_client, DAY, sleep_hours=8).json()["sleep_hours"] == 8
    assert api_put_wellness(auth_client, DAY).json()["sleep_hours"] is None


def _nights(client: TestClient, hours_by_offset: dict[int, float | None], **ratings: int) -> None:
    for offset, hours in hours_by_offset.items():
        res = api_put_wellness(client, DAY - D(days=offset), sleep_hours=hours, **ratings)
        assert res.status_code == 200, res.text


def test_comparison_needs_14_logged_days_and_reports_the_days_used(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    """13 prior nights of 8 hours: nothing is called different, however far off today is.
    The 14th makes the comparison: SD 0, so 6 hours is `below` and 8 is `about`."""
    _nights(auth_client, dict.fromkeys(range(1, 14), 8.0))
    body = api_put_wellness(auth_client, DAY, sleep_hours=3, fatigue=7).json()
    assert body["comparison"]["sleep_hours"] == {**NOT_ENOUGH, "days_used": 13}
    assert body["comparison"]["fatigue"] == {**NOT_ENOUGH, "days_used": 13}
    assert body["vs_usual"]["fatigue"] is None
    assert body["sleep"]["mean_28d"] == 8.0 and body["sleep"]["sd_28d"] is None

    _nights(auth_client, {14: 8.0})
    body = api_put_wellness(auth_client, DAY, sleep_hours=6, fatigue=7).json()
    assert body["comparison"]["sleep_hours"] == {
        "status": "below",
        "label": "below your usual",
        "days_used": 14,
        "mean_28d": 8.0,
        "sd_28d": 0.0,
    }
    assert body["comparison"]["fatigue"] == {
        "status": "above",
        "label": "above your usual",
        "days_used": 14,
        "mean_28d": 3.0,
        "sd_28d": 0.0,
    }
    assert body["vs_usual"]["fatigue"] == "above your usual"
    assert body["vs_usual"]["stress"] == "about your usual"
    assert set(body["vs_usual"]) == set(WELLNESS_METRICS)  # the older field has no sleep_hours
    assert (
        api_put_wellness(auth_client, DAY, sleep_hours=8).json()["comparison"]["sleep_hours"][
            "status"
        ]
        == "about"
    )


def test_sleep_hours_days_are_counted_apart_from_the_ratings(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    """20 prior check-ins but hours on only 10 of them: the ratings can be compared, the
    hours cannot yet. Ratings: fatigue 2 on ten days and 4 on ten -> mean 3, SD 1.03."""
    for offset in range(1, 21):
        hours = 7.5 if offset <= 10 else None
        _nights(auth_client, {offset: hours}, fatigue=2 if offset % 2 else 4)
    body = api_put_wellness(auth_client, DAY, sleep_hours=4, fatigue=4).json()
    assert body["comparison"]["sleep_hours"] == {**NOT_ENOUGH, "days_used": 10}
    assert body["comparison"]["fatigue"] == {
        "status": "about",  # 1.0 away, inside one SD of 1.03
        "label": "about your usual",
        "days_used": 20,
        "mean_28d": 3.0,
        "sd_28d": 1.03,
    }
    assert (
        api_put_wellness(auth_client, DAY, fatigue=5).json()["comparison"]["fatigue"]["status"]
        == "above"
    )
    assert body["sleep"] == {
        "mean_7d": 7.0,  # days -6..0: six nights of 7.5 and today's 4 -> 49 / 7
        "days_7d": 7,
        "mean_28d": 7.5,
        "sd_28d": None,
        "days_logged": 10,
    }


def test_range_returns_sleep_as_of_end_and_each_items_comparison(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    _nights(auth_client, {3: 9.5, 2: 6.0, 1: 7.5, 0: 8.0})
    body = api_get_wellness(auth_client, DAY - D(days=2), DAY).json()
    assert [item["sleep_hours"] for item in body["items"]] == [6.0, 7.5, 8.0]
    assert body["sleep"] == {
        "mean_7d": 7.75,  # (9.5 + 6 + 7.5 + 8) / 4
        "days_7d": 4,
        "mean_28d": 7.67,  # the 28 days before `end`: (9.5 + 6 + 7.5) / 3
        "sd_28d": None,
        "days_logged": 3,
    }
    assert body["items"][-1]["sleep"]["mean_7d"] == 7.75
    assert body["items"][0]["sleep"] == {
        "mean_7d": 7.75,  # as of day -2: 9.5 and 6
        "days_7d": 2,
        "mean_28d": None,
        "sd_28d": None,
        "days_logged": 1,
    }
    assert all(set(item["comparison"]) == set(COMPARISON_METRICS) for item in body["items"])
    assert [b["metric"] for b in body["baselines"]] == list(WELLNESS_METRICS)


def test_comparison_only_uses_the_callers_own_days(
    auth_client: TestClient, other_client: TestClient, clock: list[datetime]
) -> None:
    _nights(other_client, dict.fromkeys(range(1, 20), 4.0))
    body = api_put_wellness(auth_client, DAY, sleep_hours=9).json()
    assert body["comparison"]["sleep_hours"] == {**NOT_ENOUGH, "days_used": 0}
    assert body["sleep"]["days_logged"] == 0


def test_shared_wellness_carries_the_hours_under_the_wellness_grant_and_no_note(
    fastapi_app: Any, session_factory: Any
) -> None:
    from app.api.deps import get_now

    fastapi_app.dependency_overrides[get_now] = Clock(NOW)
    world = World(fastapi_app, session_factory)
    try:
        owner, coach, other = world.person("Owner"), world.person("Coach"), world.person("Other")
        world.grant(owner, coach, "coach", ["wellness"])
        world.grant(owner, other, "coach", ["training", "load", "soreness", "matches"])
        res = owner.client.put(
            f"{WELLNESS_URL}/2026-10-06",
            json={"sleep_quality": 5, "fatigue": 3, "stress": 2, "soreness": 4,
                  "sleep_hours": 7.5, "note": "SENTINEL-SLEEP-NOTE"},
        )  # fmt: skip
        assert res.status_code == 200, res.text
        url = f"{SHARED}/{owner.athlete_id}/wellness"
        params = {"start": "2026-10-05", "end": "2026-10-11"}
        seen = coach.client.get(url, params=params)
        assert seen.status_code == 200, seen.text
        assert "SENTINEL-SLEEP-NOTE" not in seen.text
        (item,) = seen.json()["items"]
        assert item["sleep_hours"] == 7.5 and item["note"] is None
        assert other.client.get(url, params=params).status_code == 404
    finally:
        world.close()


def test_openapi_documents_sleep_hours_and_the_comparison(client: TestClient) -> None:
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    hours = schemas["WellnessIn"]["properties"]["sleep_hours"]["anyOf"][0]
    assert (hours["minimum"], hours["maximum"], hours["multipleOf"]) == (0.0, 16.0, 0.5)
    assert "sleep_hours" not in schemas["WellnessIn"]["required"]
    comparison = schemas["WellnessComparison"]
    assert comparison["properties"]["status"]["enum"] == [
        "above",
        "below",
        "about",
        "not_enough_days",
    ]
    assert set(comparison["required"]) == {"status", "label", "days_used", "mean_28d", "sd_28d"}
