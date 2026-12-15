"""Rolling load descriptors: EWMA, weekly monotony and strain. See docs/LOAD_MODEL.md.

These are relative descriptors of training load. They are NOT injury-risk scores.
"""

from collections.abc import Sequence
from statistics import fmean, pstdev


def ewma(daily_loads: Sequence[float], span_days: int) -> list[float]:
    """Exponentially weighted moving average of a gap-free daily series (rest days = 0).

    lambda = 2 / (span_days + 1)  (Williams et al., 2017).
    EWMA_today = load_today * lambda + (1 - lambda) * EWMA_yesterday, seeded with the first day.
    Returns one value per input day; empty input returns an empty list.
    """
    if span_days < 1:
        raise ValueError("span_days must be >= 1")
    if any(load < 0 for load in daily_loads):
        raise ValueError("daily loads must be non-negative")
    if not daily_loads:
        return []
    lam = 2.0 / (span_days + 1)
    result = [float(daily_loads[0])]
    for load in daily_loads[1:]:
        result.append(load * lam + (1.0 - lam) * result[-1])
    return result


def ewma_skipping(daily_loads: Sequence[float | None], span_days: int) -> list[float | None]:
    """EWMA over a daily series in which `None` marks a day that is not fed (engine 0.8.0,
    docs/LOAD_MODEL.md sections 2 and 6.6).

    The average advances only on days that carry a value: a fed day applies the same update as
    `ewma` (lambda = 2 / (span_days + 1)), with the first fed day as the seed; a skipped day
    leaves the average where it was, so it neither decays nor counts as 0. Returns one value
    per input day: None until the first fed day, then the average as of that day. It equals
    `ewma` applied to the fed values alone.
    """
    if span_days < 1:
        raise ValueError("span_days must be >= 1")
    if any(load is not None and load < 0 for load in daily_loads):
        raise ValueError("daily loads must be non-negative")
    lam = 2.0 / (span_days + 1)
    result: list[float | None] = []
    current: float | None = None
    for load in daily_loads:
        if load is not None:
            current = float(load) if current is None else load * lam + (1.0 - lam) * current
        result.append(current)
    return result


def weekly_monotony(daily_loads: Sequence[float]) -> float | None:
    """Foster (1998) monotony: mean daily load / standard deviation of daily load over 7 days.

    Uses the population standard deviation. Returns None when all 7 days are identical
    (standard deviation of zero, monotony undefined). Requires exactly 7 values.
    """
    if len(daily_loads) != 7:
        raise ValueError("weekly_monotony needs exactly 7 daily values")
    if any(load < 0 for load in daily_loads):
        raise ValueError("daily loads must be non-negative")
    sd = pstdev(daily_loads)
    if sd == 0:
        return None
    return fmean(daily_loads) / sd


def weekly_strain(daily_loads: Sequence[float]) -> float | None:
    """Foster (1998) strain: weekly total load x monotony. None when monotony is undefined."""
    monotony = weekly_monotony(daily_loads)
    if monotony is None:
        return None
    return float(sum(daily_loads)) * monotony
