"""Session-RPE load (Foster et al., 2001): duration (min) x session RPE (CR-10) = AU.

See docs/LOAD_MODEL.md section 1 (load) and section 6.3 (its confidence, engine 0.3.2).
"""

from app.schemas.parsed_session import ParsedSession


def session_rpe_load(duration_min: float, session_rpe: float) -> float:
    """Return session load in arbitrary units (AU).

    Raises ValueError for non-positive duration or RPE outside 0-10.
    """
    # zero or negative minutes isn't a session
    if duration_min <= 0:
        raise ValueError("duration_min must be > 0")
    # effort has to be on the 0 to 10 scale. if it's off I stop instead of guessing
    if not 0 <= session_rpe <= 10:
        raise ValueError("session_rpe must be between 0 and 10")
    # the whole formula: minutes times how hard it felt
    return duration_min * session_rpe


def session_rpe_confidence(session: ParsedSession) -> float | None:
    """Confidence of the session's session-RPE load (engine 0.3.2, LOAD_MODEL.md section 6.3).

    Both inputs, duration and session RPE, are athlete-reported session-level fields, so the
    load inherits the parse's `overall_confidence`. None when either input is missing, because
    there is then no session-RPE load to qualify.
    """
    # without both numbers there's no load, so there's nothing to be confident about
    if session.duration_min is None or session.session_rpe is None:
        return None
    # both numbers come straight from the athlete, so I just use how sure the parser was
    return float(session.overall_confidence)
