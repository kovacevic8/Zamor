"""Phase 7 edge cases around the multi-sport pieces (KB 0.4.0 + the athlete sport model).

Complements `tests/test_multisport.py` (sport enum, capabilities per sport, signup / profile
validation, migration 0020) without repeating it. Covered here:

- KB 0.4.0 alias resolution for bare words the CHANGELOG assigns to one sport (`shooting` ->
  basketball, `swim` -> swimming, `round` -> golf, `bullpen` -> baseball), via the loader's alias
  index, plus the words the alias policy deliberately keeps out of the bare index.
- Running entries spread across `conditioning.yaml` and `running.yaml` all resolve to
  `sport: running` entries of the same KB.
- The seven new movement patterns exist and are each used by at least one activity.
- `capabilities_for` with tennis as a secondary sport in awkward positions (last of five, repeated,
  given as a one-shot iterator).
- A non-tennis athlete saving a session that contains tennis activities still gets a load estimate
  (session-RPE load, regional exposures, surface factors) and the weekly view counts it; a
  non-tennis session gets estimates with no tennis-only fields (surface, share, serves).
"""

from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from app.core.sport_capabilities import athlete_sports, capabilities_for
from app.knowledge.loader import DEFAULT_KB_DIR
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.schemas.common import Sport
from tests.conftest import (
    api_create_session,
    api_explain,
    api_weekly,
    make_activity,
    make_client,
    signup,
)

MONDAY = "2026-10-05"
PROFILE_URL = "/api/v1/auth/profile"
ALL_TRUE = dict.fromkeys(
    ("matches", "tournaments", "equipment", "surface", "serve_counts", "asymmetry"), True
)

SERVES_100 = make_activity(
    name_raw="serves",
    canonical_id="tennis_serve_practice",
    duration_min=None,
    count=100,
    count_unit="serves",
    intensity="moderate",
)
RALLY_30 = make_activity(
    name_raw="crosscourts",
    canonical_id="tennis_groundstroke_rally",
    duration_min=30,
    intensity="moderate",
)
SHOOTING_40 = make_activity(
    name_raw="shooting",
    canonical_id="basketball_shooting_drill",
    kind="sport_drill",
    duration_min=40,
    intensity="moderate",
)
EASY_RUN_30 = make_activity(
    name_raw="easy run",
    canonical_id="easy_run",
    kind="conditioning",
    duration_min=30,
    intensity="low",
)


def _ok(res: Any, status: int = 200) -> dict[str, Any]:
    assert res.status_code == status, res.text
    body: dict[str, Any] = res.json()
    return body


def _yaml_ids(file_name: str) -> list[str]:
    raw = yaml.safe_load((DEFAULT_KB_DIR / "activities" / file_name).read_text(encoding="utf-8"))
    return [str(entry["id"]) for entry in raw["activities"]]


# === KB 0.4.0: alias resolution ==============================================================


def test_kb_version_is_0_6_0_and_keeps_the_phase7_sport_files(kb: KnowledgeBase) -> None:
    """The files are the ones the CHANGELOG 0.4.0 entry lists (the bump this suite exercises);
    KB 0.5.0 (region coverage) added regions to their entries and kept every file and id;
    KB 0.6.0 (structures) added `structures.yaml` and changed no activity file; KB 0.7.0 added
    `body_areas.yaml` and `sites.yaml` and moved the strength entries to sets (same files and
    ids)."""
    assert kb.version == "0.7.0"
    files = {p.name for p in (DEFAULT_KB_DIR / "activities").glob("*.yaml")}
    assert {
        "running.yaml",
        "soccer.yaml",
        "basketball.yaml",
        "baseball_softball.yaml",
        "swimming.yaml",
        "golf.yaml",
        "volleyball.yaml",
    } <= files


@pytest.mark.parametrize(
    ("word", "canonical_id", "sport"),
    [
        ("shooting", "basketball_shooting_drill", Sport.BASKETBALL),
        ("swim", "swim_training_session", Sport.SWIMMING),
        ("round", "golf_round", Sport.GOLF),
        ("bullpen", "baseball_pitching_bullpen", Sport.BASEBALL),
        ("finishing", "soccer_shooting_drill", Sport.SOCCER),  # CHANGELOG: bare -> soccer
        ("run", "running_training_session", Sport.RUNNING),
        ("race", "running_race", Sport.RUNNING),
        ("windmill", "softball_pitching", Sport.SOFTBALL),
    ],
)
def test_bare_word_aliases_resolve_to_the_sport_the_changelog_assigns(
    kb: KnowledgeBase, word: str, canonical_id: str, sport: Sport
) -> None:
    definition = kb.resolve(word)
    assert definition is not None, word
    assert definition.id == canonical_id
    assert definition.sport is sport
    # the same lookup through the raw index, with the case / whitespace noise a parser might emit
    for noisy in (word.upper(), f"  {word} ", word.title()):
        resolved = kb.resolve(noisy)
        assert resolved is not None and resolved.id == canonical_id, noisy


@pytest.mark.parametrize("ambiguous", ["scrimmage", "passing drills", "dribbling", "sets"])
def test_words_shared_by_several_sports_are_not_bare_aliases(
    kb: KnowledgeBase, ambiguous: str
) -> None:
    """CHANGELOG 0.4.0 alias policy: these stay sport-prefixed so no sport silently wins."""
    assert kb.resolve(ambiguous) is None, ambiguous


@pytest.mark.parametrize(
    ("word", "tennis_id"),
    [
        ("serving", "tennis_serve_practice"),
        ("hitting", "tennis_groundstroke_rally"),
        ("footwork", "tennis_footwork_drill"),
    ],
)
def test_pre_0_4_0_bare_tennis_aliases_were_not_taken_over_by_a_new_sport(
    kb: KnowledgeBase, word: str, tennis_id: str
) -> None:
    """`serving`, `hitting` and `footwork` have been bare tennis aliases since KB 0.2.0. The 0.4.0
    policy lists them as shared words, meaning the new sport files use prefixed forms only; the
    tennis entries keep the bare word (the loader would reject a collision anyway)."""
    definition = kb.resolve(word)
    assert definition is not None, word
    assert definition.id == tennis_id and definition.sport is Sport.TENNIS
    prefixed = [
        a.id
        for a in kb.activities.values()
        if a.sport is not Sport.TENNIS and any(word in alias.lower() for alias in a.aliases)
    ]
    assert prefixed, f"expected at least one sport-prefixed '{word}' alias on a non-tennis entry"


def test_every_alias_maps_to_an_existing_activity_of_a_known_sport(kb: KnowledgeBase) -> None:
    for alias, activity_id in kb.alias_index.items():
        assert alias == alias.strip().lower(), alias
        definition = kb.activities.get(activity_id)
        assert definition is not None, (alias, activity_id)
        assert isinstance(definition.sport, Sport)
    sports_in_kb = {a.sport for a in kb.activities.values()}
    assert {
        Sport.TENNIS,
        Sport.RUNNING,
        Sport.STRENGTH,
        Sport.SOCCER,
        Sport.BASKETBALL,
        Sport.BASEBALL,
        Sport.SOFTBALL,
        Sport.SWIMMING,
        Sport.GOLF,
        Sport.VOLLEYBALL,
    } <= sports_in_kb


# === KB 0.4.0: running split over two files ==================================================


def test_running_entries_in_conditioning_and_running_files_all_resolve(kb: KnowledgeBase) -> None:
    conditioning_running = ["easy_run", "interval_run", "hill_sprints", "flat_sprints"]
    running_file = [
        "running_training_session",
        "running_race",
        "tempo_run",
        "long_run",
        "strides",
        "fartlek",
        "treadmill_run",
    ]
    # they really are spread across the two files (the CHANGELOG says so; keep it true)
    assert set(conditioning_running) <= set(_yaml_ids("conditioning.yaml"))
    assert _yaml_ids("running.yaml") == running_file
    assert not set(conditioning_running) & set(_yaml_ids("running.yaml"))

    for activity_id in [*conditioning_running, *running_file]:
        definition = kb.activities.get(activity_id)
        assert definition is not None, activity_id
        assert definition.sport is Sport.RUNNING, activity_id
        # the id-with-spaces and the display name are aliases by construction
        for text in (activity_id.replace("_", " "), definition.name):
            resolved = kb.resolve(text)
            assert resolved is not None and resolved.id == activity_id, text

    running_ids = sorted(a.id for a in kb.activities.values() if a.sport is Sport.RUNNING)
    assert running_ids == sorted([*conditioning_running, *running_file])


@pytest.mark.parametrize(
    ("text", "canonical_id"),
    [("easy run", "easy_run"), ("tempo", "tempo_run"), ("long run", "long_run")],
)
def test_run_type_words_resolve_across_the_two_files(
    kb: KnowledgeBase, text: str, canonical_id: str
) -> None:
    definition = kb.resolve(text)
    assert definition is not None, text
    assert definition.id == canonical_id


# === KB 0.4.0: movement patterns =============================================================


def test_the_seven_new_movement_patterns_exist_and_are_used(kb: KnowledgeBase) -> None:
    new_patterns = {
        "kicking",
        "throwing",
        "golf_swing",
        "swim_stroke_freestyle",
        "swim_stroke_backstroke",
        "swim_stroke_butterfly_breast",
        "swim_kick",
    }
    assert new_patterns <= set(kb.movement_patterns)
    used = {p for a in kb.activities.values() for p in a.movement_patterns}
    assert new_patterns <= used, new_patterns - used
    assert used <= set(kb.movement_patterns)  # the loader enforces this; keep it visible


def test_no_non_tennis_entry_carries_a_dominant_side_share_in_0_4_0(kb: KnowledgeBase) -> None:
    """CHANGELOG 0.4.0: one-sided actions record the intended share in the evidence note only."""
    offenders = [
        a.id
        for a in kb.activities.values()
        if a.sport is not Sport.TENNIS and a.dominant_side_share is not None
    ]
    assert offenders == []
    for activity_id in ("basketball_shooting_drill", "baseball_pitching_bullpen", "golf_round"):
        definition = kb.activities[activity_id]
        assert definition.dominant_side_share is None
        assert definition.evidence and definition.evidence[0].type == "expert_estimate"


# === capabilities_for: secondary tennis in awkward positions ==================================


def test_tennis_last_in_a_full_secondary_list_still_grants_capabilities() -> None:
    sports = athlete_sports(
        Sport.RUNNING, [Sport.STRENGTH, Sport.SOCCER, Sport.SWIMMING, Sport.GOLF, Sport.TENNIS]
    )
    assert len(sports) == 6 and sports[-1] is Sport.TENNIS
    assert capabilities_for(sports).model_dump() == ALL_TRUE


def test_capabilities_for_accepts_a_one_shot_iterator() -> None:
    """The signature says `Iterable`; a generator must not be iterated twice or skipped."""
    assert capabilities_for(s for s in [Sport.CYCLING, Sport.TENNIS]).model_dump() == ALL_TRUE
    assert capabilities_for(iter([Sport.TENNIS, Sport.TENNIS])).model_dump() == ALL_TRUE
    assert not any(capabilities_for(iter([Sport.CYCLING, Sport.OTHER])).model_dump().values())


def test_capabilities_are_the_same_whether_tennis_is_primary_or_secondary() -> None:
    as_primary = capabilities_for(athlete_sports(Sport.TENNIS, [Sport.GOLF]))
    as_secondary = capabilities_for(athlete_sports(Sport.GOLF, [Sport.TENNIS]))
    assert as_primary == as_secondary
    assert as_primary.model_dump() == ALL_TRUE


# === API: a non-tennis athlete logging tennis (and non-tennis) work ==========================


@pytest.fixture()
def hooper(fastapi_app: Any) -> Any:
    """A signed-in adult basketball player with no secondary sports (every capability false)."""
    with make_client(fastapi_app) as c:
        res = signup(
            c, email="hooper@example.com", display_name="Hooper", primary_sport="basketball"
        )
        assert res.status_code == 201, res.text
        assert res.json()["athlete"]["capabilities"] == dict.fromkeys(ALL_TRUE, False)
        yield c


def test_basketball_athlete_saving_tennis_activities_gets_a_full_estimate(
    hooper: TestClient, kb: KnowledgeBase
) -> None:
    """Capabilities gate the UI only; the load engine keys off the KB entry's sport, so tennis
    activities inside any athlete's session get surface factors, shares and serve counts."""
    created = api_create_session(
        hooper,
        session_date=MONDAY,
        duration_min=60,
        session_rpe=6,
        surface="clay",
        activities=[SERVES_100, RALLY_30],
    )
    detail = _ok(api_explain(hooper, created["id"]))
    estimate = detail["estimate"]
    assert estimate["session_rpe_load"] == 360  # 60 x 6, hand-computed
    assert estimate["stale"] is False
    assert estimate["kb_version"] == kb.version
    assert estimate["engine_version"] == ENGINE_VERSION
    assert estimate["confidence"] is not None and 0.0 < estimate["confidence"] <= 1.0
    regional = estimate["regional"]
    assert regional["unmapped"] == []
    assert regional["serve_count"] == 100
    assert regional["exposures"], "tennis activities must produce exposures for any athlete"
    assert all(e["value"] >= 0 for e in regional["exposures"])
    assert sum(regional["region_totals"].values()) == pytest.approx(
        sum(e["value"] for e in regional["exposures"])
    )
    for factors in regional["activity_factors"]:
        assert factors["surface"] == "clay"
        assert factors["surface_multipliers"] is not None
        expected_share = kb.activities[factors["canonical_id"]].dominant_side_share
        assert factors["dominant_side_share"] == expected_share

    body = _ok(api_weekly(hooper, MONDAY))
    assert body["stale_estimates"] == 0
    assert body["serves"]["total"] == 100
    assert [(s["session_id"], s["sport"], s["stale"]) for s in body["sessions"]] == [
        (created["id"], "tennis", False)
    ]


def test_basketball_athlete_with_handedness_gets_a_side_split_on_tennis_work(
    hooper: TestClient,
) -> None:
    _ok(hooper.patch(PROFILE_URL, json={"handedness": "left"}))
    created = api_create_session(
        hooper, session_date=MONDAY, duration_min=30, session_rpe=5, activities=[SERVES_100]
    )
    detail = _ok(api_explain(hooper, created["id"]))
    # KB 0.5.0 / engine 0.5.1: the serve also loads upper_arm and hand, which join the split
    assert sorted(detail["side_split"]) == [
        "elbow", "forearm_wrist", "hand", "shoulder", "upper_arm"
    ]  # fmt: skip
    assert detail["side_split"]["shoulder"]["dominant_side"] == "left"
    assert detail["side_split"]["shoulder"]["dominant_pct"] == pytest.approx(90.0)


def test_basketball_session_gets_estimates_without_tennis_only_fields(
    hooper: TestClient, kb: KnowledgeBase
) -> None:
    """A `sport: basketball` session with a 0.4.0 entry: load and exposures are computed, and the
    tennis-only factors are null even when a surface is given on the session."""
    _ok(hooper.patch(PROFILE_URL, json={"handedness": "right"}))
    created = api_create_session(
        hooper,
        session_date=MONDAY,
        sport="basketball",
        duration_min=40,
        session_rpe=7,
        surface="hard",  # a basketball court; the tennis modifier must not apply
        activities=[SHOOTING_40],
        original_text="40 min shooting",
    )
    detail = _ok(api_explain(hooper, created["id"]))
    estimate = detail["estimate"]
    assert estimate["session_rpe_load"] == 280
    regional = estimate["regional"]
    assert regional["unmapped"] == []
    assert regional["serve_count"] == 0
    (factors,) = regional["activity_factors"]
    assert factors["canonical_id"] == "basketball_shooting_drill"
    assert factors["surface"] is None and factors["surface_multipliers"] is None
    assert factors["dominant_side_share"] is None
    # 40 min x 1.0 (moderate) x 0.6 unit_scale; shoulder repetition weight 0.6
    definition = kb.activities["basketball_shooting_drill"]
    assert factors["scaled_units"] == pytest.approx(40 * 1.0 * definition.unit_scale)
    shoulder_rep = [
        e
        for e in regional["exposures"]
        if e["region_id"] == "shoulder" and e["load_type"] == "repetition"
    ]
    assert len(shoulder_rep) == 1
    assert shoulder_rep[0]["value"] == pytest.approx(factors["scaled_units"] * 0.6)
    assert detail["side_split"] == {}  # no tennis upper-limb share -> nothing to split

    body = _ok(api_weekly(hooper, MONDAY))
    assert body["serves"]["total"] == 0 and body["serves"]["confidence"] is None
    regions = {r["region_id"]: r for r in body["regions"]}
    assert regions["shoulder"]["side_split"] is None


def test_mixed_week_of_a_runner_with_secondary_tennis_sums_both_sports(fastapi_app: Any) -> None:
    with make_client(fastapi_app) as runner:
        res = signup(
            runner,
            email="runner@example.com",
            display_name="Runner",
            primary_sport="running",
            secondary_sports=["tennis"],
        )
        assert res.status_code == 201, res.text
        assert res.json()["athlete"]["capabilities"] == ALL_TRUE
        run = api_create_session(
            runner,
            session_date=MONDAY,
            sport="running",
            duration_min=30,
            session_rpe=4,
            activities=[EASY_RUN_30],
            original_text="30 min easy run",
        )
        tennis = api_create_session(
            runner,
            session_date="2026-10-06",
            duration_min=60,
            session_rpe=6,
            activities=[RALLY_30, SERVES_100],
        )
        body = _ok(api_weekly(runner, MONDAY))
        assert body["stale_estimates"] == 0
        refs = {s["session_id"]: s for s in body["sessions"]}
        assert set(refs) == {run["id"], tennis["id"]}
        assert refs[run["id"]]["sport"] == "running"
        assert refs[tennis["id"]]["sport"] == "tennis"
        assert {k: v["session_rpe_load"] for k, v in refs.items()} == {
            run["id"]: 120,
            tennis["id"]: 360,
        }
        assert body["total_session_rpe_load"] == 480
        assert body["serves"]["total"] == 100
        regions = {r["region_id"]: r for r in body["regions"]}
        # the run loads the calves; it carries no shoulder repetition, the tennis does
        assert regions["calves"]["total"] > 0
        assert regions["shoulder"]["total"] > 0
        for session_id in (run["id"], tennis["id"]):
            assert _ok(api_explain(runner, session_id))["estimate"]["regional"]["unmapped"] == []


def test_unknown_0_4_0_looking_id_is_reported_not_guessed(hooper: TestClient) -> None:
    """A canonical_id that looks like a Phase 7 entry but does not exist is `unknown_id`, never
    silently mapped to a neighbour (`basketball_shooting_drill` exists; this one does not)."""
    created = api_create_session(
        hooper,
        session_date=MONDAY,
        sport="basketball",
        duration_min=30,
        session_rpe=5,
        activities=[
            make_activity(
                name_raw="shootaround",
                canonical_id="basketball_shootaround",
                kind="sport_drill",
                duration_min=30,
                intensity="moderate",
            )
        ],
        original_text="30 min shootaround",
    )
    detail = _ok(api_explain(hooper, created["id"]))
    regional = detail["estimate"]["regional"]
    assert regional["exposures"] == [] and regional["activity_factors"] == []
    assert [u["reason_code"] for u in regional["unmapped"]] == ["unknown_id"]
    assert detail["estimate"]["session_rpe_load"] == 150  # session load never depends on the KB


def test_kb_dir_constant_points_at_the_shipped_knowledge_base() -> None:
    assert isinstance(DEFAULT_KB_DIR, Path)
    assert (DEFAULT_KB_DIR / "version.yaml").is_file()
    assert (DEFAULT_KB_DIR / "activities" / "running.yaml").is_file()


# === Vocabulary: ambiguous sport words are reserved for exactly the athletes they would claim ====


def test_football_is_reserved_for_a_soccer_athlete_but_saveable_for_a_tennis_athlete(
    fastapi_app: Any,
) -> None:
    """`upsert` must use the same sport list as the parse path: for a soccer athlete
    "the usual football session" would be claimed by the repeat path at parse time, so saving
    it as a phrase is a 422 `reserved_phrase`. For a tennis athlete the word is not a sport
    word, so the phrase is an ordinary vocabulary entry."""
    from tests.conftest import api_upsert_vocabulary

    with make_client(fastapi_app) as soccer:
        assert (
            signup(
                soccer, email="keeper@example.com", display_name="Keeper", primary_sport="soccer"
            ).status_code
            == 201
        )
        res = api_upsert_vocabulary(soccer, "the usual football session", "soccer_training_session")
        assert res.status_code == 422, res.text
        assert res.json()["detail"]["code"] == "reserved_phrase"
    with make_client(fastapi_app) as tennis:
        assert (
            signup(
                tennis, email="server@example.com", display_name="Server", primary_sport="tennis"
            ).status_code
            == 201
        )
        res = api_upsert_vocabulary(tennis, "the usual football session", "soccer_training_session")
        assert res.status_code == 201, res.text
