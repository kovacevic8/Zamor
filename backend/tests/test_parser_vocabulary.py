"""Personal vocabulary (AC3.1): phrase matching, the zero-call exact path, repeat detection,
enforcement after the model call and the history trigger. Fake client only; every test that
involves a client counts its calls."""

from datetime import date
from typing import Any

import pytest

from app.knowledge.models import KnowledgeBase
from app.parser.client import FakeLLMClient
from app.parser.context import AthleteContext, VocabularyEntry
from app.parser.service import PROMPT_VERSION, VOCABULARY_MODEL, parse_or_resolve
from app.parser.vocabulary import (
    CLARIFICATION_REASON,
    QUANTITY_QUESTIONS,
    VOCABULARY_CONFIDENCE,
    PhraseMatch,
    RepeatIntent,
    detect_repeat,
    enforce,
    find_phrases,
    resolve_exact,
    resolve_exact_with_answer,
    split_clarification,
    wants_history,
)
from app.safety.language import find_violations
from app.schemas.common import Sport
from app.schemas.parsed_session import ParsedSession

VOCAB = [
    VocabularyEntry(phrase="x drill", canonical_id="tennis_side_to_side_drill"),
    VocabularyEntry(phrase="x", canonical_id="tennis_serve_practice"),
    VocabularyEntry(phrase="heavy squats", canonical_id="back_squat"),
    VocabularyEntry(phrase="my serves", canonical_id="tennis_serve_practice"),
]


def _context(**overrides: Any) -> AthleteContext:
    base: dict[str, Any] = {
        "primary_sport": Sport.TENNIS,
        "today": date(2026, 10, 10),
        "vocabulary": VOCAB,
    }
    base.update(overrides)
    return AthleteContext.model_validate(base)


def _activity(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "name_raw": "x drill",
        "canonical_id": None,
        "kind": "sport_drill",
        "duration_min": 20,
        "confidence": 0.5,
        "assumptions": [],
    }
    base.update(overrides)
    return base


def _session(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "sport": "tennis",
        "activities": [_activity()],
        "overall_confidence": 0.6,
    }
    base.update(overrides)
    return base


def _parsed(**overrides: Any) -> ParsedSession:
    return ParsedSession.model_validate(_session(**overrides))


# --- find_phrases ---------------------------------------------------------------------------


def test_find_phrases_longest_first_whole_words_non_overlapping() -> None:
    matches = find_phrases("X Drill then x then heavy squats!", VOCAB)
    assert matches == [
        PhraseMatch("x drill", "tennis_side_to_side_drill", 0, 7),
        PhraseMatch("x", "tennis_serve_practice", 13, 14),
        PhraseMatch("heavy squats", "back_squat", 20, 32),
    ]


@pytest.mark.parametrize("text", ["xdrill and more", "heavy squat", "3x8 squats", "extra heavy"])
def test_find_phrases_needs_whole_words(text: str) -> None:
    assert find_phrases(text, VOCAB) == []


def test_find_phrases_normalises_entries_defensively() -> None:
    vocab = [VocabularyEntry(phrase="  The GRIND!! ", canonical_id="tennis_side_to_side_drill")]
    assert find_phrases("30 min of the grind", vocab) == [
        PhraseMatch("the grind", "tennis_side_to_side_drill", 10, 19)
    ]


def test_find_phrases_first_entry_wins_on_duplicate_phrases() -> None:
    vocab = [
        VocabularyEntry(phrase="x", canonical_id="tennis_serve_practice"),
        VocabularyEntry(phrase="X", canonical_id="tennis_volley_drill"),
    ]
    assert find_phrases("x", vocab) == [PhraseMatch("x", "tennis_serve_practice", 0, 1)]


def test_find_phrases_empty_inputs() -> None:
    assert find_phrases("", VOCAB) == []
    assert find_phrases("   ", VOCAB) == []
    assert find_phrases("x drill", []) == []
    assert find_phrases("x drill", [VocabularyEntry(phrase="  ", canonical_id="back_squat")]) == []


# --- resolve_exact (zero LLM calls) ---------------------------------------------------------


def _assert_exact_draft(
    draft: ParsedSession | None, *, name_raw: str, phrase: str
) -> ParsedSession:
    assert draft is not None
    assert draft.overall_confidence == VOCABULARY_CONFIDENCE
    assert draft.session_date is None and draft.duration_min is None
    (activity,) = draft.activities
    assert activity.name_raw == name_raw
    assert activity.confidence == VOCABULARY_CONFIDENCE
    assert activity.source == "reported"
    assert activity.assumptions == [f"Matched your saved phrase '{phrase}'"]
    assert draft.clarification is not None
    assert draft.clarification.activity_index == 0
    assert draft.clarification.reason == CLARIFICATION_REASON
    for text in [
        draft.clarification.question,
        draft.clarification.reason,
        *draft.clarification.options,
        *activity.assumptions,
    ]:
        assert find_violations(text) == []
    return draft


def test_resolve_exact_minutes_entry_asks_for_duration(kb: KnowledgeBase) -> None:
    draft = _assert_exact_draft(
        resolve_exact("X drill", VOCAB, kb), name_raw="X drill", phrase="x drill"
    )
    assert draft.sport == Sport.TENNIS
    activity = draft.activities[0]
    assert activity.canonical_id == "tennis_side_to_side_drill"
    assert activity.kind == kb.activities["tennis_side_to_side_drill"].kind
    assert activity.duration_min is None and activity.sets is None and activity.count is None
    assert draft.clarification is not None
    assert draft.clarification.question == "How long was it?"
    assert draft.clarification.options == ["15 min", "30 min", "45 min", "60 min"]


def test_resolve_exact_count_entry_asks_for_a_count(kb: KnowledgeBase) -> None:
    draft = _assert_exact_draft(
        resolve_exact("my serves", VOCAB, kb), name_raw="my serves", phrase="my serves"
    )
    assert draft.activities[0].canonical_id == "tennis_serve_practice"
    assert draft.clarification is not None
    assert draft.clarification.question == "About how many?"
    assert draft.clarification.options == ["20", "40", "60", "80"]


def test_resolve_exact_strength_entry_without_a_dose_returns_none(kb: KnowledgeBase) -> None:
    """`ParsedActivity` requires sets+reps or a duration for strength, so a bare strength
    phrase cannot become a draft without inventing a quantity: it takes the LLM path (with the
    mapping enforced afterwards). The phrase-plus-answer form below still resolves."""
    assert kb.activities["back_squat"].base_unit == "sets"  # KB 0.7.0 (was reps)
    assert resolve_exact("heavy squats", VOCAB, kb) is None


@pytest.mark.parametrize("text", ["X-Drill!!", "  x   drill  ", "X DRILL."])
def test_resolve_exact_is_insensitive_to_case_punctuation_and_spacing(
    text: str, kb: KnowledgeBase
) -> None:
    draft = resolve_exact(text, VOCAB, kb)
    assert draft is not None
    assert draft.activities[0].canonical_id == "tennis_side_to_side_drill"
    assert draft.activities[0].name_raw == text.strip()


@pytest.mark.parametrize(
    "text",
    ["x drill and 20 min serves", "", "   ", "x drill x", "20 min x drill", "rallying", "x drills"],
)
def test_resolve_exact_returns_none_for_anything_but_one_phrase(
    text: str, kb: KnowledgeBase
) -> None:
    assert resolve_exact(text, VOCAB, kb) is None


def test_resolve_exact_ignores_entries_whose_id_is_not_in_the_kb(kb: KnowledgeBase) -> None:
    vocab = [VocabularyEntry(phrase="zzz", canonical_id="not_in_kb")]
    assert resolve_exact("zzz", vocab, kb) is None


def test_resolve_exact_without_vocabulary_is_none(kb: KnowledgeBase) -> None:
    assert resolve_exact("x drill", [], kb) is None


# --- resolve_exact_with_answer ---------------------------------------------------------------


def test_split_clarification() -> None:
    assert split_clarification("x drill\nClarification - How long was it? 30 min") == (
        "x drill",
        "How long was it? 30 min",
    )
    assert split_clarification("x drill clarification - q a") == ("x drill", "q a")
    assert split_clarification("x drill") is None
    assert split_clarification("x\nClarification - q a\nClarification - q2 b") is None


def test_answer_fills_duration_for_a_minutes_entry(kb: KnowledgeBase) -> None:
    text = "x drill\nClarification - How long was it? 30 min"
    draft = resolve_exact_with_answer(text, VOCAB, kb)
    assert draft is not None
    assert draft.clarification is None
    assert draft.duration_min == 30
    (activity,) = draft.activities
    assert activity.name_raw == "x drill"
    assert activity.canonical_id == "tennis_side_to_side_drill"
    assert activity.duration_min == 30
    assert activity.confidence == VOCABULARY_CONFIDENCE
    assert activity.assumptions == ["Matched your saved phrase 'x drill'"]
    # `resolve_exact` delegates to the answer form, so the backend needs one call.
    assert resolve_exact(text, VOCAB, kb) == draft


def test_answer_fills_sets_and_reps_for_a_strength_entry(kb: KnowledgeBase) -> None:
    text = "heavy squats\nClarification - How many sets and reps? 3 x 8"
    draft = resolve_exact(text, VOCAB, kb)
    assert draft is not None
    assert draft.sport == Sport.STRENGTH
    assert draft.clarification is None and draft.duration_min is None
    (activity,) = draft.activities
    assert activity.canonical_id == "back_squat"
    assert activity.kind == "strength"
    assert (activity.sets, activity.reps, activity.load_kg) == (3, 8, None)


def test_answer_fills_count_for_a_count_entry(kb: KnowledgeBase) -> None:
    draft = resolve_exact("my serves\nClarification - About how many? 40", VOCAB, kb)
    assert draft is not None
    assert draft.clarification is None
    (activity,) = draft.activities
    assert activity.canonical_id == "tennis_serve_practice"
    assert (activity.count, activity.count_unit) == (40, "reps")


@pytest.mark.parametrize(
    ("base_unit", "phrase"),
    [("minutes", "x drill"), ("reps", "heavy squats"), ("count", "my serves")],
)
def test_every_offered_option_resolves(base_unit: str, phrase: str, kb: KnowledgeBase) -> None:
    question, options = QUANTITY_QUESTIONS[base_unit]
    for option in options:
        draft = resolve_exact(f"{phrase}\nClarification - {question} {option}", VOCAB, kb)
        assert draft is not None, option
        activity = draft.activities[0]
        if base_unit == "minutes":
            assert activity.duration_min == float(option.split()[0])
        elif base_unit == "reps":
            sets, reps = (int(p) for p in option.split("x"))
            assert (activity.sets, activity.reps) == (sets, reps)
        else:
            assert activity.count == int(option)


@pytest.mark.parametrize(
    "text",
    [
        "x drill\nClarification - How long was it? ages",  # not an offered option
        "x drill\nClarification - How many sets and reps? 3 x 8",  # wrong question for the unit
        "x drill and serves\nClarification - How long was it? 30 min",  # head is not one phrase
        "x drill\nClarification - How long was it? 30 min\nClarification - Full court? Full",
        "Clarification - How long was it? 30 min",
    ],
)
def test_answer_form_returns_none_when_it_does_not_match(text: str, kb: KnowledgeBase) -> None:
    assert resolve_exact_with_answer(text, VOCAB, kb) is None
    assert resolve_exact(text, VOCAB, kb) is None


# --- detect_repeat -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "kind", "sport"),
    [
        ("same as last time", "last_session", None),
        ("Same as last session.", "last_session", None),
        ("same as my last session", "last_session", None),
        ("repeat my last session", "last_session", None),
        ("repeat last session", "last_session", None),
        ("repeat last time", "last_session", None),
        ("same as the last one", "last_session", None),
        ("same workout as last time", "last_session", None),
        ("same again", "last_session", None),
        ("same as before", "last_session", None),
        ("same as previous session", "last_session", None),
        ("Today: same as last time", "last_session", None),
        ("same as last time please", "last_session", None),
        ("same tennis session as last time", "last_session", Sport.TENNIS),
        ("repeat my last run", "last_session", Sport.RUNNING),
        ("same as yesterday", "yesterday", None),
        ("same as yesterday's session", "yesterday", None),
        ("repeat yesterday", "yesterday", None),
        ("repeat yesterday's workout", "yesterday", None),
        ("same as usual", "usual", None),
        ("the usual", "usual", None),
        ("usual", "usual", None),
        ("my usual", "usual", None),
        ("my regular session", "usual", None),
        ("usual tennis session", "usual", Sport.TENNIS),
        ("the usual gym session", "usual", Sport.STRENGTH),
        ("same as usual, tennis", "usual", Sport.TENNIS),
        ("Usual tennis", "usual", Sport.TENNIS),
    ],
)
def test_detect_repeat_positives(text: str, kind: str, sport: Sport | None) -> None:
    assert detect_repeat(text) == RepeatIntent(kind=kind, sport=sport)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "text",
    [
        "same as last week but 5 kg heavier",
        "same squats as Tuesday, one more set",
        "same as last time plus 10 min",
        "same as last time, 90 min",
        "same as yesterday but easier",
        "same as usual then 3x8 squats",
        "same as last week",  # not one identifiable session: LLM with history
        "45 min rallying",
        "usually I play tennis on mondays",
        "last session was hard",
        "nothing like last time",
        "repeat 3x8 squats",
        "the usual suspects",
        "tennis",
        "tennis and gym same as last time",  # two sports
        "",
        "   ",
    ],
)
def test_detect_repeat_negatives(text: str) -> None:
    assert detect_repeat(text) is None


# --- wants_history --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "same as last week but 5 kg heavier",
        "Same squats as Tuesday, one more set",
        "like last time but easier",
        "the usual plus 20 min serves",
        "squats again, 100 kg",
        "as before",
        "repeat the hill sprints",
        "last session's drills + 10 min",
        "same as last time, 90 min",
    ],
)
def test_wants_history_positives(text: str) -> None:
    assert wants_history(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "45 min rallying",
        "3x8 squats at 100 kg",
        "played a match on clay",
        "usually I play on mondays",
        "5 kg heavier",  # a modifier without a reference
        "",
    ],
)
def test_wants_history_negatives(text: str) -> None:
    assert wants_history(text) is False


# --- enforce ---------------------------------------------------------------------------------


def _matches(text: str) -> list[PhraseMatch]:
    return find_phrases(text, VOCAB)


def test_enforce_sets_a_null_mapping(kb: KnowledgeBase) -> None:
    session, changed = enforce(_parsed(), _matches("20 min x drill"), kb)
    (activity,) = session.activities
    assert activity.canonical_id == "tennis_side_to_side_drill"
    assert activity.kind == "sport_drill"
    assert activity.confidence == VOCABULARY_CONFIDENCE
    assert activity.duration_min == 20
    assert activity.assumptions == ["Mapped by your saved phrase 'x drill'"]
    assert changed == ["activities[0].canonical_id", "activities[0].confidence"]


def test_enforce_replaces_the_models_wrong_id(kb: KnowledgeBase) -> None:
    raw = _parsed(activities=[_activity(canonical_id="tennis_groundstroke_rally", confidence=0.95)])
    session, changed = enforce(raw, _matches("x drill"), kb)
    assert session.activities[0].canonical_id == "tennis_side_to_side_drill"
    assert session.activities[0].confidence == 0.95
    assert session.activities[0].assumptions == ["Mapped by your saved phrase 'x drill'"]
    assert changed == ["activities[0].canonical_id"]


def test_enforce_leaves_a_correct_confident_mapping_untouched(kb: KnowledgeBase) -> None:
    raw = _parsed(activities=[_activity(canonical_id="tennis_side_to_side_drill", confidence=0.95)])
    session, changed = enforce(raw, _matches("x drill"), kb)
    assert session == raw
    assert changed == []


def test_enforce_raises_a_low_confidence_on_a_correct_mapping(kb: KnowledgeBase) -> None:
    raw = _parsed(activities=[_activity(canonical_id="tennis_side_to_side_drill", confidence=0.6)])
    session, changed = enforce(raw, _matches("x drill"), kb)
    assert session.activities[0].confidence == VOCABULARY_CONFIDENCE
    assert changed == ["activities[0].confidence"]
    assert session.activities[0].assumptions == ["Mapped by your saved phrase 'x drill'"]


def test_enforce_preserves_quantities_and_follows_the_kb_kind(kb: KnowledgeBase) -> None:
    raw = _parsed(
        sport="strength",
        activities=[
            _activity(
                name_raw="heavy squats",
                kind="other",
                duration_min=None,
                sets=3,
                reps=8,
                load_kg=100,
                confidence=0.4,
                assumptions=["Unknown exercise name"],
            )
        ],
    )
    session, changed = enforce(raw, _matches("heavy squats 3x8 100kg"), kb)
    (activity,) = session.activities
    assert activity.canonical_id == "back_squat"
    assert activity.kind == "strength"
    assert (activity.sets, activity.reps, activity.load_kg) == (3, 8, 100)
    assert activity.assumptions == [
        "Unknown exercise name",
        "Mapped by your saved phrase 'heavy squats'",
    ]
    assert changed == [
        "activities[0].canonical_id",
        "activities[0].kind",
        "activities[0].confidence",
    ]


def test_enforce_keeps_the_kind_when_the_kb_kind_would_invalidate_the_item(
    kb: KnowledgeBase,
) -> None:
    """A strength item needs a dose; the model logged 'heavy squats' as `other` with none."""
    raw = _parsed(activities=[_activity(name_raw="heavy squats", kind="other", duration_min=None)])
    session, changed = enforce(raw, _matches("heavy squats"), kb)
    (activity,) = session.activities
    assert activity.canonical_id == "back_squat"
    assert activity.kind == "other"
    assert changed == ["activities[0].canonical_id", "activities[0].confidence"]


def test_enforce_matches_names_that_contain_the_phrase_and_prefers_the_longest(
    kb: KnowledgeBase,
) -> None:
    raw = _parsed(
        activities=[
            _activity(name_raw="20 min of x drill"),
            _activity(
                name_raw="x", canonical_id=None, duration_min=None, count=30, count_unit="serves"
            ),
        ]
    )
    session, changed = enforce(raw, _matches("20 min of x drill then x 30 serves"), kb)
    first, second = session.activities
    assert first.canonical_id == "tennis_side_to_side_drill"
    assert second.canonical_id == "tennis_serve_practice"
    assert changed == [
        "activities[0].canonical_id",
        "activities[0].confidence",
        "activities[1].canonical_id",
        "activities[1].confidence",
    ]


def test_enforce_leaves_other_activities_alone(kb: KnowledgeBase) -> None:
    raw = _parsed(
        activities=[
            _activity(),
            _activity(name_raw="volleys", canonical_id="tennis_volley_drill", confidence=0.7),
        ]
    )
    session, changed = enforce(raw, _matches("x drill then volleys"), kb)
    assert session.activities[1] == raw.activities[1]
    assert changed == ["activities[0].canonical_id", "activities[0].confidence"]


def test_enforce_with_no_matches_returns_the_same_session(kb: KnowledgeBase) -> None:
    raw = _parsed()
    assert enforce(raw, [], kb) == (raw, [])
    assert enforce(raw, _matches("rallying"), kb) == (raw, [])


def test_enforce_skips_ids_the_kb_does_not_know(kb: KnowledgeBase) -> None:
    raw = _parsed()
    matches = [PhraseMatch("x drill", "not_in_kb", 0, 7)]
    assert enforce(raw, matches, kb) == (raw, [])


def test_enforce_respects_the_assumption_cap(kb: KnowledgeBase) -> None:
    existing = [f"assumption {i}" for i in range(10)]
    raw = _parsed(activities=[_activity(assumptions=existing)])
    session, _ = enforce(raw, _matches("x drill"), kb)
    assumptions = session.activities[0].assumptions
    assert len(assumptions) == 10
    assert assumptions[:9] == existing[:9]
    assert assumptions[9] == "Mapped by your saved phrase 'x drill'"


# --- parse_or_resolve: AC3.1 call counting ---------------------------------------------------


def test_exact_phrase_resolves_with_zero_llm_calls(kb: KnowledgeBase) -> None:
    fake = FakeLLMClient([])
    outcome = parse_or_resolve("x drill", _context(), fake, kb)

    assert fake.calls == []
    assert outcome.path == "vocabulary"
    assert outcome.status == "success"
    assert outcome.attempts == []
    assert outcome.latency_ms == 0
    assert outcome.model == VOCABULARY_MODEL == "none:vocabulary"
    assert outcome.prompt_version == PROMPT_VERSION
    assert outcome.kb_version == kb.version
    assert outcome.safety_scrubbed == [] and outcome.vocabulary_enforced == []
    assert outcome.result == resolve_exact("x drill", VOCAB, kb)


def test_exact_phrase_with_answer_resolves_with_zero_llm_calls(kb: KnowledgeBase) -> None:
    fake = FakeLLMClient([])
    text = "my serves\nClarification - About how many? 60"
    outcome = parse_or_resolve(text, _context(), fake, kb)
    assert fake.calls == []
    assert outcome.path == "vocabulary"
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.clarification is None
    assert outcome.result.activities[0].count == 60


def test_vocabulary_path_scrubs_an_unsafe_saved_phrase_from_the_assumptions(
    kb: KnowledgeBase,
) -> None:
    # The zero-call draft quotes the saved phrase in an assumption; a phrase that trips the
    # safety checker must not reach the athlete through that assumption.
    phrase = "prevent injury warmup"
    vocabulary = [VocabularyEntry(phrase=phrase, canonical_id="general_mobility")]
    assert find_violations(f"Matched your saved phrase '{phrase}'")
    fake = FakeLLMClient([])
    outcome = parse_or_resolve(phrase, _context(vocabulary=vocabulary), fake, kb)

    assert fake.calls == []
    assert outcome.path == "vocabulary"
    assert outcome.safety_scrubbed == ["activities[0].assumptions[0]"]
    assert isinstance(outcome.result, ParsedSession)
    (activity,) = outcome.result.activities
    assert activity.canonical_id == "general_mobility"
    assert activity.assumptions == []
    # name_raw is the athlete's own words (not AI text) and stays verbatim.
    assert activity.name_raw == phrase
    texts = [*activity.assumptions, outcome.result.notes or ""]
    if outcome.result.clarification is not None:
        clarification = outcome.result.clarification
        texts += [clarification.question, clarification.reason, *clarification.options]
    assert all(find_violations(t) == [] for t in texts)


def test_vocabulary_path_with_a_safe_phrase_scrubs_nothing(kb: KnowledgeBase) -> None:
    outcome = parse_or_resolve("x drill", _context(), FakeLLMClient([]), kb)
    assert outcome.safety_scrubbed == []
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == ["Matched your saved phrase 'x drill'"]


def test_other_text_makes_one_llm_call_and_enforces_the_vocabulary(kb: KnowledgeBase) -> None:
    raw = _session(
        activities=[
            _activity(),  # x drill, model left it unmapped
            _activity(
                name_raw="heavy squats",
                kind="strength",
                duration_min=None,
                sets=3,
                reps=8,
                confidence=0.6,
            ),
        ]
    )
    fake = FakeLLMClient([raw])
    outcome = parse_or_resolve("20 min x drill then 3x8 heavy squats", _context(), fake, kb)

    assert len(fake.calls) == 1
    assert outcome.path == "llm"
    assert len(outcome.attempts) == 1
    assert outcome.model == "fake"
    assert outcome.vocabulary_enforced == [
        "activities[0].canonical_id",
        "activities[0].confidence",
        "activities[1].canonical_id",
        "activities[1].confidence",
    ]
    assert isinstance(outcome.result, ParsedSession)
    first, second = outcome.result.activities
    assert first.canonical_id == "tennis_side_to_side_drill"
    assert second.canonical_id == "back_squat"
    assert (second.sets, second.reps) == (3, 8)
    assert first.assumptions == ["Mapped by your saved phrase 'x drill'"]
    system = fake.calls[0]["system"]
    assert "'x drill' -> tennis_side_to_side_drill" in system
    assert "MUST map to its id" in system


def test_bare_strength_phrase_takes_the_llm_path(kb: KnowledgeBase) -> None:
    raw = _session(
        sport="strength",
        activities=[
            _activity(name_raw="heavy squats", kind="strength", duration_min=None, sets=5, reps=5)
        ],
    )
    fake = FakeLLMClient([raw])
    outcome = parse_or_resolve("heavy squats", _context(), fake, kb)
    assert len(fake.calls) == 1
    assert outcome.path == "llm"
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].canonical_id == "back_squat"
    assert outcome.vocabulary_enforced == [
        "activities[0].canonical_id",
        "activities[0].confidence",
    ]


def test_without_vocabulary_nothing_is_enforced(kb: KnowledgeBase) -> None:
    fake = FakeLLMClient([_session()])
    outcome = parse_or_resolve("x drill", _context(vocabulary=[]), fake, kb)
    assert len(fake.calls) == 1
    assert outcome.path == "llm"
    assert outcome.vocabulary_enforced == []
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].canonical_id is None


def test_enforcement_runs_before_the_safety_scrub(kb: KnowledgeBase) -> None:
    raw = _session(notes="Your injury risk is high")
    fake = FakeLLMClient([raw])
    outcome = parse_or_resolve("20 min x drill", _context(), fake, kb)
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.notes is None
    assert outcome.safety_scrubbed == ["notes"]
    assert outcome.vocabulary_enforced == ["activities[0].canonical_id", "activities[0].confidence"]
    assert outcome.result.activities[0].assumptions == ["Mapped by your saved phrase 'x drill'"]
