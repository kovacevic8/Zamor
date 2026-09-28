"""Guardrail for user-facing AI text. See docs/SAFETY_AND_LANGUAGE.md.

This is a backstop, not the primary control: prompts must already forbid these claims.
Any AI-generated text shown to users must pass `find_violations(text) == []`, or be replaced by
a safe fallback message.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Violation:
    rule: str
    match: str


_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "diagnosis",
        re.compile(
            r"\b(diagnos(e|es|ed|is|ing)|you (likely |probably )?have (a |an )?"
            r"(tear|fracture|sprain|strain|tendinopathy|tendinitis|tendonitis|"
            r"stress fracture|impingement))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "injury_prediction",
        re.compile(
            r"\b(injury[- ]risk|risk of (an )?injur(y|ies)|"
            r"(will|going to|likely to) (get )?injur(e|ed|y))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "prevention_promise",
        re.compile(
            r"\b(prevents?|guarantees?|eliminates?) "
            r"(\w+ ){0,2}injur(y|ies)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "treatment_advice",
        re.compile(
            r"\b(take|prescribe|dose of) (ibuprofen|nsaids?|painkillers?|"
            r"medication|steroids?)\b",
            re.IGNORECASE,
        ),
    ),
    ("danger_zone", re.compile(r"\b(danger|red) zone\b", re.IGNORECASE)),
]


def find_violations(text: str) -> list[Violation]:
    """Return every rule the text violates. Empty list means the text passed."""
    found: list[Violation] = []
    for rule, pattern in _RULES:
        for m in pattern.finditer(text):
            found.append(Violation(rule=rule, match=m.group(0)))
    return found


SAFE_FALLBACK = (
    "I can't phrase that answer safely. Here is the underlying data instead; for pain or "
    "injury questions, please talk to a qualified professional."
)
