"""Phase 7 P7-2: the multi-sport athlete model (docs/API.md "Sport capabilities",
docs/DATA_MODEL.md "athletes", docs/ROADMAP.md AC7.4).

`Sport` values, `secondary_sports` validation at signup and on `PATCH /auth/profile`, the
`capabilities` object for every sport, the required `primary_sport`, and the stored default for
athletes who existed before migration 0020.
"""

import uuid
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.sport_capabilities import athlete_sports, capabilities_for, check_sports
from app.db.models import Athlete, User
from app.schemas.auth import AthleteOut, ProfilePatch, SignupRequest, SportCapabilities
from app.schemas.common import Sport
from tests.conftest import DEFAULT_PASSWORD, signup, signup_payload

SIGNUP = "/api/v1/auth/signup"
ME = "/api/v1/auth/me"
PROFILE = "/api/v1/auth/profile"
LOGIN = "/api/v1/auth/login"

CAPABILITY_NAMES = ("matches", "tournaments", "equipment", "surface", "serve_counts", "asymmetry")
ALL_TRUE = dict.fromkeys(CAPABILITY_NAMES, True)
ALL_FALSE = dict.fromkeys(CAPABILITY_NAMES, False)


# --- enum --------------------------------------------------------------------------------------


def test_sport_enum_has_the_phase7_values_and_keeps_the_old_ones() -> None:
    values = {s.value for s in Sport}
    assert {"softball", "volleyball", "track_field", "cycling", "other"} <= values
    assert {
        "tennis",
        "running",
        "strength",
        "soccer",
        "basketball",
        "swimming",
        "baseball",
        "golf",
    } <= values
    assert len(values) == len(list(Sport)) == 13
    assert Sport("track_field") is Sport.TRACK_FIELD


# --- capabilities (pure) -----------------------------------------------------------------------


def test_sport_capabilities_model_has_exactly_the_documented_flags() -> None:
    assert tuple(SportCapabilities.model_fields) == CAPABILITY_NAMES
    assert tuple(AthleteOut.model_fields) == (
        "id",
        "display_name",
        "date_of_birth",
        "is_minor",
        "primary_sport",
        "secondary_sports",
        "handedness",
        # 2026-12-04 (migration 0030): the account's own profile fields.
        "backhand",
        "max_heart_rate",
        "timezone",
        "units",
        "capabilities",
    )


@pytest.mark.parametrize("sport", list(Sport))
def test_capabilities_for_a_single_sport(sport: Sport) -> None:
    """Only tennis grants anything today; the match endpoints store tennis set scores, so
    `matches` is not a generic game flag for team sports either."""
    flags = capabilities_for([sport]).model_dump()
    assert flags == (ALL_TRUE if sport is Sport.TENNIS else ALL_FALSE), sport


@pytest.mark.parametrize("sport", [s for s in Sport if s is not Sport.TENNIS])
def test_tennis_as_a_secondary_sport_grants_the_tennis_capabilities(sport: Sport) -> None:
    assert capabilities_for(athlete_sports(sport, [Sport.TENNIS])).model_dump() == ALL_TRUE
    assert capabilities_for(athlete_sports(Sport.TENNIS, [sport])).model_dump() == ALL_TRUE


def test_capabilities_for_no_sports_is_all_false_and_pure() -> None:
    assert capabilities_for([]).model_dump() == ALL_FALSE
    first = capabilities_for([Sport.TENNIS])
    second = capabilities_for([Sport.TENNIS])
    assert first == second
    assert capabilities_for([Sport.RUNNING, Sport.CYCLING]).model_dump() == ALL_FALSE


def test_check_sports_refuses_the_primary_in_the_secondary_list() -> None:
    check_sports(Sport.TENNIS, [])
    check_sports(Sport.TENNIS, [Sport.RUNNING, Sport.STRENGTH])
    with pytest.raises(Exception) as excinfo:
        check_sports(Sport.RUNNING, [Sport.TENNIS, Sport.RUNNING])
    assert getattr(excinfo.value, "code", None) == "sports_conflict"
    assert getattr(excinfo.value, "status_code", None) == 422


# --- DTO validation -------------------------------------------------------------------------


def _signup_dto(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "email": "dto@example.com",
        "password": DEFAULT_PASSWORD,
        "display_name": "Dto",
        "date_of_birth": "2000-01-01",
        "primary_sport": "running",
        "accepted_terms_version": "0123456789ab",
        "accepted_privacy_version": "ba9876543210",
    }
    base.update(overrides)
    return base


def test_signup_request_requires_primary_sport_and_defaults_secondary_to_empty() -> None:
    body = _signup_dto()
    del body["primary_sport"]
    with pytest.raises(ValueError):
        SignupRequest.model_validate(body)
    parsed = SignupRequest.model_validate(_signup_dto())
    assert parsed.primary_sport is Sport.RUNNING
    assert parsed.secondary_sports == []


@pytest.mark.parametrize(
    "secondary",
    [
        ["tennis", "tennis"],
        ["tennis", "strength", "soccer", "basketball", "swimming", "golf"],
        ["curling"],
        "tennis",
        [None],
    ],
)
def test_signup_request_rejects_bad_secondary_sports(secondary: Any) -> None:
    with pytest.raises(ValueError):
        SignupRequest.model_validate(_signup_dto(secondary_sports=secondary))


def test_signup_request_accepts_five_distinct_secondary_sports() -> None:
    five = ["tennis", "strength", "soccer", "basketball", "swimming"]
    parsed = SignupRequest.model_validate(_signup_dto(secondary_sports=five))
    assert [s.value for s in parsed.secondary_sports] == five


def test_profile_patch_sport_fields() -> None:
    assert ProfilePatch.model_validate({"primary_sport": "golf"}).primary_sport is Sport.GOLF
    assert ProfilePatch.model_validate({"secondary_sports": []}).secondary_sports == []
    for body in (
        {"primary_sport": None},
        {"secondary_sports": None},
        {"secondary_sports": ["running", "running"]},
        {"secondary_sports": ["a", "b", "c", "d", "e", "f"]},
        {"primary_sport": "quidditch"},
        {},
    ):
        with pytest.raises(ValueError):
            ProfilePatch.model_validate(body)


# --- API: signup ------------------------------------------------------------------------------


def test_signup_without_primary_sport_is_422_and_stores_nothing(
    client: TestClient, db_session: Session
) -> None:
    body = signup_payload()
    del body["primary_sport"]
    res = client.post(SIGNUP, json=body)
    assert res.status_code == 422, res.text
    locs = [tuple(entry["loc"]) for entry in res.json()["detail"]]
    assert ("body", "primary_sport") in locs
    assert db_session.scalar(select(User.id)) is None


def test_signup_with_sports_returns_them_with_capabilities(client: TestClient) -> None:
    res = signup(client, primary_sport="soccer", secondary_sports=["running", "strength"])
    assert res.status_code == 201, res.text
    athlete = res.json()["athlete"]
    assert athlete["primary_sport"] == "soccer"
    assert athlete["secondary_sports"] == ["running", "strength"]
    assert athlete["capabilities"] == ALL_FALSE
    assert client.get(ME).json()["athlete"] == athlete


def test_signup_tennis_athlete_has_every_capability_and_empty_secondary_list(
    client: TestClient,
) -> None:
    res = signup(client, primary_sport="tennis")
    assert res.status_code == 201, res.text
    athlete = res.json()["athlete"]
    assert athlete["secondary_sports"] == []
    assert athlete["capabilities"] == ALL_TRUE


def test_signup_with_tennis_as_secondary_sport_keeps_tennis_screens(client: TestClient) -> None:
    res = signup(client, primary_sport="volleyball", secondary_sports=["tennis"])
    assert res.status_code == 201, res.text
    assert res.json()["athlete"]["capabilities"] == ALL_TRUE


def test_signup_secondary_sports_containing_the_primary_is_422_sports_conflict(
    client: TestClient, db_session: Session
) -> None:
    res = signup(client, primary_sport="running", secondary_sports=["strength", "running"])
    assert res.status_code == 422, res.text
    detail = res.json()["detail"]
    assert detail["code"] == "sports_conflict"
    assert "sport" in detail["message"].lower()
    assert db_session.scalar(select(User.id)) is None


def test_signup_secondary_sports_duplicate_or_unknown_or_too_many_is_422(
    client: TestClient,
) -> None:
    for secondary in (
        ["running", "running"],
        ["curling"],
        ["running", "strength", "soccer", "basketball", "swimming", "golf"],
    ):
        res = client.post(
            SIGNUP, json=signup_payload(primary_sport="tennis", secondary_sports=secondary)
        )
        assert res.status_code == 422, (secondary, res.text)
        assert isinstance(res.json()["detail"], list)
        assert "curling" not in res.text  # never echoes the input


@pytest.mark.parametrize("sport", list(Sport))
def test_every_sport_can_be_a_primary_sport_at_signup(client: TestClient, sport: Sport) -> None:
    res = signup(client, email=f"{sport.value}@example.com", primary_sport=sport.value)
    assert res.status_code == 201, res.text
    athlete = res.json()["athlete"]
    assert athlete["primary_sport"] == sport.value
    assert athlete["capabilities"] == (ALL_TRUE if sport is Sport.TENNIS else ALL_FALSE)


# --- API: PATCH /auth/profile -----------------------------------------------------------------


def test_patch_profile_changes_primary_and_secondary_sports(
    auth_client: TestClient, db_session: Session
) -> None:
    res = auth_client.patch(
        PROFILE, json={"primary_sport": "basketball", "secondary_sports": ["running"]}
    )
    assert res.status_code == 200, res.text
    athlete = res.json()["athlete"]
    assert athlete["primary_sport"] == "basketball"
    assert athlete["secondary_sports"] == ["running"]
    assert athlete["capabilities"] == ALL_FALSE
    assert auth_client.get(ME).json()["athlete"] == athlete
    stored = db_session.scalar(select(Athlete))
    assert stored is not None
    assert stored.primary_sport == "basketball"
    assert stored.secondary_sports == ["running"]


def test_patch_profile_secondary_only_is_checked_against_the_stored_primary(
    auth_client: TestClient,
) -> None:
    """The fixture athlete is a tennis player: `tennis` cannot become a secondary sport."""
    res = auth_client.patch(PROFILE, json={"secondary_sports": ["tennis"]})
    assert res.status_code == 422, res.text
    assert res.json()["detail"]["code"] == "sports_conflict"
    me = auth_client.get(ME).json()["athlete"]
    assert me["primary_sport"] == "tennis" and me["secondary_sports"] == []


def test_patch_profile_primary_only_is_checked_against_the_stored_secondary_list(
    auth_client: TestClient,
) -> None:
    assert auth_client.patch(PROFILE, json={"secondary_sports": ["running"]}).status_code == 200
    res = auth_client.patch(PROFILE, json={"primary_sport": "running"})
    assert res.status_code == 422, res.text
    assert res.json()["detail"]["code"] == "sports_conflict"
    # Both at once, consistent: allowed (the old list is replaced).
    res = auth_client.patch(PROFILE, json={"primary_sport": "running", "secondary_sports": []})
    assert res.status_code == 200, res.text
    athlete = res.json()["athlete"]
    assert athlete["primary_sport"] == "running" and athlete["secondary_sports"] == []


def test_patch_profile_rejects_null_sport_fields_and_bad_lists(auth_client: TestClient) -> None:
    for body in (
        {"primary_sport": None},
        {"secondary_sports": None},
        {"primary_sport": "quidditch"},
        {"secondary_sports": ["running", "running"]},
        {"secondary_sports": ["running", "strength", "soccer", "basketball", "swimming", "golf"]},
    ):
        res = auth_client.patch(PROFILE, json=body)
        assert res.status_code == 422, (body, res.text)
        assert isinstance(res.json()["detail"], list), body
    me = auth_client.get(ME).json()["athlete"]
    assert me["primary_sport"] == "tennis" and me["secondary_sports"] == []


def test_patch_profile_other_fields_leave_sports_alone(auth_client: TestClient) -> None:
    assert (
        auth_client.patch(
            PROFILE, json={"primary_sport": "golf", "secondary_sports": ["tennis"]}
        ).status_code
        == 200
    )
    res = auth_client.patch(PROFILE, json={"handedness": "left", "display_name": "Ana B"})
    assert res.status_code == 200, res.text
    athlete = res.json()["athlete"]
    assert athlete["primary_sport"] == "golf"
    assert athlete["secondary_sports"] == ["tennis"]
    assert athlete["capabilities"] == ALL_TRUE


def test_changing_sport_away_from_tennis_keeps_tennis_endpoints_reachable(
    auth_client: TestClient,
) -> None:
    """Capabilities gate the UI only; an athlete who logged tennis before switching still reads
    their matches, tournaments and equipment (Phase 7 decision)."""
    assert auth_client.patch(PROFILE, json={"primary_sport": "running"}).status_code == 200
    assert auth_client.get(ME).json()["athlete"]["capabilities"] == ALL_FALSE
    for path in ("/api/v1/tournaments", "/api/v1/equipment"):
        res = auth_client.get(path)
        assert res.status_code == 200, (path, res.text)
    res = auth_client.post(
        "/api/v1/tournaments",
        json={"name": "Club Open", "start_date": "2026-09-20", "end_date": "2026-09-22"},
    )
    assert res.status_code == 201, res.text


# --- existing rows (AC7.4) ---------------------------------------------------------------------


def test_athlete_rows_without_the_column_value_read_back_as_empty_list(
    session_factory: sessionmaker[Session],
) -> None:
    """A row written the pre-0020 way (no `secondary_sports`) gets the column default `[]`:
    what migration 0020's server default gives every existing athlete. The ORM default is also
    `[]`."""
    user_id, athlete_id = uuid.uuid4(), uuid.uuid4()
    stamp = "2026-01-01 00:00:00"
    with session_factory() as db:
        db.execute(
            text(
                "INSERT INTO users (id, email, password_hash, is_active, token_version, "
                "created_at, updated_at) "
                "VALUES (:id, 'old@example.com', '$argon2id$stub', 1, 0, :t, :t)"
            ),
            {"id": user_id.hex, "t": stamp},
        )
        db.execute(
            text(
                "INSERT INTO athletes (id, user_id, display_name, date_of_birth, is_minor, "
                "primary_sport, handedness, timezone, units, ai_coach_opt_in, created_at, "
                "updated_at) "
                "VALUES (:id, :user_id, 'Old', '2000-01-01', 0, 'tennis', NULL, 'UTC', "
                "'metric', 0, :t, :t)"
            ),
            {"id": athlete_id.hex, "user_id": user_id.hex, "t": stamp},
        )
        db.commit()
    with session_factory() as db:
        athlete = db.get(Athlete, athlete_id)
        assert athlete is not None
        assert athlete.primary_sport == "tennis"
        assert athlete.secondary_sports == []
        orm_default = Athlete(
            user=User(email="new@example.com", password_hash="$argon2id$stub"),
            display_name="New",
            date_of_birth=date(2000, 1, 1),
            is_minor=False,
            primary_sport="tennis",
            handedness=None,
            timezone="UTC",
            units="metric",
        )
        db.add(orm_default)
        db.commit()
        db.refresh(orm_default)
        assert orm_default.secondary_sports == []


def test_existing_tennis_athlete_logs_in_with_empty_secondary_and_full_capabilities(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    """An account created before Phase 7 (tennis, no secondary sports) is served exactly as
    AC7.4 requires: `primary_sport=tennis`, `secondary_sports=[]`, every tennis capability."""
    res = signup(client, primary_sport="tennis")
    assert res.status_code == 201
    with session_factory() as db:  # the migrated shape of a pre-Phase-7 row
        db.execute(text("UPDATE athletes SET secondary_sports = '[]'"))
        db.commit()
    client.cookies.clear()
    res = client.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
    assert res.status_code == 200, res.text
    athlete = res.json()["athlete"]
    assert athlete["primary_sport"] == "tennis"
    assert athlete["secondary_sports"] == []
    assert athlete["capabilities"] == ALL_TRUE


# --- migration file -------------------------------------------------------------------------


def test_migration_0020_follows_0019_and_is_reversible() -> None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from tests.conftest import BACKEND_DIR

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    scripts = ScriptDirectory.from_config(cfg)
    revision = scripts.get_revision("0020")
    assert revision.down_revision == "0019"
    # 0020 was the head until Phase 7b added 0021 on top of it; it must stay in the one chain.
    assert "0020" in {r.revision for r in scripts.walk_revisions()}
    assert len(scripts.get_heads()) == 1
    assert revision.module.downgrade is not None
    assert "secondary_sports" in (revision.doc or "")
