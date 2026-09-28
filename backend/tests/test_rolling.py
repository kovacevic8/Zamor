import pytest

from app.load_engine.rolling import ewma, weekly_monotony, weekly_strain


def test_ewma_hand_computed() -> None:
    # span 3 -> lambda = 2/4 = 0.5
    # day0 = 100; day1 = 0*0.5 + 0.5*100 = 50; day2 = 200*0.5 + 0.5*50 = 125
    assert ewma([100, 0, 200], span_days=3) == pytest.approx([100, 50, 125])


def test_ewma_empty_and_constant() -> None:
    assert ewma([], 7) == []
    assert ewma([50, 50, 50, 50], 7) == pytest.approx([50, 50, 50, 50])


@pytest.mark.parametrize("bad", [[-1.0], [10.0, -5.0]])
def test_ewma_rejects_negative(bad: list[float]) -> None:
    with pytest.raises(ValueError):
        ewma(bad, 7)


def test_ewma_rejects_bad_span() -> None:
    with pytest.raises(ValueError):
        ewma([1.0], 0)


def test_monotony_hand_computed() -> None:
    # loads: 4 days of 100, 3 days of 0 -> mean = 400/7 = 57.142857
    # population variance = (4*(100-57.142857)^2 + 3*(57.142857)^2) / 7 = 2448.979592
    # sd = 49.487166 -> monotony = 57.142857 / 49.487166 = 1.154701
    loads = [100, 100, 0, 100, 0, 100, 0]
    assert weekly_monotony(loads) == pytest.approx(1.154701, rel=1e-5)
    # strain = 400 * 1.154701 = 461.880
    assert weekly_strain(loads) == pytest.approx(461.880, rel=1e-4)


def test_monotony_undefined_for_zero_variance() -> None:
    assert weekly_monotony([60] * 7) is None
    assert weekly_strain([60] * 7) is None
    assert weekly_monotony([0] * 7) is None


def test_monotony_requires_seven_days() -> None:
    with pytest.raises(ValueError):
        weekly_monotony([1, 2, 3])
