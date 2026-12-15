"""Personal vocabulary: athlete-confirmed phrases resolved before, and enforced after, the LLM.

Pure functions, no I/O, no model call (docs/PARSER_CONTRACT.md "Vocabulary"):

- `find_phrases`: confirmed phrases found in the text (longest first, whole words, no overlap).
- `resolve_exact` / `resolve_exact_with_answer`: a text that IS one confirmed phrase (optionally
  followed by the answer to the quantity question this module asked) becomes a draft with zero
  LLM calls.
- `detect_repeat`: "same as last time" style texts the backend replays from history.
- `enforce`: after a model call, the saved mapping wins over the model's choice.
- `wants_history`: whether the backend should retrieve recent matching activities.

Phrases arrive normalised by the backend (`normalize_alias`) and are normalised again here, so
matching is insensitive to case, punctuation and spacing.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import ValidationError

from app.knowledge.models import ActivityDefinition, KnowledgeBase, normalize_alias
from app.parser.context import VocabularyEntry
from app.schemas.common import Source, Sport
from app.schemas.parsed_session import ParsedActivity, ParsedSession

VOCABULARY_CONFIDENCE = 0.9
"""Confidence of a vocabulary-resolved or vocabulary-enforced mapping."""
CLARIFICATION_REASON = "The amount decides the estimate."
COUNT_UNIT_DEFAULT = "reps"
QUANTITY_QUESTIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "minutes": ("How long was it?", ("15 min", "30 min", "45 min", "60 min")),
    "reps": ("How many sets and reps?", ("3 x 8", "3 x 10", "4 x 6", "5 x 5")),
    # KB 0.7.0: strength entries are measured in sets; the draft still needs sets and reps
    # together (`ParsedActivity`), so the question and its options are the `reps` ones.
    "sets": ("How many sets and reps?", ("3 x 8", "3 x 10", "4 x 6", "5 x 5")),
    "count": ("About how many?", ("20", "40", "60", "80")),
}
"""Per knowledge-base `base_unit`: the question the exact path asks and its tappable options."""

RepeatKind = Literal["last_session", "yesterday", "usual"]

_MAX_ASSUMPTIONS = 10
_NAME_RAW_MAX_CHARS = 300
_CLARIFICATION_SPLIT = re.compile(r"\s*\bclarification\s*-\s*", re.IGNORECASE)


@dataclass(frozen=True)
class PhraseMatch:
    """A confirmed phrase found in the normalised text (`start`/`end` index that text)."""

    phrase: str
    canonical_id: str
    start: int
    end: int


@dataclass(frozen=True)
class RepeatIntent:
    """The athlete asked to replay an earlier session; the backend resolves which one."""

    kind: RepeatKind
    sport: Sport | None = None


# --- phrase matching ------------------------------------------------------------------------


def _normalised_entries(vocabulary: Sequence[VocabularyEntry]) -> list[tuple[str, VocabularyEntry]]:
    """(normalised phrase, entry) pairs, longest phrase first, first entry wins on duplicates."""
    seen: set[str] = set()
    entries: list[tuple[str, VocabularyEntry]] = []
    for entry in vocabulary:
        phrase = normalize_alias(entry.phrase)
        if not phrase or phrase in seen:
            continue
        seen.add(phrase)
        entries.append((phrase, entry))
    entries.sort(key=lambda pair: (-len(pair[0]), pair[0]))
    return entries


def _whole_word(phrase: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\S)" + re.escape(phrase) + r"(?!\S)")


def find_phrases(text: str, vocabulary: Sequence[VocabularyEntry]) -> list[PhraseMatch]:
    """Confirmed phrases in `text`: longest phrases first, whole words, non-overlapping.

    Positions index the normalised text (`normalize_alias(text)`). Sorted by start.
    """
    normalised = normalize_alias(text)
    if not normalised:
        return []
    taken: list[tuple[int, int]] = []
    matches: list[PhraseMatch] = []
    for phrase, entry in _normalised_entries(vocabulary):
        for found in _whole_word(phrase).finditer(normalised):
            if any(found.start() < end and start < found.end() for start, end in taken):
                continue
            taken.append((found.start(), found.end()))
            matches.append(PhraseMatch(phrase, entry.canonical_id, found.start(), found.end()))
    return sorted(matches, key=lambda m: m.start)


# --- exact path (zero LLM calls) ----------------------------------------------------------


def _entry_for_exact_text(
    normalised_text: str, vocabulary: Sequence[VocabularyEntry], kb: KnowledgeBase
) -> tuple[str, ActivityDefinition] | None:
    """The (phrase, KB activity) when the whole normalised text is one confirmed phrase."""
    for phrase, entry in _normalised_entries(vocabulary):
        if phrase != normalised_text:
            continue
        activity = kb.activities.get(entry.canonical_id)
        return None if activity is None else (phrase, activity)
    return None


def _quantity_from_option(base_unit: str, option: str) -> dict[str, Any]:
    if base_unit == "minutes":
        return {"duration_min": float(option.split()[0])}
    if base_unit in ("reps", "sets"):
        sets, reps = (int(part) for part in option.lower().split("x"))
        return {"sets": sets, "reps": reps}
    return {"count": int(option), "count_unit": COUNT_UNIT_DEFAULT}


def _draft(
    name_raw: str,
    phrase: str,
    activity: ActivityDefinition,
    quantity: dict[str, Any] | None,
) -> ParsedSession | None:
    """A draft for one confirmed phrase; None when the schema cannot hold it.

    The only such case today: a strength entry without sets/reps or a duration
    (`ParsedActivity` requires a dose for strength), so a bare strength phrase takes the LLM
    path with the mapping enforced afterwards.
    """
    name = name_raw.strip()[:_NAME_RAW_MAX_CHARS].strip() or phrase
    item: dict[str, Any] = {
        "name_raw": name,
        "canonical_id": activity.id,
        "kind": activity.kind,
        "confidence": VOCABULARY_CONFIDENCE,
        "source": Source.REPORTED,
        "assumptions": [f"Matched your saved phrase '{phrase}'"],
    }
    session: dict[str, Any] = {
        "sport": activity.sport,
        "activities": [item],
        "overall_confidence": VOCABULARY_CONFIDENCE,
    }
    if quantity is None:
        question, options = QUANTITY_QUESTIONS[activity.base_unit]
        session["clarification"] = {
            "question": question,
            "options": list(options),
            "activity_index": 0,
            "reason": CLARIFICATION_REASON,
        }
    else:
        item.update(quantity)
        if "duration_min" in quantity:
            session["duration_min"] = quantity["duration_min"]
    try:
        return ParsedSession.model_validate(session)
    except ValidationError:
        return None


def split_clarification(text: str) -> tuple[str, str] | None:
    """`(head, rest)` for the Phase 1 follow-up form `<text>\\nClarification - <question> <answer>`.

    None when there is no clarification line or more than one.
    """
    parts = _CLARIFICATION_SPLIT.split(text, maxsplit=1)
    if len(parts) != 2:
        return None
    head, rest = parts
    if _CLARIFICATION_SPLIT.search(rest):
        return None
    return head, rest


def resolve_exact_with_answer(
    text: str, vocabulary: Sequence[VocabularyEntry], kb: KnowledgeBase
) -> ParsedSession | None:
    """A confirmed phrase plus the answer to its quantity question -> a complete draft.

    The frontend re-parses with `Clarification - <question> <answer>` appended (Phase 1 flow);
    when the question and answer are the ones `resolve_exact` offered for that phrase, the
    quantity is filled here without the model. Any other answer returns None (LLM path).
    """
    split = split_clarification(text)
    if split is None:
        return None
    head, rest = split
    found = _entry_for_exact_text(normalize_alias(head), vocabulary, kb)
    if found is None:
        return None
    phrase, activity = found
    question, options = QUANTITY_QUESTIONS[activity.base_unit]
    answer = normalize_alias(rest)
    for option in options:
        if answer == normalize_alias(f"{question} {option}"):
            return _draft(head, phrase, activity, _quantity_from_option(activity.base_unit, option))
    return None


def resolve_exact(
    text: str, vocabulary: Sequence[VocabularyEntry], kb: KnowledgeBase
) -> ParsedSession | None:
    """A text that is exactly one confirmed phrase -> a draft with zero LLM calls, else None.

    The draft maps the item to the saved id (confidence 0.9) and asks for the quantity the
    knowledge-base entry needs (`QUANTITY_QUESTIONS`). A text in the phrase-plus-answer form is
    delegated to `resolve_exact_with_answer`. Strength entries without a dose return None (see
    `_draft`).
    """
    found = _entry_for_exact_text(normalize_alias(text), vocabulary, kb)
    if found is None:
        return resolve_exact_with_answer(text, vocabulary, kb)
    phrase, activity = found
    return _draft(text, phrase, activity, quantity=None)


# --- repeat detection ---------------------------------------------------------------------

_SPORT_WORDS: dict[str, Sport] = {
    "tennis": Sport.TENNIS,
    "running": Sport.RUNNING,
    "run": Sport.RUNNING,
    "jog": Sport.RUNNING,
    "jogging": Sport.RUNNING,
    "strength": Sport.STRENGTH,
    "gym": Sport.STRENGTH,
    "lifting": Sport.STRENGTH,
    "lift": Sport.STRENGTH,
    "weights": Sport.STRENGTH,
    "soccer": Sport.SOCCER,
    "futsal": Sport.SOCCER,
    "basketball": Sport.BASKETBALL,
    "hoops": Sport.BASKETBALL,
    "bball": Sport.BASKETBALL,
    "swimming": Sport.SWIMMING,
    "swim": Sport.SWIMMING,
    "pool": Sport.SWIMMING,
    "baseball": Sport.BASEBALL,
    "softball": Sport.SOFTBALL,
    "golf": Sport.GOLF,
    "volleyball": Sport.VOLLEYBALL,
    "track": Sport.TRACK_FIELD,
    "athletics": Sport.TRACK_FIELD,
    "cycling": Sport.CYCLING,
    "bike": Sport.CYCLING,
    "ride": Sport.CYCLING,
    "spin": Sport.CYCLING,
}
"""Unambiguous sport words (one sport each; `normalize_alias` tokens). Every `Sport` value
except `other` has at least one. "football" is NOT here: it means soccer in most of the world
and American football in the US, so it lives in `_AMBIGUOUS_SPORT_WORDS`."""
_AMBIGUOUS_SPORT_WORDS: dict[str, frozenset[Sport]] = {
    "football": frozenset({Sport.SOCCER}),
}
"""Words that only name a sport for an athlete who plays one of the listed sports. In
`detect_repeat` such a word resolves when exactly one of its sports is among the athlete's
`sports`; otherwise the text is not a repeat phrase and goes to the LLM with history context,
where the model can ask or leave the sport to the athlete's primary sport. Never guessed."""
_SPORT_TOKEN = "sport"


def sport_words() -> dict[str, Sport]:
    """A copy of the unambiguous sport-word map (tests and the backend's sport hints)."""
    return dict(_SPORT_WORDS)


def resolve_sport_word(token: str, sports: Sequence[Sport] = ()) -> Sport | None:
    """The sport a single normalised token names, or None.

    Unambiguous words resolve always; an ambiguous word ("football") resolves only when exactly
    one of its candidate sports is among the athlete's `sports`.
    """
    sport = _SPORT_WORDS.get(token)
    if sport is not None:
        return sport
    candidates = _AMBIGUOUS_SPORT_WORDS.get(token)
    if candidates is None:
        return None
    played = [s for s in sports if s in candidates]
    return played[0] if len(played) == 1 else None


_EDGE_FILLERS = frozenset({"today", "just", "ok", "okay", "please", "thanks", "so", "and"})
_SESSION = r"(?:(?:sport )?(?:session|workout|practice|training|one|routine|thing)|sport)"
_OWNER = r"(?:the |my )?"
_LAST_REF = rf"{_OWNER}(?:last|previous) (?:time|{_SESSION})"
_REPEAT_BODIES: list[tuple[RepeatKind, str]] = [
    ("yesterday", rf"(?:same|repeat)(?: {_SESSION})? as yesterday(?: s)?(?: {_SESSION})?"),
    ("yesterday", rf"repeat yesterday(?: s)?(?: {_SESSION})?"),
    ("last_session", rf"(?:same|repeat)(?: {_SESSION})? as {_LAST_REF}"),
    ("last_session", rf"repeat {_LAST_REF}"),
    ("last_session", rf"(?:the )?same(?: {_SESSION})? (?:again|as before)"),
    ("usual", rf"(?:same|repeat)(?: {_SESSION})? as (?:usual|always|normal)"),
    ("usual", rf"{_OWNER}usual(?: {_SESSION})?"),
    ("usual", rf"{_OWNER}(?:normal|regular|standard) {_SESSION}"),
]
_REPEAT_PATTERNS: list[tuple[RepeatKind, re.Pattern[str]]] = [
    (kind, re.compile(rf"(?:{_SPORT_TOKEN} )?(?:{body})(?: {_SPORT_TOKEN})?"))
    for kind, body in _REPEAT_BODIES
]


def detect_repeat(text: str, *, sports: Sequence[Sport] = ()) -> RepeatIntent | None:
    """A repeat phrase ("same as last time", "the usual tennis session") or None.

    Pure regex on the normalised text. Edge fillers ("today", "please") are ignored; one sport
    word anywhere sets `sport`. Anything beyond the phrase (a modifier, a quantity, a second
    sport) returns None so the text goes to the LLM with history context instead. `sports` are
    the athlete's sports (primary first): an ambiguous sport word ("football") resolves only
    when exactly one of its candidate sports is among them; otherwise the text is not treated
    as a repeat phrase (LLM path), so a sport is never guessed.
    """
    tokens = normalize_alias(text).split()
    while tokens and tokens[0] in _EDGE_FILLERS:
        tokens.pop(0)
    while tokens and tokens[-1] in _EDGE_FILLERS:
        tokens.pop()
    if any(t in _AMBIGUOUS_SPORT_WORDS and resolve_sport_word(t, sports) is None for t in tokens):
        return None
    resolved = {t: resolve_sport_word(t, sports) for t in tokens}
    found = {s for s in resolved.values() if s is not None}
    if len(found) > 1:
        return None
    core = " ".join(_SPORT_TOKEN if resolved[t] is not None else t for t in tokens)
    if not core:
        return None
    sport = next(iter(found), None)
    for kind, pattern in _REPEAT_PATTERNS:
        if pattern.fullmatch(core):
            return RepeatIntent(kind=kind, sport=sport)
    return None


# --- history retrieval trigger -------------------------------------------------------------

_WEEKDAYS = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_HISTORY_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bsame as\b"),
    re.compile(r"\bsame \w+(?: \w+){0,2} as\b"),
    re.compile(r"\blike (?:my |the )?last\b"),
    re.compile(rf"\blast (?:week|time|session|workout|practice|training|{_WEEKDAYS})\b"),
    re.compile(r"\bprevious (?:week|time|session|workout|practice|training)\b"),
    re.compile(r"\byesterday s (?:session|workout|practice|training)\b"),
    re.compile(r"\busual\b"),
    re.compile(r"\bagain\b"),
    re.compile(r"\bas before\b"),
    re.compile(r"\brepeat\b"),
]


def wants_history(text: str) -> bool:
    """True when the text refers to an earlier workout, so the backend fetches history.

    Modifiers alone ("5 kg heavier") do not count; they only matter after a reference.
    """
    normalised = normalize_alias(text)
    return any(p.search(normalised) for p in _HISTORY_PATTERNS)


# --- enforcement after the LLM call --------------------------------------------------------


def _match_for_name(name_norm: str, matches: Sequence[PhraseMatch]) -> PhraseMatch | None:
    """The phrase an activity name equals, else the longest one it contains as whole words."""
    for match in matches:
        if match.phrase == name_norm:
            return match
    contained = [m for m in matches if _whole_word(m.phrase).search(name_norm)]
    if not contained:
        return None
    return max(contained, key=lambda m: len(m.phrase))


def _append_assumption(item: dict[str, Any], note: str) -> None:
    assumptions: list[str] = list(item["assumptions"])
    if note in assumptions:
        return
    if len(assumptions) >= _MAX_ASSUMPTIONS:
        assumptions[-1] = note
    else:
        assumptions.append(note)
    item["assumptions"] = assumptions


def enforce(
    session: ParsedSession, matches: Sequence[PhraseMatch], kb: KnowledgeBase
) -> tuple[ParsedSession, list[str]]:
    """The saved mapping wins over the model's: returns the session and the changed paths.

    For every activity whose normalised `name_raw` equals or contains a matched phrase:
    `canonical_id` becomes the confirmed id, `kind` follows the knowledge-base entry (unless
    that would make the activity invalid, e.g. strength without a dose), `confidence` is raised
    to at least 0.9, and the assumption "Mapped by your saved phrase '<phrase>'" is added when
    anything changed. Quantities are never touched. The session is re-validated.
    """
    if not matches:
        return session, []
    data = session.model_dump()
    changed: list[str] = []
    for index, item in enumerate(data["activities"]):
        match = _match_for_name(normalize_alias(str(item["name_raw"])), matches)
        if match is None:
            continue
        activity = kb.activities.get(match.canonical_id)
        if activity is None:
            continue
        fields: list[str] = []
        if item["canonical_id"] != activity.id:
            item["canonical_id"] = activity.id
            fields.append("canonical_id")
        if item["kind"] != activity.kind:
            try:
                ParsedActivity.model_validate({**item, "kind": activity.kind})
            except ValidationError:
                pass
            else:
                item["kind"] = activity.kind
                fields.append("kind")
        if float(item["confidence"]) < VOCABULARY_CONFIDENCE:
            item["confidence"] = VOCABULARY_CONFIDENCE
            fields.append("confidence")
        if fields:
            _append_assumption(item, f"Mapped by your saved phrase '{match.phrase}'")
            changed.extend(f"activities[{index}].{field}" for field in fields)
    if not changed:
        return session, []
    return ParsedSession.model_validate(data), changed
