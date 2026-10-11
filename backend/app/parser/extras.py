"""Phase 4 session extras (matches, weather context) from the parser's tool call.

The model fills ONE tool, `record_parsed_session`, whose input schema is the `ParsedSession`
schema plus one optional top-level key `extras` (a `SessionExtras`). One LLM call, and a
`ParsedSession`-only output (older fakes, the stub) is still a complete answer. A
`{"session": {...}, "extras": ...}` envelope is unwrapped deterministically (`unwrap_envelope`)
before validation; the attempt records that it happened.

`ParsedSession` and `extras` are validated separately: an invalid `ParsedSession` triggers the
retry as before, while an invalid `extras` NEVER fails the parse. Its invalid parts are dropped
one by one (a match that does not validate, a weather value outside its band), each drop is
recorded in `ParseOutcome.extras_errors`, and the first activity gets one neutral assumption
per kind asking the athlete to add or check what was lost.

Deterministic guards on top of `MatchIn` validation:
- blank optional strings (`opponent_level`, `surface`, `self_rating`) become null before
  validation; an invalid optional detail (or an unknown key) is nulled and the match kept;
- grounding: the athlete's text is a pool of number pairs (`6-4`, `6/4`, `6:4`, `6 - 4`,
  `6-love`), each occurrence usable once, either way round, each with the tiebreak written right
  after it (`7-6 (5)`, `7-6(5)`, `7-6 (7-5)`; the pair inside the brackets is not a pair of its
  own). Matches are grounded in order and each set of a score consumes one occurrence; a match
  whose sets cannot all be consumed is an invented score and is dropped (consuming nothing). A
  set tiebreak (`7-6(5)`) needs that tiebreak after that set in the text; otherwise the
  tiebreak is removed and the set kept. `w/o` needs a walkover word ("walkover", "w/o", "wo");
  a score ending in `ret` (or exactly `ret`) needs a retirement word. ASCII digits only;
- a match without a score (`score` null, prompt 1.2.2) consumes no pair; it is kept only when
  the text has a word for its result (`RESULT_WORDS`); otherwise it is dropped as invented;
- `retired_by` is kept only when the text says who retired (`retired_by_is_grounded`); otherwise
  it is nulled and the match kept. A `retired_by` that is not a valid value or does not pair
  with the result / score (the `MatchIn` rule) is nulled like an invalid optional detail;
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
    MatchResult,
    RetiredBy,
    SessionExtras,
)

EXTRAS_KEY = "extras"
SCORE_ASSUMPTION = "Couldn't read the match score; please add it"
DETAILS_ASSUMPTION = "Couldn't read some match details; please check them"
WEATHER_ASSUMPTION = "Couldn't read the weather details; please add them"
WEATHER_FIELDS = ("temperature_band", "humidity_band", "indoor")
OPTIONAL_MATCH_FIELDS = ("opponent_level", "self_rating", "surface", "retired_by")
"""`MatchIn` fields whose invalid value is nulled instead of dropping the match (`retired_by`
also when it does not pair with the result / score)."""
EXTRAS_DESCRIPTION = (
    "Optional. Matches and weather context from the athlete's words, reported in addition to "
    "the activities (a played match is still a `tennis_match` activity). Null or omitted when "
    "the log reports neither. Never a load number."
)
TOOL_SCHEMA_DESCRIPTION = (
    "One logged training session. This object IS the session: its top-level keys are the "
    "session fields (`sport`, `activities`, `overall_confidence`, ...) plus the optional "
    "`extras`. Never wrap it in another object such as `session`."
)
SESSION_EXTRAS_SCHEMA_DESCRIPTION = (
    "Matches with a reported result or score, and weather words the athlete used. Every field "
    "is null unless the log states it."
)
INDOOR_SCHEMA_DESCRIPTION = (
    "True only when the log says indoors / indoor court / in the bubble; false only when it "
    "says outdoors / outside. Null otherwise: never inferred from the surface, place or season."
)
MATCH_SCHEMA_DESCRIPTION = (
    "One match with a reported result or score, as the athlete wrote it. Reported in addition "
    "to the match's `tennis_match` activity."
)
TOURNAMENT_ID_SCHEMA_DESCRIPTION = "Always null: the parser never links tournaments."
SCORE_SCHEMA_DESCRIPTION = (
    "The sets as written, from the athlete's side ('6-4 7-6(5)'), ending in ' ret' when it "
    "stopped on a retirement, or 'ret' / 'w/o'. Null when the athlete reported a result without "
    "a score. Never invented, completed or guessed."
)
RETIRED_BY_SCHEMA_DESCRIPTION = (
    "'self' only when the athlete says they retired ('I retired', 'retired hurt'); 'opponent' "
    "only when they say the opponent did ('opponent retired', 'he retired', 'they pulled out'). "
    "Null otherwise. Only with result 'retired' or a score ending in 'ret'."
)
ENVELOPE_KEY = "session"
SESSION_REQUIRED_KEYS = frozenset(
    name for name, info in ParsedSession.model_fields.items() if info.is_required()
)
"""`sport`, `activities`, `overall_confidence`: the keys whose joint absence (with a `session`
object present) marks an envelope."""

_SET_IN_SCORE = re.compile(r"([0-9]{1,2})-([0-9]{1,2})(?:\(([0-9]{1,2})\))?")
_SEP = r"\s*(?:-|/|:|\u2013|\u2014|\u2212)\s*"
_PAIR_IN_TEXT = re.compile(
    rf"(?<!\d)([0-9]{{1,2}}){_SEP}([0-9]{{1,2}}|love)(?!\d)"
    rf"(?:\s*\(\s*([0-9]{{1,2}})(?:{_SEP}([0-9]{{1,2}}))?\s*\))?",
    re.IGNORECASE,
)
"""A set pair, optionally followed by its tiebreak: `(5)` or the tiebreak score `(7-5)`."""
_WALKOVER_WORD = re.compile(r"\bwalk\s*-?\s*over\b|\bw\s*/\s*o\b|\bw\.o\.?|\bwo\b", re.IGNORECASE)
_RETIREMENT_WORD = re.compile(
    r"\bretir(?:e|ed|es|ing|ement)\b|\bret\b|\bpulled\s+out\b"
    r"|\bstopped\s+(?:injured|hurt|with\s+(?:an\s+)?injury)\b",
    re.IGNORECASE,
)
"""Bare "stopped" is not a retirement word ("stopped for rain at 6-4" is not `6-4 ret`)."""
_RETIRED_SUFFIX = "ret"

_OPPONENT_SUBJECT = (
    r"(?:(?:my|the|our)\s+)?(?:opponent|opp|other\s+(?:guy|girl|player|team)|"
    r"he|she|they|him|her)"
)
_RETIRED_VERB = (
    r"(?:had\s+to\s+)?(?:retire|retired|retires|pull(?:ed|s)?\s+out|"
    r"stopped\s+(?:injured|hurt))"
)
_OPPONENT_RETIRED = re.compile(
    rf"\b{_OPPONENT_SUBJECT}\s+{_RETIRED_VERB}\b|\bopponent'?s\s+retirement\b",
    re.IGNORECASE,
)
"""The athlete says the opponent retired: "opponent retired", "he retired hurt", "they pulled
out", "my opponent had to retire", "opponent's retirement"."""
_SELF_RETIRED = re.compile(
    rf"\bI\s+{_RETIRED_VERB}\b|\bI'?ve\s+(?:retired|pulled\s+out)\b"
    r"|\bretired\s+hurt\b|\bmy\s+retirement\b",
    re.IGNORECASE,
)
"""The athlete says they retired: "I retired", "I had to retire", "I pulled out", "I stopped
injured", "retired hurt" (when not part of an opponent phrase such as "he retired hurt")."""

RESULT_WORDS: dict[MatchResult, re.Pattern[str]] = {
    MatchResult.WON: re.compile(r"\b(?:won|win|wins|winning|beat|victory)\b", re.IGNORECASE),
    MatchResult.LOST: re.compile(r"\b(?:lost|lose|loses|losing|loss)\b", re.IGNORECASE),
    MatchResult.RETIRED: _RETIREMENT_WORD,
    MatchResult.WALKOVER: _WALKOVER_WORD,
    MatchResult.UNFINISHED: re.compile(
        r"\bunfinished\b|\bdid(?:n'?t|\s+not)\s+finish\b|\brain(?:ed)?\s+(?:off|out)\b"
        r"|\babandoned\b|\bsuspended\b|\bstopped\b",
        re.IGNORECASE,
    ),
}
"""Words that ground a match reported without a score, per result. Presence-only (one word
grounds any number of scoreless matches with that result), like the walkover word. "beaten" and
"defeat(ed)" are left out: their direction depends on the sentence ("got beaten" vs "I
defeated him")."""

Pair = tuple[int, int]
SetKey = tuple[Pair, int | None]
"""A set pair and its tiebreak (the lower tiebreak score, as in `7-6(5)`), or None."""


class _ParserToolInput(ParsedSession):
    """Schema-only model: the tool input is a `ParsedSession` plus an optional `extras`.

    Never used to validate: `ParsedSession` and `SessionExtras` are validated separately so an
    invalid `extras` cannot fail the parse.
    """

    extras: SessionExtras | None = Field(default=None, description=EXTRAS_DESCRIPTION)


def tool_json_schema() -> dict[str, Any]:
    """The JSON schema of the `record_parsed_session` tool input.

    The model-facing descriptions are set here: the top-level description says the object IS
    the session (prompt 1.2.0 sent `_ParserToolInput`'s docstring, "the tool input is a
    `ParsedSession` plus an optional `extras`", which invited a `{"session": ...}` envelope),
    and `SessionExtras` / `MatchIn` get parser-facing descriptions instead of their API
    docstrings (endpoints, 404s). The property schemas of the `ParsedSession` fields are
    unchanged.
    """
    schema = _ParserToolInput.model_json_schema()
    schema["title"] = "ParsedSessionWithExtras"
    schema["description"] = TOOL_SCHEMA_DESCRIPTION
    extras_def = schema["$defs"]["SessionExtras"]
    extras_def["description"] = SESSION_EXTRAS_SCHEMA_DESCRIPTION
    extras_def["properties"]["indoor"]["description"] = INDOOR_SCHEMA_DESCRIPTION
    match_def = schema["$defs"]["MatchIn"]
    match_def["description"] = MATCH_SCHEMA_DESCRIPTION
    match_def["properties"]["tournament_id"]["description"] = TOURNAMENT_ID_SCHEMA_DESCRIPTION
    match_def["properties"]["score"]["description"] = SCORE_SCHEMA_DESCRIPTION
    match_def["properties"]["retired_by"]["description"] = RETIRED_BY_SCHEMA_DESCRIPTION
    return schema


def unwrap_envelope(raw: dict[str, Any]) -> dict[str, Any] | None:
    """The session object from a `{"session": {...}, "extras": ...}` envelope, or None when
    `raw` is not one.

    An envelope is: no required `ParsedSession` key at the top level, a `session` object, and no
    top-level keys other than `session` and `extras`. The top-level `extras` moves inside the
    returned object; when both levels carry a non-null `extras` the input is ambiguous and is
    not unwrapped (validation then fails and the normal retry runs). Nothing is added or
    invented: the returned object holds exactly the model's values.
    """
    inner = raw.get(ENVELOPE_KEY)
    if not isinstance(inner, dict):
        return None
    if SESSION_REQUIRED_KEYS & raw.keys():
        return None
    if not set(raw) <= {ENVELOPE_KEY, EXTRAS_KEY}:
        return None
    outer_extras = raw.get(EXTRAS_KEY)
    if outer_extras is not None and inner.get(EXTRAS_KEY) is not None:
        return None
    unwrapped: dict[str, Any] = dict(inner)
    if outer_extras is not None:
        unwrapped[EXTRAS_KEY] = outer_extras
    return unwrapped


def split_tool_output(raw: dict[str, Any]) -> tuple[dict[str, Any], object]:
    """`(session_part, extras_part)`: the `ParsedSession` keys and the raw `extras` value
    (None when the key is absent)."""
    session_part = {k: v for k, v in raw.items() if k != EXTRAS_KEY}
    return session_part, raw.get(EXTRAS_KEY)


def _pair(left: int, right: int) -> Pair:
    """Order-free key: a pair in the text grounds a set either way round."""
    return (min(left, right), max(left, right))


def _text_pairs(text: str) -> Counter[SetKey]:
    """Every number pair in `text` with the tiebreak written right after it, counted per
    occurrence. The pair inside a tiebreak bracket (`7-6 (7-5)`) is not a pair of its own."""
    pairs: Counter[SetKey] = Counter()
    for match in _PAIR_IN_TEXT.finditer(text):
        right_raw = match.group(2).lower()
        right = 0 if right_raw == "love" else int(right_raw)
        tiebreak: int | None = None
        if match.group(3) is not None:
            tiebreak = int(match.group(3))
            if match.group(4) is not None:
                tiebreak = min(tiebreak, int(match.group(4)))
        pairs[(_pair(int(match.group(1)), right), tiebreak)] += 1
    return pairs


@dataclass(frozen=True)
class _ScoreSet:
    left: int
    right: int
    tiebreak: int | None

    @property
    def pair(self) -> Pair:
        return _pair(self.left, self.right)


def _score_sets(score: str) -> list[_ScoreSet] | None:
    """The sets of a normalised score; None when a set is not ASCII `n-n` / `n-n(n)` (so it can
    never be grounded)."""
    tokens = score.split(" ")
    if tokens and tokens[-1] == _RETIRED_SUFFIX:
        tokens = tokens[:-1]
    sets: list[_ScoreSet] = []
    for token in tokens:
        found = _SET_IN_SCORE.fullmatch(token)
        if found is None:
            return None
        tiebreak = None if found.group(3) is None else int(found.group(3))
        sets.append(_ScoreSet(int(found.group(1)), int(found.group(2)), tiebreak))
    return sets


def _take(pool: Counter[SetKey], pair: Pair) -> bool:
    """Take one occurrence of `pair` from `pool`, one without a tiebreak first."""
    keys = sorted(
        (key for key, count in pool.items() if key[0] == pair and count > 0),
        key=lambda key: (key[1] is not None, key[1] or 0),
    )
    if not keys:
        return False
    pool[keys[0]] -= 1
    return True


@dataclass(frozen=True)
class _Grounded:
    score: str
    """The score as kept: ungrounded tiebreaks removed."""
    tiebreaks_removed: list[int] = field(default_factory=list)
    """1-based numbers of the sets whose tiebreak was not in the text."""


def _consume_score(score: str, text: str, pool: Counter[SetKey]) -> _Grounded | None:
    """Ground `score` against `text`, taking one occurrence from `pool` per set. On success the
    occurrences are removed from `pool`; on failure (None) `pool` is left unchanged.

    A set tiebreak is grounded only by the same tiebreak after that pair in the text; an
    ungrounded tiebreak is removed (the set still consumes a plain occurrence of its pair)."""
    if score == WALKOVER_SCORE:
        return _Grounded(score) if _WALKOVER_WORD.search(text) else None
    retired = score.split(" ")[-1] == _RETIRED_SUFFIX
    if retired and not _RETIREMENT_WORD.search(text):
        return None
    sets = _score_sets(score)
    if sets is None:
        return None
    work = Counter(pool)
    tiebreak_ok = [False] * len(sets)
    # Exact tiebreak matches first, so a set without one cannot take the occurrence it needs.
    for i, item in enumerate(sets):
        key = (item.pair, item.tiebreak)
        if item.tiebreak is not None and work[key] > 0:
            work[key] -= 1
            tiebreak_ok[i] = True
    for i, item in enumerate(sets):
        if not tiebreak_ok[i] and not _take(work, item.pair):
            return None
    removed = [
        i + 1 for i, item in enumerate(sets) if item.tiebreak is not None and not tiebreak_ok[i]
    ]
    tokens = [
        f"{item.left}-{item.right}"
        if item.tiebreak is None or (i + 1) in removed
        else f"{item.left}-{item.right}({item.tiebreak})"
        for i, item in enumerate(sets)
    ]
    if retired:
        tokens.append(_RETIRED_SUFFIX)
    pool.clear()
    pool.update(+work)
    return _Grounded(" ".join(tokens), removed)


def score_is_grounded(score: str | None, text: str) -> bool:
    """True when every set of the normalised `score` appears in `text` (either way round, each
    occurrence used once) with its tiebreak, a `w/o` score has a walkover word and a `ret` score
    a retirement word. A missing score (None) has nothing to ground: True (a scoreless match is
    grounded by its result word, `result_is_grounded`)."""
    if score is None:
        return True
    grounded = _consume_score(score, text, _text_pairs(text))
    return grounded is not None and not grounded.tiebreaks_removed


def result_is_grounded(result: MatchResult, text: str) -> bool:
    """True when `text` has a word for `result` (`RESULT_WORDS`): what a match without a score
    needs to be kept."""
    return RESULT_WORDS[result].search(text) is not None


def retired_by_is_grounded(retired_by: RetiredBy, text: str) -> bool:
    """True when `text` says explicitly who retired: the opponent (`_OPPONENT_RETIRED`) or the
    athlete (`_SELF_RETIRED`, not counting a span inside an opponent phrase, so "he retired
    hurt" never grounds `self`). Presence-only."""
    opponent_spans = [m.span() for m in _OPPONENT_RETIRED.finditer(text)]
    if retired_by is RetiredBy.OPPONENT:
        return bool(opponent_spans)
    return any(
        not any(start < end_o and start_o < end for start_o, end_o in opponent_spans)
        for start, end in (m.span() for m in _SELF_RETIRED.finditer(text))
    )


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


def _validate_match(item: object, prefix: str, out: _MatchesResult) -> tuple[MatchIn | None, bool]:
    """`(match, details_nulled)`: the `MatchIn` for one raw match, or None when its score/result
    cannot be read. Invalid optional details and unknown keys are nulled / removed (recorded in
    `out.errors`); `details_nulled` is True when an `OPTIONAL_MATCH_FIELDS` value was nulled (an
    unknown key alone is not a lost detail). The caller sets `details_dropped` only for a match
    it keeps."""
    if isinstance(item, dict):
        item = _blank_optionals_to_none(item)
        if item.get("tournament_id") is not None:
            item = {**item, "tournament_id": None}
            out.errors.append(
                f"{prefix}.tournament_id: removed (the parser never links tournaments)"
            )
    retired_by: object = None
    if isinstance(item, dict) and "retired_by" in item:
        retired_by = item["retired_by"]
        item = {key: value for key, value in item.items() if key != "retired_by"}
    match, details_nulled = _validate_match_core(item, prefix, out)
    if match is None or retired_by is None:
        return match, details_nulled
    try:
        with_retired_by = {**match.model_dump(exclude_unset=True), "retired_by": retired_by}
        return MatchIn.model_validate(with_retired_by), details_nulled
    except ValidationError as exc:
        out.errors.extend(
            f"{prefix}.retired_by: {line.split(': ', 1)[1]}" for line in _errors(exc, prefix)
        )
        return match, True


def _validate_match_core(
    item: object, prefix: str, out: _MatchesResult
) -> tuple[MatchIn | None, bool]:
    """`_validate_match` without `retired_by` (validated last, against the kept match)."""
    try:
        return MatchIn.model_validate(item), False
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
            return None, False
        bad = {err["loc"][0] for err in details}
        cleaned = {
            key: (None if key in bad else value)
            for key, value in item.items()
            if key in MatchIn.model_fields
        }
        details_nulled = any(key in OPTIONAL_MATCH_FIELDS for key in bad)
        try:
            return MatchIn.model_validate(cleaned), details_nulled
        except ValidationError as again:  # e.g. the walkover check, which runs last
            out.errors.extend(_errors(again, prefix))
            return None, False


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
        match, details_nulled = _validate_match(item, prefix, out)
        if match is None:
            out.dropped = True
            continue
        if match.score is None:
            if not result_is_grounded(match.result, text):
                out.errors.append(
                    f"{prefix}.result: no score and the result is not in the athlete's text; "
                    "dropped"
                )
                out.dropped = True
                continue
            grounded = None
        else:
            grounded = _consume_score(match.score, text, pool)
            if grounded is None:
                out.errors.append(f"{prefix}.score: not found in the athlete's text; dropped")
                out.dropped = True
                continue
        for set_number in grounded.tiebreaks_removed if grounded else []:
            out.errors.append(
                f"{prefix}.score: tiebreak of set {set_number} not found in the athlete's text; "
                "removed"
            )
        if grounded is not None and grounded.score != match.score:
            match = match.model_copy(update={"score": grounded.score})
        if match.retired_by is not None and not retired_by_is_grounded(match.retired_by, text):
            match = match.model_copy(update={"retired_by": None})
            out.errors.append(f"{prefix}.retired_by: not stated in the athlete's text; removed")
        if details_nulled:
            out.details_dropped = True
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
