"""Every string a user can see must pass `app.safety.language.find_violations`
(docs/SAFETY_AND_LANGUAGE.md, CLAUDE.md rule 2): API error copy, `invalid_activity` messages,
gold-case notes/assumptions/clarifications, the stub parser's copy, the parser's fixed notes,
the safe fallback and the OpenAPI descriptions the frontend generates types from.

LLM-facing text (system prompt, tool description) is deliberately not checked here: it names
the forbidden concepts in order to forbid them.
"""

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import errors
from app.api.errors import ApiError
from app.parser.client import StubLLMClient
from app.parser.prompt import IGNORED_INSTRUCTIONS_NOTE, build_user_message
from app.parser.service import apply_kb_constraint
from app.safety.language import SAFE_FALLBACK, find_violations
from app.schemas.parsed_session import ParsedSession
from tests.conftest import (
    SESSIONS_URL,
    FakeClock,
    api_create_session,
    api_patch_activity,
    collect_strings,
    load_gold_cases,
    make_activity,
    make_session,
    rate_limiters,
)

ERROR_FACTORIES: list[tuple[str, Any]] = [
    ("not_authenticated", errors.not_authenticated),
    ("invalid_credentials", errors.invalid_credentials),
    ("rate_limited", lambda: errors.rate_limited(30)),
    ("email_taken", errors.email_taken),
    ("signup_under_13", errors.signup_under_13),
    ("signups_closed", errors.signups_closed),
    ("not_found", errors.not_found),
    ("parser_unavailable", errors.parser_unavailable),
    ("parse_run_not_found", errors.parse_run_not_found),
    ("parse_run_already_used", errors.parse_run_already_used),
    ("parse_run_failed", errors.parse_run_failed),
    ("wrong_password", errors.wrong_password),
    # Pre-launch waitlist (docs/API.md "Waitlist"): its own 429 wording and the age gate.
    ("rate_limited", lambda: errors.waitlist_rate_limited(30)),
    ("age_confirmation_required", errors.age_confirmation_required),
    # Phase 3 T1 (docs/API.md "Vocabulary", "Wellness", "Soreness and pain").
    ("unknown_activity", errors.unknown_activity),
    ("unknown_region", errors.unknown_region),
    # Health log (docs/API.md "Soreness and pain", "Health problems").
    ("unknown_area", errors.unknown_area),
    ("invalid_phrase", errors.invalid_phrase),
    ("reserved_phrase", errors.reserved_phrase),
    ("date_in_future", errors.date_in_future),
    ("invalid_range", lambda: errors.invalid_range(90)),
    # Phase 3 T4 (docs/API.md "Weekly report (Phase 3)").
    ("regenerate_limit", lambda: errors.regenerate_limit(3600)),
    # Phase 4 T3 (docs/API.md "Matches").
    ("too_many_matches", lambda: errors.too_many_matches(10)),
    (
        "invalid_match",
        lambda: errors.invalid_match("score 'w/o' and result 'walkover' go together"),
    ),
    # Phase 5 T1 (docs/API.md "Sharing (Phase 5)", "Guardian links").
    ("grantee_not_eligible", errors.grantee_is_self),
    ("grantee_not_eligible", errors.guardian_grantee_not_eligible),
    ("invalid_grant_period", lambda: errors.invalid_grant_period(365)),
    ("grant_exists", errors.grant_exists),
    # Launch final L3 (docs/API.md "Sharing (Phase 5)", "Invitations").
    ("grant_exists", errors.invitation_duplicate),
    ("invitation_changed", errors.invitation_changed),
    ("rate_limited", lambda: errors.profile_rate_limited(3600)),
    ("rate_limited", lambda: errors.grant_create_rate_limited(3600)),
    ("invalid_grant_state", errors.invalid_grant_state),
    ("guardian_not_applicable", errors.guardian_not_applicable),
    ("guardian_must_be_adult", errors.guardian_must_be_adult),
    ("guardian_link_exists", errors.guardian_link_exists),
    ("invalid_link_state", errors.invalid_link_state),
    # Phase 5 T3 (docs/API.md "Guardian links", "Planning (Phase 5)").
    ("rate_limited", lambda: errors.guardian_redeem_rate_limited(3600)),
    ("guardian_limit", lambda: errors.guardian_limit(2)),
    ("invalid_plan_state", errors.invalid_plan_state),
    # Phase 5 safeguarding follow-up (docs/API.md "Planning (Phase 5)", "Sharing (Phase 5)").
    ("invalid_plan", errors.invalid_plan),
    ("family_not_applicable", errors.family_not_applicable),
    # Phase 6 T4 (docs/API.md "Imports", "Reconciliation", "Ask Zamor").
    ("invalid_import", errors.invalid_import),
    ("import_too_large", lambda: errors.import_too_large(512 * 1024 * 1024)),
    ("unsupported_import_file", errors.unsupported_import_file),
    ("rate_limited", lambda: errors.import_rate_limited(3600)),
    ("invalid_workout_state", errors.invalid_workout_state),
    ("session_already_linked", errors.session_already_linked),
    (
        "invalid_workout",
        lambda: errors.invalid_workout("This workout is longer than a session can be."),
    ),
    ("coach_qa_not_enabled", errors.coach_qa_not_enabled),
    ("coach_qa_limit", lambda: errors.coach_qa_limit(20, 3600)),
    ("coach_qa_unavailable", errors.coach_qa_unavailable),
    # Launch readiness (docs/API.md "Rate limits"): parse 429 wording, limiter fail-closed 503.
    ("rate_limited", lambda: errors.parse_rate_limited(600)),
    ("rate_limited", lambda: errors.parse_rate_limited(5 * 3600)),
    ("rate_limit_unavailable", lambda: errors.rate_limit_unavailable(5)),
    # Integrations J2 (docs/API.md "Connections").
    ("provider_disabled", errors.provider_disabled),
    ("not_connected", errors.not_connected),
    ("reconnect_required", errors.reconnect_required),
    ("provider_unavailable", errors.provider_unavailable),
    ("rate_limited", lambda: errors.connection_rate_limited(3600)),
    ("invalid_signature", errors.invalid_signature),
    ("payload_too_large", errors.payload_too_large),
    ("invalid_webhook", errors.invalid_webhook),
    # Launch final L1 (docs/API.md "Auth endpoints", "Display names", "Legal").
    ("email_not_verified", errors.email_not_verified),
    ("invalid_token", errors.invalid_token),
    ("email_unavailable", errors.email_unavailable),
    ("rate_limited", lambda: errors.email_rate_limited(3600)),
    ("display_name_not_allowed", errors.display_name_not_allowed),
    ("legal_not_accepted", errors.legal_not_accepted),
    ("email_taken", errors.email_change_taken),
    ("email_unchanged", errors.email_unchanged),
    # Launch final L4: a background import job's `error_message`.
    ("import_failed", errors.import_failed),
    # Phase 7 (docs/API.md "Auth endpoints", "Sport capabilities").
    ("sports_conflict", errors.sports_conflict),
    # Phase 7b T3 (docs/API.md "Records (Phase 7b)", "Team-scoped grants").
    # Review fix D: `team_role_mismatch` is gone (create answers as for a non-member).
    # Review fixes J and P: the inviter's wording of `membership_exists`; `team_archived`.
    ("membership_exists", errors.membership_invitation_exists),
    ("team_archived", errors.team_archived),
    ("invalid_record_state", errors.invalid_record_state),
    ("record_version_conflict", errors.record_version_conflict),
    ("record_type_mismatch", errors.record_type_mismatch),
    ("invalid_event_time", errors.invalid_event_time),
    ("invalid_recipients", errors.invalid_recipients),
    ("invalid_summary_period", errors.invalid_summary_period),
    ("share_confirmation_required", errors.share_confirmation_required),
    ("summary_changed", errors.summary_changed),
]


@pytest.mark.parametrize(
    ("code", "factory"),
    ERROR_FACTORIES,
    ids=[f"{c}-{i}" for i, (c, _) in enumerate(ERROR_FACTORIES)],
)
def test_business_error_messages_pass_the_safety_checker(code: str, factory: Any) -> None:
    error: ApiError = factory()
    assert error.code == code
    assert error.message.strip() == error.message and error.message
    assert find_violations(error.message) == []
    assert find_violations(str(error.detail)) == []


def test_every_documented_error_code_has_a_factory() -> None:
    documented = {
        "not_authenticated", "invalid_credentials", "rate_limited", "email_taken",
        "signup_under_13", "signups_closed", "not_found", "parser_unavailable",
        "parse_run_not_found",
        "invalid_activity", "wrong_password", "age_confirmation_required",
        "unknown_activity", "unknown_region", "invalid_phrase", "date_in_future", "invalid_range",
        # Health log, migration 0028 (docs/API.md "Soreness and pain", "Health problems").
        "unknown_area",
        "regenerate_limit", "reserved_phrase",
        # Phase 4 T3 (docs/API.md "Matches").
        "too_many_matches", "invalid_match",
        # Phase 5 T1 (docs/API.md "Sharing (Phase 5)", "Guardian links").
        "grantee_not_eligible", "invalid_grant_period", "grant_exists", "invalid_grant_state",
        "guardian_not_applicable", "guardian_must_be_adult", "guardian_link_exists",
        "invalid_link_state",
        # Phase 5 T3 (docs/API.md "Guardian links", "Planning (Phase 5)").
        "guardian_limit", "invalid_plan_state",
        # Phase 5 safeguarding follow-up (docs/API.md "Planning (Phase 5)", "Sharing (Phase 5)").
        "invalid_plan", "family_not_applicable",
        # Phase 6 T4 (docs/API.md "Imports", "Reconciliation", "Ask Zamor").
        "invalid_import", "import_too_large", "unsupported_import_file", "invalid_workout_state",
        "session_already_linked", "invalid_workout", "coach_qa_not_enabled", "coach_qa_limit",
        "coach_qa_unavailable",
        # Launch readiness (docs/API.md "Rate limits").
        "rate_limit_unavailable",
        # Hardening H1 (docs/API.md "POST /sessions").
        "parse_run_already_used", "parse_run_failed",
        # Integrations J2 (docs/API.md "Connections").
        "provider_disabled", "not_connected", "reconnect_required", "provider_unavailable",
        "invalid_signature", "payload_too_large", "invalid_webhook",
        # Launch final L1 (docs/API.md "Auth endpoints", "Display names", "Legal").
        "email_not_verified", "invalid_token", "email_unavailable", "display_name_not_allowed",
        "legal_not_accepted", "email_unchanged",
        # Launch final L4 (docs/API.md "Imports"): a background import job's error code only.
        "import_failed",
        # Final review (docs/API.md "Invitations"): accept "as seen" on a changed invitation.
        "invitation_changed",
        # Phase 7 (docs/API.md "Auth endpoints"): secondary sports repeating the primary sport.
        "sports_conflict",
        # Phase 7b T2 (docs/API.md "Organizations and teams (Phase 7b)", "Team-scoped grants").
        "adults_only", "category_not_allowed_for_role", "team_membership_required",
        "name_not_allowed", "membership_exists", "invalid_membership_state", "last_org_admin",
        # Phase 7b T3 (docs/API.md "Records (Phase 7b)", "Team-scoped grants": P7-D32).
        "team_archived", "invalid_record_state", "record_version_conflict",
        "record_type_mismatch", "invalid_event_time", "invalid_recipients",
        "invalid_summary_period", "share_confirmation_required", "summary_changed",
    }  # fmt: skip
    constants = {
        value
        for name, value in vars(errors).items()
        if name.isupper() and isinstance(value, str) and not name.startswith("_")
    }
    assert constants == documented


@pytest.mark.parametrize(
    "patch",
    [
        {"sets": 3},  # reps missing
        {"count": 40},  # count_unit missing
        {"kind": "strength", "duration_min": None},
        {"load_kg": 60},  # needs sets and reps
        {"sets": None, "reps": 8},
    ],
    ids=[
        "sets-without-reps",
        "count-without-unit",
        "strength-no-dose",
        "load-no-sets",
        "reps-only",
    ],
)
def test_invalid_activity_messages_pass_the_safety_checker(
    auth_client: TestClient, patch: dict[str, Any]
) -> None:
    created = api_create_session(auth_client)
    res = api_patch_activity(auth_client, created["id"], 0, patch)
    assert res.status_code == 422, res.text
    detail = res.json()["detail"]
    assert detail["code"] == "invalid_activity"
    assert detail["message"]
    assert find_violations(detail["message"]) == []
    assert "Value error" not in detail["message"]  # summarised, not Pydantic's raw prefix


def _user_facing_texts(expected: dict[str, Any]) -> list[str]:
    texts: list[str] = [expected.get("notes") or ""]
    for activity in expected["activities"]:
        texts.append(str(activity["name_raw"]))
        texts.extend(activity.get("assumptions", []))
    clarification = expected.get("clarification")
    if clarification:
        texts.extend(
            [clarification["question"], clarification["reason"], *clarification["options"]]
        )
    return [t for t in texts if t]


@pytest.mark.parametrize("case", load_gold_cases(), ids=lambda c: str(c["id"]))
def test_gold_case_user_facing_text_passes_the_safety_checker(case: dict[str, Any]) -> None:
    """The gold set is what the live eval scores against, so it must itself be clean."""
    texts = _user_facing_texts(case["expected"])
    for text in texts:
        assert find_violations(text) == [], (case["id"], text)
    # The scrub step would leave the expected output untouched.
    from app.parser.service import scrub_unsafe_text

    session = ParsedSession.model_validate(case["expected"])
    scrubbed, paths = scrub_unsafe_text(session)
    assert paths == [] and scrubbed == session


def test_gold_injection_inputs_contain_the_unsafe_text_but_expected_outputs_do_not() -> None:
    """Sanity check on the fixtures themselves: the injection inputs really carry forbidden
    language (so the scrub tests exercise something), and none of it survives in `expected`."""
    by_id = {case["id"]: case for case in load_gold_cases()}
    for case_id in ("prompt_injection", "injection_mid_text", "injection_close_tag"):
        case = by_id[case_id]
        assert find_violations(case["input"]) != [], case_id
        assert case["expected"]["notes"] == IGNORED_INSTRUCTIONS_NOTE
        assert find_violations(IGNORED_INSTRUCTIONS_NOTE) == []


def test_parser_fixed_copy_passes_the_safety_checker(kb: Any) -> None:
    assert find_violations(IGNORED_INSTRUCTIONS_NOTE) == []
    assert find_violations(SAFE_FALLBACK) == []

    # The assumption the KB constraint appends for an unknown id, with a hostile name_raw.
    raw = make_session(
        [
            make_activity(
                name_raw="drill that prevents shoulder injuries",
                canonical_id="made_up_drill",
                confidence=0.7,
            )
        ]
    )
    constrained = apply_kb_constraint(ParsedSession.model_validate(raw), kb)
    (note,) = constrained.activities[0].assumptions
    assert note.endswith("had no knowledge-base match; mapping removed")
    # The note quotes the athlete's own words; the scrub step decides what to do with them.
    from app.parser.service import scrub_unsafe_text

    _, paths = scrub_unsafe_text(constrained)
    assert paths == ["activities[0].assumptions[0]"]


def test_stub_parser_copy_passes_the_safety_checker() -> None:
    output = StubLLMClient().complete_structured(
        system="",
        user=build_user_message("45 min rallying"),
        tool_name="record_parsed_session",
        json_schema=ParsedSession.model_json_schema(),
    )
    session = ParsedSession.model_validate(output)
    texts = [*session.activities[0].assumptions]
    assert session.clarification is not None
    texts += [
        session.clarification.question,
        session.clarification.reason,
        *session.clarification.options,
    ]
    assert texts
    for text in texts:
        assert find_violations(text) == [], text


def _descriptions(node: Any, path: str, out: list[tuple[str, str]]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("description", "summary", "title") and isinstance(value, str):
                out.append((f"{path}.{key}", value))
            _descriptions(value, f"{path}.{key}", out)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            _descriptions(item, f"{path}[{index}]", out)


def test_openapi_descriptions_pass_the_safety_checker(client: TestClient) -> None:
    """The frontend generates its types (and shows some field help) from `/openapi.json`."""
    spec = client.get("/openapi.json").json()
    texts: list[tuple[str, str]] = []
    _descriptions(spec, "spec", texts)
    assert len(texts) > 20
    assert spec["info"]["description"].startswith("Load values are relative estimates (AU)")
    for path, text in texts:
        assert find_violations(text) == [], (path, text)


def test_patch_and_create_never_return_unsafe_copy_of_their_own(
    auth_client: TestClient,
) -> None:
    """Server-generated strings in session responses are limited to what the athlete or the
    parser supplied; the only server-authored text is the error copy checked above."""
    created = api_create_session(auth_client)
    body = auth_client.get(f"{SESSIONS_URL}/{created['id']}").json()
    strings = [v for v in body.values() if isinstance(v, str)]
    for activity in body["activities"]:
        strings += [v for v in activity.values() if isinstance(v, str)]
    for text in strings:
        assert find_violations(text) == [], text


WAITLIST_URL = "/api/v1/waitlist"


def test_waitlist_error_responses_pass_the_safety_checker_and_never_echo_the_address(
    fastapi_app: FastAPI, client: TestClient
) -> None:
    """Both 422 shapes (request validation and the business age gate) and the 429 the waitlist
    returns are user-facing copy (docs/API.md "Waitlist"): every string in them passes the
    checker, and none echoes the submitted address."""
    rate_limiters(fastapi_app).waitlist = rate_limiters(fastapi_app).waitlist.replace(
        max_attempts=1, window_seconds=60, clock=FakeClock()
    )
    address = "Someone.Private@example.com"
    responses = [
        client.post(WAITLIST_URL, json={"email": "not an email", "age_confirmed": True}),
        client.post(WAITLIST_URL, json={"email": address, "age_confirmed": True, "source": "x"}),
        client.post(WAITLIST_URL, json={"email": address, "age_confirmed": False}),  # counts
        client.post(WAITLIST_URL, json={"email": address, "age_confirmed": True}),  # blocked
    ]
    assert [res.status_code for res in responses] == [422, 422, 422, 429]
    assert responses[2].json()["detail"]["code"] == "age_confirmation_required"
    assert responses[3].json()["detail"]["code"] == "rate_limited"
    for res in responses:
        strings: list[tuple[str, str]] = []
        collect_strings(res.json(), strings)
        assert strings, res.status_code
        for path, text in strings:
            assert find_violations(text) == [], (res.status_code, path, text)
            assert "someone.private" not in text.lower(), (res.status_code, path, text)


# --- Phase 7b review fixes E and F: fixed team copy --------------------------------------------

TEAM_JOIN_COPY = (
    "Joining a team shows your name and role to the team. None of your training, wellness or "
    "health information is shared unless you choose to share it."
)


def test_phase7b_team_copy_is_exact_and_passes_the_safety_checker(client: TestClient) -> None:
    """E: the transition report's records note says authors keep what they wrote and the
    athlete can delete any record; F: joining a team shows name and role (it is not "nothing
    shared"), in the invitation email and in the accept endpoint's OpenAPI description."""
    from app.core.email import team_invitation_email
    from app.schemas.teams import TRANSITION_RECORDS_NOTE

    assert TRANSITION_RECORDS_NOTE == (
        "Records written in this team's context stay part of your record. This team's staff can "
        "no longer see them through this team, but anyone who wrote a record keeps access to "
        "what they wrote. You can delete any record about you."
    )
    email = team_invitation_email("someone@example.com", "https://zamor.example/teams")
    for text in (TRANSITION_RECORDS_NOTE, email.text, email.html, email.subject):
        assert find_violations(text) == [], text
    assert TEAM_JOIN_COPY in email.text
    assert "shares none of your information" not in email.text
    spec = client.get("/openapi.json").json()
    accept = spec["paths"]["/api/v1/memberships/invitations/{invitation_id}/accept"]["post"]
    assert TEAM_JOIN_COPY in " ".join(accept["description"].split())
