"""The two static safety notes (health log, package H3; docs/SAFETY_AND_LANGUAGE.md "Static
safety notes", docs/API.md "Safety notes").

They are the only places the product tells an athlete to act, so the exact text is pinned
here: any change to a word fails this test and needs a safety review. Both pass the language
checker unchanged, so the checker carries no exemption for them (asserted below).
"""

import inspect

from fastapi.testclient import TestClient

from app.safety import language, notes
from app.safety.language import find_violations

URL = "/api/v1/safety-info"

HEAD_KNOCK = (
    "After a knock to the head: neck pain, double vision, weakness or tingling in arms or "
    "legs, a severe or worsening headache, a seizure, passing out, repeated vomiting, or "
    "growing confusion are reasons to get urgent medical help. After any knock to the head "
    "with symptoms, sports medicine guidance is to stop activity until assessed by a doctor."
)
EXERTION_SYMPTOMS = (
    "During exercise: chest pain or pressure, fainting or nearly fainting, a racing or "
    "irregular heartbeat, or breathlessness far beyond the effort are reasons to stop and get "
    "medical assessment."
)


def test_the_two_notes_are_exactly_the_reviewed_text() -> None:
    assert notes.SAFETY_NOTES == {
        "head_knock": HEAD_KNOCK,
        "exertion_symptoms": EXERTION_SYMPTOMS,
    }
    assert list(notes.SAFETY_NOTES) == ["head_knock", "exertion_symptoms"]
    assert notes.SAFETY_NOTE_SHOWN_WHEN == {
        "head_knock": "area_head",
        "exertion_symptoms": "always",
    }


def test_the_notes_pass_the_language_checker_without_any_exemption() -> None:
    for text in (*notes.SAFETY_NOTES.values(), *notes.SAFETY_NOTE_TITLES.values()):
        assert find_violations(text) == [], text
        lowered = text.lower()
        # No condition is named, nothing is predicted and nobody is told what they have.
        for word in ("concussion", "cardiac", "heart attack", "diagnos", "you have", "you should",
                     "risk", "injur", "danger"):  # fmt: skip
            assert word not in lowered, (word, text)
    # The checker has no allowlist: the two strings pass on the rules as they are.
    source = inspect.getsource(language)
    assert "knock to the head" not in source and "During exercise" not in source
    assert "exempt" not in source.lower() and "allowlist" not in source.lower()


def test_endpoint_serves_both_notes_verbatim_to_any_signed_in_athlete(
    auth_client: TestClient, client: TestClient
) -> None:
    assert client.get(URL).status_code == 401
    res = auth_client.get(URL)
    assert res.status_code == 200, res.text
    assert res.json() == {
        "items": [
            {
                "id": "head_knock",
                "title": "A knock to the head",
                "text": HEAD_KNOCK,
                "shown_when": "area_head",
            },
            {
                "id": "exertion_symptoms",
                "title": "Symptoms during exercise",
                "text": EXERTION_SYMPTOMS,
                "shown_when": "always",
            },
        ]
    }


def test_the_notes_do_not_depend_on_anything_the_athlete_logged(
    auth_client: TestClient, other_client: TestClient
) -> None:
    before = auth_client.get(URL).json()
    res = auth_client.post(
        "/api/v1/soreness",
        json={"date": "2026-10-05", "area": "head", "severity": 9, "kind": "pain",
              "flags": ["sudden_onset"]},
    )  # fmt: skip
    assert res.status_code == 201, res.text
    assert auth_client.get(URL).json() == before == other_client.get(URL).json()
