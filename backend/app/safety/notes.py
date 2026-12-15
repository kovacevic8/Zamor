"""The two static safety notes (docs/SAFETY_AND_LANGUAGE.md "Static safety notes"; medical and
biomechanics review 2026-12-04, package H).

These two fixed strings are the only places the product tells an athlete to act. They are not
triggered by a score or a rule: `head_knock` is shown when an entry's body area is `head`,
`exertion_symptoms` is a standing note on the log sheet. Zamor's own wording, not copied from
any published tool. Served by `GET /safety-info` so the app, shared code and tests use one
text. Both pass `app.safety.language.find_violations` unchanged (test-guarded), so the checker
has no exemption for them. Changing a word here is a safety-reviewed change.
"""

from typing import Literal

SafetyNoteId = Literal["head_knock", "exertion_symptoms"]

HEAD_KNOCK_NOTE = (
    "After a knock to the head: neck pain, double vision, weakness or tingling in arms or "
    "legs, a severe or worsening headache, a seizure, passing out, repeated vomiting, or "
    "growing confusion are reasons to get urgent medical help. After any knock to the head "
    "with symptoms, sports medicine guidance is to stop activity until assessed by a doctor."
)

EXERTION_SYMPTOMS_NOTE = (
    "During exercise: chest pain or pressure, fainting or nearly fainting, a racing or "
    "irregular heartbeat, or breathlessness far beyond the effort are reasons to stop and get "
    "medical assessment."
)

SAFETY_NOTES: dict[SafetyNoteId, str] = {
    "head_knock": HEAD_KNOCK_NOTE,
    "exertion_symptoms": EXERTION_SYMPTOMS_NOTE,
}
"""Note id -> its fixed text, in display order."""

SAFETY_NOTE_TITLES: dict[SafetyNoteId, str] = {
    "head_knock": "A knock to the head",
    "exertion_symptoms": "Symptoms during exercise",
}

SAFETY_NOTE_SHOWN_WHEN: dict[SafetyNoteId, str] = {
    "head_knock": "area_head",
    "exertion_symptoms": "always",
}
"""`area_head`: when a soreness, pain or health-problem entry's body area is `head`.
`always`: a standing note reachable from the log sheet."""
