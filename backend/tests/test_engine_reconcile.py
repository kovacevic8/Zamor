"""Engine 0.4.0 reconciliation matcher (LOAD_MODEL.md section 11.1, AC6.2)."""

import datetime as dt
import inspect
import itertools
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import session_estimate_confidence, weekly_summary, window_load
from app.load_engine.reconcile import (
    FAMILY_COMPATIBILITY,
    WORKOUT_TYPE_FAMILY,
    ImportedWorkout,
    LoggedSessionRef,
    SessionFamily,
    WorkoutFamily,
    WorkoutMatch,
    activity_family,
    linked_duration_choice,
    local_date_of,
    normalize_workout_type,
    session_families,
    suggest_links,
    wearable_session_inputs,
    workout_family,
)
from app.load_engine.session_rpe import session_rpe_load
from app.schemas.common import Source, Sport
from app.schemas.load import RegionalLoadResult, SessionLoadInput

UTC = dt.UTC
DAY = dt.date(2026, 10, 7)


def at(hour: int, minute: int = 0, day: dt.date = DAY) -> dt.datetime:
    return dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


def wid(n: int) -> UUID:
    return UUID(int=1000 + n)


def sid(n: int) -> UUID:
    return UUID(int=n)


def workout(
    n: int,
    start: dt.datetime,
    minutes: float,
    family: WorkoutFamily = "tennis",
    *,
    local: dt.date = DAY,
    linked: bool = False,
) -> ImportedWorkout:
    return ImportedWorkout(
        workout_id=wid(n),
        start=start,
        end=start + dt.timedelta(minutes=minutes),
        local_date=local,
        family=family,
        already_linked=linked,
    )


def session(
    n: int,
    start: dt.datetime | None = None,
    minutes: float | None = None,
    families: frozenset[SessionFamily] = frozenset({"tennis"}),
    *,
    local: dt.date = DAY,
    linked: bool = False,
) -> LoggedSessionRef:
    return LoggedSessionRef(
        session_id=sid(n),
        local_date=local,
        start=start,
        duration_min=minutes,
        families=families,
        already_linked=linked,
    )


def only(result: list[WorkoutMatch]) -> WorkoutMatch:
    assert len(result) == 1
    return result[0]


# --- families --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "normalized", "family"),
    [
        ("HKWorkoutActivityTypeTennis", "tennis", "tennis"),
        (
            "HKWorkoutActivityTypeTraditionalStrengthTraining",
            "traditional_strength_training",
            "strength",
        ),
        (
            "HKWorkoutActivityTypeHighIntensityIntervalTraining",
            "high_intensity_interval_training",
            "hiit",
        ),
        ("HKWorkoutActivityTypeTableTennis", "table_tennis", "racket_other"),
        ("HKWorkoutActivityTypeYoga", "yoga", "mobility"),
        ("EXERCISE_TYPE_TENNIS", "tennis", "tennis"),
        ("EXERCISE_TYPE_BIKING_STATIONARY", "biking_stationary", "cycling"),
        ("EXERCISE_TYPE_SWIMMING_POOL", "swimming_pool", "swimming"),
        ("running", "running", "running"),
        ("Walking", "walking", "walking"),
        ("HKWorkoutActivityTypeSoccer", "soccer", "other"),
        ("something new", "something_new", "other"),
        ("", "", "other"),
        # WHOOP v2 `sport_name` (engine 0.5.0)
        ("tennis", "tennis", "tennis"),
        ("padel", "padel", "racket_other"),
        ("pickleball", "pickleball", "racket_other"),
        ("squash", "squash", "racket_other"),
        ("badminton", "badminton", "racket_other"),
        ("weightlifting", "weightlifting", "strength"),
        ("powerlifting", "powerlifting", "strength"),
        ("functional fitness", "functional_fitness", "hiit"),
        ("functional_fitness", "functional_fitness", "hiit"),
        ("hiit", "hiit", "hiit"),
        ("cycling", "cycling", "cycling"),
        ("spin", "spin", "cycling"),
        ("swimming", "swimming", "swimming"),
        ("walking", "walking", "walking"),
        ("yoga", "yoga", "mobility"),
        ("pilates", "pilates", "mobility"),
        ("stretching", "stretching", "mobility"),
        ("rowing", "rowing", "other"),
        ("activity", "activity", "other"),
        # Garmin activity types (engine 0.5.0)
        ("TENNIS", "tennis", "tennis"),
        ("PADEL", "padel", "racket_other"),
        ("PICKLEBALL", "pickleball", "racket_other"),
        ("RUNNING", "running", "running"),
        ("TREADMILL_RUNNING", "treadmill_running", "running"),
        ("TRAIL_RUNNING", "trail_running", "running"),
        ("CYCLING", "cycling", "cycling"),
        ("INDOOR_CYCLING", "indoor_cycling", "cycling"),
        ("STRENGTH_TRAINING", "strength_training", "strength"),
        ("HIIT", "hiit", "hiit"),
        ("YOGA", "yoga", "mobility"),
        ("PILATES", "pilates", "mobility"),
        ("LAP_SWIMMING", "lap_swimming", "swimming"),
        ("OPEN_WATER_SWIMMING", "open_water_swimming", "swimming"),
        ("WALKING", "walking", "walking"),
        ("HIKING", "hiking", "walking"),
        ("CARDIO", "cardio", "hiit"),
        ("OTHER", "other", "other"),
        ("BOULDERING", "bouldering", "other"),  # unknown Garmin type
        ("  Functional  Fitness ", "functional_fitness", "hiit"),
    ],
)
def test_workout_type_mapping(raw: str, normalized: str, family: str) -> None:
    assert normalize_workout_type(raw) == normalized
    assert workout_family(raw) == family


def test_mapping_keys_are_already_normalized() -> None:
    # every key is a fixed point of the normalizer, so each source spelling reaches it
    for key in WORKOUT_TYPE_FAMILY:
        assert normalize_workout_type(key) == key
        assert normalize_workout_type(key.upper()) == key
        assert normalize_workout_type(key.replace("_", " ")) == key


def test_every_mapped_family_has_a_compatibility_row() -> None:
    assert set(WORKOUT_TYPE_FAMILY.values()) | {"other"} == set(FAMILY_COMPATIBILITY)


def test_other_is_compatible_only_with_other() -> None:
    assert FAMILY_COMPATIBILITY["other"] == frozenset({"other"})
    for family, compatible in FAMILY_COMPATIBILITY.items():
        if family != "other":
            assert "other" not in compatible


@pytest.mark.parametrize(
    ("canonical_id", "family"),
    [
        ("tennis_match", "tennis"),
        ("tennis_serve_practice", "tennis"),
        ("easy_run", "running"),
        ("back_squat", "strength"),
        ("easy_bike", "cycling"),  # sport other, movement pattern `cycling`
        ("jump_rope", "conditioning"),  # sport other, kind conditioning
        ("general_mobility", "mobility"),
        ("shoulder_band_routine", "mobility"),
    ],
)
def test_activity_family_from_kb(kb: KnowledgeBase, canonical_id: str, family: str) -> None:
    assert activity_family(kb.activities[canonical_id]) == family


def test_session_families(kb: KnowledgeBase) -> None:
    assert session_families(Sport.TENNIS, ["back_squat"], kb) == {"tennis", "strength"}
    # unknown and missing ids add nothing; a non-family sport with nothing mapped is `other`
    assert session_families(Sport.OTHER, ["no_such_drill", None], kb) == {"other"}
    assert session_families(Sport.SOCCER, [], kb) == {"other"}
    assert session_families(Sport.OTHER, ["easy_bike"], kb) == {"cycling"}


# --- local dates (timezone and DST edges) ----------------------------------------------------


def test_local_date_of_across_midnight_and_dst() -> None:
    berlin = ZoneInfo("Europe/Berlin")
    # 2026-10-24 22:30 UTC is 00:30 CEST (+2) on the 25th
    assert local_date_of(dt.datetime(2026, 10, 24, 22, 30, tzinfo=UTC), berlin) == dt.date(
        2026, 10, 25
    )
    # DST ends 2026-10-25 01:00 UTC; 22:30 UTC that day is 23:30 CET (+1), still the 25th
    assert local_date_of(dt.datetime(2026, 10, 25, 22, 30, tzinfo=UTC), berlin) == dt.date(
        2026, 10, 25
    )
    # spring forward 2026-03-29 01:00 UTC: 22:30 UTC on the 28th is 23:30 CET, on the 29th it is
    # 00:30 CEST on the 30th
    assert local_date_of(dt.datetime(2026, 3, 28, 22, 30, tzinfo=UTC), berlin) == dt.date(
        2026, 3, 28
    )
    assert local_date_of(dt.datetime(2026, 3, 29, 22, 30, tzinfo=UTC), berlin) == dt.date(
        2026, 3, 30
    )
    la = ZoneInfo("America/Los_Angeles")
    assert local_date_of(dt.datetime(2026, 10, 11, 3, 0, tzinfo=UTC), la) == dt.date(2026, 10, 10)


def test_local_date_of_rejects_naive() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        local_date_of(dt.datetime(2026, 10, 7, 12, 0), UTC)


def test_different_local_dates_never_match_even_minutes_apart() -> None:
    # Workout 23:30-00:30 local on the 7th; session logged at 00:10 on the 8th: 40 min apart,
    # but different local dates, so no suggestion.
    w = workout(1, at(23, 30), 60)
    s = session(1, at(0, 10, DAY + dt.timedelta(days=1)), 60, local=DAY + dt.timedelta(days=1))
    assert only(suggest_links([w], [s])).suggestion is None


def test_start_gap_uses_absolute_instants_across_offsets() -> None:
    # Session start written in CET (+1) after the DST change, workout in UTC: 02:30+01:00 is
    # 01:30 UTC, the workout starts 01:45 UTC -> 15 min apart.
    cet = dt.timezone(dt.timedelta(hours=1))
    day = dt.date(2026, 10, 25)
    w = workout(1, dt.datetime(2026, 10, 25, 1, 45, tzinfo=UTC), 60, local=day)
    s = session(1, dt.datetime(2026, 10, 25, 2, 30, tzinfo=cet), 60, local=day)
    suggestion = only(suggest_links([w], [s])).suggestion
    assert suggestion.start_gap_min == pytest.approx(15.0)


# --- scoring ---------------------------------------------------------------------------------


def test_full_match_scores_one() -> None:
    # points: date 2 + compatible 2 + same family 1 + start within 90 3 + overlap 1
    # + duration 85 vs 90 (|5| <= 27) 1 = 10 -> 1.0
    w = workout(1, at(18, 0), 90)
    s = session(1, at(18, 10), 85)
    match = only(suggest_links([w], [s]))
    assert match.workout_id == wid(1)
    suggestion = match.suggestion
    assert suggestion.session_id == sid(1)
    assert suggestion.score == 1.0
    assert suggestion.reasons == [
        "same_local_date",
        "compatible_activity_family",
        "same_activity_family",
        "start_within_90_min",
        "time_overlap",
        "duration_similar",
    ]
    assert suggestion.start_gap_min == pytest.approx(10.0)
    assert match.engine_version == ENGINE_VERSION == "0.5.0"


def test_incompatible_family_never_matches() -> None:
    w = workout(1, at(18, 0), 60, "tennis")
    s = session(1, at(18, 0), 60, frozenset({"strength"}))
    assert only(suggest_links([w], [s])).suggestion is None
    w_other = workout(2, at(18, 0), 60, "other")
    assert only(suggest_links([w_other], [s])).suggestion is None
    s_other = session(2, at(18, 0), 60, frozenset({"other"}))
    hit = only(suggest_links([w_other], [s_other])).suggestion
    assert hit.session_id == sid(2)


def test_compatible_but_not_same_family() -> None:
    # hiit workout vs conditioning session: 2 + 2 + 3 + 1 + 1 = 9 -> 0.9, no same-family point
    w = workout(1, at(7, 0), 30, "hiit")
    s = session(1, at(7, 5), 30, frozenset({"conditioning"}))
    suggestion = only(suggest_links([w], [s])).suggestion
    assert suggestion.score == 0.9
    assert "same_activity_family" not in suggestion.reasons


def test_start_known_but_far_and_not_overlapping_is_excluded() -> None:
    w = workout(1, at(8, 0), 60)  # 08:00-09:00
    s = session(1, at(9, 31), 60)  # starts 91 min later, after the workout ended
    assert only(suggest_links([w], [s])).suggestion is None


def test_start_exactly_90_minutes_counts() -> None:
    w = workout(1, at(8, 0), 30)  # ends 08:30, no overlap with 09:30
    s = session(1, at(9, 30), 30)
    suggestion = only(suggest_links([w], [s])).suggestion
    # 2 + 2 + 1 + 3 + duration 30 vs 30 1 = 9
    assert suggestion.score == 0.9
    assert "time_overlap" not in suggestion.reasons


def test_overlap_without_close_start_counts() -> None:
    # Workout 10:00-13:00 (180 min); session starts 11:45 (105 min later) for 60 min -> overlaps.
    # 2 + 2 + 1 + overlap 1 = 6; durations 180 vs 60 not similar.
    w = workout(1, at(10, 0), 180)
    s = session(1, at(11, 45), 60)
    suggestion = only(suggest_links([w], [s])).suggestion
    assert suggestion.score == 0.6
    assert suggestion.reasons == [
        "same_local_date",
        "compatible_activity_family",
        "same_activity_family",
        "time_overlap",
    ]


def test_session_start_without_duration_overlaps_as_a_point() -> None:
    w = workout(1, at(10, 0), 180)  # 10:00-13:00
    s = session(1, at(12, 0), None)  # 120 min after the start, inside the workout
    suggestion = only(suggest_links([w], [s])).suggestion
    assert suggestion.reasons[-1] == "time_overlap"
    assert suggestion.score == 0.6  # 2 + 2 + 1 + 1, no duration to compare


def test_unknown_session_start_uses_duration_as_weaker_reason() -> None:
    w = workout(1, at(18, 0), 75)
    # 75 vs 60: |15| <= 0.3 x 60 = 18 -> similar; 2 + 2 + 1 + 1 = 6
    similar = only(suggest_links([w], [session(1, None, 60)])).suggestion
    assert similar.score == 0.6
    assert similar.reasons[-1] == "duration_similar"
    assert similar.start_gap_min is None
    # 75 vs 50: |25| > 15 -> still eligible on date and family alone, 0.5
    plain = only(suggest_links([w], [session(2, None, 50)])).suggestion
    assert plain.score == 0.5
    # no duration and no start: date + family only
    bare = only(suggest_links([w], [session(3, None, None)])).suggestion
    assert bare.score == 0.5


@pytest.mark.parametrize(
    ("minutes", "similar"), [(129, True), (71, True), (131, False), (69, False)]
)
def test_duration_tolerance_boundaries(minutes: float, similar: bool) -> None:
    # session 100 min, tolerance 30 min
    w = workout(1, at(9, 0), minutes)
    suggestion = only(suggest_links([w], [session(1, None, 100)])).suggestion
    assert ("duration_similar" in suggestion.reasons) is similar


# --- tie-breaks and one-to-one -----------------------------------------------------------------


def test_tie_on_score_breaks_on_smaller_start_gap() -> None:
    w = workout(1, at(18, 0), 60)
    near = session(9, at(18, 20), 60)  # gap 20
    far = session(1, at(17, 30), 60)  # gap 30, smaller id
    # both: 2 + 2 + 1 + 3 + 1 + 1 = 10
    suggestion = only(suggest_links([w], [far, near])).suggestion
    assert suggestion.session_id == sid(9)


def test_tie_on_score_and_gap_breaks_on_session_id() -> None:
    w = workout(1, at(18, 0), 60)
    sessions = [session(7, None, 60), session(3, None, 60), session(5, None, 60)]
    suggestion = only(suggest_links([w], sessions)).suggestion
    assert suggestion.session_id == sid(3)


def test_higher_score_beats_smaller_gap() -> None:
    w = workout(1, at(18, 0), 60)
    close_but_wrong_duration = session(1, at(18, 0), 200)  # 2+2+1+3+1 = 9
    later_right_duration = session(2, at(18, 30), 60)  # 2+2+1+3+1+1 = 10
    suggestion = only(
        suggest_links([w], [close_but_wrong_duration, later_right_duration])
    ).suggestion
    assert suggestion.session_id == sid(2)


def test_one_to_one_greedy_gives_session_to_the_better_workout() -> None:
    # One tennis session at 18:00 (60 min). Workout A starts 18:00 (60 min, score 1.0),
    # workout B starts 18:40 (60 min, also 1.0 but gap 40). A takes S1, B falls back to S2
    # (no start, 0.6) rather than sharing S1.
    a = workout(1, at(18, 0), 60)
    b = workout(2, at(18, 40), 60)
    s1 = session(1, at(18, 0), 60)
    s2 = session(2, None, 60)
    result = {m.workout_id: m.suggestion for m in suggest_links([b, a], [s2, s1])}
    assert result[wid(1)] is not None and result[wid(1)].session_id == sid(1)
    assert result[wid(2)] is not None and result[wid(2)].session_id == sid(2)
    assert result[wid(2)].score == 0.6
    taken = [s.session_id for s in result.values() if s is not None]
    assert len(taken) == len(set(taken))


def test_one_to_one_leaves_the_loser_without_a_suggestion() -> None:
    a = workout(1, at(18, 0), 60)
    b = workout(2, at(18, 5), 60)
    s1 = session(1, at(18, 0), 60)
    result = {m.workout_id: m.suggestion for m in suggest_links([a, b], [s1])}
    assert result[wid(1)] is not None and result[wid(1)].session_id == sid(1)  # gap 0 < 5
    assert result[wid(2)] is None


def test_equal_score_and_gap_across_workouts_breaks_on_workout_id() -> None:
    # Two identical workouts (same start), one session without start: the lower workout id wins.
    a = workout(2, at(18, 0), 60)
    b = workout(1, at(18, 0), 60)
    result = {m.workout_id: m.suggestion for m in suggest_links([a, b], [session(1, None, 60)])}
    assert result[wid(1)] is not None
    assert result[wid(2)] is None


def test_already_linked_sessions_and_workouts_are_excluded() -> None:
    linked_w = workout(1, at(18, 0), 60, linked=True)
    open_w = workout(2, at(18, 0), 60)
    linked_s = session(1, at(18, 0), 60, linked=True)
    open_s = session(2, at(19, 0), 60)
    result = suggest_links([linked_w, open_w], [linked_s, open_s])
    assert [m.workout_id for m in result] == [wid(2)]
    assert result[0].suggestion is not None and result[0].suggestion.session_id == sid(2)


def test_output_is_ordered_by_start_then_id() -> None:
    ws = [workout(3, at(9, 0), 30), workout(1, at(18, 0), 30), workout(2, at(9, 0), 30)]
    assert [m.workout_id for m in suggest_links(ws, [])] == [wid(2), wid(3), wid(1)]


def test_empty_inputs() -> None:
    assert suggest_links([], []) == []
    assert suggest_links([], [session(1)]) == []
    assert only(suggest_links([workout(1, at(9, 0), 30)], [])).suggestion is None


def test_shuffled_input_order_gives_identical_output() -> None:
    ws = [
        workout(1, at(18, 0), 60),
        workout(2, at(18, 40), 60),
        workout(3, at(7, 0), 45, "running"),
        workout(4, at(12, 0), 30, "hiit"),
        workout(5, at(12, 0), 30, "hiit"),
    ]
    ss = [
        session(1, at(18, 0), 60),
        session(2, None, 60),
        session(3, None, 40, frozenset({"tennis", "running"})),
        session(4, at(12, 10), 30, frozenset({"strength"})),
        session(5, None, 30, frozenset({"conditioning"})),
    ]
    reference = [m.model_dump_json() for m in suggest_links(ws, ss)]
    for perm_w in itertools.permutations(ws):
        for perm_s in (ss, list(reversed(ss)), ss[2:] + ss[:2]):
            assert [m.model_dump_json() for m in suggest_links(perm_w, perm_s)] == reference


def test_validation() -> None:
    w = workout(1, at(9, 0), 30)
    with pytest.raises(ValueError, match="duplicate workout"):
        suggest_links([w, w], [])
    with pytest.raises(ValueError, match="duplicate session"):
        suggest_links([], [session(1), session(1)])
    naive = ImportedWorkout(
        workout_id=wid(9),
        start=dt.datetime(2026, 10, 7, 9, 0),
        end=dt.datetime(2026, 10, 7, 10, 0),
        local_date=DAY,
        family="tennis",
    )
    with pytest.raises(ValueError, match="timezone-aware"):
        suggest_links([naive], [])
    backwards = ImportedWorkout(
        workout_id=wid(8), start=at(10, 0), end=at(9, 0), local_date=DAY, family="tennis"
    )
    with pytest.raises(ValueError, match="before its start"):
        suggest_links([backwards], [])
    naive_session = session(1, dt.datetime(2026, 10, 7, 9, 0), 30)
    with pytest.raises(ValueError, match="timezone-aware"):
        suggest_links([w], [naive_session])


# --- invariant: unconfirmed workouts never touch load (AC6.2) ---------------------------------


def _load_input(n: int, day: dt.date, load: float) -> SessionLoadInput:
    regional = RegionalLoadResult(kb_version="0.3.0", exposures=[], region_totals={}, unmapped=[])
    return SessionLoadInput(
        session_id=sid(n),
        session_date=day,
        sport=Sport.TENNIS,
        session_rpe_load=load,
        regional=regional,
        confidence=session_estimate_confidence(regional),
        source=Source.REPORTED,
        stale=False,
    )


def test_unconfirmed_workouts_leave_weekly_and_session_loads_unchanged(kb: KnowledgeBase) -> None:
    monday = dt.date(2026, 10, 5)
    sessions = [_load_input(1, DAY, 540.0), _load_input(2, monday, 300.0)]
    snapshot = [s.model_dump_json() for s in sessions]

    def week() -> str:
        return weekly_summary(
            sessions, monday, kb=kb, kb_version=kb.version, engine_version=ENGINE_VERSION
        ).model_dump_json()

    before = week()
    before_window = window_load(sessions, monday, monday + dt.timedelta(days=6))

    # import: the matcher runs, suggestions exist, nothing is confirmed
    refs = [session(1, at(18, 0), 90), session(2, None, 60, local=monday)]
    workouts = [workout(1, at(18, 0), 90), workout(2, at(7, 0), 50, "running")]
    assert any(m.suggestion is not None for m in suggest_links(workouts, refs))

    assert [s.model_dump_json() for s in sessions] == snapshot
    assert week() == before
    assert window_load(sessions, monday, monday + dt.timedelta(days=6)) == before_window
    assert before_window.total_session_rpe_load == 840.0  # 540 + 300, no workout minutes


def test_aggregation_entry_points_take_no_workouts() -> None:
    """The weekly and window aggregations only accept logged sessions: there is no parameter
    through which an imported workout could reach them."""
    for fn in (weekly_summary, window_load):
        for parameter in inspect.signature(fn).parameters.values():
            assert "workout" not in parameter.name
            assert "ImportedWorkout" not in str(parameter.annotation)


# --- confirmed workouts ----------------------------------------------------------------------


def test_wearable_session_inputs() -> None:
    w = workout(1, at(18, 0), 75)
    inputs = wearable_session_inputs(w, 6)
    # 75 min x RPE 6 = 450 AU (section 1)
    assert inputs.session_rpe_load == 450.0 == session_rpe_load(75, 6)
    assert inputs.duration_min == 75.0
    assert (inputs.duration_source, inputs.rpe_source) == ("wearable", "reported")
    assert inputs.source is Source.WEARABLE
    assert inputs.confidence == 0.9
    assert inputs.session_date == DAY
    assert inputs.unit == "AU"
    assert inputs.engine_version == ENGINE_VERSION


def test_wearable_session_inputs_scale_linearly_and_validate() -> None:
    single = wearable_session_inputs(workout(1, at(8, 0), 40), 5).session_rpe_load
    double = wearable_session_inputs(workout(1, at(8, 0), 80), 5).session_rpe_load
    assert double == 2 * single == 400.0  # 40 x 5 = 200
    assert wearable_session_inputs(workout(1, at(8, 0), 40), 0).session_rpe_load == 0.0
    with pytest.raises(ValueError):
        wearable_session_inputs(workout(1, at(8, 0), 40), 11)
    with pytest.raises(ValueError):
        wearable_session_inputs(workout(1, at(8, 0), 0), 5)  # zero duration


def test_linking_keeps_the_session_load_unless_wearable_duration_is_chosen() -> None:
    w = workout(1, at(18, 0), 100)
    kept = linked_duration_choice(90.0, 6.0, w, use_wearable_duration=False)
    # 90 x 6 = 540, exactly the load before the link
    assert kept.session_rpe_load == 540.0 == session_rpe_load(90.0, 6.0)
    assert (kept.duration_min, kept.duration_source) == (90.0, "reported")
    chosen = linked_duration_choice(90.0, 6.0, w, use_wearable_duration=True)
    # 100 x 6 = 600
    assert (chosen.duration_min, chosen.duration_source, chosen.session_rpe_load) == (
        100.0,
        "wearable",
        600.0,
    )


def test_linked_duration_choice_with_missing_inputs() -> None:
    w = workout(1, at(18, 0), 100)
    no_duration = linked_duration_choice(None, 6.0, w, use_wearable_duration=False)
    assert (no_duration.duration_min, no_duration.duration_source) == (None, None)
    assert no_duration.session_rpe_load is None
    # the wearable duration fills the gap only when chosen
    assert linked_duration_choice(None, 6.0, w, use_wearable_duration=True).session_rpe_load == 600
    assert (
        linked_duration_choice(90.0, None, w, use_wearable_duration=True).session_rpe_load is None
    )
