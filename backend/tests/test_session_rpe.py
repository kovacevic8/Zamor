import pytest

from app.load_engine.session_rpe import session_rpe_load


def test_blueprint_example() -> None:
    # 120 min x RPE 8 = 960 AU
    assert session_rpe_load(120, 8) == 960


@pytest.mark.parametrize(("duration", "rpe"), [(0, 5), (-10, 5), (60, -1), (60, 10.5)])
def test_invalid_inputs(duration: float, rpe: float) -> None:
    with pytest.raises(ValueError):
        session_rpe_load(duration, rpe)


def test_rpe_zero_is_allowed() -> None:
    assert session_rpe_load(30, 0) == 0
