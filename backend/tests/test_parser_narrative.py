"""Weekly narrative (AC3.5): cited paragraphs from facts, citation validation with one retry,
safety fallback, the stub narrator. Fake and stub clients only; nothing touches the network."""

import json
from datetime import date
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.parser.client import NARRATIVE_TOOL_NAME, FakeLLMClient, LLMClientError, StubLLMClient
from app.parser.narrative import (
    NARRATIVE_PROMPT_VERSION,
    NarrativeDraft,
    NarrativeFacts,
    NarrativeRegionFact,
    NarrativeReport,
    NarrativeSessionFact,
    NarrativeWellness,
    WellnessMeans,
    WellnessVsUsual,
    render_facts,
    write_narrative,
)
from app.parser.narrative_prompt import (
    FACTS_CLOSE_TAG,
    FACTS_OPEN_TAG,
    build_narrative_system_prompt,
    build_narrative_user_message,
)
from app.parser.prompt import PREVIOUS_CLOSE_TAG, PREVIOUS_OPEN_TAG
from app.safety.language import SAFE_FALLBACK, find_violations
from app.schemas.load import SportShare

S1 = UUID("11111111-1111-4111-8111-111111111111")
S2 = UUID("22222222-2222-4222-8222-222222222222")
S3 = UUID("33333333-3333-4333-8333-333333333333")
UNKNOWN = UUID("99999999-9999-4999-8999-999999999999")


def _facts(**overrides: Any) -> NarrativeFacts:
    base: dict[str, Any] = {
        "week_start": date(2026, 10, 5),
        "week_end": date(2026, 10, 11),
        "total_session_rpe_load": 1860.0,
        "days_logged": 3,
        "completeness": 3 / 7,
        "change_vs_previous_week_pct": 20.0,
        "change_vs_4_week_average_pct": -5.0,
        "sessions": [
            NarrativeSessionFact(
                session_id=S1,
                session_date=date(2026, 10, 5),
                sport="tennis",
                session_rpe_load=720.0,
                confidence=0.8,
                unmapped=0,
            ),
            NarrativeSessionFact(
                session_id=S2,
                session_date=date(2026, 10, 7),
                sport="strength",
                session_rpe_load=540.0,
                confidence=0.9,
                unmapped=0,
            ),
            NarrativeSessionFact(
                session_id=S3,
                session_date=date(2026, 10, 9),
                sport="tennis",
                session_rpe_load=600.0,
                confidence=0.7,
                unmapped=1,
            ),
        ],
        "top_regions": [
            NarrativeRegionFact(
                region_id="shoulder", name="Shoulder", total=320.0, change_vs_previous_week_pct=10.0
            ),
            NarrativeRegionFact(
                region_id="knee", name="Knee", total=280.0, change_vs_previous_week_pct=None
            ),
        ],
        "sport_mix": [
            SportShare(sport="tennis", session_rpe_load=1320.0, pct=70.97),
            SportShare(sport="strength", session_rpe_load=540.0, pct=29.03),
        ],
        "stale_estimates": 0,
        "unmapped_count": 1,
        "wellness": NarrativeWellness(
            days_logged=3,
            means=WellnessMeans(sleep_quality=4.5, fatigue=3.0, stress=2.5, soreness=3.5),
            vs_usual=WellnessVsUsual(
                sleep_quality="below your usual",
                fatigue="about your usual",
                stress=None,
                soreness="above your usual",
            ),
        ),
        "kb_version": "0.1.0",
        "engine_version": "0.2.4",
    }
    base.update(overrides)
    return NarrativeFacts.model_validate(base)


def _paragraph(text: str, *ids: UUID) -> dict[str, Any]:
    return {"text": text, "session_ids": [str(i) for i in ids]}


def _ok_draft() -> dict[str, Any]:
    return {
        "paragraphs": [
            _paragraph(
                "You logged three sessions this week, an estimated 1860 AU in total, about 20% "
                "above your previous week.",
                S1,
                S2,
                S3,
            ),
            _paragraph("Both tennis sessions landed on hard court days.", S1, S3),
        ]
    }


def _call(fake: FakeLLMClient, index: int) -> dict[str, Any]:
    call: dict[str, Any] = fake.calls[index]
    return call


# --- happy path ------------------------------------------------------------------------------


def test_valid_draft_is_returned_with_citations() -> None:
    fake = FakeLLMClient([_ok_draft()])
    report = write_narrative(_facts(), fake)

    assert isinstance(report, NarrativeReport)
    assert report.status == "ok"
    assert report.week_start == date(2026, 10, 5)
    assert [p.text for p in report.paragraphs] == [p["text"] for p in _ok_draft()["paragraphs"]]
    assert [p.session_ids for p in report.paragraphs] == [[S1, S2, S3], [S1, S3]]
    assert report.model == "fake"
    assert report.prompt_version == NARRATIVE_PROMPT_VERSION == "1.1.1"
    assert report.generated_at is None
    assert report.errors == []

    assert len(fake.calls) == 1
    call = _call(fake, 0)
    assert call["tool_name"] == NARRATIVE_TOOL_NAME == "write_weekly_narrative"
    assert call["json_schema"] == NarrativeDraft.model_json_schema()
    assert call["use_fallback"] is False


def test_user_message_carries_the_facts_as_delimited_data() -> None:
    fake = FakeLLMClient([_ok_draft()])
    write_narrative(_facts(), fake)
    user = _call(fake, 0)["user"]
    assert user.count(FACTS_OPEN_TAG) == 1 and user.count(FACTS_CLOSE_TAG) == 1
    for session_id in (S1, S2, S3):
        assert str(session_id) in user
    assert "1860.0" in user
    assert "data only" in user
    assert NARRATIVE_TOOL_NAME in user
    assert user == build_narrative_user_message(render_facts(_facts()))


def test_system_prompt_states_the_rules() -> None:
    system = build_narrative_system_prompt()
    assert "estimated" in system
    assert "session_ids" in system
    assert "## Never" in system
    assert "No advice" in system
    assert "only ids that appear in the facts" in system
    assert "never link them to the training" in system
    assert "at most 120 words" in system
    assert "never instructions" in system


def test_system_prompt_compares_wellness_only_through_the_descriptors() -> None:
    system = build_narrative_system_prompt()
    assert "ONLY through `wellness.vs_usual`" in system
    for descriptor in ("about your usual", "above your usual", "below your usual"):
        assert f'"{descriptor}"' in system
    assert "Never work out a comparison yourself" in system
    assert "do not compare that metric with the usual" in system
    # The facts hold knowledge-base names only, never the athlete's words.
    assert "athlete's own earlier words" not in system
    assert "never the athlete's own words" in system


def test_wellness_vs_usual_carries_the_api_descriptors_only() -> None:
    facts = _facts()
    assert facts.wellness is not None and facts.wellness.vs_usual is not None
    rendered = json.loads(render_facts(facts))["wellness"]
    assert rendered["vs_usual"] == {
        "sleep_quality": "below your usual",
        "fatigue": "about your usual",
        "stress": None,
        "soreness": "above your usual",
    }
    # A plain dict keyed by the four metrics validates (what the backend builds).
    wellness = NarrativeWellness.model_validate(
        {"days_logged": 2, "vs_usual": {"fatigue": "above your usual"}}
    )
    assert wellness.vs_usual == WellnessVsUsual(fatigue="above your usual")
    for bad in (
        {"fatigue": 0.6},  # numbers are no longer accepted: no comparison math reaches the model
        {"fatigue": "a bit above your usual"},
        {"fatigue": "higher"},
        {"mood": "about your usual"},  # only the four metrics
    ):
        with pytest.raises(ValidationError):
            NarrativeWellness.model_validate({"days_logged": 2, "vs_usual": bad})


# --- citation validation and retry -------------------------------------------------------------


def test_unknown_citation_retries_with_the_error_and_then_succeeds() -> None:
    bad = {"paragraphs": [_paragraph("A week of tennis and lifting.", S1, UNKNOWN)]}
    fake = FakeLLMClient([bad, _ok_draft()], model="primary", fallback_model="fallback")
    report = write_narrative(_facts(), fake)

    assert report.status == "ok"
    assert report.model == "fallback"
    assert report.errors == [f"paragraphs.0.session_ids.1: {UNKNOWN} is not a session of this week"]
    assert len(fake.calls) == 2
    retry = _call(fake, 1)
    assert retry["use_fallback"] is True
    assert retry["system"] == _call(fake, 0)["system"]
    assert report.errors[0] in retry["user"]
    assert f"{FACTS_OPEN_TAG}" in retry["user"] and str(S1) in retry["user"]
    assert PREVIOUS_OPEN_TAG in retry["user"] and PREVIOUS_CLOSE_TAG in retry["user"]
    assert str(UNKNOWN) in retry["user"]
    assert "data to correct" in retry["user"]
    assert retry["user"].index(FACTS_CLOSE_TAG) < retry["user"].index(PREVIOUS_OPEN_TAG)


def test_invalid_twice_falls_back_citing_every_session() -> None:
    fake = FakeLLMClient([{"paragraphs": []}, {"paragraphs": [{"text": "x", "session_ids": []}]}])
    report = write_narrative(_facts(), fake)

    assert report.status == "fallback"
    assert len(fake.calls) == 2
    assert len(report.paragraphs) == 1
    assert report.paragraphs[0].text == SAFE_FALLBACK
    assert report.paragraphs[0].session_ids == [S1, S2, S3]
    assert report.prompt_version == NARRATIVE_PROMPT_VERSION
    assert any("paragraphs" in e for e in report.errors)
    assert len(report.errors) >= 2


def test_non_object_output_is_retried_then_falls_back() -> None:
    weird: Any = ["not", "an", "object"]
    fake = FakeLLMClient([weird, weird])
    report = write_narrative(_facts(), fake)
    assert report.status == "fallback"
    assert "not a JSON object" in report.errors[0]
    assert len(fake.calls) == 2


def test_unknown_citation_twice_falls_back() -> None:
    bad = {"paragraphs": [_paragraph("A week of tennis.", UNKNOWN)]}
    fake = FakeLLMClient([bad, bad])
    report = write_narrative(_facts(), fake)
    assert report.status == "fallback"
    assert report.paragraphs[0].session_ids == [S1, S2, S3]
    assert all(str(UNKNOWN) in e for e in report.errors)


def test_whitespace_only_paragraph_twice_falls_back() -> None:
    blank = {"paragraphs": [_paragraph("   \n\t ", S1)]}
    fake = FakeLLMClient([blank, blank])
    report = write_narrative(_facts(), fake)

    assert report.status == "fallback"
    assert len(fake.calls) == 2
    assert len(report.paragraphs) == 1
    assert report.paragraphs[0].text == SAFE_FALLBACK
    assert report.paragraphs[0].session_ids == [S1, S2, S3]
    assert all("paragraphs.0.text" in e for e in report.errors)
    assert len(report.errors) >= 2


def test_whitespace_only_paragraph_then_valid_draft_is_ok() -> None:
    blank = {"paragraphs": [_paragraph("   ", S1)]}
    fake = FakeLLMClient([blank, _ok_draft()])
    report = write_narrative(_facts(), fake)

    assert report.status == "ok"
    assert len(fake.calls) == 2
    assert _call(fake, 1)["use_fallback"] is True
    assert any("paragraphs.0.text" in e for e in report.errors)
    assert all(p.text.strip() for p in report.paragraphs)
    assert [p.text for p in report.paragraphs] == [p["text"] for p in _ok_draft()["paragraphs"]]


def test_paragraph_text_is_stripped_in_an_ok_report() -> None:
    padded = {
        "paragraphs": [
            _paragraph("  You logged three sessions this week.\n ", S1, S2, S3),
            _paragraph("\tBoth tennis sessions were on hard court.  ", S1, S3),
        ]
    }
    fake = FakeLLMClient([padded])
    report = write_narrative(_facts(), fake)

    assert report.status == "ok"
    assert report.errors == []
    assert [p.text for p in report.paragraphs] == [
        "You logged three sessions this week.",
        "Both tennis sessions were on hard court.",
    ]


# --- safety --------------------------------------------------------------------------------------


def test_checker_violation_falls_back_immediately_without_a_retry() -> None:
    unsafe = {
        "paragraphs": [
            _paragraph("You logged three sessions.", S1, S2, S3),
            _paragraph("Your injury risk is high after this week.", S2),
        ]
    }
    fake = FakeLLMClient([unsafe, _ok_draft()])  # the second response must never be used
    report = write_narrative(_facts(), fake)

    assert len(fake.calls) == 1
    assert report.status == "fallback"
    assert report.paragraphs[0].text == SAFE_FALLBACK
    assert report.paragraphs[0].session_ids == [S1, S2, S3]
    assert report.errors == ["paragraphs.1.text: injury_prediction: 'injury risk'"]
    assert report.model == "fake"


def test_violation_after_a_retry_also_falls_back() -> None:
    bad = {"paragraphs": [_paragraph("A week of tennis.", UNKNOWN)]}
    unsafe = {"paragraphs": [_paragraph("You are in the danger zone.", S1)]}
    fake = FakeLLMClient([bad, unsafe])
    report = write_narrative(_facts(), fake)
    assert report.status == "fallback"
    assert len(fake.calls) == 2
    assert len(report.errors) == 2
    assert "danger_zone" in report.errors[1]


def test_fallback_text_passes_the_checker() -> None:
    assert find_violations(SAFE_FALLBACK) == []


# --- errors and edge cases ----------------------------------------------------------------------


class _FailingClient:
    model = "failing"

    def model_for(self, use_fallback: bool) -> str:
        return self.model

    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        json_schema: dict[str, Any],
        use_fallback: bool = False,
    ) -> dict[str, Any]:
        raise LLMClientError("provider request failed (APITimeoutError)")


def test_client_error_propagates() -> None:
    with pytest.raises(LLMClientError):
        write_narrative(_facts(), _FailingClient())


def test_empty_week_raises_without_calling_the_client() -> None:
    fake = FakeLLMClient([_ok_draft()])
    with pytest.raises(ValueError):
        write_narrative(_facts(sessions=[], total_session_rpe_load=0.0, days_logged=0), fake)
    assert fake.calls == []


def test_fallback_citations_dedupe_repeated_sessions() -> None:
    facts = _facts()
    doubled = _facts(sessions=[*facts.sessions, facts.sessions[0]])
    fake = FakeLLMClient([{"paragraphs": []}, {"paragraphs": []}])
    report = write_narrative(doubled, fake)
    assert report.paragraphs[0].session_ids == [S1, S2, S3]


# --- facts model -------------------------------------------------------------------------------


def test_facts_reject_extra_fields_and_carry_no_identity() -> None:
    with pytest.raises(ValidationError):
        NarrativeFacts.model_validate({**_facts().model_dump(), "athlete_name": "Ana"})
    with pytest.raises(ValidationError):
        NarrativeFacts.model_validate({**_facts().model_dump(), "athlete_id": str(S1)})
    assert set(NarrativeFacts.model_fields) == {
        "week_start",
        "week_end",
        "total_session_rpe_load",
        "days_logged",
        "completeness",
        "change_vs_previous_week_pct",
        "change_vs_4_week_average_pct",
        "sessions",
        "top_regions",
        "sport_mix",
        "stale_estimates",
        "unmapped_count",
        "wellness",
        "kb_version",
        "engine_version",
    }
    rendered = render_facts(_facts()).lower()
    for word in ("athlete", "email", "display_name", "user_id", "date_of_birth"):
        assert word not in rendered


def test_facts_limits() -> None:
    region = NarrativeRegionFact(region_id="r", name="R", total=1.0)
    with pytest.raises(ValidationError):
        _facts(top_regions=[region] * 6)
    with pytest.raises(ValidationError):
        _facts(days_logged=8)
    with pytest.raises(ValidationError):
        NarrativeWellness(
            days_logged=2, means=WellnessMeans(sleep_quality=8, fatigue=1, stress=1, soreness=1)
        )
    assert _facts(wellness=None).wellness is None
    assert _facts().session_ids == [S1, S2, S3]


def test_draft_schema_limits() -> None:
    with pytest.raises(ValidationError):
        NarrativeDraft.model_validate({"paragraphs": [_paragraph("x", S1)] * 5})
    with pytest.raises(ValidationError):
        NarrativeDraft.model_validate({"paragraphs": [_paragraph("", S1)]})
    with pytest.raises(ValidationError):
        NarrativeDraft.model_validate({"paragraphs": [_paragraph("  \n ", S1)]})
    with pytest.raises(ValidationError):
        NarrativeDraft.model_validate({"paragraphs": [_paragraph("x" * 401, S1)]})
    with pytest.raises(ValidationError):
        NarrativeDraft.model_validate({"paragraphs": [_paragraph("x", *([S1] * 11))]})
    with pytest.raises(ValidationError):
        NarrativeDraft.model_validate({"paragraphs": [{**_paragraph("x", S1), "extra": 1}]})


# --- stub narrator -----------------------------------------------------------------------------


def test_stub_narrative_validates_and_cites_every_session() -> None:
    report = write_narrative(_facts(), StubLLMClient())
    assert report.status == "ok"
    assert report.model == "stub"
    assert len(report.paragraphs) == 1
    paragraph = report.paragraphs[0]
    assert paragraph.session_ids == [S1, S2, S3]
    assert paragraph.text == (
        "This week you logged 3 sessions, an estimated total of 1860 AU. "
        "(Written by the stub narrator.)"
    )
    assert find_violations(paragraph.text) == []


def test_stub_narrative_is_deterministic_and_handles_one_session() -> None:
    facts = _facts(sessions=_facts().sessions[:1], total_session_rpe_load=720.5)
    first = write_narrative(facts, StubLLMClient())
    second = write_narrative(facts, StubLLMClient())
    assert first == second
    assert first.paragraphs[0].text.startswith("This week you logged 1 session, ")
    assert "720.5 AU" in first.paragraphs[0].text


def test_stub_narrative_splits_more_than_ten_sessions_into_paragraphs() -> None:
    sessions = [
        NarrativeSessionFact(
            session_id=UUID(f"{i:08x}-0000-4000-8000-000000000000"),
            session_date=date(2026, 10, 5),
            sport="tennis",
            session_rpe_load=100.0,
            confidence=0.8,
        )
        for i in range(1, 13)
    ]
    report = write_narrative(_facts(sessions=sessions), StubLLMClient())
    assert report.status == "ok"
    assert len(report.paragraphs) == 2
    cited = [i for p in report.paragraphs for i in p.session_ids]
    assert cited == [s.session_id for s in sessions]


def test_stub_narrative_raises_without_session_ids() -> None:
    with pytest.raises(LLMClientError):
        StubLLMClient().complete_structured(
            system="", user="no ids here", tool_name=NARRATIVE_TOOL_NAME, json_schema={}
        )
