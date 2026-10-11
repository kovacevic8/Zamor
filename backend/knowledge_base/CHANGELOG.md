# Knowledge base changelog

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
