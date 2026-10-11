"""Phase 4 session extras (matches, weather context) from the parser's tool call.

The model fills ONE tool, `record_parsed_session`, whose input schema is the `ParsedSession`
schema plus one optional top-level key `extras` (a `SessionExtras`). One LLM call, and a
`ParsedSession`-only output (older fakes, the stub) is still a complete answer.

`ParsedSession` and `extras` are validated separately: an invalid `ParsedSession` triggers the
retry as before, while an invalid `extras` NEVER fails the parse. Its invalid parts are dropped
one by one (a match that does not validate, a weather value outside its band), each drop is
recorded in `ParseOutcome.extras_errors`, and the first activity gets one neutral assumption
per kind asking the athlete to add or check what was lost.

Deterministic guards on top of `MatchIn` validation:
- blank optional strings (`opponent_level`, `surface`, `self_rating`) become null before
  validation; an invalid optional detail (or an unknown key) is nulled and the match kept;
- grounding: the athlete's text is a pool of number pairs (`6-4`, `6/4`, `6:4`, `6 - 4`,
  `6-love`), each occurrence usable once, either way round. Matches are grounded in order and
  each set of a score consumes one occurrence; a match whose sets cannot all be consumed is an
  invented score and is dropped (consuming nothing). `w/o` needs a walkover word ("walkover",
  "w/o", "wo"); a score ending in `ret` (or exactly `ret`) needs a retirement word. ASCII digits
  only;
- `opponent_level` is kept only when it appears in the athlete's text (case-insensitive,
  whitespace-normalised); otherwise it is nulled and the match kept;
- `tournament_id` is never taken from the model (it cannot know the athlete's tournament ids);
- at most `MAX_MATCHES_PER_SESSION` matches (the first ones are kept);
- an all-empty `extras` (no match, no weather) is reported as None.

Error strings carry paths and Pydantic messages only, never the athlete's text or input values.
"""

import re
from collections import Counter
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
DETAILS_ASSUMPTION = "Couldn't read some match details; please check them"
WEATHER_ASSUMPTION = "Couldn't read the weather details; please add them"
WEATHER_FIELDS = ("temperature_band", "humidity_band", "indoor")
OPTIONAL_MATCH_FIELDS = ("opponent_level", "self_rating", "surface")
"""`MatchIn` fields whose invalid value is nulled instead of dropping the match."""
EXTRAS_DESCRIPTION = (
    "Matches and weather context from the athlete's words. Null or omitted when the log "
    "reports neither. Never a load number."
)

_SET_IN_SCORE = re.compile(r"([0-9]{1,2})-([0-9]{1,2})(?:\([0-9]{1,2}\))?")
_PAIR_IN_TEXT = re.compile(
    r"(?<!\d)([0-9]{1,2})\s*(?:-|/|:|\u2013|\u2014|\u2212)\s*([0-9]{1,2}|love)(?!\d)",
    re.IGNORECASE,
)
_WALKOVER_WORD = re.compile(r"\bwalk\s*-?\s*over\b|\bw\s*/\s*o\b|\bw\.o\.?|\bwo\b", re.IGNORECASE)
_RETIREMENT_WORD = re.compile(
    r"\bretir(?:e|ed|es|ing|ement)\b|\bret\b|\bpulled\s+out\b|\bstopped\b", re.IGNORECASE
)
_RETIRED_SUFFIX = "ret"

Pair = tuple[int, int]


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


def _pair(left: int, right: int) -> Pair:
    """Order-free key: a pair in the text grounds a set either way round."""
    return (min(left, right), max(left, right))


def _text_pairs(text: str) -> Counter[Pair]:
    """Every number pair in `text`, counted per occurrence."""
    pairs: Counter[Pair] = Counter()
    for match in _PAIR_IN_TEXT.finditer(text):
        right_raw = match.group(2).lower()
        right = 0 if right_raw == "love" else int(right_raw)
        pairs[_pair(int(match.group(1)), right)] += 1
    return pairs


def _score_pairs(score: str) -> Counter[Pair] | None:
    """The sets of a normalised score as pairs; None when a set is not ASCII `n-n` (so it can
    never be grounded)."""
    tokens = score.split(" ")
    if tokens and tokens[-1] == _RETIRED_SUFFIX:
        tokens = tokens[:-1]
    needed: Counter[Pair] = Counter()
    for token in tokens:
        found = _SET_IN_SCORE.fullmatch(token)
        if found is None:
            return None
        needed[_pair(int(found.group(1)), int(found.group(2)))] += 1
    return needed


def _consume_score(score: str, text: str, pool: Counter[Pair]) -> bool:
    """Ground `score` against `text`, taking one occurrence from `pool` per set. On success the
    occurrences are removed from `pool`; on failure `pool` is left unchanged."""
    if score == WALKOVER_SCORE:
        return bool(_WALKOVER_WORD.search(text))
    if score.split(" ")[-1] == _RETIRED_SUFFIX and not _RETIREMENT_WORD.search(text):
        return False
    needed = _score_pairs(score)
    if needed is None:
        return False
    if any(pool[pair] < count for pair, count in needed.items()):
        return False
    pool.subtract(needed)
    return True


def score_is_grounded(score: str, text: str) -> bool:
    """True when every set of the normalised `score` appears in `text` (either way round, each
    occurrence used once), a `w/o` score has a walkover word and a `ret` score a retirement
    word."""
    return _consume_score(score, text, _text_pairs(text))


def _normalise_words(value: str) -> str:
    return " ".join(value.casefold().split())


def level_is_grounded(level: str, text: str) -> bool:
    """True when `level` appears in `text` as written (case-insensitive, whitespace-normalised,
    not inside a longer word or number)."""
    needle = _normalise_words(level)
    if not needle:
        return False
    pattern = rf"(?<![\w.]){re.escape(needle)}(?![\w]|\.\w)"
    return re.search(pattern, _normalise_words(text)) is not None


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
    """A match was dropped (invalid score/result or an ungrounded score)."""
    details_dropped: bool = False
    """A kept match lost an invalid optional detail (`opponent_level`, `self_rating`,
    `surface`)."""
    weather_dropped: bool = False
    scrubbed: list[str] = field(default_factory=list)
    """`opponent_level` values removed by the safety scrub (`extras.matches[0].opponent_level`)."""


@dataclass
class _MatchesResult:
    kept: list[MatchIn] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    dropped: bool = False
    details_dropped: bool = False
    scrubbed: list[str] = field(default_factory=list)


def _blank_optionals_to_none(item: dict[str, Any]) -> dict[str, Any]:
    return {
        key: None
        if key in OPTIONAL_MATCH_FIELDS and isinstance(value, str) and not value.strip()
        else value
        for key, value in item.items()
    }


def _validate_match(item: object, prefix: str, out: _MatchesResult) -> MatchIn | None:
    """`MatchIn` for one raw match, or None when its score/result cannot be read. Invalid
    optional details and unknown keys are nulled / removed (recorded in `out.errors`)."""
    if isinstance(item, dict):
        item = _blank_optionals_to_none(item)
        if item.get("tournament_id") is not None:
            item = {**item, "tournament_id": None}
            out.errors.append(
                f"{prefix}.tournament_id: removed (the parser never links tournaments)"
            )
    try:
        return MatchIn.model_validate(item)
    except ValidationError as exc:
        details = exc.errors(include_url=False, include_context=False, include_input=False)
        recoverable = isinstance(item, dict) and all(
            err["loc"]
            and (
                err["loc"][0] in OPTIONAL_MATCH_FIELDS
                or (err["type"] == "extra_forbidden" and len(err["loc"]) == 1)
            )
            for err in details
        )
        out.errors.extend(_errors(exc, prefix))
        if not recoverable or not isinstance(item, dict):
            return None
        bad = {err["loc"][0] for err in details}
        cleaned = {
            key: (None if key in bad else value)
            for key, value in item.items()
            if key in MatchIn.model_fields
        }
        out.details_dropped = True
        try:
            return MatchIn.model_validate(cleaned)
        except ValidationError as again:  # e.g. the walkover check, which runs last
            out.errors.extend(_errors(again, prefix))
            return None


def _validate_matches(raw_matches: object, text: str) -> _MatchesResult:
    out = _MatchesResult()
    if raw_matches is None:
        return out
    if not isinstance(raw_matches, list):
        out.errors.append("extras.matches: Input should be a valid list")
        out.dropped = True
        return out
    pool = _text_pairs(text)
    for i, item in enumerate(raw_matches):
        prefix = f"extras.matches.{i}"
        match = _validate_match(item, prefix, out)
        if match is None:
            out.dropped = True
            continue
        if not _consume_score(match.score, text, pool):
            out.errors.append(f"{prefix}.score: not found in the athlete's text; dropped")
            out.dropped = True
            continue
        if match.opponent_level is not None and find_violations(match.opponent_level):
            match = match.model_copy(update={"opponent_level": None})
            out.scrubbed.append(f"extras.matches[{len(out.kept)}].opponent_level")
        elif match.opponent_level is not None and not level_is_grounded(match.opponent_level, text):
            match = match.model_copy(update={"opponent_level": None})
            out.errors.append(f"{prefix}.opponent_level: not found in the athlete's text; removed")
        out.kept.append(match)
    if len(out.kept) > MAX_MATCHES_PER_SESSION:
        out.errors.append(
            f"extras.matches: more than {MAX_MATCHES_PER_SESSION} matches; "
            f"kept the first {MAX_MATCHES_PER_SESSION}"
        )
        out.kept = out.kept[:MAX_MATCHES_PER_SESSION]
    return out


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
    matches_out = _validate_matches(raw.get("matches"), text)
    errors.extend(matches_out.errors)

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

    extras = SessionExtras(matches=matches_out.kept, **weather)
    empty = not extras.matches and all(getattr(extras, k) is None for k in WEATHER_FIELDS)
    return ExtrasResult(
        None if empty else extras,
        errors,
        match_dropped=matches_out.dropped,
        details_dropped=matches_out.details_dropped,
        weather_dropped=weather_dropped,
        scrubbed=matches_out.scrubbed,
    )


def add_extras_assumptions(
    session: ParsedSession, result: ExtrasResult, max_assumptions: int
) -> ParsedSession:
    """Tell the athlete on the first activity what could not be read (once per kind). At the
    `max_assumptions` cap a note is skipped: the model's own assumptions are never overwritten
    (the drop is still in `extras_errors`)."""
    notes: list[str] = []
    if result.match_dropped:
        notes.append(SCORE_ASSUMPTION)
    if result.details_dropped:
        notes.append(DETAILS_ASSUMPTION)
    if result.weather_dropped:
        notes.append(WEATHER_ASSUMPTION)
    if not notes:
        return session
    first = session.activities[0]
    assumptions = list(first.assumptions)
    for note in notes:
        if note in assumptions or len(assumptions) >= max_assumptions:
            continue
        assumptions.append(note)
    activities = [first.model_copy(update={"assumptions": assumptions}), *session.activities[1:]]
    return ParsedSession.model_validate(
        {**session.model_dump(), "activities": [a.model_dump() for a in activities]}
    )
