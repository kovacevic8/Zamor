"""Structured fields that can carry an athlete's (or a proposer's) own words, and the fixed
values that replace them whenever they leave their author (Phase 5 T5; docs/API.md "Shared
reads" and "Planning (Phase 5)").

`canonical_id` accepts any `[a-z0-9_]+` and `count_unit` any 1-40 characters, so both can carry
free text ("zqx_meet_at_the_park", "call me after practice"). Free text never leaves through a
grant (it belongs to `journal`, not shareable in Phase 5) and planning is not a free-text
channel (decision 5, AC5.6). Every non-owner payload and every stored plan therefore uses:

- `known_canonical_id`: the id only when it is an entry of the current knowledge base, else
  null (knowledge-base ids are our words, not the author's).
- `allowed_count_unit`: the unit only when it is in `COUNT_UNITS` (compared lowercase, words
  normalised like knowledge-base aliases, singular or plural), else `COUNT_UNIT_FALLBACK`.
- `UNMAPPED_REASON_TEXT`: one fixed reason sentence per `reason_code` (the engine's `reason`
  for `unknown_id` quotes the id).

Owners always see their own data unchanged. Pure: no database, no clock.
"""

from app.knowledge.models import KnowledgeBase, normalize_alias
from app.schemas.load import UnmappedReason

COUNT_UNIT_PLURALS: dict[str, str] = {
    "serve": "serves",
    "rep": "reps",
    "sprint": "sprints",
    "point": "points",
    "game": "games",
    "set": "sets",
    "ball": "balls",
    "lap": "laps",
    "round": "rounds",
    "jump": "jumps",
    "throw": "throws",
    "hit": "hits",
    "shot": "shots",
    "stroke": "strokes",
    "return": "returns",
    "volley": "volleys",
    "smash": "smashes",
}
"""Singular -> plural of every count unit that may leave its author. Defined once."""

COUNT_UNITS: frozenset[str] = frozenset(COUNT_UNIT_PLURALS) | frozenset(COUNT_UNIT_PLURALS.values())
"""Allowed normalised `count_unit` values (singular and plural forms)."""

COUNT_UNIT_FALLBACK = "count"
"""Replaces a `count_unit` that is not in `COUNT_UNITS`."""

UNMAPPED_REASON_TEXT: dict[UnmappedReason, str] = {
    "no_match": "no confident knowledge-base match",
    "unknown_id": "not a known activity",
    "missing_quantity": "missing quantity for the activity's base unit",
}
"""Fixed `unmapped[].reason` per `reason_code` in non-owner payloads."""


def known_canonical_id(canonical_id: str | None, kb: KnowledgeBase) -> str | None:
    """`canonical_id` when it is an entry of `kb`, else None."""
    return canonical_id if canonical_id is not None and canonical_id in kb.activities else None


def allowed_count_unit(count_unit: str | None) -> str | None:
    """The normalised unit when it is in `COUNT_UNITS`, `COUNT_UNIT_FALLBACK` for any other
    text, None when there is no unit."""
    if count_unit is None:
        return None
    normalised = normalize_alias(count_unit)
    return normalised if normalised in COUNT_UNITS else COUNT_UNIT_FALLBACK


def unmapped_reason_text(reason_code: UnmappedReason) -> str:
    return UNMAPPED_REASON_TEXT[reason_code]
