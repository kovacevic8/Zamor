"""`/api/v1/health-problems` and `/api/v1/measurements` (health log, package H6; docs/API.md
"Health problems", "Measurements").

Two record types the athlete keeps about themselves. A health problem has no field for a cause
or a condition name, and its only derived value is the band of the days missed. A measurement
is returned exactly as entered: no threshold, band, colour or comparison. Both are owner-only:
401 without a cookie, 404 for another athlete's row, no shared route.
"""

import logging
import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.sharing import CATEGORY_OF_TABLE, OWNER_ONLY_TABLES
from app.db.models import HealthProblem, Measurement
from app.safety.language import find_violations
from app.schemas.health_records import (
    MEASUREMENT_KIND_LABELS,
    MEASUREMENT_KINDS,
    days_missed_band,
)
from tests.conftest import make_client, signup

PROBLEMS = "/api/v1/health-problems"
MEASUREMENTS = "/api/v1/measurements"
SECRET = "XYZZY-2288 pickled kumquat physio said"
NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.services.health_records.utcnow", lambda: datetime(2026, 10, 10, 12, 0, tzinfo=UTC)
    )


def problem(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"onset_date": "2026-10-01", "area": "shoulder"}
    body.update(overrides)
    return body


def measurement(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "date": "2026-10-01",
        "kind": "shoulder_internal_rotation_deg",
        "left_value": 62,
        "right_value": 48,
        "unit": "deg",
    }
    body.update(overrides)
    return body


def _count(db: Session, model: Any) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


# --- health problems ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("days", "band"),
    [(0, "none"), (1, "1-7"), (7, "1-7"), (8, "8-28"), (28, "8-28"), (29, "over-28"),
     (400, "over-28")],
)  # fmt: skip
def test_days_missed_bands(days: int, band: str) -> None:
    assert days_missed_band(days) == band


def test_create_a_health_problem_with_every_field(
    auth_client: TestClient, db_session: Session
) -> None:
    res = auth_client.post(
        PROBLEMS,
        json=problem(
            side="right",
            sudden_onset=True,
            days_missed=9,
            end_date="2026-10-09",
            note=f" {SECRET} ",
        ),
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert set(body) == {
        "id", "onset_date", "area", "area_name", "side", "sudden_onset", "days_missed",
        "days_missed_band", "end_date", "note",
    }  # fmt: skip
    assert uuid.UUID(body["id"])
    assert {k: v for k, v in body.items() if k != "id"} == {
        "onset_date": "2026-10-01",
        "area": "shoulder",
        "area_name": "Shoulder",
        "side": "right",
        "sudden_onset": True,
        "days_missed": 9,
        "days_missed_band": "8-28",
        "end_date": "2026-10-09",
        "note": SECRET,
    }
    (row,) = db_session.scalars(select(HealthProblem)).all()
    assert (row.onset_date, row.area, row.side, row.sudden_onset, row.days_missed) == (
        date(2026, 10, 1),
        "shoulder",
        "right",
        True,
        9,
    )


def test_minimal_health_problem_defaults(auth_client: TestClient) -> None:
    body = auth_client.post(PROBLEMS, json=problem(area="head")).json()
    assert (body["area_name"], body["side"], body["sudden_onset"]) == ("Head", None, None)
    assert (body["days_missed"], body["days_missed_band"]) == (0, "none")
    assert (body["end_date"], body["note"]) == (None, None)


def test_a_health_problem_has_no_field_for_a_cause_or_a_condition(
    auth_client: TestClient, client: TestClient, db_session: Session
) -> None:
    for extra in ("diagnosis", "condition", "cause", "tissue", "severity", "region_id"):
        res = auth_client.post(PROBLEMS, json=problem(**{extra: "x"}))
        assert res.status_code == 422, extra
    assert _count(db_session, HealthProblem) == 0
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    for name in ("HealthProblemIn", "HealthProblemOut"):
        fields = set(schemas[name]["properties"])
        assert fields.isdisjoint({"diagnosis", "condition", "cause", "tissue", "pathology"})
    assert {column.name for column in HealthProblem.__table__.columns} == {
        "id", "athlete_id", "onset_date", "area", "side", "sudden_onset", "days_missed",
        "end_date", "note", "created_at", "updated_at",
    }  # fmt: skip


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"area": "nose"}, "unknown_area"),
        ({"area": "forearm_wrist"}, "unknown_area"),  # a load region is not a body area
        ({"onset_date": "2026-10-11"}, "date_in_future"),
        ({"end_date": "2026-10-11"}, "date_in_future"),
    ],
)
def test_health_problem_business_errors(
    auth_client: TestClient, db_session: Session, overrides: dict[str, Any], code: str
) -> None:
    res = auth_client.post(PROBLEMS, json=problem(**overrides))
    assert res.status_code == 422, res.text
    assert res.json()["detail"]["code"] == code
    assert _count(db_session, HealthProblem) == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"end_date": "2026-09-30"},  # before it started
        {"days_missed": -1},
        {"days_missed": 3651},
        {"days_missed": 2.5},
        {"side": "middle"},
        {"sudden_onset": "sort of"},
        {"note": "n" * 501},
        {"area": None},
        {"onset_date": None},
    ],
)
def test_invalid_health_problems_are_422(
    auth_client: TestClient, db_session: Session, overrides: dict[str, Any]
) -> None:
    res = auth_client.post(PROBLEMS, json=problem(**overrides))
    assert res.status_code == 422, res.text
    assert isinstance(res.json()["detail"], list)
    assert _count(db_session, HealthProblem) == 0


def test_list_get_replace_and_delete_a_health_problem(
    auth_client: TestClient, db_session: Session
) -> None:
    older = auth_client.post(PROBLEMS, json=problem(onset_date="2026-08-01", area="knee")).json()
    newer = auth_client.post(PROBLEMS, json=problem(days_missed=3)).json()
    listed = auth_client.get(PROBLEMS).json()
    assert listed["total"] == 2
    assert [item["id"] for item in listed["items"]] == [newer["id"], older["id"]]  # newest first
    assert auth_client.get(f"{PROBLEMS}/{newer['id']}").json() == newer

    res = auth_client.put(
        f"{PROBLEMS}/{newer['id']}", json=problem(days_missed=30, end_date="2026-10-10")
    )
    assert res.status_code == 200, res.text
    assert (res.json()["days_missed_band"], res.json()["end_date"]) == ("over-28", "2026-10-10")
    assert res.json()["id"] == newer["id"] and _count(db_session, HealthProblem) == 2
    bad = auth_client.put(f"{PROBLEMS}/{newer['id']}", json=problem(area="nose"))
    assert bad.json()["detail"]["code"] == "unknown_area"
    assert auth_client.get(f"{PROBLEMS}/{newer['id']}").json()["area"] == "shoulder"

    assert auth_client.delete(f"{PROBLEMS}/{older['id']}").status_code == 204
    assert auth_client.delete(f"{PROBLEMS}/{older['id']}").json() == NOT_FOUND
    assert auth_client.get(f"{PROBLEMS}/{older['id']}").json() == NOT_FOUND
    assert auth_client.put(f"{PROBLEMS}/{uuid.uuid4()}", json=problem()).json() == NOT_FOUND
    assert auth_client.get(PROBLEMS).json()["total"] == 1


# --- measurements ------------------------------------------------------------------------------


def test_measurement_kinds_are_the_fixed_list(auth_client: TestClient, client: TestClient) -> None:
    assert MEASUREMENT_KINDS == (
        "shoulder_internal_rotation_deg",
        "shoulder_external_rotation_deg",
        "shoulder_er_strength",
        "shoulder_ir_strength",
        "hip_internal_rotation_deg",
        "grip_strength_kg",
        "other",
    )
    assert all(find_violations(label) == [] for label in MEASUREMENT_KIND_LABELS.values())
    assert client.get(f"{MEASUREMENTS}/kinds").status_code == 401
    kinds = auth_client.get(f"{MEASUREMENTS}/kinds").json()["kinds"]
    assert [kind["id"] for kind in kinds] == list(MEASUREMENT_KINDS)
    assert kinds[0] == {
        "id": "shoulder_internal_rotation_deg",
        "label": "Shoulder internal rotation range",
        "default_unit": "deg",
    }
    assert {kind["id"]: kind["default_unit"] for kind in kinds}["grip_strength_kg"] == "kg"
    assert {kind["id"]: kind["default_unit"] for kind in kinds}["shoulder_er_strength"] is None


def test_create_a_measurement_returns_it_exactly_as_entered(
    auth_client: TestClient, db_session: Session
) -> None:
    res = auth_client.post(
        MEASUREMENTS, json=measurement(measured_by=" Club physio ", note=f" {SECRET} ")
    )
    assert res.status_code == 201, res.text
    body = res.json()
    # Exactly these fields: nothing derived from the two values (no difference, ratio, band,
    # threshold, flag or colour), although left and right differ by 14 degrees here.
    assert set(body) == {
        "id", "date", "measured_by", "kind", "kind_label", "left_value", "right_value", "unit",
        "note",
    }  # fmt: skip
    assert {k: v for k, v in body.items() if k != "id"} == {
        "date": "2026-10-01",
        "measured_by": "Club physio",
        "kind": "shoulder_internal_rotation_deg",
        "kind_label": "Shoulder internal rotation range",
        "left_value": 62.0,
        "right_value": 48.0,
        "unit": "deg",
        "note": SECRET,
    }
    (row,) = db_session.scalars(select(Measurement)).all()
    assert (row.left_value, row.right_value, row.unit, row.measured_by) == (
        62.0,
        48.0,
        "deg",
        "Club physio",
    )


def test_one_sided_measurement_and_blank_text(auth_client: TestClient) -> None:
    body = auth_client.post(
        MEASUREMENTS,
        json=measurement(kind="grip_strength_kg", left_value=None, right_value=46.5, unit="kg",
                         measured_by="  ", note=""),
    ).json()  # fmt: skip
    assert (body["left_value"], body["right_value"]) == (None, 46.5)
    assert (body["measured_by"], body["note"]) == (None, None)


@pytest.mark.parametrize(
    "overrides",
    [
        {"left_value": None, "right_value": None},  # no value at all
        {"kind": "body_fat_percent"},
        {"unit": ""},
        {"unit": "u" * 17},
        {"measured_by": "m" * 81},
        {"note": "n" * 501},
        {"left_value": "strong"},
        {"left_value": 100001},
        {"date": None},
        {"threshold": 20},  # no such field
        {"band": "low"},
    ],
)
def test_invalid_measurements_are_422(
    auth_client: TestClient, db_session: Session, overrides: dict[str, Any]
) -> None:
    res = auth_client.post(MEASUREMENTS, json=measurement(**overrides))
    assert res.status_code == 422, res.text
    assert _count(db_session, Measurement) == 0


def test_measurement_future_date_and_text_limits(auth_client: TestClient) -> None:
    res = auth_client.post(MEASUREMENTS, json=measurement(date="2026-10-11"))
    assert res.status_code == 422 and res.json()["detail"]["code"] == "date_in_future"
    ok = auth_client.post(MEASUREMENTS, json=measurement(measured_by="m" * 80, unit="u" * 16))
    assert ok.status_code == 201, ok.text


def test_list_filter_replace_and_delete_measurements(
    auth_client: TestClient, db_session: Session
) -> None:
    later = auth_client.post(MEASUREMENTS, json=measurement(date="2026-10-05")).json()
    first = auth_client.post(MEASUREMENTS, json=measurement(date="2026-09-01")).json()
    grip = auth_client.post(
        MEASUREMENTS, json=measurement(kind="grip_strength_kg", unit="kg", date="2026-09-15")
    ).json()
    listed = auth_client.get(MEASUREMENTS).json()
    assert listed["total"] == 3
    assert [item["id"] for item in listed["items"]] == [first["id"], grip["id"], later["id"]]
    only = auth_client.get(MEASUREMENTS, params={"kind": "grip_strength_kg"}).json()
    assert (only["total"], [item["id"] for item in only["items"]]) == (1, [grip["id"]])
    assert auth_client.get(MEASUREMENTS, params={"kind": "nope"}).status_code == 422

    res = auth_client.put(
        f"{MEASUREMENTS}/{grip['id']}",
        json=measurement(kind="other", unit="N", left_value=120.5, right_value=None),
    )
    assert res.status_code == 200, res.text
    assert (res.json()["kind"], res.json()["kind_label"], res.json()["right_value"]) == (
        "other",
        "Other",
        None,
    )
    assert auth_client.put(f"{MEASUREMENTS}/{uuid.uuid4()}", json=measurement()).json() == NOT_FOUND
    assert auth_client.delete(f"{MEASUREMENTS}/{first['id']}").status_code == 204
    assert auth_client.delete(f"{MEASUREMENTS}/{first['id']}").json() == NOT_FOUND
    assert _count(db_session, Measurement) == 2


def test_measurement_schema_and_table_have_no_threshold_band_or_colour(
    client: TestClient,
) -> None:
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    banned = {"threshold", "band", "colour", "color", "status", "flag", "deficit", "asymmetry",
              "difference", "ratio", "normal", "reference"}  # fmt: skip
    for name in ("MeasurementIn", "MeasurementOut"):
        assert set(schemas[name]["properties"]).isdisjoint(banned), name
    assert {column.name for column in Measurement.__table__.columns}.isdisjoint(banned)


# --- privacy -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", PROBLEMS, problem()),
        ("POST", PROBLEMS, {"area": 3}),  # 401 before 422
        ("GET", PROBLEMS, None),
        ("GET", f"{PROBLEMS}/{uuid.UUID(int=1)}", None),
        ("PUT", f"{PROBLEMS}/{uuid.UUID(int=1)}", problem()),
        ("DELETE", f"{PROBLEMS}/{uuid.UUID(int=1)}", None),
        ("POST", MEASUREMENTS, measurement()),
        ("GET", MEASUREMENTS, None),
        ("PUT", f"{MEASUREMENTS}/{uuid.UUID(int=1)}", measurement()),
        ("DELETE", f"{MEASUREMENTS}/not-a-uuid", None),
    ],
)
def test_401_without_cookie(
    client: TestClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    assert client.request(method, path, json=body).status_code == 401


def test_records_are_private_to_their_athlete_adult_or_minor(
    fastapi_app: FastAPI, other_client: TestClient, db_session: Session
) -> None:
    with make_client(fastapi_app) as minor:
        res = signup(minor, email="kid@example.com", date_of_birth="2011-06-01")
        assert res.status_code == 201 and res.json()["athlete"]["is_minor"] is True
        mine = minor.post(PROBLEMS, json=problem(note=SECRET)).json()
        measured = minor.post(MEASUREMENTS, json=measurement(measured_by=SECRET)).json()

        assert other_client.get(PROBLEMS).json() == {"items": [], "total": 0}
        assert other_client.get(MEASUREMENTS).json() == {"items": [], "total": 0}
        for method, path, body in (
            ("GET", f"{PROBLEMS}/{mine['id']}", None),
            ("PUT", f"{PROBLEMS}/{mine['id']}", problem()),
            ("DELETE", f"{PROBLEMS}/{mine['id']}", None),
            ("PUT", f"{MEASUREMENTS}/{measured['id']}", measurement()),
            ("DELETE", f"{MEASUREMENTS}/{measured['id']}", None),
        ):
            assert other_client.request(method, path, json=body).json() == NOT_FOUND
        assert minor.get(PROBLEMS).json()["total"] == 1
        assert minor.get(MEASUREMENTS).json()["total"] == 1
    assert (_count(db_session, HealthProblem), _count(db_session, Measurement)) == (1, 1)


def test_both_tables_are_owner_only_and_no_shared_route_reads_them(client: TestClient) -> None:
    for table in ("health_problems", "measurements"):
        assert table in OWNER_ONLY_TABLES and table not in CATEGORY_OF_TABLE
    paths = client.get("/openapi.json").json()["paths"]
    for word in ("health-problems", "measurements"):
        assert sorted(path for path in paths if word in path) == sorted(
            path for path in paths if path.startswith(f"/api/v1/{word}")
        )


def test_logs_never_contain_the_values_the_area_or_the_free_text(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        auth_client.post(PROBLEMS, json=problem(area="lumbosacral", note=SECRET, days_missed=17))
        auth_client.get(PROBLEMS)
        auth_client.post(
            MEASUREMENTS, json=measurement(measured_by=SECRET, left_value=61.25, note=SECRET)
        )
        auth_client.get(MEASUREMENTS)
    assert any("health problem created" in r.getMessage() for r in caplog.records)
    assert any("measurement created" in r.getMessage() for r in caplog.records)
    for secret in (SECRET, "kumquat", "lumbosacral", "61.25", "days_missed"):
        assert secret not in caplog.text, secret
