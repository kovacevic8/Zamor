"""Phase 4 session extras (matches, weather context) from the parser's tool call.

The model fills ONE tool, `record_parsed_session`, whose input schema is the `ParsedSession`
schema plus one optional top-level key `extras` (a `SessionExtras`). One LLM call, and a
`ParsedSession`-only output (older fakes, the stub) is still a complete answer.

`ParsedSession` and `extras` are validated separately: an invalid `ParsedSession` triggers the
retry as before, while an invalid `extras` NEVER fails the parse. Its invalid parts are dropped
one by one (a match that does not validate, a weather value outside its band), each drop is
recorded in `ParseOutcome.extras_errors`, and the first activity gets one neutral assumption
asking the athlete to add what was lost.

Deterministic guards on top of `MatchIn` validation:
- grounding: every set of a score (`6-4`, read either way round) must appear in the athlete's
  text as a pair of numbers (`6-4`, `6/4`, `6:4`, `6 - 4`, `6-love`), and `w/o` needs a
  walkover word ("walkover", "w/o", "wo"). Anything else is an invented score and is dropped;
- `tournament_id` is never taken from the model (it cannot know the athlete's tournament ids);
- at most `MAX_MATCHES_PER_SESSION` matches (the first ones are kept);
- an all-empty `extras` (no match, no weather) is reported as None.

Error strings carry paths and Pydantic messages only, never the athlete's text or input values.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import Field, ValidationError

from app.safety.language import find_violations
from app.schemas.parsed_session import ParsedSession
from app.schemas.tennis import (
    MAX_MATCHES_PER_SESSION,
    WALKOVER_SCORE,
    MatchIn,
    SessionExtras,
)

EXTRAS_KEY = "extras"
SCORE_ASSUMPTION = "Couldn't read the match score; please add it"
WEATHER_ASSUMPTION = "Couldn't read the weather details; please add them"
WEATHER_FIELDS = ("temperature_band", "humidity_band", "indoor")
EXTRAS_DESCRIPTION = (
    "Matches and weather context from the athlete's words. Null or omitted when the log "
    "reports neither. Never a load number."
)

_SET_IN_SCORE = re.compile(r"(\d{1,2})-(\d{1,2})")
_PAIR_IN_TEXT = re.compile(
    r"(?<!\d)(\d{1,2})\s*(?:-|/|:|\u2013|\u2014|\u2212)\s*(\d{1,2}|love)(?!\d)", re.IGNORECASE
)
_WALKOVER_WORD = re.compile(r"\bwalk\s*-?\s*over\b|\bw\s*/\s*o\b|\bw\.o\.?|\bwo\b", re.IGNORECASE)


class _ParserToolInput(ParsedSession):
    """Schema-only model: the tool input is a `ParsedSession` plus an optional `extras`.

    Never used to validate: `ParsedSession` and `SessionExtras` are validated separately so an
    invalid `extras` cannot fail the parse.
    """

    extras: SessionExtras | None = Field(default=None, description=EXTRAS_DESCRIPTION)


def tool_json_schema() -> dict[str, Any]:
    """The JSON schema of the `record_parsed_session` tool input."""
    schema = _ParserToolInput.model_json_schema()
    schema["title"] = "ParsedSessionWithExtras"
    return schema


def split_tool_output(raw: dict[str, Any]) -> tuple[dict[str, Any], object]:
    """`(session_part, extras_part)`: the `ParsedSession` keys and the raw `extras` value
    (None when the key is absent)."""
    session_part = {k: v for k, v in raw.items() if k != EXTRAS_KEY}
    return session_part, raw.get(EXTRAS_KEY)


def _text_pairs(text: str) -> set[tuple[int, int]]:
    pairs: set[tuple[int, int]] = set()
    for match in _PAIR_IN_TEXT.finditer(text):
        left = int(match.group(1))
        right_raw = match.group(2).lower()
        right = 0 if right_raw == "love" else int(right_raw)
        pairs.add((left, right))
        pairs.add((right, left))
    return pairs


def score_is_grounded(score: str, text: str) -> bool:
    """True when every set of the normalised `score` appears in `text` (either way round) and a
    `w/o` score has a walkover word. `ret` alone needs nothing more (the result says it)."""
    if score == WALKOVER_SCORE:
        return bool(_WALKOVER_WORD.search(text))
    pairs = _text_pairs(text)
    return all((int(left), int(right)) in pairs for left, right in _SET_IN_SCORE.findall(score))


def _errors(exc: ValidationError, prefix: str) -> list[str]:
    lines: list[str] = []
    for err in exc.errors(include_url=False, include_context=False, include_input=False):
        loc = ".".join(str(part) for part in err["loc"])
        lines.append(f"{prefix}.{loc}: {err['msg']}" if loc else f"{prefix}: {err['msg']}")
    return lines


@dataclass(frozen=True)
class ExtrasResult:
    extras: SessionExtras | None
    errors: list[str] = field(default_factory=list)
    """Why parts were dropped (`extras.matches.0.score: ...`); empty when nothing was."""
    match_dropped: bool = False
    weather_dropped: bool = False
    scrubbed: list[str] = field(default_factory=list)
    """`opponent_level` values removed by the safety scrub (`extras.matches[0].opponent_level`)."""


def _validate_matches(
    raw_matches: object, text: str
) -> tuple[list[MatchIn], list[str], bool, list[str]]:
    errors: list[str] = []
    scrubbed: list[str] = []
    dropped = False
    kept: list[MatchIn] = []
    if raw_matches is None:
        return kept, errors, dropped, scrubbed
    if not isinstance(raw_matches, list):
        return kept, ["extras.matches: Input should be a valid list"], True, scrubbed
    for i, item in enumerate(raw_matches):
        prefix = f"extras.matches.{i}"
        if isinstance(item, dict) and item.get("tournament_id") is not None:
            item = {**item, "tournament_id": None}
            errors.append(f"{prefix}.tournament_id: removed (the parser never links tournaments)")
        try:
            match = MatchIn.model_validate(item)
        except ValidationError as exc:
            errors.extend(_errors(exc, prefix))
            dropped = True
            continue
        if not score_is_grounded(match.score, text):
            errors.append(f"{prefix}.score: not found in the athlete's text; dropped")
            dropped = True
            continue
        if match.opponent_level is not None and find_violations(match.opponent_level):
            match = match.model_copy(update={"opponent_level": None})
            scrubbed.append(f"extras.matches[{len(kept)}].opponent_level")
        kept.append(match)
    if len(kept) > MAX_MATCHES_PER_SESSION:
        errors.append(
            f"extras.matches: more than {MAX_MATCHES_PER_SESSION} matches; "
            f"kept the first {MAX_MATCHES_PER_SESSION}"
        )
        kept = kept[:MAX_MATCHES_PER_SESSION]
    return kept, errors, dropped, scrubbed


def validate_extras(raw: object, text: str) -> ExtrasResult:
    """Lenient validation of the model's `extras`: keep every valid part, drop the rest."""
    if raw is None:
        return ExtrasResult(None)
    if not isinstance(raw, dict):
        return ExtrasResult(None, ["extras: Input should be an object or null"], match_dropped=True)

    errors: list[str] = [
        f"extras.{key}: unknown field; ignored"
        for key in raw
        if key not in SessionExtras.model_fields
    ]
    matches, match_errors, match_dropped, scrubbed = _validate_matches(raw.get("matches"), text)
    errors.extend(match_errors)

    weather: dict[str, Any] = {}
    weather_dropped = False
    for key in WEATHER_FIELDS:
        value = raw.get(key)
        if value is None:
            continue
        try:
            weather[key] = getattr(SessionExtras.model_validate({key: value}), key)
        except ValidationError as exc:
            errors.extend(_errors(exc, "extras"))
            weather_dropped = True

    extras = SessionExtras(matches=matches, **weather)
    empty = not extras.matches and all(getattr(extras, k) is None for k in WEATHER_FIELDS)
    return ExtrasResult(
        None if empty else extras,
        errors,
        match_dropped=match_dropped,
        weather_dropped=weather_dropped,
        scrubbed=scrubbed,
    )


def add_extras_assumptions(
    session: ParsedSession, result: ExtrasResult, max_assumptions: int
) -> ParsedSession:
    """Tell the athlete on the first activity what could not be read (once per kind)."""
    notes: list[str] = []
    if result.match_dropped:
        notes.append(SCORE_ASSUMPTION)
    if result.weather_dropped:
        notes.append(WEATHER_ASSUMPTION)
    if not notes:
        return session
    first = session.activities[0]
    assumptions = list(first.assumptions)
    for note in notes:
        if note in assumptions:
            continue
        if len(assumptions) >= max_assumptions:
            assumptions[-1] = note
        else:
            assumptions.append(note)
    activities = [first.model_copy(update={"assumptions": assumptions}), *session.activities[1:]]
    return ParsedSession.model_validate(
        {**session.model_dump(), "activities": [a.model_dump() for a in activities]}
    )
