import pytest

from app.safety.language import find_violations


@pytest.mark.parametrize(
    "text",
    [
        "You probably have tendinitis in your elbow.",
        "Your injury risk is high this week.",
        "This routine prevents shoulder injuries.",
        "You are likely to get injured if you keep serving.",
        "Take ibuprofen before practice.",
        "You're in the red zone.",
        "Based on your logs I would diagnose a strain.",
    ],
)
def test_unsafe_text_is_flagged(text: str) -> None:
    assert find_violations(text), text


@pytest.mark.parametrize(
    "text",
    [
        "Estimated shoulder load is about 40% above your 4-week average, mostly from serving.",
        "This coincided with a rise in serve volume; it may be worth reviewing with your coach.",
        "Weekly strain rose to 2,400 AU.",
        "If pain persists, consider talking to a qualified professional.",
    ],
)
def test_safe_text_passes(text: str) -> None:
    assert find_violations(text) == []
