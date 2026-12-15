# Knowledge base changelog

## 0.7.0 — body areas for the pain log
- New file `body_areas.yaml` (medical and biomechanics review 2026-12-04, package H): the 18
  body areas an athlete can log soreness, pain or a health problem against (`head`, `neck`,
  `shoulder`, `upper_arm`, `elbow`, `forearm`, `wrist`, `hand`, `chest`, `thoracic_spine`,
  `lumbosacral`, `abdomen`, `hip_groin`, `thigh`, `knee`, `lower_leg`, `ankle`, `foot`) with
  display names, and `region_to_area`: one area for each of the 21 load regions (`whole_body`
  has none), so entries logged against a region show under an area. Areas are not load
  regions: no estimate is computed for an area and no activity, pattern, weight or structure
  changed. Served by `GET /soreness/areas`.
- Strength dose on sets (package E, review section 4.1): the ten entries of
  `activities/strength.yaml` change `base_unit` from `reps` to `sets` and their `unit_scale` is
  multiplied by 10 (`back_squat`, `trap_bar_deadlift`, `romanian_deadlift`,
  `bulgarian_split_squat`, `pull_up`, `copenhagen_plank` 0.3 -> 3.0; `bench_press`,
  `overhead_press` 0.25 -> 2.5; `pallof_press` 0.1 -> 1.0; `nordic_curl` 0.5 -> 5.0). A set of
  ten gives the same estimate as before; a set of five now counts the same as a set of ten
  (it was half) and a set of twenty the same too (it was double): reps no longer enter the
  estimate. No region, weight or pattern changed. Expert estimate, not reviewed. No entry uses `reps` any
  more; the base unit stays valid for AI profiles. Used by engine 0.8.0 (LOAD_MODEL.md
  section 4).
- New file `sites.yaml` (package E, review sections 3.1 and 4.2): seven joint, tendon and bone
  sites (`shoulder_elbow`, `wrist`, `lower_back`, `hip_groin`, `knee`, `shin_foot`,
  `achilles_calf`) and, for each, which activity ids, movement patterns, kinds and sports feed
  which plain count (serves, sets, minutes, running distance, hard strength sets). **Expert-set,
  not reviewed by a sport scientist.** A site is not a load region: no estimate, level or
  share is computed for it and no count is a limit. Validated by the loader; read by engine
  0.8.0 (LOAD_MODEL.md section 15).

## 0.6.0 — structures: muscles, tendons, fascia and ligaments within each region
**Expert estimates, not yet reviewed by a sport scientist. No validated method exists for
splitting training load between the muscles of a region.** The shares and factors below are
relative; they are not forces or measurements, and nothing here is a medical claim. Owner
decision 2026-12-03 (docs/PROGRESS.md "Decisions"). Used by engine 0.6.0
(docs/LOAD_MODEL.md section 13).
- New file `structures.yaml`: 114 structures (ids, names, kinds and regions as in
  `tools/anatomy/structures.json`) in the 21 mapped regions, each with a `base_share`; the
  shares of one region sum to 1.0. `whole_body` has no structures.
  - Muscles (`share_basis: volume`): in proportion to `volume_cm3` (one side, measured from the
    anatomy model) over the part of the region that is not hand-set, rounded to 4 decimals.
  - Hand-set in steps of 0.1 (`share_basis: expert_estimate`, each with an evidence note): the
    five structures drawn by hand on the model, whose placeholder volume is not used
    (`latissimus_dorsi` 0.4, `rectus_abdominis` 0.4, `patellar_tendon` 0.4, `quadriceps_tendon`
    0.3, `plantar_fascia` 0.4); the other non-muscle structures (`iliotibial_band` 0.2,
    `long_plantar_ligament` 0.1, `achilles_tendon` 1.0); and `popliteus` 0.1, the one muscle of
    the mostly-tendon knee region.
- `movement_patterns.yaml`: 32 of the 33 patterns gain `structure_emphasis` (structure id ->
  0.5, 1.5 or 2.0; a structure not listed is 1.0) and a `structure_emphasis_evidence` note.
  `isometric_hold` has none. Every factor is `expert_estimate` from general functional anatomy;
  no study is cited. Pattern ids and names are unchanged (names are now quoted strings).
- No activity entry, region, load type or weight changed, so recomputing a stored estimate
  gives the same exposure values; stored estimates are stale through `kb_version` only.
- Loader: rejects an unknown region or structure id, a structure on `whole_body`, a mapped
  region without a structure, shares that do not sum to 1.0 per region, a volume-based share
  that is not a muscle or not in proportion to its volume, a hand-set share without a note, a
  factor outside {0.5, 1.5, 2.0} and a `structure_emphasis` without evidence.

## 0.5.0 — region coverage: neck, upper arm, hand, shin, foot
**Expert estimates of relative exposure, not yet reviewed by a sport scientist.** Every new weight
is `evidence.type: expert_estimate`; the sources below informed which structures each movement
involves, not the numbers. Nothing here is a medical claim or an injury prediction.
- New body regions (`body_regions.yaml`): `neck` "Neck", `upper_arm` "Upper arm (biceps and
  triceps)", `hand` "Hand and fingers", `shin` "Shin (tibialis anterior and tibia)", `foot` "Foot
  (incl. plantar fascia)". No existing id changed. `ankle_foot` keeps its id (stored estimates and
  soreness entries reference it); its display name changes from "Ankle and foot" to "Ankle".
  `forearm_wrist` keeps forearm and wrist; grip and finger work is now on `hand`.
- 71 of 80 activity entries changed (all files except `mobility.yaml`); each changed entry has a
  new evidence note that names the reason for every added region. Unchanged: `easy_bike`,
  `shoulder_band_routine`, `general_mobility`, `back_squat`, `bulgarian_split_squat`,
  `pallof_press`, `nordic_curl`, `copenhagen_plank`, `volleyball_passing_drill`.
- **Weights of existing regions are unchanged, except `ankle_foot` `impact`.** Weights are not
  normalised (README: relative demand per region), so a new region adds its own exposure and
  takes nothing from the others.
- **Ankle/foot split rule.** `ankle_foot` `joint` and `deceleration` weights stay on the ankle.
  `impact` is shared between `ankle_foot` and `foot` so the two sum to the old weight, the foot
  taking the larger part: 0.8 -> ankle 0.4 + foot 0.4; 0.6 -> ankle 0.2 + foot 0.4; 0.4 -> 0.2 +
  0.2. Exceptions: `golf_round` 0.2 (walking) and `soccer_shooting_drill` 0.4 (ball strike) move
  to `foot` whole, so `golf_round` no longer loads `ankle_foot`; `swim_kick_set` `ankle_foot`
  joint 0.6 -> 0.4 with `foot` muscular 0.2.
- New exposure by region (weights 0.2 to 1.0, same coarse steps):
  - `foot`: `impact` for running, court and field entries that had none on `ankle_foot`;
    `tendon` (plantar fascia at push-off and in hops) for running, sprinting and jump-heavy
    entries; `repetition` for soccer ball contacts. Tennis entries that had no `impact` weight
    before (side-to-side, rally, mini tennis, volley, return, point play, match) get their foot
    weight as `deceleration` (braking foot plants), so the set of tennis entries that respond
    to the surface modifier is the same as in 0.4.0.
  - `shin`: `impact` (tibial loading) and `muscular` (tibialis anterior) for running, sprinting,
    jumping, cutting and kicking entries.
  - `hand`: grip (`muscular`), `repetition`, finger `joint` and ball `impact` for racket, bat,
    club, ball-handling, throwing, volleyball and pulling/holding strength entries. Tennis
    entries carry no `impact` on `hand`, so the surface modifier (docs/LOAD_MODEL.md 7.3) still
    touches lower-limb regions only.
  - `upper_arm`: `muscular` and `repetition` (plus `tendon` for throwing and pitching) for
    serves, strokes, throws, swimming strokes, shooting, setting, spiking and press/pull lifts.
  - `neck`: swimming (breathing rotation, sighting, extension in butterfly and breaststroke),
    tennis serve and overhead, volleyball (looking up), golf (head position), soccer (heading),
    `overhead_press`.
- `dominant_side_share`: no value changed. `upper_arm` and `hand` join the upper-limb regions the
  split covers (`UPPER_LIMB_REGIONS`, engine 0.5.1, docs/LOAD_MODEL.md section 8), so a tennis
  entry's share now also applies to its upper-arm and hand exposure.
- Sources consulted (indirect support for which structures are involved; full list and caveats
  in docs/LOAD_MODEL.md section 12):
  - Region list: Bahr R. et al. (2020), IOC consensus statement on recording and reporting of
    epidemiological data on injury and illness in sport, Br J Sports Med 54(7):372-389 (body
    areas include neck, upper arm, forearm, wrist, hand, lower leg, ankle and foot).
  - Tennis arm and grip: Morris M. et al. (1989), Electromyographic analysis of elbow function in
    tennis players, Am J Sports Med 17(2):241-247.
  - Throwing and overhead sports: Escamilla R.F. & Andrews J.R. (2009), Shoulder muscle
    recruitment patterns and related biomechanics during upper extremity sports, Sports Med
    39(7):569-590; Rojas I.L. et al. (2009), Biceps activity during windmill softball pitching,
    Am J Sports Med 37(3):558-565.
  - Running, shin and foot: Meardon S.A. et al. (2021), Peak and per-step tibial bone stress
    during walking and running in female and male recreational runners, Am J Sports Med.
  - Kicking: Lees A. et al. (2010), The biomechanics of kicking in soccer: a review, J Sports Sci
    28(8):805-817.
  - Volleyball hand: Bere T. et al. (2015), Injury risk is low among world-class volleyball
    players: 4-year data from the FIVB Injury Surveillance System, Br J Sports Med
    49(17):1132-1137 (used only to decide that finger contacts belong on `hand`).
- Open questions for a sport scientist: whether the ankle/foot impact split should conserve the
  old weight (as here) or give the foot the full weight; whether `shin` `impact` is the right
  load type for tibial loading (bending from muscle forces, not only ground impact); neck weights
  for swimming strokes; hand `impact` for volleyball and catching; whether head and face,
  thoracic spine and abdomen need their own regions (not added, see docs/LOAD_MODEL.md 12.4).

## 0.4.0 — multi-sport coverage (Phase 7, task P7-1)
**Unvalidated expert estimates, not yet reviewed by a sport scientist.** No literature cited;
every new value is `evidence.type: expert_estimate`. Weights stay in coarse 0.2 steps.
- New activity files (each with a generic training-session entry, a match/game entry and the
  common drills): `activities/running.yaml` (7 entries: `running_training_session`,
  `running_race`, `tempo_run`, `long_run`, `strides`, `fartlek`, `treadmill_run`; the existing
  `easy_run`, `interval_run`, `hill_sprints`, `flat_sprints` stay in `conditioning.yaml`),
  `activities/soccer.yaml` (7), `activities/basketball.yaml` (8),
  `activities/baseball_softball.yaml` (8, incl. `softball_pitching` with `sport: softball`),
  `activities/swimming.yaml` (8), `activities/golf.yaml` (7), `activities/volleyball.yaml` (7).
- New movement patterns: `kicking`, `throwing`, `golf_swing`, `swim_stroke_freestyle`,
  `swim_stroke_backstroke`, `swim_stroke_butterfly_breast`, `swim_kick`.
- `dominant_side_share` is **not set** on any new entry: the loader only accepts it on tennis
  entries and the engine ignores it elsewhere (docs/LOAD_MODEL.md 8.2). Where an action is
  one-sided (throwing, pitching, volleyball serve/spike, basketball shot, golf swing) the intended
  share is written in the evidence note so it can be lifted once the engine supports other sports.
- Alias policy: words used by several sports (`scrimmage`, `passing drills`, `dribbling`,
  `serving`, `hitting`, `footwork`, `sets`) are not bare aliases; sport-prefixed forms are used.
  Bare `shooting` resolves to basketball; bare `finishing` to soccer; bare `run`/`race` to running.
- Open questions for a sport scientist: unit_scale for standing-heavy sports (baseball game 0.8,
  golf round 0.6); whether windmill pitching elbow demand should match overhand pitching; whether
  swim meet duration should be racing time only; position-specific profiles (goalkeeper, libero,
  catcher, pitcher) are not modelled.

## 0.3.0 — dominant_side_share literature review (Phase 5)
**Literature-informed, still expert estimates; not yet reviewed by a sport scientist.** No study
measures the dominant-side fraction of upper-limb load; values stay `evidence.type: expert_estimate`.
Indirect support cited in the notes: dominant-arm muscle and bone asymmetry in tennis players
(Sanchis-Moysi et al. 2010, Scand J Med Sci Sports; Sanchis-Moysi et al. 2012, PLoS One;
Kontulainen et al. 2002, J Bone Miner Res); two-handed backhands involve the non-dominant arm
(Genevois et al. 2015, J Sports Sci Med).
- `dominant_side_share` changes: `tennis_volley_drill` 0.85 -> 0.9 (volleys are almost always
  one-handed); `tennis_side_to_side_drill` 0.7 -> 0.75 (aligned with `tennis_groundstroke_rally`).
- Evidence notes extended with the indirect-evidence sentence (values unchanged):
  `tennis_serve_practice`, `tennis_groundstroke_rally`, `tennis_return_drill`.
- Open question: a per-athlete backhand type (one- vs two-handed) would change the share for
  groundstroke-heavy entries (a one-handed backhand sits nearer 0.9); the KB uses a single
  population value for now.

## 0.2.0 — tennis review and dominant_side_share (Phase 4)
**Expert estimates, not yet reviewed by a sport scientist.** No literature cited; every new value is
`evidence.type: expert_estimate`.
- `dominant_side_share` filled (new field, docs/LOAD_MODEL.md section 8): `tennis_serve_practice`
  0.9, `tennis_overhead_drill` 0.9, `tennis_volley_drill` 0.85, `tennis_point_play` 0.8,
  `tennis_match` 0.8, `tennis_groundstroke_rally` 0.75, `tennis_return_drill` 0.75,
  `tennis_mini_tennis` 0.75, `tennis_side_to_side_drill` 0.7. `tennis_footwork_drill`: none (no
  upper-limb region).
- New entries: `tennis_overhead_drill` (overheads/smashes, minutes-based so overheads are not
  counted as serves), `tennis_mini_tennis` (mini tennis / warm-up rally, low demand).
- Weight changes: `tennis_return_drill` + calves {muscular 0.4, tendon 0.4} and elbow
  {repetition 0.4}; `tennis_point_play` + elbow {repetition 0.4} and lumbar {rotational 0.4};
  `tennis_match` + lumbar {rotational 0.4}.
- Aliases added: `tennis_serve_practice`, `tennis_side_to_side_drill`, `tennis_groundstroke_rally`
  (incl. "baseline", "crosscourts", "forehands", "backhands"), `tennis_volley_drill`,
  `tennis_return_drill`, `tennis_point_play` (incl. "practice match", "practice sets", "live
  balls"), `tennis_match` (incl. "matches", "singles"), `tennis_footwork_drill`. "sets" deliberately
  not added (ambiguous with strength sets).

## 0.1.0 — initial seed
- Seed body regions, load types, movement patterns.
- Seed tennis, strength, conditioning and mobility activities.
- All weights are coarse expert estimates (`evidence.type: expert_estimate`) pending review by a
  qualified sport scientist. None are validated measurements.
