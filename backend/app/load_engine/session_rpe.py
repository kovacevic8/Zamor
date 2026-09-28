"""Session-RPE load (Foster et al., 2001): duration (min) x session RPE (CR-10) = AU."""


def session_rpe_load(duration_min: float, session_rpe: float) -> float:
    """Return session load in arbitrary units (AU).

    Raises ValueError for non-positive duration or RPE outside 0-10.
    """
    if duration_min <= 0:
        raise ValueError("duration_min must be > 0")
    if not 0 <= session_rpe <= 10:
        raise ValueError("session_rpe must be between 0 and 10")
    return duration_min * session_rpe
