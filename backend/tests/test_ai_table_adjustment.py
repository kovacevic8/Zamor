"""Policy `always` in the pure engine (docs/LOAD_MODEL.md section 14.16): a stored AI profile
applied to an activity the knowledge base knows moves levels by at most one and nothing else."""

import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine.ai_profile import check_sample
from app.load_engine.regional import compute_regional_exposure
from app.schemas.ai_estimate import EstimatorSample
from app.schemas.common import Sport
from app.schemas.parsed_session import ParsedSession
from tests.ai_estimator_helpers import attach, make_dose, make_payload, make_profile
from tests.conftest import make_activity, make_session

TABLE_ID = "tennis_side_to_side_drill"


def table_levels(kb: KnowledgeBase, activity_id: str = TABLE_ID) -> dict[tuple[str, str], int]:
    return {
        (region, load_type): round(weight * 5)
        for region, weights in kb.activities[activity_id].regions.items()
        for load_type, weight in weights.items()
    }


def session(**overrides: object) -> ParsedSession:
    return ParsedSession.model_validate(make_session([make_activity()], **overrides))


def exposures(result: object) -> dict[tuple[str, str], float]:
    return {(e.region_id, e.load_type): e.value for e in result.exposures}  # type: ignore[attr-defined]


def profile_for(kb: KnowledgeBase, levels: dict[tuple[str, str], int], **kwargs: object):  # type: ignore[no-untyped-def]
    return attach(
        make_profile(
            {cell: level for cell, level in levels.items() if level > 0},
            anchor_id=kwargs.pop("anchor_id", TABLE_ID),  # type: ignore[arg-type]
            anchor_fit=kwargs.pop("anchor_fit", "exact"),  # type: ignore[arg-type]
            **kwargs,  # type: ignore[arg-type]
        ),
        profile_confidence=0.5,
    )


def test_a_confirming_profile_gives_the_table_result_exactly(kb: KnowledgeBase) -> None:
    plain = compute_regional_exposure(session(), kb)
    checked = compute_regional_exposure(
        session(), kb, ai_profiles={0: profile_for(kb, table_levels(kb))}
    )
    assert checked.exposures == plain.exposures
    assert checked.region_totals == plain.region_totals
    [factors] = checked.activity_factors
    assert factors.ai_adjustment is not None
    assert factors.ai_adjustment.changed == []
    assert factors.confidence == plain.activity_factors[0].confidence
    assert checked.ai_estimates == []
    assert checked.unmapped == []


def test_one_level_up_and_one_down_move_only_those_cells(kb: KnowledgeBase) -> None:
    levels = table_levels(kb)
    cells = sorted(cell for cell, level in levels.items() if 2 <= level <= 4)
    up, down = cells[0], cells[1]
    moved = {**levels, up: levels[up] + 1, down: levels[down] - 1}
    plain = compute_regional_exposure(session(), kb)
    result = compute_regional_exposure(session(), kb, ai_profiles={0: profile_for(kb, moved)})
    before, after = exposures(plain), exposures(result)
    scaled = plain.activity_factors[0].scaled_units
    assert after[up] == pytest.approx(scaled * (levels[up] + 1) / 5)
    assert after[down] == pytest.approx(scaled * (levels[down] - 1) / 5)
    assert {c: v for c, v in after.items() if c not in (up, down)} == {
        c: v for c, v in before.items() if c not in (up, down)
    }
    [factors] = result.activity_factors
    assert factors.ai_adjustment is not None
    assert {
        (c.region_id, c.load_type): (c.table_level, c.level) for c in factors.ai_adjustment.changed
    } == {
        up: (levels[up], levels[up] + 1),
        down: (levels[down], levels[down] - 1),
    }
    assert factors.scaled_units == scaled
    assert factors.unit_scale == plain.activity_factors[0].unit_scale
    assert factors.confidence == pytest.approx(plain.activity_factors[0].confidence * 0.5)
    for contribution in (c for e in result.exposures for c in e.contributions):
        assert contribution.canonical_id == TABLE_ID
        assert contribution.provenance == "table"


def test_a_stored_level_outside_the_bound_keeps_the_table_weight(kb: KnowledgeBase) -> None:
    levels = table_levels(kb)
    cell = next(cell for cell, level in sorted(levels.items()) if level >= 3)
    result = compute_regional_exposure(
        session(), kb, ai_profiles={0: profile_for(kb, {**levels, cell: levels[cell] - 2})}
    )
    plain = compute_regional_exposure(session(), kb)
    assert exposures(result) == exposures(plain)
    assert result.activity_factors[0].ai_adjustment is not None
    assert result.activity_factors[0].ai_adjustment.changed == []


def test_a_cell_left_out_drops_only_a_level_one_cell(kb: KnowledgeBase) -> None:
    levels = table_levels(kb)
    low = [cell for cell, level in levels.items() if level == 1]
    high = next(cell for cell, level in sorted(levels.items()) if level >= 2)
    kept = {cell: level for cell, level in levels.items() if cell != high and cell not in low}
    result = compute_regional_exposure(session(), kb, ai_profiles={0: profile_for(kb, kept)})
    after = exposures(result)
    assert high in after  # two or more levels from 0: the table's weight stays
    for cell in low:
        assert cell not in after


def test_an_added_cell_enters_at_level_one(kb: KnowledgeBase) -> None:
    levels = table_levels(kb)
    region = next(r for r in kb.body_regions if all(c[0] != r for c in levels))
    load_type = next(iter(kb.load_types))
    result = compute_regional_exposure(
        session(), kb, ai_profiles={0: profile_for(kb, {**levels, (region, load_type): 1})}
    )
    scaled = result.activity_factors[0].scaled_units
    assert exposures(result)[(region, load_type)] == pytest.approx(scaled * 0.2)


@pytest.mark.parametrize(
    "kwargs",
    [{"anchor_id": "tennis_match"}, {"anchor_fit": "close"}, {"base_unit": "count"}],
)
def test_a_profile_about_something_else_is_not_applied(
    kb: KnowledgeBase, kwargs: dict[str, object]
) -> None:
    levels = table_levels(kb)
    cell = next(cell for cell, level in sorted(levels.items()) if level <= 4)
    attached = profile_for(kb, {**levels, cell: levels[cell] + 1}, **kwargs)
    result = compute_regional_exposure(session(), kb, ai_profiles={0: attached})
    assert result.exposures == compute_regional_exposure(session(), kb).exposures
    assert result.activity_factors[0].ai_adjustment is None


def test_surface_modifier_still_applies_to_an_adjusted_tennis_activity(kb: KnowledgeBase) -> None:
    entry = next(
        definition
        for definition in kb.activities.values()
        if definition.sport is Sport.TENNIS
        and definition.base_unit == "minutes"
        and any(0 < w.get("impact", 0) < 1 for w in definition.regions.values())
    )
    levels = table_levels(kb, entry.id)
    impact = next(c for c in sorted(levels) if c[1] == "impact" and levels[c] <= 4)
    attached = profile_for(kb, {**levels, impact: levels[impact] + 1}, anchor_id=entry.id)

    def run(surface: str) -> dict[tuple[str, str], float]:
        parsed = ParsedSession.model_validate(
            make_session(
                [make_activity(canonical_id=entry.id, kind=entry.kind.value)], surface=surface
            )
        )
        result = compute_regional_exposure(parsed, kb, ai_profiles={0: attached})
        assert result.activity_factors[0].ai_adjustment is not None
        assert result.activity_factors[0].ai_adjustment.changed
        return exposures(result)

    assert run("clay")[impact] == pytest.approx(run("hard")[impact] * 0.9)


def test_required_anchor_forces_the_reference_and_rejects_a_refusal(kb: KnowledgeBase) -> None:
    levels = table_levels(kb)
    dose = make_dose()
    answer = EstimatorSample.model_validate(make_payload(levels, dose=dose))
    result = check_sample(answer, kb, dose, required_anchor=TABLE_ID)
    assert result.valid
    assert (result.anchor_id, result.anchor_fit) == (TABLE_ID, "exact")
    assert [e.code for e in result.events if e.check == "anchor"] == ["anchor_forced"]
    assert {cell: level for cell, (level, _) in result.cells.items()} == levels

    refusal = answer.model_copy(update={"cannot_estimate": True})
    refused = check_sample(refusal, kb, dose, required_anchor=TABLE_ID)
    assert not refused.valid
    assert refused.failure == "refused_table_activity"
    # Without a required anchor a refusal is still a valid answer.
    assert check_sample(refusal, kb, dose).cannot_estimate
