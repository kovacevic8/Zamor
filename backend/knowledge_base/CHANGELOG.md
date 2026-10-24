# Knowledge base changelog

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
