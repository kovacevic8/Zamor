"""AI activity profiles: the checks on one sample, the merge, confidence and the arithmetic
(`app.load_engine.ai_profile`; docs/LOAD_MODEL.md section 14; decisions D1, D3, D4, D5, D8 of
docs/research/ai-load-rules-proposal.md section 10). Pure: no database, no HTTP, no model."""

from collections import defaultdict
from itertools import permutations
from typing import Any

import pytest

from app.knowledge.models import ActivityDefinition, KnowledgeBase
from app.load_engine import ai_profile, regional
from app.load_engine.ai_profile import (
    AGREEMENT_FLOOR,
    ANCHOR_BOUND,
    ARITHMETIC_TOLERANCE,
    CLAMP_PENALTY_FLOOR,
    EMPHASIS_VALUES,
    EVIDENCE_CONFIDENCE,
    EXTRA_SAMPLE_RANGE,
    FIT_FACTOR,
    LEVEL_WEIGHT,
    MAX_DROPPED_ROWS,
    MAX_LEVEL,
    MAX_REGIONS_AT_LEVEL_2,
    UNIT_SCALE,
    UNIT_SCALE_ORDER,
    UNVERIFIED_EVIDENCE_CAP,
    Cell,
    CheckedSample,
    agreement_factor,
    anchor_levels,
    cell_confidence,
    check_sample,
    clamp_factor,
    combine_samples,
    evidence_confidence,
    needs_extra_samples,
    profile_confidence,
    profile_values,
    rank_regions,
    sample_agreement,
    validate_profile,
)
from app.schemas.ai_estimate import CheckEvent, EstimatorSample, SampleAgreement
from app.schemas.common import Intensity
from tests.ai_estimator_helpers import (
    METABOLIC,
    WHOLE_BODY,
    checked,
    default_cells,
    first_load_type,
    invalid,
    make_dose,
    make_payload,
    make_profile,
    make_sample,
    refusal,
    refusal_payload,
    regions_with_structures,
)

# --- helpers ----------------------------------------------------------------------------------


def codes(result: CheckedSample) -> list[tuple[str, str]]:
    return [(event.check, event.code) for event in result.events]


def the_event(result: CheckedSample, check: str, code: str) -> CheckEvent:
    matches = [event for event in result.events if (event.check, event.code) == (check, code)]
    assert len(matches) == 1, f"expected one {check}/{code} event, got {codes(result)}"
    return matches[0]


def raw_row(region: str, load_type: str, level: int) -> dict[str, Any]:
    return {
        "region_id": region,
        "load_type": load_type,
        "level": level,
        "rule": "expert",
        "basis": "x",
    }


def sample_of(payload: dict[str, Any]) -> EstimatorSample:
    return EstimatorSample.model_validate(payload)


def reference_activity(kb: KnowledgeBase) -> ActivityDefinition:
    """A compact table activity with at least one strong cell (level 4 or 5), by a fixed rule."""
    strong = [
        entry for entry in kb.activities.values() if max(anchor_levels(kb, entry.id).values()) >= 4
    ]
    return min(strong, key=lambda entry: (len(entry.regions), entry.id))


def cell_outside(kb: KnowledgeBase, anchor: ActivityDefinition) -> Cell:
    """A cell in a region the reference activity does not involve at all."""
    region = next(r for r in regions_with_structures(kb) if r not in anchor.regions)
    return (region, first_load_type(kb))


def abc(kb: KnowledgeBase) -> tuple[Cell, Cell, Cell]:
    regions = regions_with_structures(kb)
    load_type = first_load_type(kb)
    return (regions[0], load_type), (regions[1], load_type), (regions[2], load_type)


# --- constants --------------------------------------------------------------------------------


def test_intensity_multiplier_mirrors_the_regional_engine() -> None:
    assert ai_profile._INTENSITY_MULTIPLIER == regional.INTENSITY_MULTIPLIER
    assert set(ai_profile._INTENSITY_MULTIPLIER) == set(Intensity)


def test_level_weight_is_level_over_five() -> None:
    assert list(LEVEL_WEIGHT) == [0, 1, 2, 3, 4, 5]
    for level, weight in LEVEL_WEIGHT.items():
        assert weight == level / MAX_LEVEL
    assert LEVEL_WEIGHT[0] == 0.0
    assert LEVEL_WEIGHT[5] == 1.0


def test_level_weights_cover_the_knowledge_base_weight_steps(kb: KnowledgeBase) -> None:
    """D4, one scale: every weight a table entry uses is the weight of one level, and no level
    weight lies outside the range of the table's weights (0 excluded: it means "left out")."""
    table_weights = {
        weight
        for entry in kb.activities.values()
        for weights in entry.regions.values()
        for weight in weights.values()
    }
    for weight in table_weights:
        assert any(weight == pytest.approx(step) for step in LEVEL_WEIGHT.values()), weight
    for level in range(1, MAX_LEVEL + 1):
        assert min(table_weights) <= LEVEL_WEIGHT[level] <= max(table_weights)


def test_unit_scale_values_lie_inside_the_knowledge_base_range(kb: KnowledgeBase) -> None:
    used: dict[str, list[float]] = defaultdict(list)
    for entry in kb.activities.values():
        used[entry.base_unit].append(entry.unit_scale)
    assert set(UNIT_SCALE) == {"minutes", "reps", "sets", "count"}
    # KB 0.7.0 moved every strength entry from reps to sets (unit scale x 10), so no table
    # entry is measured in reps any more: the `reps` row is kept for activities outside the
    # table and is checked against the `sets` row (rulebook 0.3.0: sets = reps x 10), whose
    # values lie inside the range the table's strength entries use.
    assert not used["reps"]
    for name in UNIT_SCALE_ORDER:
        assert UNIT_SCALE["sets"][name] == pytest.approx(UNIT_SCALE["reps"][name] * 10)
    for base_unit, classes in UNIT_SCALE.items():
        assert list(classes) == list(UNIT_SCALE_ORDER)
        if base_unit != "reps":
            assert used[base_unit], f"the knowledge base has no entry measured in {base_unit}"
            low, high = min(used[base_unit]), max(used[base_unit])
            for name, value in classes.items():
                assert low <= value <= high, (base_unit, name, value, low, high)
        ordered = [classes[name] for name in UNIT_SCALE_ORDER]
        assert ordered == sorted(ordered)
        assert len(set(ordered)) == len(ordered)


def test_emphasis_values_are_the_knowledge_base_factors_plus_neutral() -> None:
    from app.knowledge.models import STRUCTURE_EMPHASIS_FACTORS

    assert set(EMPHASIS_VALUES) == set(STRUCTURE_EMPHASIS_FACTORS) | {1.0}


# --- check_sample: happy path -------------------------------------------------------------------


def test_check_sample_happy_path(kb: KnowledgeBase) -> None:
    cells = default_cells(kb)
    result = check_sample(make_sample(cells, scale_class="low"), kb, make_dose(), index=3)
    assert result.valid is True
    assert result.failure is None
    assert result.cannot_estimate is False
    assert result.index == 3
    assert result.cells == {cell: (level, "expert") for cell, level in cells.items()}
    assert result.emphasis == {}
    assert result.unit_scale_class == "low"
    assert result.anchor_id is None
    assert result.anchor_fit == "none"
    assert result.events == ()
    assert result.clamps == 0
    assert result.arithmetic_mismatches == 0


@pytest.mark.parametrize("base_unit", ["minutes", "reps", "count"])
@pytest.mark.parametrize("intensity", list(Intensity))
def test_check_sample_happy_path_for_every_dose(
    kb: KnowledgeBase, base_unit: str, intensity: Intensity
) -> None:
    dose = make_dose(base_unit, 24.0, intensity)
    result = check_sample(make_sample(default_cells(kb), dose=dose), kb, dose)
    assert result.valid is True
    assert result.events == ()
    assert result.arithmetic_mismatches == 0


def test_check_sample_normalises_id_case_and_spaces(kb: KnowledgeBase) -> None:
    cells = default_cells(kb)
    payload = make_payload(cells)
    for row in payload["regions"] + payload["model_values"]:
        row["region_id"] = f"  {row['region_id'].upper()} "
        row["load_type"] = f" {row['load_type'].upper()}"
    payload["ranked_regions"] = [region.upper() for region in payload["ranked_regions"]]
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is True
    assert result.events == ()
    assert set(result.cells) == set(cells)


# --- check_sample: ids, ranges, duplicates ------------------------------------------------------


def test_unknown_region_and_load_type_are_dropped(kb: KnowledgeBase) -> None:
    cells = default_cells(kb)
    payload = make_payload(cells)
    region = regions_with_structures(kb)[0]
    payload["regions"].append(raw_row("not_a_region", first_load_type(kb), 3))
    payload["regions"].append(raw_row(region, "not_a_load_type", 3))
    assert MAX_DROPPED_ROWS == 2
    result = check_sample(sample_of(payload), kb, make_dose(), index=1)
    assert result.valid is True
    assert codes(result).count(("ids", "unknown_cell")) == 2
    assert set(result.cells) == set(cells)
    assert all(event.sample == 1 for event in result.events)


def test_more_than_max_dropped_rows_fails_the_sample(kb: KnowledgeBase) -> None:
    payload = make_payload(default_cells(kb))
    for n in range(MAX_DROPPED_ROWS + 1):
        payload["regions"].append(raw_row(f"not_a_region_{n}", first_load_type(kb), 1))
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is False
    assert result.failure == "too_many_unknown_ids"
    assert result.cells == {}
    assert codes(result).count(("ids", "unknown_cell")) == MAX_DROPPED_ROWS + 1


def test_dropped_rows_count_cells_and_structures_together(kb: KnowledgeBase) -> None:
    payload = make_payload(
        default_cells(kb), structures=[("not_a_structure", 1.5), ("also_not_a_structure", 2.0)]
    )
    payload["regions"].append(raw_row("not_a_region", first_load_type(kb), 1))
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is False
    assert result.failure == "too_many_unknown_ids"


@pytest.mark.parametrize(("level", "expected"), [(7, 5), (6, 5), (100, 5)])
def test_level_above_range_is_clamped(kb: KnowledgeBase, level: int, expected: int) -> None:
    a, b, _ = abc(kb)
    result = check_sample(make_sample({a: level, b: 2}), kb, make_dose())
    assert result.valid is True
    assert result.cells[a][0] == expected
    assert result.clamps == 1
    event = the_event(result, "range", "level_clamped")
    assert (event.region_id, event.load_type) == a
    assert (event.expected, event.got) == (float(expected), float(level))


def test_level_below_range_is_clamped_to_zero_and_left_out(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    result = check_sample(make_sample({a: -2, b: 2}), kb, make_dose())
    assert result.valid is True
    assert a not in result.cells
    assert result.cells == {b: (2, "expert")}
    assert result.clamps == 1
    event = the_event(result, "range", "level_clamped")
    assert (event.expected, event.got) == (0.0, -2.0)


def test_level_zero_is_left_out_without_an_event(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    result = check_sample(make_sample({a: 0, b: 2}), kb, make_dose())
    assert result.valid is True
    assert result.cells == {b: (2, "expert")}
    assert result.clamps == 0
    assert result.events == ()


@pytest.mark.parametrize("levels", [(2, 4), (4, 2)])
def test_duplicate_cell_keeps_the_highest_level(kb: KnowledgeBase, levels: tuple[int, int]) -> None:
    a, b, _ = abc(kb)
    payload = make_payload({a: 4, b: 2})
    row = next(r for r in payload["regions"] if (r["region_id"], r["load_type"]) == a)
    first = {**row, "level": levels[0]}
    second = {**row, "level": levels[1]}
    payload["regions"] = [first, second] + [r for r in payload["regions"] if r is not row]
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is True
    assert result.cells[a][0] == 4
    event = the_event(result, "ids", "duplicate_cell")
    assert (event.region_id, event.load_type) == a
    assert result.arithmetic_mismatches == 0


# --- check_sample: reference activity ----------------------------------------------------------


@pytest.mark.parametrize("fit", ["exact", "close"])
def test_sample_equal_to_the_reference_is_not_bounded(kb: KnowledgeBase, fit: str) -> None:
    anchor = reference_activity(kb)
    reference = anchor_levels(kb, anchor.id)
    result = check_sample(
        make_sample(reference, anchor_id=anchor.id, anchor_fit=fit, rule="analogy"),
        kb,
        make_dose(),
    )
    assert result.valid is True
    assert result.anchor_id == anchor.id
    assert result.anchor_fit == fit
    assert result.clamps == 0
    assert result.events == ()
    assert {cell: level for cell, (level, _) in result.cells.items()} == {
        cell: level for cell, level in reference.items() if level > 0
    }


def test_anchor_bound_constants() -> None:
    assert ANCHOR_BOUND == {"exact": 1, "close": 2, "none": None}


@pytest.mark.parametrize(("fit", "bound"), [("exact", 1), ("close", 2)])
def test_cell_the_reference_lacks_is_pulled_down_to_the_bound(
    kb: KnowledgeBase, fit: str, bound: int
) -> None:
    anchor = reference_activity(kb)
    reference = anchor_levels(kb, anchor.id)
    extra = cell_outside(kb, anchor)
    assert extra not in reference
    result = check_sample(
        make_sample({**reference, extra: 5}, anchor_id=anchor.id, anchor_fit=fit), kb, make_dose()
    )
    assert result.valid is True
    assert result.cells[extra] == (bound, "expert")
    assert result.clamps == 1
    event = the_event(result, "anchor_bound", "level_bounded")
    assert (event.region_id, event.load_type) == extra
    assert (event.expected, event.got) == (float(bound), 5.0)


@pytest.mark.parametrize(("fit", "bound"), [("exact", 1), ("close", 2)])
def test_cell_at_the_bound_is_kept(kb: KnowledgeBase, fit: str, bound: int) -> None:
    anchor = reference_activity(kb)
    reference = anchor_levels(kb, anchor.id)
    extra = cell_outside(kb, anchor)
    result = check_sample(
        make_sample({**reference, extra: bound}, anchor_id=anchor.id, anchor_fit=fit),
        kb,
        make_dose(),
    )
    assert result.cells[extra] == (bound, "expert")
    assert result.clamps == 0
    assert result.events == ()


@pytest.mark.parametrize(("fit", "bound"), [("exact", 1), ("close", 2)])
def test_reference_cells_the_sample_omits_are_pulled_up_to_the_bound(
    kb: KnowledgeBase, fit: str, bound: int
) -> None:
    """The bound applies to every cell either side names: a cell the reference has at level t
    and the sample leaves out (level 0) becomes t - bound, with rule `analogy`."""
    anchor = reference_activity(kb)
    reference = anchor_levels(kb, anchor.id)
    extra = cell_outside(kb, anchor)
    result = check_sample(
        make_sample({extra: bound}, anchor_id=anchor.id, anchor_fit=fit), kb, make_dose()
    )
    assert result.valid is True
    pulled = {cell: level - bound for cell, level in reference.items() if level > bound}
    assert pulled, "the reference activity has no cell above the bound"
    expected: dict[Cell, tuple[int, str]] = {cell: (lvl, "analogy") for cell, lvl in pulled.items()}
    expected[extra] = (bound, "expert")
    assert result.cells == expected
    assert result.clamps == len(pulled)
    bounded = [e for e in result.events if (e.check, e.code) == ("anchor_bound", "level_bounded")]
    assert {(e.region_id, e.load_type): (e.expected, e.got) for e in bounded} == {
        cell: (float(level), 0.0) for cell, level in pulled.items()
    }


@pytest.mark.parametrize(("fit", "bound"), [("exact", 1), ("close", 2)])
def test_reference_cell_moved_too_far_is_pulled_back(
    kb: KnowledgeBase, fit: str, bound: int
) -> None:
    anchor = reference_activity(kb)
    reference = anchor_levels(kb, anchor.id)
    cell, target = max(sorted(reference.items()), key=lambda item: item[1])
    assert target >= 4
    cells = {**reference, cell: target - bound - 1}
    result = check_sample(make_sample(cells, anchor_id=anchor.id, anchor_fit=fit), kb, make_dose())
    assert result.valid is True
    assert result.cells[cell][0] == target - bound
    assert result.clamps == 1
    event = the_event(result, "anchor_bound", "level_bounded")
    assert (event.expected, event.got) == (float(target - bound), float(target - bound - 1))


def test_no_bound_without_a_reference_activity(kb: KnowledgeBase) -> None:
    anchor = reference_activity(kb)
    extra = cell_outside(kb, anchor)
    result = check_sample(make_sample({extra: 5}), kb, make_dose())
    assert result.cells == {extra: (5, "expert")}
    assert result.clamps == 0


def test_unknown_anchor_is_dropped_with_its_fit(kb: KnowledgeBase) -> None:
    anchor = reference_activity(kb)
    extra = cell_outside(kb, anchor)
    assert "not_a_table_activity" not in kb.activities
    result = check_sample(
        make_sample({extra: 5}, anchor_id="not_a_table_activity", anchor_fit="exact"),
        kb,
        make_dose(),
    )
    assert result.valid is True
    assert result.anchor_id is None
    assert result.anchor_fit == "none"
    assert codes(result) == [("anchor", "unknown_anchor"), ("anchor", "fit_without_anchor")]
    # No reference, so nothing is bounded.
    assert result.cells == {extra: (5, "expert")}
    assert result.clamps == 0


@pytest.mark.parametrize("anchor_id", ["none", "", "  NONE "])
@pytest.mark.parametrize("fit", ["exact", "close"])
def test_fit_without_anchor_becomes_none(kb: KnowledgeBase, anchor_id: str, fit: str) -> None:
    result = check_sample(
        make_sample(default_cells(kb), anchor_id=anchor_id, anchor_fit=fit), kb, make_dose()
    )
    assert result.valid is True
    assert result.anchor_id is None
    assert result.anchor_fit == "none"
    assert codes(result) == [("anchor", "fit_without_anchor")]


def test_known_anchor_with_fit_none_is_not_kept(kb: KnowledgeBase) -> None:
    anchor = reference_activity(kb)
    extra = cell_outside(kb, anchor)
    result = check_sample(
        make_sample({extra: 5}, anchor_id=anchor.id, anchor_fit="none"), kb, make_dose()
    )
    assert result.valid is True
    assert result.anchor_id is None
    assert result.anchor_fit == "none"
    assert result.cells == {extra: (5, "expert")}


# --- check_sample: structures -------------------------------------------------------------------


def test_structure_emphasis_is_kept_for_an_involved_region(kb: KnowledgeBase) -> None:
    a, _, _ = abc(kb)
    structures = kb.structures_of(a[0])
    result = check_sample(
        make_sample(
            default_cells(kb), structures=[(structures[0].id, 2.0), (structures[1].id, 0.5)]
        ),
        kb,
        make_dose(),
    )
    assert result.emphasis == {structures[0].id: 2.0, structures[1].id: 0.5}
    assert result.events == ()
    assert result.clamps == 0


def test_neutral_emphasis_is_not_stored(kb: KnowledgeBase) -> None:
    a, _, _ = abc(kb)
    structure = kb.structures_of(a[0])[0]
    result = check_sample(
        make_sample(default_cells(kb), structures=[(structure.id, 1.0)]), kb, make_dose()
    )
    assert result.emphasis == {}
    assert result.events == ()
    assert result.clamps == 0


def test_structure_in_a_region_not_involved_is_dropped(kb: KnowledgeBase) -> None:
    cells = default_cells(kb)
    outside = next(r for r in regions_with_structures(kb) if r not in {c[0] for c in cells})
    structure = kb.structures_of(outside)[0]
    result = check_sample(make_sample(cells, structures=[(structure.id, 2.0)]), kb, make_dose())
    assert result.valid is True
    assert result.emphasis == {}
    event = the_event(result, "ids", "structure_region_not_involved")
    assert event.structure_id == structure.id


def test_structure_of_a_region_bounded_to_zero_is_dropped(kb: KnowledgeBase) -> None:
    """Involvement is judged after clamping: a region whose only level was clamped to 0 is not
    involved."""
    a, b, _ = abc(kb)
    structure = kb.structures_of(a[0])[0]
    result = check_sample(
        make_sample({a: -1, b: 3}, structures=[(structure.id, 2.0)]), kb, make_dose()
    )
    assert result.valid is True
    assert result.emphasis == {}
    assert ("ids", "structure_region_not_involved") in codes(result)


def test_unknown_structure_is_dropped(kb: KnowledgeBase) -> None:
    result = check_sample(
        make_sample(default_cells(kb), structures=[("not_a_structure", 2.0)]), kb, make_dose()
    )
    assert result.valid is True
    assert result.emphasis == {}
    assert codes(result) == [("ids", "unknown_structure")]


@pytest.mark.parametrize(
    ("given", "snapped"),
    [
        (1.7, 1.5),
        (1.8, 2.0),
        (3.0, 2.0),
        (0.1, 0.5),
        (-1.0, 0.5),
        (0.6, 0.5),
        (1.3, 1.5),
        (0.75, 0.5),  # equally far from 0.5 and 1.0: the smaller allowed value
        (1.25, 1.0),  # equally far from 1.0 and 1.5: the smaller allowed value
    ],
)
def test_emphasis_is_snapped_to_the_nearest_allowed(
    kb: KnowledgeBase, given: float, snapped: float
) -> None:
    a, _, _ = abc(kb)
    structure = kb.structures_of(a[0])[0]
    result = check_sample(
        make_sample(default_cells(kb), structures=[(structure.id, given)]), kb, make_dose()
    )
    assert result.valid is True
    assert result.clamps == 1
    event = the_event(result, "range", "emphasis_clamped")
    assert event.structure_id == structure.id
    assert (event.expected, event.got) == (snapped, given)
    # The neutral factor is never stored.
    assert result.emphasis == ({} if snapped == 1.0 else {structure.id: snapped})


# --- check_sample: plausibility ------------------------------------------------------------------


def test_no_region_fails_the_sample(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    for cells in ({}, {a: 0, b: 0}):
        result = check_sample(make_sample(cells), kb, make_dose())
        assert result.valid is False
        assert result.failure == "no_region"
        assert ("plausibility", "no_region") in codes(result)
        assert result.cells == {}


def test_too_many_regions_fails_the_sample(kb: KnowledgeBase) -> None:
    load_type = first_load_type(kb)
    regions = list(kb.body_regions)
    assert len(regions) > MAX_REGIONS_AT_LEVEL_2
    at_limit = {(region, load_type): 2 for region in regions[:MAX_REGIONS_AT_LEVEL_2]}
    result = check_sample(make_sample(at_limit), kb, make_dose())
    assert result.valid is True
    assert ("plausibility", "too_many_regions") not in codes(result)

    over = {(region, load_type): 2 for region in regions[: MAX_REGIONS_AT_LEVEL_2 + 1]}
    result = check_sample(make_sample(over), kb, make_dose())
    assert result.valid is False
    assert result.failure == "too_many_regions"
    assert ("plausibility", "too_many_regions") in codes(result)


def test_regions_at_level_one_do_not_count_as_busy(kb: KnowledgeBase) -> None:
    load_type = first_load_type(kb)
    cells = {(region, load_type): 1 for region in kb.body_regions}
    result = check_sample(make_sample(cells), kb, make_dose())
    assert result.valid is True


# --- check_sample: dose --------------------------------------------------------------------------


def test_base_units_mismatch_is_an_event_and_the_program_dose_wins(kb: KnowledgeBase) -> None:
    """The model says it used 30 where 45 was sent: recorded, the sample stays valid, and its
    own numbers (consistent with its own stated inputs) are not an arithmetic mismatch."""
    stated = make_dose("minutes", 30.0)
    sent = make_dose("minutes", 45.0)
    result = check_sample(make_sample(default_cells(kb), dose=stated), kb, sent)
    assert result.valid is True
    assert codes(result) == [("dose", "base_units_mismatch")]
    event = result.events[0]
    assert (event.expected, event.got) == (45.0, 30.0)
    assert result.arithmetic_mismatches == 0
    assert result.clamps == 0
    # Levels only come out of a sample; no dose is carried on the checked sample.
    assert not hasattr(result, "base_units")


def test_base_unit_mismatch_is_an_event(kb: KnowledgeBase) -> None:
    result = check_sample(
        make_sample(default_cells(kb), dose=make_dose("reps", 30.0)), kb, make_dose("minutes", 30.0)
    )
    assert result.valid is True
    assert codes(result) == [("dose", "base_unit_mismatch")]
    assert result.arithmetic_mismatches == 0


def test_intensity_mismatch_is_an_event(kb: KnowledgeBase) -> None:
    result = check_sample(
        make_sample(default_cells(kb), dose=make_dose(intensity=Intensity.VERY_HIGH)),
        kb,
        make_dose(intensity=Intensity.LOW),
    )
    assert result.valid is True
    assert codes(result) == [("dose", "intensity_mismatch")]
    assert result.arithmetic_mismatches == 0


def test_all_three_dose_mismatches_are_recorded(kb: KnowledgeBase) -> None:
    result = check_sample(
        make_sample(default_cells(kb), dose=make_dose("count", 10.0, Intensity.HIGH)),
        kb,
        make_dose("minutes", 30.0, Intensity.MODERATE),
    )
    assert result.valid is True
    assert codes(result) == [
        ("dose", "base_unit_mismatch"),
        ("dose", "base_units_mismatch"),
        ("dose", "intensity_mismatch"),
    ]


# --- check_sample: arithmetic, ranking, evidence -------------------------------------------------


@pytest.mark.parametrize("factor", [1.03, 0.97, 1.5, 0.0, -1.0])
def test_model_value_beyond_tolerance_is_recorded(kb: KnowledgeBase, factor: float) -> None:
    assert ARITHMETIC_TOLERANCE == 0.02
    payload = make_payload(default_cells(kb))
    right = payload["model_values"][0]["value"]
    payload["model_values"][0]["value"] = right * factor
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is True
    assert result.arithmetic_mismatches == 1
    event = the_event(result, "arithmetic", "value_mismatch")
    assert event.expected == pytest.approx(right)
    assert event.got == pytest.approx(right * factor)
    assert (event.region_id, event.load_type) == (
        payload["model_values"][0]["region_id"],
        payload["model_values"][0]["load_type"],
    )
    # The checked sample carries levels, never the model's numbers.
    assert result.cells == {cell: (level, "expert") for cell, level in default_cells(kb).items()}


@pytest.mark.parametrize("factor", [1.019, 0.981, 1.0, 1.0001])
def test_model_value_within_tolerance_is_not_recorded(kb: KnowledgeBase, factor: float) -> None:
    payload = make_payload(default_cells(kb))
    for row in payload["model_values"]:
        row["value"] *= factor
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is True
    assert result.arithmetic_mismatches == 0
    assert result.events == ()


def test_every_wrong_model_value_is_counted(kb: KnowledgeBase) -> None:
    cells = default_cells(kb)
    payload = make_payload(cells)
    for row in payload["model_values"]:
        row["value"] = 999.0
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is True
    assert result.arithmetic_mismatches == len(cells)
    assert codes(result).count(("arithmetic", "value_mismatch")) == len(cells)


def test_missing_model_value_is_recorded(kb: KnowledgeBase) -> None:
    payload = make_payload(default_cells(kb))
    removed = payload["model_values"].pop(0)
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is True
    assert result.arithmetic_mismatches == 1
    event = the_event(result, "arithmetic", "value_missing")
    assert (event.region_id, event.load_type) == (removed["region_id"], removed["load_type"])
    assert event.expected == pytest.approx(removed["value"])
    assert event.got is None


def test_model_value_for_a_cell_without_a_level_is_a_mismatch(kb: KnowledgeBase) -> None:
    _, _, c = abc(kb)
    cells = default_cells(kb)
    assert c not in cells
    payload = make_payload(cells)
    payload["model_values"].append({"region_id": c[0], "load_type": c[1], "value": 4.0})
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is True
    assert result.arithmetic_mismatches == 1
    event = the_event(result, "arithmetic", "value_mismatch")
    assert (event.expected, event.got) == (0.0, 4.0)
    assert c not in result.cells


def test_arithmetic_is_checked_against_the_models_own_stated_inputs(kb: KnowledgeBase) -> None:
    """D1: the recomputation uses the model's stated inputs. Numbers that would be right for the
    dose that was sent, next to stated inputs that differ, are a mismatch."""
    cells = default_cells(kb)
    sent = make_dose("minutes", 60.0)
    payload = make_payload(cells, dose=sent)
    payload["stated_inputs"]["base_units"] = 30.0
    result = check_sample(sample_of(payload), kb, sent)
    assert result.valid is True
    assert ("dose", "base_units_mismatch") in codes(result)
    assert result.arithmetic_mismatches == len(cells)


def test_ranking_mismatch_is_recorded(kb: KnowledgeBase) -> None:
    cells = default_cells(kb)
    payload = make_payload(cells)
    assert len(payload["ranked_regions"]) == 3
    payload["ranked_regions"] = payload["ranked_regions"][:1]
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is True
    assert codes(result) == [("ranking", "top_regions_differ")]
    assert result.arithmetic_mismatches == 0


def test_ranking_with_a_wrong_region_is_recorded(kb: KnowledgeBase) -> None:
    _, _, c = abc(kb)
    payload = make_payload(default_cells(kb))
    payload["ranked_regions"][-1] = c[0]
    result = check_sample(sample_of(payload), kb, make_dose())
    assert codes(result) == [("ranking", "top_regions_differ")]


def test_ranking_is_compared_as_a_set(kb: KnowledgeBase) -> None:
    payload = make_payload(default_cells(kb))
    payload["ranked_regions"] = list(reversed(payload["ranked_regions"]))
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.events == ()


def test_published_exact_claim_is_recorded_and_the_sample_stays_valid(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    result = check_sample(make_sample({a: 4, b: 2}, rules={a: "published_exact"}), kb, make_dose())
    assert result.valid is True
    assert codes(result) == [("evidence", "published_claim_capped")]
    assert result.cells == {a: (4, "published_exact"), b: (2, "expert")}


def test_published_exact_on_a_level_zero_cell_is_not_an_evidence_event(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    result = check_sample(make_sample({a: 0, b: 2}, rules={a: "published_exact"}), kb, make_dose())
    assert ("evidence", "published_claim_capped") not in codes(result)


def test_cannot_estimate_sample_is_valid_and_empty(kb: KnowledgeBase) -> None:
    result = check_sample(sample_of(refusal_payload()), kb, make_dose(), index=2)
    assert result == CheckedSample(index=2, valid=True, cannot_estimate=True)
    assert result.cells == {}
    assert result.events == ()


def test_cannot_estimate_wins_over_any_levels_in_the_same_answer(kb: KnowledgeBase) -> None:
    payload = make_payload(default_cells(kb))
    payload["cannot_estimate"] = True
    result = check_sample(sample_of(payload), kb, make_dose())
    assert result.valid is True
    assert result.cannot_estimate is True
    assert result.cells == {}


def test_check_sample_is_deterministic(kb: KnowledgeBase) -> None:
    anchor = reference_activity(kb)
    payload = make_payload(
        {**anchor_levels(kb, anchor.id), cell_outside(kb, anchor): 5},
        anchor_id=anchor.id,
        anchor_fit="close",
    )
    payload["model_values"][0]["value"] = 12345.0
    first = check_sample(sample_of(payload), kb, make_dose(), index=1)
    second = check_sample(sample_of(payload), kb, make_dose(), index=1)
    assert first == second


# --- combine_samples -----------------------------------------------------------------------------


def levels_of(combined: Any) -> dict[Cell, int]:
    assert combined.profile is not None
    return {(cell.region_id, cell.load_type): cell.level for cell in combined.profile.cells}


def test_combine_takes_the_median_level_per_cell(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    combined = combine_samples(
        [checked({a: 2, b: 1}), checked({a: 5, b: 1}), checked({a: 3, b: 4})], "minutes", kb
    )
    assert combined.cannot_estimate is False
    assert levels_of(combined) == {a: 3, b: 1}


@pytest.mark.parametrize(
    ("levels", "expected"),
    [((2, 4), 2), ((4, 2), 2), ((1, 2, 4, 5), 2), ((5, 4, 2, 1), 2), ((3, 3, 4, 4), 3)],
)
def test_combine_takes_the_lower_middle_for_an_even_count(
    kb: KnowledgeBase, levels: tuple[int, ...], expected: int
) -> None:
    a, _, _ = abc(kb)
    combined = combine_samples([checked({a: level}) for level in levels], "minutes", kb)
    assert levels_of(combined) == {a: expected}


def test_combine_counts_an_omitted_cell_as_zero(kb: KnowledgeBase) -> None:
    a, b, c = abc(kb)
    combined = combine_samples(
        [checked({a: 3, b: 3, c: 5}), checked({a: 3, b: 4}), checked({a: 3})], "minutes", kb
    )
    # b: median of (3, 4, 0) = 3; c: median of (5, 0, 0) = 0, dropped.
    assert levels_of(combined) == {a: 3, b: 3}


def test_combine_without_a_surviving_cell_cannot_estimate(kb: KnowledgeBase) -> None:
    a, b, c = abc(kb)
    combined = combine_samples([checked({a: 5}), checked({b: 5}), checked({c: 5})], "minutes", kb)
    assert combined.cannot_estimate is True
    assert combined.profile is None


def test_combine_orders_cells_by_the_knowledge_base(kb: KnowledgeBase) -> None:
    regions = list(kb.body_regions)
    load_types = list(kb.load_types)
    given = {
        (regions[3], load_types[1]): 2,
        (regions[0], load_types[2]): 2,
        (regions[3], load_types[0]): 2,
        (regions[0], load_types[0]): 2,
    }
    combined = combine_samples([checked(given)], "minutes", kb)
    assert combined.profile is not None
    assert [(cell.region_id, cell.load_type) for cell in combined.profile.cells] == [
        (regions[0], load_types[0]),
        (regions[0], load_types[2]),
        (regions[3], load_types[0]),
        (regions[3], load_types[1]),
    ]


@pytest.mark.parametrize(
    ("rules", "expected"),
    [
        (("analogy", "analogy", "expert"), "analogy"),
        (("expert", "published_exact", "published_exact"), "published_exact"),
        (("analogy", "expert"), "expert"),
        (("published_exact", "analogy"), "analogy"),
        (("analogy", "resistance_rule"), "resistance_rule"),
        (("resistance_rule", "expert"), "expert"),
        (("published_exact", "analogy", "resistance_rule", "expert"), "expert"),
        (("published_exact", "published_exact", "analogy", "analogy"), "analogy"),
    ],
)
def test_combine_rule_is_the_most_common_with_ties_to_the_weaker_claim(
    kb: KnowledgeBase, rules: tuple[str, ...], expected: str
) -> None:
    a, _, _ = abc(kb)
    samples = [checked({a: (3, rule)}) for rule in rules]  # type: ignore[dict-item]
    for order in (samples, list(reversed(samples))):
        combined = combine_samples(order, "minutes", kb)
        assert combined.profile is not None
        assert combined.profile.cells[0].rule == expected


def test_combine_rule_ignores_samples_that_omit_the_cell(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    combined = combine_samples(
        [
            checked({a: (3, "analogy"), b: (2, "expert")}),
            checked({a: (3, "analogy"), b: (2, "expert")}),
            checked({b: (2, "expert")}),
        ],
        "minutes",
        kb,
    )
    assert combined.profile is not None
    by_cell = {(c.region_id, c.load_type): c.rule for c in combined.profile.cells}
    assert by_cell == {a: "analogy", b: "expert"}


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ((2.0, 1.5, None), 1.5),
        ((0.5, 0.5, None), 0.5),
        ((2.0, 2.0, 0.5), 2.0),
        ((2.0, None, None), None),  # median is the neutral 1.0: not stored
        ((2.0, None), None),  # lower middle of (1.0, 2.0)
        ((0.5, None), 0.5),  # lower middle of (0.5, 1.0)
        ((0.5, 2.0, None), None),
    ],
)
def test_combine_emphasis_is_the_median(
    kb: KnowledgeBase, values: tuple[float | None, ...], expected: float | None
) -> None:
    a, _, _ = abc(kb)
    structure = kb.structures_of(a[0])[0].id
    samples = [
        checked({a: 3}, emphasis={} if value is None else {structure: value}) for value in values
    ]
    for order in (samples, list(reversed(samples))):
        combined = combine_samples(order, "minutes", kb)
        assert combined.profile is not None
        assert combined.profile.structure_emphasis == (
            {} if expected is None else {structure: expected}
        )


def test_combine_drops_emphasis_of_a_region_that_did_not_survive(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    kept = kb.structures_of(a[0])[0].id
    gone = kb.structures_of(b[0])[0].id
    combined = combine_samples(
        [
            checked({a: 3, b: 4}, emphasis={kept: 2.0, gone: 2.0}),
            checked({a: 3}, emphasis={kept: 2.0, gone: 2.0}),
            checked({a: 3}, emphasis={kept: 2.0, gone: 2.0}),
        ],
        "minutes",
        kb,
    )
    assert levels_of(combined) == {a: 3}
    assert combined.profile is not None
    assert combined.profile.structure_emphasis == {kept: 2.0}
    assert validate_profile(combined.profile, kb) == []


@pytest.mark.parametrize(
    ("classes", "expected"),
    [
        (("very_low", "standard", "high"), "standard"),
        (("high", "high", "low"), "high"),
        (("low", "high"), "low"),
        (("very_low", "low", "standard", "high"), "low"),
        (("standard",), "standard"),
    ],
)
@pytest.mark.parametrize("base_unit", ["minutes", "reps", "count"])
def test_combine_unit_scale_class_is_the_median(
    kb: KnowledgeBase, classes: tuple[str, ...], expected: str, base_unit: str
) -> None:
    a, _, _ = abc(kb)
    samples = [checked({a: 3}, scale_class=name) for name in classes]
    for order in (samples, list(reversed(samples))):
        combined = combine_samples(order, base_unit, kb)  # type: ignore[arg-type]
        assert combined.profile is not None
        assert combined.profile.base_unit == base_unit
        assert combined.profile.unit_scale_class == expected
        assert combined.profile.unit_scale == UNIT_SCALE[base_unit][expected]  # type: ignore[index]


def test_combine_anchor_and_fit_are_the_most_common(kb: KnowledgeBase) -> None:
    a, _, _ = abc(kb)
    first, second = sorted(kb.activities)[:2]

    def merged(*anchors: tuple[str | None, str]) -> tuple[str | None, str]:
        samples = [
            checked({a: 3}, anchor_id=anchor_id, anchor_fit=fit) for anchor_id, fit in anchors
        ]
        results = set()
        for order in permutations(samples):
            combined = combine_samples(list(order), "minutes", kb)
            assert combined.profile is not None
            results.add((combined.profile.anchor_id, combined.profile.anchor_fit))
        assert len(results) == 1, "the reference activity depends on the sample order"
        return results.pop()

    # The most common fit, and the most common activity among the samples with that fit.
    assert merged((second, "close"), (second, "close"), (first, "exact")) == (second, "close")
    assert merged((first, "exact"), (first, "exact"), (None, "none")) == (first, "exact")
    # Fit ties go to the weaker claim: none before close before exact.
    assert merged((first, "exact"), (second, "close")) == (second, "close")
    assert merged((first, "exact"), (None, "none")) == (None, "none")
    assert merged((first, "close"), (None, "none")) == (None, "none")
    # Activity ties go to the first id in sorted order.
    assert merged((second, "close"), (first, "close"), (first, "exact")) == (first, "close")
    assert merged((None, "none"), (None, "none"), (first, "exact")) == (None, "none")


@pytest.mark.parametrize(
    ("refusals", "others", "cannot"),
    [(1, 2, False), (2, 2, True), (2, 1, True), (3, 0, True), (1, 1, True), (2, 3, False)],
)
def test_combine_cannot_estimate_when_at_least_half_refuse(
    kb: KnowledgeBase, refusals: int, others: int, cannot: bool
) -> None:
    a, _, _ = abc(kb)
    samples = [refusal(n) for n in range(refusals)] + [checked({a: 3}) for _ in range(others)]
    for order in (samples, list(reversed(samples))):
        combined = combine_samples(order, "minutes", kb)
        assert combined.cannot_estimate is cannot
        assert (combined.profile is None) is cannot
    if not cannot:
        # The refusing samples take no part in the median.
        assert levels_of(combine_samples(samples, "minutes", kb)) == {a: 3}


def test_combine_without_a_valid_sample_raises(kb: KnowledgeBase) -> None:
    with pytest.raises(ValueError):
        combine_samples([], "minutes", kb)
    with pytest.raises(ValueError):
        combine_samples([invalid(0), invalid(1)], "minutes", kb)


def test_combine_ignores_invalid_samples_but_keeps_their_events(kb: KnowledgeBase) -> None:
    a, _, _ = abc(kb)
    event = CheckEvent(sample=0, check="plausibility", code="no_region")
    bad = CheckedSample(index=0, valid=False, failure="no_region", events=(event,), clamps=7)
    combined = combine_samples([bad, checked({a: 4}), checked({a: 4})], "minutes", kb)
    assert levels_of(combined) == {a: 4}
    assert combined.events == (event,)
    assert combined.clamps == 0
    assert combined.agreement.samples == 2


def test_combine_sums_clamps_and_mismatches_of_the_valid_samples(kb: KnowledgeBase) -> None:
    a, _, _ = abc(kb)
    combined = combine_samples(
        [
            checked({a: 4}, clamps=1, arithmetic_mismatches=2),
            checked({a: 4}, clamps=2, arithmetic_mismatches=0),
            checked({a: 4}, clamps=0, arithmetic_mismatches=3),
        ],
        "minutes",
        kb,
    )
    assert combined.clamps == 3
    assert combined.arithmetic_mismatches == 5


def test_combined_profile_is_usable_and_has_levels_only(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    structure = kb.structures_of(a[0])[0].id
    anchor = sorted(kb.activities)[0]
    samples = [
        checked({a: 4, b: 2}, emphasis={structure: 1.5}, anchor_id=anchor, anchor_fit="close")
        for _ in range(3)
    ]
    combined = combine_samples(samples, "reps", kb)
    assert combined.profile is not None
    assert validate_profile(combined.profile, kb) == []
    assert combined.agreement == SampleAgreement(
        samples=3, cells=2, identical_share=1.0, max_range=0
    )
    dumped = combined.profile.model_dump()
    assert set(dumped) == {
        "base_unit",
        "unit_scale_class",
        "unit_scale",
        "anchor_id",
        "anchor_fit",
        "cells",
        "structure_emphasis",
    }
    for cell in dumped["cells"]:
        assert set(cell) == {"region_id", "load_type", "level", "rule"}


def _varied_samples(kb: KnowledgeBase) -> list[CheckedSample]:
    a, b, c = abc(kb)
    first, second = sorted(kb.activities)[:2]
    s_a = kb.structures_of(a[0])[0].id
    s_b = kb.structures_of(b[0])[0].id
    return [
        checked(
            {a: (4, "analogy"), b: (2, "expert"), (WHOLE_BODY, METABOLIC): (2, "expert")},
            index=0,
            emphasis={s_a: 2.0},
            scale_class="low",
            anchor_id=second,
            anchor_fit="close",
            clamps=1,
        ),
        checked(
            {a: (2, "expert"), b: (3, "analogy"), c: (1, "resistance_rule")},
            index=1,
            emphasis={s_a: 1.5, s_b: 0.5},
            scale_class="high",
            anchor_id=first,
            anchor_fit="close",
            arithmetic_mismatches=2,
        ),
        checked(
            {a: (5, "published_exact"), b: (3, "expert"), (WHOLE_BODY, METABOLIC): (3, "analogy")},
            index=2,
            emphasis={s_b: 0.5},
            scale_class="standard",
            anchor_id=first,
            anchor_fit="exact",
        ),
        checked(
            {a: (3, "expert"), c: (4, "analogy"), (WHOLE_BODY, METABOLIC): (1, "analogy")},
            index=3,
            scale_class="very_low",
        ),
    ]


def test_combine_is_deterministic(kb: KnowledgeBase) -> None:
    first = combine_samples(_varied_samples(kb), "minutes", kb)
    second = combine_samples(_varied_samples(kb), "minutes", kb)
    assert first == second
    assert first.profile is not None
    assert first.profile.model_dump_json() == second.profile.model_dump_json()  # type: ignore[union-attr]


def test_combine_does_not_depend_on_the_sample_order(kb: KnowledgeBase) -> None:
    samples = _varied_samples(kb)
    baseline = combine_samples(samples, "minutes", kb)
    assert baseline.profile is not None
    for order in permutations(samples):
        combined = combine_samples(list(order), "minutes", kb)
        assert combined.profile == baseline.profile
        assert combined.agreement == baseline.agreement
        assert combined.clamps == baseline.clamps
        assert combined.arithmetic_mismatches == baseline.arithmetic_mismatches
        assert combined.cannot_estimate is False


def test_combine_with_three_samples_does_not_depend_on_the_order(kb: KnowledgeBase) -> None:
    samples = _varied_samples(kb)[:3]
    baseline = combine_samples(samples, "count", kb)
    for order in permutations(samples):
        assert combine_samples(list(order), "count", kb).profile == baseline.profile


# --- agreement -----------------------------------------------------------------------------------


def test_sample_agreement_counts_identical_cells_and_the_largest_spread(kb: KnowledgeBase) -> None:
    a, b, c = abc(kb)
    agreement = sample_agreement(
        [checked({a: 3, b: 2, c: 1}), checked({a: 3, b: 3}), checked({a: 3, b: 2})]
    )
    # a: 3, 3, 3 identical; b: 2, 3, 2 spread 1; c: 1, 0, 0 spread 1.
    assert agreement == SampleAgreement(samples=3, cells=3, identical_share=1 / 3, max_range=1)


def test_sample_agreement_counts_an_omitted_cell_as_zero(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    agreement = sample_agreement([checked({a: 3, b: 4}), checked({a: 3})])
    assert agreement == SampleAgreement(samples=2, cells=2, identical_share=0.5, max_range=4)


def test_sample_agreement_of_identical_samples_is_full(kb: KnowledgeBase) -> None:
    cells = default_cells(kb)
    agreement = sample_agreement([checked(cells), checked(cells), checked(cells)])
    assert agreement == SampleAgreement(samples=3, cells=3, identical_share=1.0, max_range=0)


def test_sample_agreement_skips_refusals_and_invalid_samples(kb: KnowledgeBase) -> None:
    a, _, _ = abc(kb)
    agreement = sample_agreement([checked({a: 3}), refusal(1), invalid(2), checked({a: 4})])
    assert agreement == SampleAgreement(samples=2, cells=1, identical_share=0.0, max_range=1)


def test_sample_agreement_without_usable_samples() -> None:
    for samples in ([], [refusal(0), refusal(1)], [invalid(0)]):
        assert sample_agreement(samples) == SampleAgreement(
            samples=1, cells=0, identical_share=1.0, max_range=0
        )


def test_sample_agreement_does_not_depend_on_the_order(kb: KnowledgeBase) -> None:
    samples = _varied_samples(kb)
    baseline = sample_agreement(samples)
    for order in permutations(samples):
        assert sample_agreement(list(order)) == baseline


@pytest.mark.parametrize(
    ("levels", "expected"),
    [((3, 3, 3), False), ((2, 3, 3), False), ((2, 3, 4), True), ((1, 5, 5), True)],
)
def test_needs_extra_samples_at_a_range_of_two_or_more(
    kb: KnowledgeBase, levels: tuple[int, ...], expected: bool
) -> None:
    assert EXTRA_SAMPLE_RANGE == 2
    a, b, _ = abc(kb)
    samples = [checked({a: level, b: 2}) for level in levels]
    assert needs_extra_samples(samples) is expected
    assert needs_extra_samples(list(reversed(samples))) is expected


def test_needs_extra_samples_when_one_sample_omits_a_level_two_cell(kb: KnowledgeBase) -> None:
    a, b, _ = abc(kb)
    assert needs_extra_samples([checked({a: 3, b: 2}), checked({a: 3}), checked({a: 3})]) is True
    assert needs_extra_samples([checked({a: 3, b: 1}), checked({a: 3}), checked({a: 3})]) is False


def test_needs_extra_samples_when_samples_disagree_on_cannot_estimate(kb: KnowledgeBase) -> None:
    a, _, _ = abc(kb)
    assert needs_extra_samples([checked({a: 3}), checked({a: 3}), refusal(2)]) is True
    assert needs_extra_samples([refusal(0), refusal(1), checked({a: 3})]) is True
    assert needs_extra_samples([refusal(0), refusal(1), refusal(2)]) is False


def test_needs_extra_samples_ignores_invalid_samples(kb: KnowledgeBase) -> None:
    a, _, _ = abc(kb)
    assert needs_extra_samples([checked({a: 3}), checked({a: 3}), invalid(2)]) is False


# --- validate_profile ----------------------------------------------------------------------------


def test_validate_profile_accepts_a_usable_profile(kb: KnowledgeBase) -> None:
    a, _, _ = abc(kb)
    structure = kb.structures_of(a[0])[0].id
    anchor = sorted(kb.activities)[0]
    for emphasis in (0.5, 1.5, 2.0):
        profile = make_profile(
            default_cells(kb),
            anchor_id=anchor,
            anchor_fit="close",
            structure_emphasis={structure: emphasis},
        )
        assert validate_profile(profile, kb) == []
    assert validate_profile(make_profile(default_cells(kb)), kb) == []


def _one_problem(problems: list[str], *fragments: str) -> None:
    assert len(problems) == 1, problems
    for fragment in fragments:
        assert fragment in problems[0]


def test_validate_profile_unknown_region(kb: KnowledgeBase) -> None:
    profile = make_profile({**default_cells(kb), ("not_a_region", first_load_type(kb)): 2})
    _one_problem(validate_profile(profile, kb), "unknown region", "not_a_region")


def test_validate_profile_unknown_load_type(kb: KnowledgeBase) -> None:
    a, _, _ = abc(kb)
    profile = make_profile({**default_cells(kb), (a[0], "not_a_load_type"): 2})
    _one_problem(validate_profile(profile, kb), "unknown load type", "not_a_load_type")


def test_validate_profile_repeated_cell(kb: KnowledgeBase) -> None:
    profile = make_profile(default_cells(kb))
    repeated = profile.model_copy(update={"cells": [*profile.cells, profile.cells[0]]})
    _one_problem(validate_profile(repeated, kb), "repeated cell", profile.cells[0].region_id)


def test_validate_profile_unknown_structure(kb: KnowledgeBase) -> None:
    profile = make_profile(default_cells(kb), structure_emphasis={"not_a_structure": 2.0})
    _one_problem(validate_profile(profile, kb), "unknown structure", "not_a_structure")


def test_validate_profile_structure_outside_the_involved_regions(kb: KnowledgeBase) -> None:
    cells = default_cells(kb)
    outside = next(r for r in regions_with_structures(kb) if r not in {c[0] for c in cells})
    structure = kb.structures_of(outside)[0].id
    profile = make_profile(cells, structure_emphasis={structure: 2.0})
    _one_problem(validate_profile(profile, kb), structure, "outside the involved regions")


@pytest.mark.parametrize("value", [1.0, 0.7, 3.0, 0.0, -0.5])
def test_validate_profile_emphasis_outside_the_fixed_set(kb: KnowledgeBase, value: float) -> None:
    a, _, _ = abc(kb)
    structure = kb.structures_of(a[0])[0].id
    profile = make_profile(default_cells(kb), structure_emphasis={structure: value})
    _one_problem(validate_profile(profile, kb), structure, "is not allowed")


def test_validate_profile_unknown_reference_activity(kb: KnowledgeBase) -> None:
    profile = make_profile(default_cells(kb), anchor_id="not_a_table_activity", anchor_fit="close")
    _one_problem(
        validate_profile(profile, kb), "unknown reference activity", "not_a_table_activity"
    )


def test_validate_profile_reference_and_fit_disagree(kb: KnowledgeBase) -> None:
    anchor = sorted(kb.activities)[0]
    with_anchor = make_profile(default_cells(kb), anchor_id=anchor, anchor_fit="none")
    _one_problem(validate_profile(with_anchor, kb), "reference activity and fit disagree")
    without_anchor = make_profile(default_cells(kb), anchor_id=None, anchor_fit="exact")
    _one_problem(validate_profile(without_anchor, kb), "reference activity and fit disagree")


def test_validate_profile_unit_scale_not_the_rulebook_value(kb: KnowledgeBase) -> None:
    profile = make_profile(default_cells(kb), base_unit="reps", scale_class="standard")
    wrong = profile.model_copy(update={"unit_scale": UNIT_SCALE["minutes"]["standard"]})
    _one_problem(validate_profile(wrong, kb), "unit scale")
    # The class of another base unit is not accepted either.
    other = profile.model_copy(update={"unit_scale": 0.123})
    _one_problem(validate_profile(other, kb), "unit scale")


def test_validate_profile_reports_every_problem(kb: KnowledgeBase) -> None:
    profile = make_profile(
        {("not_a_region", "not_a_load_type"): 2},
        anchor_id="not_a_table_activity",
        anchor_fit="none",
        structure_emphasis={"not_a_structure": 9.0},
    )
    assert len(validate_profile(profile, kb)) == 6


# --- confidence ----------------------------------------------------------------------------------


def _agreement(share: float, max_range: int = 0) -> SampleAgreement:
    return SampleAgreement(samples=3, cells=4, identical_share=share, max_range=max_range)


def test_confidence_constants() -> None:
    assert FIT_FACTOR == {"exact": 0.9, "close": 0.75, "none": 0.5}
    assert EVIDENCE_CONFIDENCE == {
        "published_exact": 0.6,
        "analogy": 0.4,
        "resistance_rule": 0.3,
        "expert": 0.3,
    }
    assert UNVERIFIED_EVIDENCE_CAP == 0.4
    assert AGREEMENT_FLOOR == 0.6


@pytest.mark.parametrize(
    ("share", "extra", "expected"),
    [
        (1.0, False, 1.0),
        (0.0, False, 0.6),
        (0.5, False, 0.8),
        (0.25, False, 0.7),
        (1.0, True, 0.8),
        (0.0, True, 0.48),
        (0.5, True, 0.64),
    ],
)
def test_agreement_factor(share: float, extra: bool, expected: float) -> None:
    assert agreement_factor(_agreement(share), extra_samples_taken=extra) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("clamps", "expected"),
    [(0, 1.0), (1, 0.8), (2, 0.64), (3, 0.512), (7, 0.8**7), (8, 0.2), (50, 0.2)],
)
def test_clamp_factor(clamps: int, expected: float) -> None:
    assert clamp_factor(clamps) == pytest.approx(expected)
    assert clamp_factor(clamps) >= CLAMP_PENALTY_FLOOR


@pytest.mark.parametrize(
    ("fit", "share", "extra", "clamps", "expected"),
    [
        ("exact", 1.0, False, 0, 0.9),
        ("close", 1.0, False, 0, 0.75),
        ("none", 1.0, False, 0, 0.5),
        ("close", 0.5, True, 1, 0.75 * 0.8 * 0.8 * 0.8),
        ("exact", 0.0, False, 2, 0.9 * 0.6 * 0.64),
        ("none", 0.0, True, 100, 0.5 * 0.6 * 0.8 * 0.2),
    ],
)
def test_profile_confidence(
    fit: str, share: float, extra: bool, clamps: int, expected: float
) -> None:
    value = profile_confidence(
        fit,  # type: ignore[arg-type]
        _agreement(share),
        extra_samples_taken=extra,
        clamps=clamps,
    )
    assert value == pytest.approx(expected)
    assert 0.0 <= value <= 1.0


def test_profile_confidence_falls_with_disagreement_extra_samples_and_clamps() -> None:
    best = profile_confidence("close", _agreement(1.0), extra_samples_taken=False, clamps=0)
    assert profile_confidence("close", _agreement(0.5), extra_samples_taken=False, clamps=0) < best
    assert profile_confidence("close", _agreement(1.0), extra_samples_taken=True, clamps=0) < best
    assert profile_confidence("close", _agreement(1.0), extra_samples_taken=False, clamps=1) < best
    assert profile_confidence("none", _agreement(1.0), extra_samples_taken=False, clamps=0) < best
    assert profile_confidence("exact", _agreement(1.0), extra_samples_taken=False, clamps=0) > best


def test_evidence_confidence_is_capped_at_the_analogy_level() -> None:
    assert evidence_confidence("published_exact") == 0.4
    assert evidence_confidence("analogy") == 0.4
    assert evidence_confidence("resistance_rule") == 0.3
    assert evidence_confidence("expert") == 0.3
    for rule in EVIDENCE_CONFIDENCE:
        assert evidence_confidence(rule) <= EVIDENCE_CONFIDENCE["analogy"]


@pytest.mark.parametrize(
    ("rule", "profile_factor", "activity", "defaulted", "expected"),
    [
        ("analogy", 0.9, 0.8, False, 0.4 * 0.9 * 0.8),
        ("analogy", 0.9, 0.8, True, 0.4 * 0.9 * 0.8 * 0.8),
        ("expert", 0.5, 1.0, False, 0.15),
        ("resistance_rule", 0.75, 0.6, True, 0.3 * 0.75 * 0.6 * 0.8),
        ("published_exact", 0.9, 1.0, False, 0.36),
        ("expert", 0.0, 1.0, False, 0.0),
        ("expert", 1.0, 0.0, False, 0.0),
    ],
)
def test_cell_confidence_exact_values(
    rule: str, profile_factor: float, activity: float, defaulted: bool, expected: float
) -> None:
    value = cell_confidence(
        rule,  # type: ignore[arg-type]
        profile_factor,
        activity,
        intensity_defaulted=defaulted,
        defaulted_penalty=0.8,
    )
    assert value == pytest.approx(expected)


def test_cell_confidence_penalty_only_applies_to_an_assumed_intensity() -> None:
    stated = cell_confidence("analogy", 0.9, 0.8, intensity_defaulted=False, defaulted_penalty=0.1)
    assumed = cell_confidence("analogy", 0.9, 0.8, intensity_defaulted=True, defaulted_penalty=0.1)
    assert stated == pytest.approx(0.288)
    assert assumed == pytest.approx(0.0288)


def test_cell_confidence_stays_inside_zero_and_one() -> None:
    assert (
        cell_confidence("analogy", 50.0, 1.0, intensity_defaulted=False, defaulted_penalty=0.8)
        == 1.0
    )
    assert (
        cell_confidence("analogy", -3.0, 1.0, intensity_defaulted=False, defaulted_penalty=0.8)
        == 0.0
    )
    # With factors inside their ranges no cell can exceed the analogy level.
    for rule in EVIDENCE_CONFIDENCE:
        best = cell_confidence(rule, 1.0, 1.0, intensity_defaulted=False, defaulted_penalty=0.8)
        assert best <= UNVERIFIED_EVIDENCE_CAP


# --- ranking -------------------------------------------------------------------------------------


def _ranks(totals: dict[str, float]) -> list[tuple[str, int]]:
    return [(item.region_id, item.rank) for item in rank_regions(totals)]


def test_rank_regions_orders_by_value_largest_first() -> None:
    ranked = rank_regions({"c": 1.0, "a": 10.0, "b": 5.0})
    assert [(item.region_id, item.value, item.rank) for item in ranked] == [
        ("a", 10.0, 1),
        ("b", 5.0, 2),
        ("c", 1.0, 3),
    ]


def test_rank_regions_within_ten_percent_share_a_rank() -> None:
    # b and c are within 10% of the group's top (10); d is not and takes its position, 4.
    assert _ranks({"a": 10.0, "b": 9.5, "c": 9.0, "d": 5.0}) == [
        ("a", 1),
        ("b", 1),
        ("c", 1),
        ("d", 4),
    ]


def test_rank_regions_ties_are_measured_against_the_top_of_the_group() -> None:
    # c (8.5) is within 10% of b (9.1) but not of the group's top a (10): a new group.
    # d (8.0) is within 10% of that new group's top (8.5).
    assert _ranks({"a": 10.0, "b": 9.1, "c": 8.5, "d": 8.0}) == [
        ("a", 1),
        ("b", 1),
        ("c", 3),
        ("d", 3),
    ]


def test_rank_regions_just_outside_ten_percent_is_a_new_rank() -> None:
    assert _ranks({"a": 10.0, "b": 8.99}) == [("a", 1), ("b", 2)]


def test_rank_regions_does_not_rank_zero() -> None:
    assert _ranks({"a": 4.0, "b": 0.0, "c": -1.0}) == [("a", 1)]
    assert rank_regions({}) == []
    assert rank_regions({"a": 0.0}) == []


def test_rank_regions_breaks_equal_values_by_id() -> None:
    assert _ranks({"zeta": 3.0, "alpha": 3.0, "mid": 3.0, "low": 1.0}) == [
        ("alpha", 1),
        ("mid", 1),
        ("zeta", 1),
        ("low", 4),
    ]


def test_rank_regions_does_not_depend_on_the_mapping_order() -> None:
    totals = {"a": 10.0, "b": 9.5, "c": 3.0, "d": 3.0, "e": 0.0}
    baseline = rank_regions(totals)
    for order in permutations(totals):
        assert rank_regions({key: totals[key] for key in order}) == baseline


# --- arithmetic ----------------------------------------------------------------------------------


@pytest.mark.parametrize("base_unit", ["minutes", "reps", "count"])
@pytest.mark.parametrize("scale_class", list(UNIT_SCALE_ORDER))
@pytest.mark.parametrize("intensity", list(Intensity))
@pytest.mark.parametrize("base_units", [1.0, 17.0, 37.5, 90.0])
def test_profile_values_are_the_engine_formula_exactly(
    kb: KnowledgeBase, base_unit: str, scale_class: str, intensity: Intensity, base_units: float
) -> None:
    load_type = first_load_type(kb)
    regions = regions_with_structures(kb)
    cells = {(regions[n], load_type): n + 1 for n in range(5)}
    profile = make_profile(cells, base_unit=base_unit, scale_class=scale_class)
    multiplier = regional.INTENSITY_MULTIPLIER[intensity]
    unit_scale = UNIT_SCALE[base_unit][scale_class]  # type: ignore[index]
    values = profile_values(profile, base_units, multiplier)
    assert list(values) == list(cells)
    for cell, level in cells.items():
        assert values[cell] == base_units * multiplier * unit_scale * (level / 5)


def test_profile_values_use_the_table_formula_for_a_table_entry(kb: KnowledgeBase) -> None:
    """D4, one scale: a profile holding a table activity's own levels and unit scale gives the
    numbers the regional engine gives for that activity."""
    entry = reference_activity(kb)
    levels = anchor_levels(kb, entry.id)
    profile = make_profile(levels).model_copy(update={"unit_scale": entry.unit_scale})
    values = profile_values(profile, 40.0, 1.3)
    for region, weights in entry.regions.items():
        for load_type, weight in weights.items():
            assert values[(region, load_type)] == pytest.approx(
                40.0 * 1.3 * entry.unit_scale * weight
            )


def test_profile_values_scale_linearly_with_the_dose(kb: KnowledgeBase) -> None:
    profile = make_profile(default_cells(kb))
    once = profile_values(profile, 30.0, 1.3)
    twice = profile_values(profile, 60.0, 1.3)
    assert {cell: 2 * value for cell, value in once.items()} == twice
    assert profile_values(profile, 0.0, 1.3) == dict.fromkeys(once, 0.0)
