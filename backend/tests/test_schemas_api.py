"""Contract tests for the Phase 1 API DTOs (auth.py, session.py)."""

from datetime import UTC, date, datetime, timedelta
from types import NoneType, UnionType
from typing import Annotated, Any, Union, get_args, get_origin
from uuid import uuid4

import pytest
from pydantic import ValidationError
from pydantic.fields import FieldInfo

from app.core.sport_capabilities import capabilities_for
from app.db.models import ACTIVITY_MANUAL_FIELDS
from app.schemas.auth import (
    AthleteOut,
    AuthResponse,
    ChangePasswordRequest,
    LoginRequest,
    SignupRequest,
    UserOut,
)
from app.schemas.common import Handedness, Sport, Units
from app.schemas.parsed_session import ParsedActivity, ParsedSession
from app.schemas.session import (
    ActivityOut,
    ActivityPatch,
    ParseRequest,
    ParseResponse,
    SessionCreateRequest,
    SessionDetail,
    SessionListResponse,
    SessionSummary,
)
from tests.conftest import make_activity, make_session


def make_signup(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "email": "ana@example.com",
        "password": "correct horse battery",
        "display_name": "Ana",
        "date_of_birth": "2005-04-12",
        "primary_sport": "tennis",
        "accepted_terms_version": "0123456789ab",
        "accepted_privacy_version": "ba9876543210",
    }
    base.update(overrides)
    return base


def _collect_names(node: Any, names: set[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("properties", "$defs") and isinstance(value, dict):
                names.update(value.keys())
            _collect_names(value, names)
    elif isinstance(node, list):
        for item in node:
            _collect_names(item, names)


# --- auth ---------------------------------------------------------------------------------


def test_signup_lowercases_email_and_applies_defaults() -> None:
    req = SignupRequest.model_validate(make_signup(email="Ana.K@Example.COM"))
    assert req.email == "ana.k@example.com"
    assert req.primary_sport is Sport.TENNIS
    assert req.handedness is None
    assert req.timezone == "UTC"
    assert req.units is Units.METRIC
    assert req.date_of_birth == date(2005, 4, 12)


def test_signup_accepts_full_profile() -> None:
    req = SignupRequest.model_validate(
        make_signup(
            display_name="  Ana K  ",
            handedness="left",
            timezone="Europe/Zagreb",
            units="imperial",
            primary_sport="running",
        )
    )
    assert req.display_name == "Ana K"
    assert req.handedness is Handedness.LEFT
    assert req.timezone == "Europe/Zagreb"
    assert req.units is Units.IMPERIAL
    assert req.primary_sport is Sport.RUNNING


@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "short7c"},
        {"password": "x" * 129},
        {"email": "not-an-email"},
        {"display_name": "   "},
        {"display_name": "x" * 81},
        {"handedness": "ambidextrous"},
        {"units": "stone"},
        {"date_of_birth": None},
        {"is_minor": True},  # server-computed, not client-settable
        {"password_hash": "abc"},
    ],
)
def test_signup_rejects_invalid_input(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        SignupRequest.model_validate(make_signup(**overrides))


def test_signup_requires_date_of_birth() -> None:
    body = make_signup()
    del body["date_of_birth"]
    with pytest.raises(ValidationError, match="date_of_birth"):
        SignupRequest.model_validate(body)


def test_signup_rejects_future_date_of_birth_but_accepts_today() -> None:
    """The DTO compares against the UTC date; age rules (under 13, minor) live in the service."""
    today = datetime.now(UTC).date()
    with pytest.raises(ValidationError, match="date_of_birth cannot be in the future"):
        SignupRequest.model_validate(
            make_signup(date_of_birth=(today + timedelta(days=1)).isoformat())
        )
    with pytest.raises(ValidationError, match="date_of_birth cannot be in the future"):
        SignupRequest.model_validate(make_signup(date_of_birth="2999-01-01"))
    req = SignupRequest.model_validate(make_signup(date_of_birth=today.isoformat()))
    assert req.date_of_birth == today
    assert SignupRequest.model_validate(make_signup()).date_of_birth == date(2005, 4, 12)


def test_signup_rejects_unknown_timezone() -> None:
    with pytest.raises(ValidationError, match="unknown timezone"):
        SignupRequest.model_validate(make_signup(timezone="Mars/Olympus_Mons"))


def test_login_lowercases_email_and_requires_password() -> None:
    req = LoginRequest.model_validate({"email": "Ana@Example.com", "password": "pw"})
    assert req.email == "ana@example.com"
    with pytest.raises(ValidationError):
        LoginRequest.model_validate({"email": "ana@example.com", "password": ""})


def test_change_password_enforces_new_password_length() -> None:
    ChangePasswordRequest.model_validate({"current_password": "old", "new_password": "long enough"})
    with pytest.raises(ValidationError):
        ChangePasswordRequest.model_validate({"current_password": "old", "new_password": "short"})


def test_auth_output_models_never_expose_secrets() -> None:
    """Property and $defs names only: docstrings may mention the forbidden fields by name."""
    names: set[str] = set()
    _collect_names(AuthResponse.model_json_schema(), names)
    for forbidden in ("password", "token_version", "hash"):
        assert not any(forbidden in name.lower() for name in names), names
    assert set(UserOut.model_fields) == {
        "id",
        "email",
        "created_at",
        "email_verified",
        "primary_use",
    }
    assert "token_version" not in AthleteOut.model_fields


def test_auth_response_round_trip() -> None:
    now = datetime.now(tz=UTC)
    res = AuthResponse(
        user=UserOut(
            id=uuid4(),
            email="ana@example.com",
            created_at=now,
            email_verified=False,
            primary_use="athlete",
        ),
        athlete=AthleteOut(
            id=uuid4(),
            display_name="Ana",
            date_of_birth=date(2010, 1, 1),
            is_minor=True,
            primary_sport=Sport.TENNIS,
            secondary_sports=[Sport.STRENGTH],
            handedness=None,
            timezone="UTC",
            units=Units.METRIC,
            capabilities=capabilities_for([Sport.TENNIS, Sport.STRENGTH]),
        ),
    )
    dumped = res.model_dump(mode="json")
    assert dumped["athlete"]["is_minor"] is True
    assert dumped["athlete"]["secondary_sports"] == ["strength"]
    assert dumped["athlete"]["capabilities"]["matches"] is True
    assert set(dumped["user"]) == {
        "id",
        "email",
        "created_at",
        "email_verified",
        "primary_use",
    }
    assert dumped["user"]["primary_use"] == "athlete"


# --- parse --------------------------------------------------------------------------------


def test_parse_request_strips_and_rejects_blank_text() -> None:
    assert ParseRequest.model_validate({"text": "  90 min tennis  "}).text == "90 min tennis"
    with pytest.raises(ValidationError):
        ParseRequest.model_validate({"text": "   "})
    with pytest.raises(ValidationError):
        ParseRequest.model_validate({"text": "x" * 4001})


def _parse_response(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "parse_run_id": str(uuid4()),
        "status": "success",
        "draft": make_session(),
        "attempts": 1,
        "prompt_version": "1.0.0",
        "kb_version": "0.1.0",
        "path": "llm",
    }
    base.update(overrides)
    return base


def test_parse_response_success_and_failure_shapes() -> None:
    ok = ParseResponse.model_validate(_parse_response())
    assert ok.draft is not None and ok.failure is None
    failed = ParseResponse.model_validate(
        _parse_response(
            status="failure",
            draft=None,
            failure={"raw_text": "{not json", "errors": ["invalid json"]},
            attempts=2,
        )
    )
    assert failed.failure is not None and failed.draft is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"failure": {"raw_text": "x", "errors": ["e"]}},  # draft and failure both set
        {"draft": None},  # success without a draft
        {"status": "failure"},  # failure with a draft and no failure
        {"status": "failure", "draft": None},  # failure with nothing
        {"attempts": 0},
        {"status": "pending"},
        {"path": "vocabulary"},  # a no-model path with attempts 1
        {"path": "repeat", "attempts": 2},
        {"path": "repeat", "attempts": 0, "status": "failure", "draft": None,
         "failure": {"raw_text": "x", "errors": ["e"]}},  # no-model paths always succeed
        {"path": "template"},
    ],
)  # fmt: skip
def test_parse_response_rejects_inconsistent_outcome(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ParseResponse.model_validate(_parse_response(**overrides))


@pytest.mark.parametrize("path", ["llm", "vocabulary", "repeat"])
def test_parse_response_always_serialises_path(path: str) -> None:
    attempts = 1 if path == "llm" else 0
    dumped = ParseResponse.model_validate(_parse_response(path=path, attempts=attempts))
    assert dumped.model_dump(mode="json")["path"] == path


def test_session_create_request() -> None:
    req = SessionCreateRequest.model_validate(
        {"session": make_session(), "original_text": " tennis 90 min ", "parse_run_id": None}
    )
    assert isinstance(req.session, ParsedSession)
    assert req.original_text == "tennis 90 min"
    with pytest.raises(ValidationError):
        SessionCreateRequest.model_validate({"session": make_session(), "original_text": ""})


# --- activities ---------------------------------------------------------------------------


def test_activity_out_mirrors_parsed_activity() -> None:
    out = ActivityOut.model_validate({**make_activity(), "id": str(uuid4()), "position": 0})
    assert out.name_raw == "side to side hitting"
    assert out.position == 0
    # 2026-12-04: plus the hand-entered `reported_distance_m`, which is deliberately not a
    # `ParsedActivity` field (the parser never reads a distance from the text).
    assert set(ActivityOut.model_fields) == set(ParsedActivity.model_fields) | {
        "id",
        "position",
        "reported_distance_m",
    }
    assert set(ACTIVITY_MANUAL_FIELDS) == {"reported_distance_m"}
    assert out.reported_distance_m is None
    with pytest.raises(ValidationError):  # ParsedActivity cross-field rules still apply
        ActivityOut.model_validate({**make_activity(sets=3), "id": str(uuid4()), "position": 0})


def test_activity_patch_covers_every_parsed_activity_field() -> None:
    # every `ParsedActivity` field, plus the hand-entered column (`reported_distance_m`)
    assert set(ActivityPatch.model_fields) == set(ParsedActivity.model_fields) | set(
        ACTIVITY_MANUAL_FIELDS
    )
    assert all(f.default is None for f in ActivityPatch.model_fields.values())


def test_activity_patch_rejects_empty_body() -> None:
    with pytest.raises(ValidationError, match="at least one field must be provided"):
        ActivityPatch.model_validate({})


def test_activity_patch_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        ActivityPatch.model_validate({"rpe": 7, "load_au": 100})
    with pytest.raises(ValidationError):
        ActivityPatch.model_validate({"id": str(uuid4())})


def test_activity_patch_fields_set_distinguishes_explicit_null() -> None:
    cleared = ActivityPatch.model_validate({"rpe": None})
    assert cleared.model_fields_set == {"rpe"}
    assert cleared.rpe is None

    changed = ActivityPatch.model_validate({"rpe": 7.5})
    assert changed.model_fields_set == {"rpe"}
    assert "duration_min" not in changed.model_fields_set
    assert changed.model_dump(exclude_unset=True) == {"rpe": 7.5}


@pytest.mark.parametrize(
    "body",
    [
        {"rpe": 11},
        {"duration_min": 0},
        {"sets": 51},
        {"canonical_id": "Bad-Id"},
        {"confidence": 1.5},
        {"assumptions": ["x"] * 11},
        {"name_raw": "   "},
    ],
)
def test_activity_patch_keeps_parsed_activity_constraints(body: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ActivityPatch.model_validate(body)


def _effective_constraints(info: FieldInfo) -> tuple[Any, list[Any]]:
    """(base type, constraint metadata) of a field with `Optional[...]` and `Annotated[...]`
    unwrapped and a nested `FieldInfo` flattened to its constraints, so a required
    `ParsedActivity` field and its optional `ActivityPatch` twin compare equal."""
    annotation = info.annotation
    metadata: list[Any] = []
    if get_origin(annotation) in (Union, UnionType):
        (annotation,) = [arg for arg in get_args(annotation) if arg is not NoneType]
    if get_origin(annotation) is Annotated:
        annotation, *extra = get_args(annotation)
        for item in extra:
            metadata.extend(item.metadata if isinstance(item, FieldInfo) else [item])
    metadata.extend(info.metadata)
    return annotation, metadata


def test_activity_patch_constraints_are_parsed_activity_constraints() -> None:
    """`ActivityPatch` reuses the `Annotated` aliases of `ParsedActivity`: every field has the
    same base type and the same constraint metadata, so the two cannot drift."""
    for name, patch_field in ActivityPatch.model_fields.items():
        if name in ACTIVITY_MANUAL_FIELDS:  # not a `ParsedActivity` field; bounds checked below
            continue
        parsed_field = ParsedActivity.model_fields[name]
        assert _effective_constraints(patch_field) == _effective_constraints(parsed_field), name
    # The helper really sees constraints (it is not comparing empty lists).
    assert _effective_constraints(ActivityPatch.model_fields["sets"])[1] != []
    assert _effective_constraints(ActivityPatch.model_fields["name_raw"])[1] != []


def _core_schema(prop: dict[str, Any]) -> dict[str, Any]:
    if "anyOf" in prop:
        (prop,) = [branch for branch in prop["anyOf"] if branch != {"type": "null"}]
    return {k: v for k, v in prop.items() if k not in ("title", "description", "default")}


def test_activity_patch_json_schema_matches_parsed_activity_and_documented_bounds() -> None:
    parsed = ParsedActivity.model_json_schema()["properties"]
    patch = ActivityPatch.model_json_schema()["properties"]
    for name in ActivityPatch.model_fields:
        if name in ACTIVITY_MANUAL_FIELDS:
            continue
        assert _core_schema(patch[name]) == _core_schema(parsed[name]), name
    # the one hand-entered field has its own documented bounds: above 0, at most 1,000 km
    assert "reported_distance_m" not in parsed
    assert _core_schema(patch["reported_distance_m"]) == {
        "type": "number",
        "exclusiveMinimum": 0.0,
        "maximum": 1000000.0,
    }
    assert _core_schema(parsed["sets"]) == {"type": "integer", "minimum": 1, "maximum": 50}
    assert _core_schema(parsed["reps"]) == {"type": "integer", "minimum": 1, "maximum": 200}
    assert _core_schema(parsed["load_kg"]) == {"type": "number", "minimum": 0.0, "maximum": 600.0}
    assert _core_schema(parsed["count"]) == {"type": "integer", "minimum": 1, "maximum": 5000}
    assert _core_schema(parsed["count_unit"]) == {"type": "string", "minLength": 1, "maxLength": 40}
    assert _core_schema(parsed["assumptions"])["maxItems"] == 10


# --- sessions -----------------------------------------------------------------------------


def _summary(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": str(uuid4()),
        "session_date": "2026-09-28",
        "sport": "tennis",
        "duration_min": 90,
        "session_rpe": 7,
        "surface": "clay",
        "activity_count": 1,
        "match_count": 0,
        "overall_confidence": 0.8,
        "source": "reported",
        "created_at": "2026-09-28T10:00:00Z",
        "wearable_linked": False,  # hardening H2
    }
    base.update(overrides)
    return base


def test_session_summary_and_detail() -> None:
    summary = SessionSummary.model_validate(_summary())
    assert summary.sport is Sport.TENNIS
    activity_id = str(uuid4())
    detail = SessionDetail.model_validate(
        {
            **_summary(),
            "notes": None,
            "original_text": "90 min clay, side to side",
            "parse_run_id": str(uuid4()),
            "activities": [{**make_activity(), "id": activity_id, "position": 0}],
            "corrections": [
                {
                    "id": str(uuid4()),
                    "session_id": str(uuid4()),
                    "activity_id": activity_id,
                    "activity_position": 0,
                    "field": "rpe",
                    "before": None,
                    "after": 7.5,
                    "created_at": "2026-09-28T10:05:00Z",
                }
            ],
            "updated_at": "2026-09-28T10:05:00Z",
            "matches": [],
            "temperature_band": None,
            "humidity_band": None,
            "indoor": None,
        }
    )
    assert detail.corrections[0].before is None
    assert detail.corrections[0].after == 7.5


def test_session_list_response_bounds() -> None:
    SessionListResponse.model_validate({"items": [], "total": 0, "limit": 20, "offset": 0})
    for bad in ({"limit": 0}, {"limit": 101}, {"offset": -1}, {"total": -1}):
        with pytest.raises(ValidationError):
            SessionListResponse.model_validate(
                {"items": [], "total": 0, "limit": 20, "offset": 0, **bad}
            )


def test_session_detail_exposes_no_load_estimates() -> None:
    """AC1.11: no load numbers in Phase 1. `load_kg` is the athlete-reported weight lifted
    (a ParsedActivity input column), not an estimate, and is the only allowed 'load' name."""
    names: set[str] = set()
    _collect_names(SessionDetail.model_json_schema(), names)
    load_like = {n for n in names if "load" in n.lower()}
    assert load_like == {"load_kg"}
    for engine_output in ("session_rpe_load", "regional", "exposures", "region_totals", "AU"):
        assert engine_output not in names
    assert "SessionLoadPreview" not in names and "RegionalLoadResult" not in names
