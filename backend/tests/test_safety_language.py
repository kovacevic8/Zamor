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


# --- Phase 3 review rules: each one flagged (positive) and its look-alikes passing (negative) ---


@pytest.mark.parametrize(
    ("rule", "text"),
    [
        ("overtraining", "This looks like overtraining."),
        ("overtraining", "You may be overtrained this week."),
        ("overtraining", "Signs that you overtrain."),
        ("risk_framing", "Your shoulder is at risk."),
        ("risk_framing", "This puts you at high risk."),
        ("risk_framing", "Associated with a higher risk later."),
        ("risk_framing", "An increased risk this week."),
        ("risk_framing", "Elevated risk for the knee."),
        ("condition_name", "Tendinitis is common in tennis players."),
        ("condition_name", "Elbow tendonitis flared up."),
        ("condition_name", "This pattern is typical of tendinopathy."),
        ("condition_name", "Runners get a stress fracture from this."),
        ("condition_name", "Shoulder impingement."),
        ("condition_name", "It could be a tear."),
        ("condition_name", "The muscle tear is healing."),
        ("condition_name", "Signs of a ligament tear."),
        ("alarm", "This is dangerous."),
        ("alarm", "A danger for your wrist."),
        ("advice", "You should rest tomorrow."),
    ],
)
def test_review_rules_flag_their_wording(rule: str, text: str) -> None:
    assert rule in {v.rule for v in find_violations(text)}, text


@pytest.mark.parametrize(
    "text",
    [
        # overtraining: "over" + "training" as separate words, "trained over"
        "You trained over two hours on Saturday.",
        "Estimated load over the training week was about 10% above usual.",
        # risk_framing: "risk" without the listed qualifiers
        "Load is a relative estimate.",
        "You reported a risky drop shot that worked.",
        # condition_name: "tear" as a verb, "tears", plain region words
        "You tore through 3x8 squats.",
        "You said you would tear up the court.",
        "You mentioned the tears of joy after the final.",
        "Estimated shoulder load came mostly from serving.",
        # strain / sprain are deliberately not standalone rules
        "Weekly strain rose to 2,400 AU.",
        "You noted an old ankle sprain in your log.",
        # alarm
        "About the same as your 4-week average.",
        # advice: "you" and "should" apart
        "You said the session should have been longer.",
        "It may be worth reviewing with your coach.",
    ],
)
def test_review_rules_pass_neutral_text(text: str) -> None:
    assert find_violations(text) == [], text


def test_a_diagnosis_with_a_condition_name_is_reported_once() -> None:
    # The condition-name match lies inside the diagnosis span: one violation, not two.
    violations = find_violations("You likely have a tear.")
    assert [v.rule for v in violations] == ["diagnosis"]
    violations = find_violations("You probably have tendinitis.")
    assert [v.rule for v in violations] == ["diagnosis"]


def test_separate_spans_are_each_reported() -> None:
    rules = [v.rule for v in find_violations("Tendinitis is dangerous; you should stop.")]
    assert rules == ["condition_name", "alarm", "advice"]
