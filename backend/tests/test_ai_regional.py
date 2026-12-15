"""The regional engine with stored AI profiles attached (`compute_regional_exposure(...,
ai_profiles=, ai_states=)`, docs/LOAD_MODEL.md section 14.7; decisions D1, D2, D4, D7, D8 of
docs/research/ai-load-rules-proposal.md section 10), and what the explanation rows, the
structure split, the weekly aggregate and the staleness rule make of them. Pure engine only."""

import datetime as dt
import uuid
from typing import Any

import pytest

from app.knowledge.models import ActivityDefinition, KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import AI_CONTRIBUTOR_NAME, is_stale, weekly_summary
from app.load_engine.ai_profile import (
    LEVEL_WEIGHT,
    UNIT_SCALE,
    evidence_confidence,
    profile_values,
    rank_regions,
)
from app.load_engine.explain import explain_activities
from app.load_engine.regional import (
    DEFAULTED_INTENSITY_PENALTY,
    INTENSITY_MULTIPLIER,
    base_units_for,
    compute_regional_exposure,
    resolve_intensity,
    stated_base_unit,
)
from app.load_engine.structures import session_structures, structure_shares
from app.schemas.ai_estimate import UnmatchedAiState
from app.schemas.common import Intensity, Source, Sport
from app.schemas.load import RegionalLoadResult, RegionExposure, SessionLoadInput
from app.schemas.parsed_session import ParsedActivity, ParsedSession
from tests.ai_estimator_helpers import (
    METABOLIC,
    PROFILE_REF,
    WHOLE_BODY,
    attach,
    default_cells,
    first_load_type,
    make_profile,
    regions_with_structures,
    unknown_activity,
)
from tests.conftest import make_activity, make_session

MONDAY = dt.date(2026, 10, 5)


def session_of(activities: list[dict[str, Any]], **overrides: Any) -> ParsedSession:
    return ParsedSession.model_validate(make_session(activities, **overrides))


def by_cell(result: RegionalLoadResult) -> dict[tuple[str, str], RegionExposure]:
    return {(e.region_id, e.load_type): e for e in result.exposures}


def table_values(result: RegionalLoadResult, index: int) -> dict[tuple[str, str], float]:
    """One activity's own contributions, per cell."""
    return {
        (e.region_id, e.load_type): c.value
        for e in result.exposures
        for c in e.contributions
        if c.activity_index == index
    }


def reps_activity(kb: KnowledgeBase) -> ActivityDefinition:
    """A table entry that cannot be computed from minutes alone. Until KB 0.7.0 these were the
    entries measured in reps; from 0.7.0 the strength entries are measured in sets."""
    return next(entry for entry in kb.activities.values() if entry.base_unit == "sets")


# --- values -----------------------------------------------------------------------------------


@pytest.mark.parametrize("scale_class", ["very_low", "low", "standard", "high"])
@pytest.mark.parametrize("intensity", list(Intensity))
def test_ai_values_equal_the_formula(
    kb: KnowledgeBase, scale_class: str, intensity: Intensity
) -> None:
    cells = default_cells(kb)
    profile = make_profile(cells, scale_class=scale_class)
    session = session_of([unknown_activity(duration_min=45, intensity=intensity.value)])
    result = compute_regional_exposure(session, kb, ai_profiles={0: attach(profile)})

    multiplier = INTENSITY_MULTIPLIER[intensity]
    unit_scale = UNIT_SCALE["minutes"][scale_class]  # type: ignore[index]
    exposures = by_cell(result)
    assert set(exposures) == set(cells)
    for cell, level in cells.items():
        assert exposures[cell].value == 45.0 * multiplier * unit_scale * (level / 5)
    assert {cell: e.value for cell, e in exposures.items()} == profile_values(
        profile, 45.0, multiplier
    )
    for region in {cell[0] for cell in cells}:
        assert result.region_totals[region] == pytest.approx(
            sum(e.value for cell, e in exposures.items() if cell[0] == region)
        )


@pytest.mark.parametrize(
    ("base_unit", "quantities", "base_units"),
    [
        ("minutes", {"duration_min": 20}, 20.0),
        ("reps", {"duration_min": None, "sets": 4, "reps": 8}, 32.0),
        ("count", {"duration_min": None, "count": 60, "count_unit": "throws"}, 60.0),
    ],
)
def test_ai_values_for_every_base_unit(
    kb: KnowledgeBase, base_unit: str, quantities: dict[str, Any], base_units: float
) -> None:
    cells = default_cells(kb)
    profile = make_profile(cells, base_unit=base_unit, scale_class="low")
    session = session_of([unknown_activity(kind="other", intensity="high", **quantities)])
    result = compute_regional_exposure(session, kb, ai_profiles={0: attach(profile)})
    estimate = result.ai_estimates[0]
    assert estimate.base_unit == base_unit
    assert estimate.base_units == base_units
    for cell, level in cells.items():
        expected = base_units * 1.3 * UNIT_SCALE[base_unit]["low"] * (level / 5)  # type: ignore[index]
        assert by_cell(result)[cell].value == expected


def test_ai_contributions_carry_provenance_and_the_profile_reference(kb: KnowledgeBase) -> None:
    session = session_of([unknown_activity()])
    result = compute_regional_exposure(
        session, kb, ai_profiles={0: attach(make_profile(default_cells(kb)))}
    )
    assert result.exposures
    for exposure in result.exposures:
        assert len(exposure.contributions) == 1
        contribution = exposure.contributions[0]
        assert contribution.provenance == "ai"
        assert contribution.canonical_id == PROFILE_REF
        assert contribution.activity_index == 0
        assert contribution.value == exposure.value
    assert PROFILE_REF not in kb.activities


def test_ai_activity_is_in_ai_estimates_and_not_in_unmapped(kb: KnowledgeBase) -> None:
    cells = default_cells(kb)
    profile = make_profile(cells, scale_class="low")
    attached = attach(profile, profile_confidence=0.6)
    session = session_of([unknown_activity(duration_min=30, intensity="high")])
    result = compute_regional_exposure(session, kb, ai_profiles={0: attached})
    assert result.unmapped == []
    assert result.activity_factors == []
    assert len(result.ai_estimates) == 1
    estimate = result.ai_estimates[0]
    assert estimate.activity_index == 0
    assert estimate.profile_ref == PROFILE_REF
    assert estimate.source is Source.AI_ESTIMATED
    assert estimate.base_unit == "minutes"
    assert estimate.base_units == 30.0
    assert estimate.intensity is Intensity.HIGH
    assert estimate.intensity_defaulted is False
    assert estimate.intensity_multiplier == 1.3
    assert estimate.unit_scale_class == "low"
    assert estimate.unit_scale == UNIT_SCALE["minutes"]["low"]
    assert estimate.scaled_units == 30.0 * 1.3 * UNIT_SCALE["minutes"]["low"]
    assert estimate.anchor_id is None
    assert estimate.anchor_fit == "none"
    assert (estimate.model, estimate.sample_count, estimate.agreement) == (
        attached.model,
        attached.sample_count,
        attached.agreement,
    )
    assert estimate.rulebook_version == attached.rulebook_version
    assert estimate.prompt_version == attached.prompt_version
    assert estimate.schema_version == attached.schema_version
    assert [(lvl.region_id, lvl.load_type, lvl.level) for lvl in estimate.levels] == [
        (region, load_type, level) for (region, load_type), level in cells.items()
    ]
    for level in estimate.levels:
        assert level.weight == LEVEL_WEIGHT[level.level]
        assert level.value == estimate.scaled_units * (level.level / 5)
        assert 0.0 < level.confidence <= 1.0
    totals: dict[str, float] = {}
    for level in estimate.levels:
        totals[level.region_id] = totals.get(level.region_id, 0.0) + level.value
    assert estimate.ranked_regions == rank_regions(totals)


def test_unknown_canonical_id_is_estimated_through_its_profile(kb: KnowledgeBase) -> None:
    assert "not_in_the_table" not in kb.activities
    session = session_of([unknown_activity(canonical_id="not_in_the_table")])
    attached = attach(make_profile(default_cells(kb)))
    result = compute_regional_exposure(session, kb, ai_profiles={0: attached})
    assert result.unmapped == []
    assert [e.activity_index for e in result.ai_estimates] == [0]
    without = compute_regional_exposure(session, kb)
    assert [u.reason_code for u in without.unmapped] == ["unknown_id"]


# --- table activities are untouched -----------------------------------------------------------


def test_table_activities_are_unchanged_by_an_ai_activity(kb: KnowledgeBase) -> None:
    """Adding an AI estimate never changes or lowers another activity's values."""
    table = kb.activities["tennis_side_to_side_drill"]
    shared_region = next(r for r in table.regions if kb.structures_of(r))
    shared_type = next(iter(table.regions[shared_region]))
    cells = {**default_cells(kb), (shared_region, shared_type): 3}
    session = session_of(
        [
            make_activity(),
            unknown_activity(),
            make_activity(name_raw="more hitting", duration_min=12, intensity="low"),
        ],
        surface="clay",
    )
    without = compute_regional_exposure(session, kb)
    with_ai = compute_regional_exposure(session, kb, ai_profiles={1: attach(make_profile(cells))})

    for index in (0, 2):
        assert table_values(with_ai, index) == table_values(without, index)
        assert table_values(without, index)
    assert with_ai.activity_factors == without.activity_factors
    assert [u.activity_index for u in without.unmapped] == [1]
    assert with_ai.unmapped == []

    before = by_cell(without)
    after = by_cell(with_ai)
    assert set(before) <= set(after)
    for cell, exposure in before.items():
        assert after[cell].value >= exposure.value
    for region, total in without.region_totals.items():
        assert with_ai.region_totals[region] >= total

    # The cell both activities load holds the table part and the AI part, each under its own
    # provenance; the total is their sum.
    shared = after[(shared_region, shared_type)]
    assert {c.provenance for c in shared.contributions} == {"table", "ai"}
    ai_part = sum(c.value for c in shared.contributions if c.provenance == "ai")
    assert ai_part == 30.0 * 1.0 * 1.0 * (3 / 5)
    assert shared.value == pytest.approx(before[(shared_region, shared_type)].value + ai_part)
    for contribution in shared.contributions:
        if contribution.provenance == "table":
            assert contribution.canonical_id == table.id
        else:
            assert contribution.canonical_id == PROFILE_REF


def test_serve_count_is_unchanged_by_an_ai_activity(kb: KnowledgeBase) -> None:
    session = session_of(
        [
            make_activity(
                name_raw="serves",
                canonical_id="tennis_serve_practice",
                duration_min=30,
                count=80,
                count_unit="serves",
            ),
            unknown_activity(),
        ]
    )
    without = compute_regional_exposure(session, kb)
    with_ai = compute_regional_exposure(
        session, kb, ai_profiles={1: attach(make_profile(default_cells(kb)))}
    )
    assert without.serve_count == 80
    assert (with_ai.serve_count, with_ai.serve_confidence, with_ai.serve_source) == (
        without.serve_count,
        without.serve_confidence,
        without.serve_source,
    )


def test_without_ai_arguments_the_result_is_what_it_was(kb: KnowledgeBase) -> None:
    session = session_of(
        [
            make_activity(),
            unknown_activity(),
            unknown_activity(name_raw="mystery", canonical_id="not_in_the_table"),
            make_activity(
                name_raw="no minutes",
                canonical_id=reps_activity(kb).id,
                kind=reps_activity(kb).kind.value,
                duration_min=10,
            ),
        ],
        session_rpe=6,
    )
    plain = compute_regional_exposure(session, kb).model_dump()
    assert (
        compute_regional_exposure(session, kb, ai_profiles={}, ai_states={}).model_dump() == plain
    )
    assert (
        compute_regional_exposure(session, kb, ai_profiles=None, ai_states=None).model_dump()
        == plain
    )
    assert plain["ai_estimates"] == []
    assert [u["reason_code"] for u in plain["unmapped"]] == [
        "no_match",
        "unknown_id",
        "missing_quantity",
    ]
    for row in plain["unmapped"]:
        assert row["ai_state"] is None
        assert row["ai_reason_code"] is None
    for exposure in plain["exposures"]:
        for contribution in exposure["contributions"]:
            assert contribution["provenance"] == "table"


def test_engine_with_ai_is_deterministic(kb: KnowledgeBase) -> None:
    session = session_of([make_activity(), unknown_activity()])
    attached = attach(make_profile(default_cells(kb)))
    first = compute_regional_exposure(session, kb, ai_profiles={1: attached})
    second = compute_regional_exposure(session, kb, ai_profiles={1: attached})
    assert first.model_dump_json() == second.model_dump_json()


# --- nothing is invented (D7) and the table stays the source (D2) --------------------------------


@pytest.mark.parametrize(
    ("base_unit", "quantities"),
    [
        ("reps", {"duration_min": 30}),
        ("count", {"duration_min": 30}),
        ("minutes", {"duration_min": None, "count": 40, "count_unit": "throws"}),
        ("minutes", {"duration_min": None}),
    ],
)
def test_missing_quantity_for_the_profiles_base_unit_is_not_estimated(
    kb: KnowledgeBase, base_unit: str, quantities: dict[str, Any]
) -> None:
    profile = make_profile(default_cells(kb), base_unit=base_unit)
    session = session_of([unknown_activity(kind="other", **quantities)])
    result = compute_regional_exposure(session, kb, ai_profiles={0: attach(profile)})
    assert result.ai_estimates == []
    assert result.exposures == []
    assert result.region_totals == {}
    assert len(result.unmapped) == 1
    row = result.unmapped[0]
    assert row.activity_index == 0
    assert row.reason_code == "no_match"
    assert row.ai_state == "not_estimated"
    assert row.ai_reason_code == "missing_quantity"


def test_missing_quantity_wins_over_a_pending_state(kb: KnowledgeBase) -> None:
    profile = make_profile(default_cells(kb), base_unit="reps")
    session = session_of([unknown_activity()])
    result = compute_regional_exposure(
        session,
        kb,
        ai_profiles={0: attach(profile)},
        ai_states={0: UnmatchedAiState(ai_state="pending")},
    )
    assert result.ai_estimates == []
    assert (result.unmapped[0].ai_state, result.unmapped[0].ai_reason_code) == (
        "not_estimated",
        "missing_quantity",
    )


def test_ai_states_are_carried_onto_unmapped(kb: KnowledgeBase) -> None:
    session = session_of(
        [
            unknown_activity(name_raw="first"),
            unknown_activity(name_raw="second"),
            unknown_activity(name_raw="third", canonical_id="not_in_the_table"),
            unknown_activity(name_raw="fourth"),
        ]
    )
    states = {
        0: UnmatchedAiState(ai_state="pending"),
        1: UnmatchedAiState(ai_state="not_estimated", ai_reason_code="cannot_estimate"),
        2: UnmatchedAiState(ai_state="not_estimated", ai_reason_code="daily_cap"),
    }
    result = compute_regional_exposure(session, kb, ai_states=states)
    assert result.ai_estimates == []
    assert result.exposures == []
    assert [
        (u.activity_index, u.name_raw, u.reason_code, u.ai_state, u.ai_reason_code)
        for u in result.unmapped
    ] == [
        (0, "first", "no_match", "pending", None),
        (1, "second", "no_match", "not_estimated", "cannot_estimate"),
        (2, "third", "unknown_id", "not_estimated", "daily_cap"),
        (3, "fourth", "no_match", None, None),
    ]


def test_an_attached_profile_wins_over_a_state_for_the_same_activity(kb: KnowledgeBase) -> None:
    session = session_of([unknown_activity()])
    result = compute_regional_exposure(
        session,
        kb,
        ai_profiles={0: attach(make_profile(default_cells(kb)))},
        ai_states={0: UnmatchedAiState(ai_state="pending")},
    )
    assert result.unmapped == []
    assert len(result.ai_estimates) == 1


def test_known_activity_with_a_missing_quantity_is_never_given_to_ai(kb: KnowledgeBase) -> None:
    """D2: the table stays the source for the activities it covers, also when it cannot compute
    one. A profile or state attached to that index is ignored."""
    entry = reps_activity(kb)
    session = session_of(
        [
            make_activity(
                name_raw="known lift without sets",
                canonical_id=entry.id,
                kind=entry.kind.value,
                duration_min=20,
                intensity="high",
            )
        ]
    )
    profile = make_profile(default_cells(kb), base_unit="minutes")
    result = compute_regional_exposure(
        session,
        kb,
        ai_profiles={0: attach(profile)},
        ai_states={0: UnmatchedAiState(ai_state="pending")},
    )
    assert result.ai_estimates == []
    assert result.exposures == []
    assert len(result.unmapped) == 1
    row = result.unmapped[0]
    assert row.reason_code == "missing_quantity"
    assert row.ai_state is None
    assert row.ai_reason_code is None
    assert result.model_dump() == compute_regional_exposure(session, kb).model_dump()


def test_known_activity_is_computed_from_the_table_even_with_a_profile_attached(
    kb: KnowledgeBase,
) -> None:
    session = session_of([make_activity()])
    plain = compute_regional_exposure(session, kb)
    result = compute_regional_exposure(
        session, kb, ai_profiles={0: attach(make_profile(default_cells(kb)))}
    )
    assert result.model_dump() == plain.model_dump()
    assert result.ai_estimates == []
    assert all(c.provenance == "table" for e in result.exposures for c in e.contributions)


def test_base_units_for_and_stated_base_unit_invent_nothing() -> None:
    def activity(**fields: Any) -> ParsedActivity:
        return ParsedActivity.model_validate(unknown_activity(kind="other", **fields))

    minutes = activity(duration_min=25)
    assert stated_base_unit(minutes) == "minutes"
    assert base_units_for(minutes, "minutes") == 25.0
    assert base_units_for(minutes, "reps") is None
    assert base_units_for(minutes, "count") is None

    sets = activity(duration_min=None, sets=3, reps=12)
    assert stated_base_unit(sets) == "reps"
    assert base_units_for(sets, "reps") == 36.0
    assert base_units_for(sets, "minutes") is None

    count = activity(duration_min=None, count=50, count_unit="throws")
    assert stated_base_unit(count) == "count"
    assert base_units_for(count, "count") == 50.0

    # Minutes first, then sets x reps, then a count.
    everything = activity(duration_min=10, sets=3, reps=12, count=50, count_unit="throws")
    assert stated_base_unit(everything) == "minutes"
    assert stated_base_unit(
        activity(duration_min=None, sets=2, reps=5, count=9, count_unit="x")
    ) == ("reps")
    assert stated_base_unit(activity(duration_min=None)) is None


# --- intensity and confidence (D8) --------------------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "session_rpe", "intensity", "defaulted"),
    [
        ({"intensity": "high"}, None, Intensity.HIGH, False),
        ({"intensity": "low", "rpe": 9}, 9, Intensity.LOW, False),
        ({"intensity": None, "rpe": 9}, 3, Intensity.VERY_HIGH, False),
        ({"intensity": None, "rpe": 2}, 9, Intensity.VERY_LOW, False),
        ({"intensity": None}, 3, Intensity.LOW, False),
        ({"intensity": None}, 7, Intensity.HIGH, False),
        ({"intensity": None}, None, Intensity.MODERATE, True),
    ],
)
def test_intensity_rules_for_an_ai_activity(
    kb: KnowledgeBase,
    fields: dict[str, Any],
    session_rpe: float | None,
    intensity: Intensity,
    defaulted: bool,
) -> None:
    a = (regions_with_structures(kb)[0], first_load_type(kb))
    profile = make_profile({a: 5}, rule="analogy")
    session = session_of(
        [unknown_activity(duration_min=20, confidence=0.9, **fields)], session_rpe=session_rpe
    )
    assert resolve_intensity(session.activities[0], session.session_rpe) == (intensity, defaulted)
    result = compute_regional_exposure(
        session, kb, ai_profiles={0: attach(profile, profile_confidence=0.75)}
    )
    estimate = result.ai_estimates[0]
    assert estimate.intensity is intensity
    assert estimate.intensity_defaulted is defaulted
    assert estimate.intensity_multiplier == INTENSITY_MULTIPLIER[intensity]
    assert by_cell(result)[a].value == 20.0 * INTENSITY_MULTIPLIER[intensity] * 1.0 * 1.0

    # evidence level of the rule (analogy 0.4) x profile 0.75 x parser 0.9 (x 0.8 when assumed)
    expected = 0.4 * 0.75 * 0.9 * (DEFAULTED_INTENSITY_PENALTY if defaulted else 1.0)
    assert estimate.levels[0].confidence == pytest.approx(expected)
    assert estimate.confidence == pytest.approx(expected)
    assert by_cell(result)[a].confidence == pytest.approx(expected)


def test_defaulted_intensity_lowers_ai_confidence(kb: KnowledgeBase) -> None:
    profile = make_profile(default_cells(kb))
    attached = attach(profile, profile_confidence=0.5)
    stated = compute_regional_exposure(
        session_of([unknown_activity(intensity="moderate")]), kb, ai_profiles={0: attached}
    )
    assumed = compute_regional_exposure(
        session_of([unknown_activity(intensity=None)]), kb, ai_profiles={0: attached}
    )
    # Same band, so the values are equal; only the confidence differs.
    assert {c: e.value for c, e in by_cell(assumed).items()} == {
        c: e.value for c, e in by_cell(stated).items()
    }
    assert DEFAULTED_INTENSITY_PENALTY == 0.8
    for cell, exposure in by_cell(stated).items():
        assert by_cell(assumed)[cell].confidence == pytest.approx(exposure.confidence * 0.8)
    assert assumed.ai_estimates[0].confidence == pytest.approx(
        stated.ai_estimates[0].confidence * 0.8
    )


def test_ai_confidence_is_per_rule_and_value_weighted(kb: KnowledgeBase) -> None:
    regions = regions_with_structures(kb)
    load_type = first_load_type(kb)
    a, b, c = (regions[0], load_type), (regions[1], load_type), (regions[2], load_type)
    profile = make_profile(
        {a: 5, b: 2, c: 1}, rules={a: "published_exact", b: "expert", c: "resistance_rule"}
    )
    session = session_of([unknown_activity(confidence=0.8, intensity="high")])
    result = compute_regional_exposure(
        session, kb, ai_profiles={0: attach(profile, profile_confidence=0.9)}
    )
    estimate = result.ai_estimates[0]
    by_level = {(lvl.region_id, lvl.load_type): lvl for lvl in estimate.levels}
    # A "published" claim counts for no more than the analogy level (0.4).
    assert by_level[a].confidence == pytest.approx(0.4 * 0.9 * 0.8)
    assert by_level[b].confidence == pytest.approx(0.3 * 0.9 * 0.8)
    assert by_level[c].confidence == pytest.approx(0.3 * 0.9 * 0.8)
    for cell, level in by_level.items():
        assert level.confidence == pytest.approx(evidence_confidence(level.rule) * 0.9 * 0.8)
        assert by_cell(result)[cell].confidence == pytest.approx(level.confidence)
    total = sum(level.value for level in estimate.levels)
    weighted = sum(level.value * level.confidence for level in estimate.levels) / total
    assert estimate.confidence == pytest.approx(weighted)
    assert estimate.source is Source.AI_ESTIMATED


def test_ai_confidence_never_exceeds_the_analogy_level(kb: KnowledgeBase) -> None:
    profile = make_profile(default_cells(kb), rule="published_exact")
    session = session_of([unknown_activity(confidence=1.0)])
    result = compute_regional_exposure(
        session, kb, ai_profiles={0: attach(profile, profile_confidence=1.0)}
    )
    assert result.ai_estimates[0].confidence == pytest.approx(0.4)
    for exposure in result.exposures:
        assert exposure.confidence <= 0.4 + 1e-12


def test_mixed_cell_confidence_is_value_weighted_over_table_and_ai(kb: KnowledgeBase) -> None:
    table = kb.activities["tennis_side_to_side_drill"]
    region = next(iter(table.regions))
    load_type = next(iter(table.regions[region]))
    profile = make_profile({(region, load_type): 4})
    session = session_of([make_activity(), unknown_activity()])
    without = compute_regional_exposure(session, kb)
    result = compute_regional_exposure(
        session, kb, ai_profiles={1: attach(profile, profile_confidence=0.5)}
    )
    table_part = by_cell(without)[(region, load_type)]
    ai_level = result.ai_estimates[0].levels[0]
    mixed = by_cell(result)[(region, load_type)]
    assert mixed.value == pytest.approx(table_part.value + ai_level.value)
    assert mixed.confidence == pytest.approx(
        (table_part.value * table_part.confidence + ai_level.value * ai_level.confidence)
        / (table_part.value + ai_level.value)
    )


# --- rescaling without a new call (D7) --------------------------------------------------------


def test_doubling_minutes_doubles_every_ai_value_with_the_same_profile(kb: KnowledgeBase) -> None:
    attached = attach(make_profile(default_cells(kb), scale_class="high"))
    once = compute_regional_exposure(
        session_of([unknown_activity(duration_min=25, intensity="high")]),
        kb,
        ai_profiles={0: attached},
    )
    twice = compute_regional_exposure(
        session_of([unknown_activity(duration_min=50, intensity="high")]),
        kb,
        ai_profiles={0: attached},
    )
    assert by_cell(once)
    assert set(by_cell(twice)) == set(by_cell(once))
    for cell, exposure in by_cell(once).items():
        assert by_cell(twice)[cell].value == 2 * exposure.value
        assert by_cell(twice)[cell].confidence == exposure.confidence
    for region, total in once.region_totals.items():
        assert twice.region_totals[region] == pytest.approx(2 * total)
    first, second = once.ai_estimates[0], twice.ai_estimates[0]
    assert second.base_units == 2 * first.base_units
    assert second.scaled_units == 2 * first.scaled_units
    assert [(lvl.region_id, lvl.load_type, lvl.level, lvl.rule) for lvl in second.levels] == [
        (lvl.region_id, lvl.load_type, lvl.level, lvl.rule) for lvl in first.levels
    ]
    assert [(r.region_id, r.rank) for r in second.ranked_regions] == [
        (r.region_id, r.rank) for r in first.ranked_regions
    ]
    assert second.confidence == pytest.approx(first.confidence)


def test_changing_effort_rescales_by_the_multiplier_with_the_same_profile(
    kb: KnowledgeBase,
) -> None:
    attached = attach(make_profile(default_cells(kb)))
    moderate = compute_regional_exposure(
        session_of([unknown_activity(intensity="moderate")]), kb, ai_profiles={0: attached}
    )
    very_high = compute_regional_exposure(
        session_of([unknown_activity(intensity="very_high")]), kb, ai_profiles={0: attached}
    )
    for cell, exposure in by_cell(moderate).items():
        assert by_cell(very_high)[cell].value == pytest.approx(exposure.value * 1.6)


# --- explanation rows ----------------------------------------------------------------------------


def test_explain_activities_states(kb: KnowledgeBase) -> None:
    entry = reps_activity(kb)
    session = session_of(
        [
            make_activity(),
            unknown_activity(name_raw="estimated by ai"),
            unknown_activity(name_raw="on its way"),
            unknown_activity(name_raw="refused"),
            unknown_activity(name_raw="policy off"),
            unknown_activity(name_raw="profile but no reps"),
            make_activity(
                name_raw="known without sets",
                canonical_id=entry.id,
                kind=entry.kind.value,
                duration_min=15,
            ),
            unknown_activity(name_raw="old id", canonical_id="not_in_the_table"),
        ]
    )
    cells = default_cells(kb)
    regional = compute_regional_exposure(
        session,
        kb,
        ai_profiles={
            1: attach(make_profile(cells), profile_confidence=0.5),
            5: attach(make_profile(cells, base_unit="reps"), profile_ref="ai:other"),
        },
        ai_states={
            2: UnmatchedAiState(ai_state="pending"),
            3: UnmatchedAiState(ai_state="not_estimated", ai_reason_code="cannot_estimate"),
        },
    )
    rows = explain_activities(session, regional, kb)
    assert [row.position for row in rows] == list(range(8))
    assert [(row.estimate_state, row.not_estimated_reason) for row in rows] == [
        ("table", None),
        ("ai_estimated", None),
        ("ai_pending", None),
        ("not_estimated", "cannot_estimate"),
        ("not_estimated", "no_match"),
        ("not_estimated", "missing_quantity"),
        ("not_estimated", "missing_quantity"),
        ("not_estimated", "unknown_id"),
    ]

    table_row, ai_row = rows[0], rows[1]
    assert table_row.factors is not None
    assert table_row.ai is None
    assert table_row.unmapped_reason is None
    assert all(c.provenance == "table" for e in table_row.exposures for c in e.contributions)

    assert ai_row.ai == regional.ai_estimates[0]
    assert ai_row.factors is None
    assert ai_row.unmapped_reason is None
    assert ai_row.canonical_id is None
    assert ai_row.name is None
    assert {(e.region_id, e.load_type) for e in ai_row.exposures} == set(cells)
    levels = {(lvl.region_id, lvl.load_type): lvl for lvl in regional.ai_estimates[0].levels}
    for exposure in ai_row.exposures:
        level = levels[(exposure.region_id, exposure.load_type)]
        assert exposure.value == level.value
        assert exposure.confidence == level.confidence
        assert [c.provenance for c in exposure.contributions] == ["ai"]
        assert [c.canonical_id for c in exposure.contributions] == [PROFILE_REF]

    for row in rows[2:]:
        assert row.ai is None
        assert row.factors is None
        assert row.exposures == []
        assert row.unmapped_reason is not None


def test_explain_without_ai_arguments_keeps_the_old_states(kb: KnowledgeBase) -> None:
    session = session_of([make_activity(), unknown_activity()])
    rows = explain_activities(session, compute_regional_exposure(session, kb), kb)
    assert [(row.estimate_state, row.not_estimated_reason, row.ai) for row in rows] == [
        ("table", None, None),
        ("not_estimated", "no_match", None),
    ]


# --- structures ----------------------------------------------------------------------------------


def test_structures_of_an_ai_region_sum_to_the_region_and_honour_emphasis(
    kb: KnowledgeBase,
) -> None:
    region = regions_with_structures(kb)[0]
    load_type = first_load_type(kb)
    structures = kb.structures_of(region)
    assert len(structures) >= 3
    raised, lowered = structures[0], structures[1]
    emphasis = {raised.id: 2.0, lowered.id: 0.5}
    cells = {(region, load_type): 4, (WHOLE_BODY, METABOLIC): 2}
    session = session_of([unknown_activity(duration_min=40)])
    result = compute_regional_exposure(
        session, kb, ai_profiles={0: attach(make_profile(cells, structure_emphasis=emphasis))}
    )
    assert result.ai_estimates[0].structure_emphasis == emphasis

    rows = [
        row
        for row in session_structures(result, kb, source=Source.AI_ESTIMATED)
        if row.region_id == region
    ]
    region_total = result.region_totals[region]
    assert region_total == 40.0 * 1.0 * 1.0 * (4 / 5)
    assert sum(row.value for row in rows) == pytest.approx(region_total)
    assert {row.structure_id for row in rows} == {s.id for s in structures}

    weights = {s.id: s.base_share * emphasis.get(s.id, 1.0) for s in structures}
    by_id = {row.structure_id: row for row in rows}
    for structure in structures:
        expected_share = weights[structure.id] / sum(weights.values())
        assert by_id[structure.id].value == pytest.approx(region_total * expected_share)
        assert by_id[structure.id].share_of_region == pytest.approx(expected_share)
        assert by_id[structure.id].source is Source.AI_ESTIMATED
    assert structure_shares(kb, region, PROFILE_REF, {PROFILE_REF: emphasis}) == pytest.approx(
        {sid: weight / sum(weights.values()) for sid, weight in weights.items()}
    )

    # Against the same profile without emphasis: the raised structure gains, the lowered loses,
    # and the region itself does not move.
    neutral = compute_regional_exposure(session, kb, ai_profiles={0: attach(make_profile(cells))})
    assert neutral.region_totals[region] == region_total
    neutral_rows = {
        row.structure_id: row
        for row in session_structures(neutral, kb, source=Source.AI_ESTIMATED)
        if row.region_id == region
    }
    base_total = sum(s.base_share for s in structures)
    for structure in structures:
        assert neutral_rows[structure.id].value == pytest.approx(
            region_total * structure.base_share / base_total
        )
    assert by_id[raised.id].value > neutral_rows[raised.id].value
    assert by_id[lowered.id].value < neutral_rows[lowered.id].value
    # The systemic region has no structures.
    assert all(
        row.region_id != WHOLE_BODY
        for row in session_structures(result, kb, source=Source.AI_ESTIMATED)
    )


def test_structures_sum_to_every_region_with_table_and_ai_activities(kb: KnowledgeBase) -> None:
    table = kb.activities["tennis_side_to_side_drill"]
    shared_region = next(r for r in table.regions if len(kb.structures_of(r)) >= 2)
    load_type = next(iter(table.regions[shared_region]))
    other_region = next(r for r in regions_with_structures(kb) if r not in table.regions)
    structure = kb.structures_of(shared_region)[0]
    profile = make_profile(
        {(shared_region, load_type): 5, (other_region, first_load_type(kb)): 3},
        structure_emphasis={structure.id: 2.0},
    )
    session = session_of([make_activity(), unknown_activity(duration_min=60)])
    result = compute_regional_exposure(session, kb, ai_profiles={1: attach(profile)})
    rows = session_structures(result, kb, source=Source.AI_ESTIMATED)
    totals: dict[str, float] = {}
    for row in rows:
        totals[row.region_id] = totals.get(row.region_id, 0.0) + row.value
    with_structures = [r for r in result.region_totals if kb.structures_of(r)]
    assert shared_region in with_structures
    assert other_region in with_structures
    for region in with_structures:
        assert totals[region] == pytest.approx(result.region_totals[region])

    # The AI part of the shared region follows the profile's emphasis, the table part its own.
    without = compute_regional_exposure(session, kb)
    table_rows = {
        row.structure_id: row.value
        for row in session_structures(without, kb, source=Source.REPORTED)
        if row.region_id == shared_region
    }
    ai_amount = result.region_totals[shared_region] - without.region_totals[shared_region]
    ai_share = structure_shares(kb, shared_region, PROFILE_REF, {PROFILE_REF: {structure.id: 2.0}})[
        structure.id
    ]
    mixed = next(row for row in rows if row.structure_id == structure.id)
    assert mixed.value == pytest.approx(table_rows[structure.id] + ai_amount * ai_share)


# --- weekly aggregate ----------------------------------------------------------------------------


def _input(regional: RegionalLoadResult, day: dt.date, n: int = 0) -> SessionLoadInput:
    return SessionLoadInput(
        session_id=uuid.UUID(int=day.toordinal() * 100 + n),
        session_date=day,
        sport=Sport.TENNIS,
        session_rpe_load=100.0,
        regional=regional,
        confidence=0.5,
        source=Source.AI_ESTIMATED,
        stale=False,
    )


def test_weekly_summary_names_ai_contributors_generically(kb: KnowledgeBase) -> None:
    region = regions_with_structures(kb)[0]
    cells = {(region, first_load_type(kb)): 4}
    secret = "my very own secret drill name"
    session = session_of(
        [
            make_activity(),
            unknown_activity(name_raw=secret),
            unknown_activity(name_raw="still pending"),
        ]
    )
    regional = compute_regional_exposure(
        session,
        kb,
        ai_profiles={1: attach(make_profile(cells))},
        ai_states={2: UnmatchedAiState(ai_state="pending")},
    )
    plain = compute_regional_exposure(session_of([make_activity()]), kb)
    summary = weekly_summary(
        [_input(regional, MONDAY, 0), _input(plain, MONDAY + dt.timedelta(days=1), 1)],
        MONDAY,
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
    )
    assert [ref.ai_estimated_activities for ref in summary.sessions] == [1, 0]
    assert [ref.unmapped for ref in summary.sessions] == [1, 0]
    assert [(u.name_raw, u.ai_state, u.ai_reason_code) for u in summary.unmapped] == [
        ("still pending", "pending", None)
    ]

    ai_contributors = [
        contributor
        for summary_region in summary.regions
        for contributor in summary_region.top_contributors
        if contributor.provenance == "ai"
    ]
    assert len(ai_contributors) == 1
    contributor = ai_contributors[0]
    assert contributor.canonical_id == PROFILE_REF
    assert contributor.name == AI_CONTRIBUTOR_NAME
    assert contributor.value == 30.0 * 1.0 * 1.0 * (4 / 5)
    assert contributor.sessions == 1
    table_contributors = [
        contributor
        for summary_region in summary.regions
        for contributor in summary_region.top_contributors
        if contributor.provenance == "table"
    ]
    assert table_contributors
    assert all(c.canonical_id in kb.activities for c in table_contributors)
    # The athlete's words for an AI-estimated activity never reach the aggregate.
    assert secret not in summary.model_dump_json()

    ai_region = next(r for r in summary.regions if r.region_id == region)
    assert ai_region.total == pytest.approx(sum(c.value for c in ai_region.top_contributors))
    assert sum(c.pct for c in ai_region.top_contributors) == pytest.approx(100.0)


# --- staleness -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("estimator_version", "current_estimator", "stale"),
    [
        (None, None, False),
        (None, "est-2", False),
        ("est-1", None, False),
        ("est-1", "est-1", False),
        ("est-1", "est-2", True),
    ],
)
def test_is_stale_with_estimator_arguments(
    estimator_version: str | None, current_estimator: str | None, stale: bool
) -> None:
    assert (
        is_stale(
            "0.6.0",
            "0.6.0",
            "0.6.0",
            "0.6.0",
            estimator_version=estimator_version,
            current_estimator=current_estimator,
        )
        is stale
    )


@pytest.mark.parametrize("estimator_version", [None, "est-1"])
@pytest.mark.parametrize("current_estimator", [None, "est-1", "est-2"])
def test_is_stale_through_the_table_versions_whatever_the_estimator(
    estimator_version: str | None, current_estimator: str | None
) -> None:
    kwargs = {"estimator_version": estimator_version, "current_estimator": current_estimator}
    assert is_stale("0.5.0", "0.6.0", "0.6.0", "0.6.0", **kwargs) is True
    assert is_stale("0.6.0", "0.5.9", "0.6.0", "0.6.0", **kwargs) is True


def test_is_stale_without_estimator_arguments_is_the_old_rule() -> None:
    assert is_stale("a", "b", "a", "b") is False
    assert is_stale("a", "b", "c", "b") is True
    assert is_stale("a", "b", "a", "c") is True
