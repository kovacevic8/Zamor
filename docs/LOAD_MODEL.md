# Load model

All outputs are **relative estimates in arbitrary units (AU)**. They describe training exposure;
they are not forces, tissue stress, or injury-risk scores. Every stored estimate records
`kb_version` and `engine_version`.

## 1. Session-RPE load
`load = duration_min x session_rpe` (CR-10 scale). Foster C. et al. (2001), "A new approach to
monitoring exercise training", J Strength Cond Res. Implemented in `load_engine/session_rpe.py`.
Null when duration or session RPE is missing. Its confidence (`session_rpe_confidence`, engine
0.3.2) is the parse's `overall_confidence` when both inputs are present; see section 6.3.

## 2. Rolling averages (EWMA)
`lambda = 2 / (N + 1)`; `EWMA_t = load_t x lambda + (1 - lambda) x EWMA_{t-1}`, seeded with day 0.
N = 7 (acute) and 28 (chronic) by default. Williams S. et al. (2017), Br J Sports Med, on EWMA for
acute:chronic workload.

**Engine 0.8.0: the average advances only on days that are fed** (`ewma_skipping`,
`load_engine/rolling.py`). A fed day applies the update above; the first fed day is the seed; a
day that is not fed leaves the average exactly where it was (no decay, no 0). It equals the
formula applied to the fed values alone. Which days are fed is section 6.6. Until 0.8.0 the
series was gap-free and every day without a session counted as 0 (`ewma`, kept for reference).

**We do not present an acute:chronic ratio as an injury-risk indicator.** The ACWR's predictive
validity is disputed (e.g. Impellizzeri F.M. et al., 2020–2021 critiques). Comparisons are shown as
"this week vs your 4-week average" descriptors only.

## 3. Monotony and strain
Monotony = mean daily load / SD of daily load over 7 days (population SD); undefined (null) when
SD = 0. Strain = weekly total x monotony. Foster C. (1998), "Monitoring training in athletes with
reference to overtraining syndrome", Med Sci Sports Exerc.

## 4. Regional exposure (v0)
For each activity with a known `canonical_id` (an activity the knowledge base does not know
gets no exposure here; under `AI_ESTIMATE_POLICY=unmatched` or `always` it may get one from a
stored AI profile with the same formula, section 14; under `always` the weights below may
also be moved by one level by a stored profile, section 14.16):
```
base_units  = duration_min | sets | sets x reps | count     (per the KB entry's base_unit)
scaled      = base_units x intensity_multiplier x unit_scale
exposure    = scaled x weight[region][load_type]
confidence  = activity.confidence x mapping_factor x (0.8 if intensity defaulted)
```
**Base unit `sets` (engine 0.8.0, KB 0.7.0).** Every strength entry of the knowledge base is
measured in sets: `base_units = sets`, and reps and kilograms do not enter the estimate. Their
`unit_scale` is the earlier per-rep scale x 10, so a set of ten gives exactly the earlier value
(3 x 10 squats: 3 x 3.0 = 9.0, was 30 x 0.3 = 9.0), a set of five now counts the same as a set
of ten (4 x 5: 12.0, was 6.0) and so does a set of twenty. Reason: the number of sets taken
near effort describes strength work better than total reps, and counting reps made high-rep
warm-up sets look larger than heavy sets (docs/research/medical-biomechanics-review.md 4.1).
The intensity multiplier is unchanged. Expert choice, not validated. `sets x reps` (`reps`)
stays a valid base unit for an AI profile of an activity the table does not know (section
14.3); no table entry uses it. What the athlete lifted is reported separately, in kilograms,
as volume load (section 16) and never becomes AU. Stored estimates of strength sessions
computed before 0.8.0 are stale by the rule of section 6.1 and change on Recompute unless every
set had ten reps.
From engine 0.3.0, a tennis entry in a session with a `surface` also multiplies by the per-load-type
surface multiplier of section 7 (`exposure = scaled x surface_multiplier x weight`).
Intensity source priority: activity intensity > activity RPE > session RPE > default moderate.
RPE bands: <=2 very_low, <=4 low, <=6 moderate, <=8 high, >8 very_high.
Multipliers: very_low 0.5, low 0.75, moderate 1.0, high 1.3, very_high 1.6.
Mapping factors: low 0.5, moderate 0.75, high 0.9.
Aggregation: sum per (region, load_type); confidence is the value-weighted mean; contributions
are kept per activity so the UI can answer "why is this high?".

**Status:** multipliers, unit scales and weights are expert placeholders. They are internally
consistent and testable, not validated. Calibration plan: (1) sport-scientist review of tennis
entries; (2) compare against next-day regional soreness reports (Phase 3) and wearable data
(Phase 6); (3) per-athlete calibration factors. Any change here must update this doc and bump
`engine_version` or the KB version.

## 5. Not yet modeled
`load_kg` relative to strength level, heat and weather (Phase 4 records weather as athlete-entered
context only, never as a load modifier). Surface effects and the dominant/non-dominant split are
specified in sections 7 and 8 (engine 0.3.0).

## 6. Weekly aggregation (Phase 2)
Implemented in `load_engine/aggregate.py` as pure functions over the stored per-session
estimates (`SessionLoadInput`: session id, date, sport, session-RPE load, regional result,
confidence, source, stale flag). The API loads an athlete's estimates and passes them in; the
engine never touches a database or a clock. All outputs are relative descriptors in AU with
`kb_version`, `engine_version`, `unit: "AU"`, `label: "Estimated"`, a confidence and a source
(section 6.3). **None of them is an injury-risk indicator**, and no acute:chronic ratio is
produced (see section 2).

### 6.1 Engine version
`ENGINE_VERSION = "0.8.0"` (`load_engine/__init__.py`). 0.2.0 marked the aggregation outputs and
`activity_factors` below; 0.2.1 adds the session references and the stable unmapped reason codes
of section 6.11 (an output-shape change: no formula or factor changed, and the v0 regional
formulas are unchanged); 0.2.2 adds `source` to the weekly summary and to every session
reference (section 6.3; again an output-shape change only: no formula or factor changed, so
recomputing a stale 0.2.1 row gives the same numbers); 0.2.3 adds the per-region daily totals
`by_day` of section 6.12 (again an output-shape change only: no formula or factor changed, so
recomputing a stale 0.2.2 row gives the same numbers); 0.2.4 adds the per-region comparison
descriptors `change_vs_previous_week_pct` and `change_vs_4_week_average_pct` of section 6.9
(again an output-shape change only: section 6.7's existing `change_pct` applied to the region
totals, no formula or factor changed, so a stale 0.2.3 row recomputes to identical numbers; the
per-session rows never hold these fields). Policy: any change to a formula, factor
table (multipliers, mapping factors, defaulted-intensity penalty), aggregation rule or output
shape bumps `ENGINE_VERSION` and updates this document. A stored estimate is **stale** when its
`kb_version` or `engine_version` differs from the current ones (`is_stale`); stale estimates are
recomputed, never silently reinterpreted. A row with AI parts is also stale when the
estimator's versions moved on or the policy was switched off (section 14.9).

**Engine 0.3.0 (Phase 4; implemented in `load_engine/regional.py`, `side.py`, `aggregate.py`).** 0.3.0 is the first **formula**
change since 0.2.0: the surface modifier of section 7 changes the exposure values of tennis
activities in sessions that carry a `surface`. It also changes the output shape: the
`ActivityFactors` fields of sections 7.4 and 8.2, the per-session serve count of section 9.1, the
weekly side split (section 8), the weekly serve totals (section 9) and the zero-total regions of
section 6.9. Every stored row with `engine_version` 0.2.x becomes stale on deploy. Unlike the
0.2.1 to 0.2.4 bumps, recomputing a stale row does **not** always give the same numbers: a tennis
session with a `surface` other than `hard`, `indoor_hard` or `other` recomputes to different
exposure values (section 7.2). Sessions without a surface, with surface `hard`, `indoor_hard` or
`other`, and non-tennis activities recompute to the same exposure numbers (only the new fields
appear). Session-RPE load (section 1) never changes. The KB 0.2.0 release (curator review and
`dominant_side_share` values) makes rows stale through `kb_version` as well.

**Engine 0.3.1 (Phase 4 review fixes).** An output-shape change only: `RegionSummary.surface_adjusted`
and `WeeklySummary.surface_adjusted` (sections 6.9 and 7.4) and the pure `window_load` helper of
section 6.13 (new function, no stored field). No formula, factor or aggregation rule changed, and
the per-session rows never hold the new fields, so a stale 0.3.0 row recomputes to identical
numbers.

**Engine 0.3.2 (Phase 5 T0; decisions of 2026-10-11 and the surface literature review).** Four
changes, every stored 0.3.1 row becomes stale on deploy:
- **Formula change (surface table, section 7.3):** clay and grass `deceleration` 1.1 -> 1.0 and
  carpet `impact` 0.9 -> 1.0. A tennis session on clay or grass recomputes to lower
  deceleration exposure for its tennis activities (quadriceps, hip_glutes, hip_adductors, knee,
  ankle_foot), and a carpet session to higher impact exposure (back to the hard-court numbers);
  clay and grass impact (0.9) are unchanged. Sessions without a surface, on `hard`,
  `indoor_hard` or `other`, and non-tennis activities recompute to identical numbers.
  `surface_adjusted` (section 6.9) therefore flags only impact regions, and never on carpet.
- **Aggregation rule (section 6.7):** a logged week whose session-RPE total is 0 is excluded
  from the week-level 4-week mean (missing data, not rest). Weekly outputs only; nothing stored.
- **Output shape:** `RegionSummary.by_load_type_change_vs_previous_week_pct` (section 6.9) and
  `LoadEstimate.session_rpe_confidence` (section 6.3).
Session-RPE load (section 1) never changes.

**Engine 0.4.0 (Phase 6 T2; section 11).** New pure modules `load_engine/reconcile.py`,
`recovery.py` and `associations.py`, whose outputs carry `engine_version` so the Phase 6 outputs
are traceable to the engine that produced them (orchestrator decision 2026-10-11: a minor bump for
the new output family, unlike the Phase 5 read-time helpers of section 10.1). **No formula, factor
table, aggregation rule or stored output shape of sections 1 to 10 changed.** Every stored 0.3.2
row becomes stale on deploy by the policy below and recomputes to identical numbers (only
`engine_version` changes). Session-RPE load (section 1) never changes.

**Engine 0.5.0 (WHOOP and Garmin integrations, task J1; section 11).** Phase 6 outputs only:
the `hrv_rmssd` recovery metric (section 11.2), WHOOP and Garmin workout types in
`WORKOUT_TYPE_FAMILY` (section 11.1; existing Apple Health and Health Connect types map exactly
as before) and the pure `select_recovery_source` (section 11.2, "One source per metric"). **No
formula, factor table, aggregation rule or stored output shape of sections 1 to 10 changed.**
Every stored 0.4.0 row becomes stale on deploy by the policy below and recomputes to identical
numbers (only `engine_version` changes). Session-RPE load (section 1) never changes.

**Engine 0.5.1 (region coverage, with KB 0.5.0; sections 8 and 12).** One aggregation-scope
change: the dominant/non-dominant split of section 8 now covers `upper_arm` and `hand` next to
`shoulder`, `elbow` and `forearm_wrist` (`UPPER_LIMB_REGIONS`), so `RegionSummary.side_split` and
`SessionLoadExplanation.side_split` can carry those two keys. **No formula, factor table or
stored output shape changed**; the per-session rows never hold the split. KB 0.5.0 ships in the
same change and does change numbers: every stored row becomes stale through `kb_version` (and
`engine_version`) and recomputes with exposure on the new regions `neck`, `upper_arm`, `hand`,
`shin` and `foot`, and with the `ankle_foot` impact shared with `foot` (section 12). The
exposure of every other region, and session-RPE load (section 1), recompute to identical
numbers.

**Engine 0.6.0 (per-structure estimates, with KB 0.6.0; section 13).** A new output family: the
pure module `load_engine/structures.py` shares each region's exposure out between the region's
muscles, tendons, fascia and ligaments, and `GET /load/weekly` returns the result as
`WeeklySummary.structures` and `WeeklySummary.structure_reference`. **No formula, factor table,
aggregation rule or stored output shape of sections 1 to 12 changed**: structures are derived at
read time from the stored exposures and their contributions, no stored row holds a structure
value, and there is no migration. KB 0.6.0 adds `structures.yaml` and the movement patterns'
`structure_emphasis`; no activity entry, region or weight changed. Every stored row becomes
stale through `kb_version` and `engine_version` by the policy above and recomputes to identical
numbers (only the two versions change). Structure values do not depend on whether a row is
stale: they are computed from whatever exposures the row holds, with the current knowledge
base's shares.

**Engine 0.7.0 (AI estimator fields, ADR 0003; section 14).** An output-shape change only: the
stored `RegionalLoadResult` gains `ai_estimates`, `Contribution.provenance` and
`UnmappedActivity.ai_state` / `ai_reason_code`, `is_stale` gains the estimator rule of section
14.9, and the pure module `load_engine/ai_profile.py` is new. **No formula, factor table or
aggregation rule of sections 1 to 13 changed**, and the knowledge base stays 0.6.0. Every
stored 0.6.0 row becomes stale on deploy by the policy above and recomputes to identical
numbers (only `engine_version` changes) while `AI_ESTIMATE_POLICY` is `off`. Under policy
`unmatched` a recomputed row can gain exposure for an activity the table does not know
(section 14), and the session estimate's `source` becomes `ai_estimated` when it does (section
14.8). `ActivityFactors.ai_adjustment` (policy `always`, section 14.16, 2026-12-04) is part of
the same output-shape change: 0.7.0 was never released without it, so there is no further
bump. Under `always` a recomputed row can also hold table activities whose levels moved by
one. Session-RPE load (section 1) never changes.
The response-analysis rules of section 11.3 changed on 2026-12-04 (owner approval of the
medical and biomechanics review, sections 3.9 and 4.7): minimum 12 weeks / 30 days (was 8 / 20),
a tendency only when |rho| reaches the two-sided 5% critical value for n, no strength adjective
in the sentence, and the new caveat. These are also part of 0.7.0, which was never released, so
there is no further bump; `Association` is computed at read time and never stored, so no stored
row changes. The recovery sentences of section 11.2 changed wording on 2026-12-04 (same
approval, review sections 2.5, 3.8 and 4.6): the 25th-75th percentile band is called "the middle
half of your last 28 days" instead of "your usual range" (half of ordinary days fall outside
it), and sleep in the sentences is rounded to the nearest 15 minutes. Wording and presentation
rounding only: the computation, window, minimums, descriptor ids and every numeric field are
unchanged, so this is also part of 0.7.0 with no further bump.

**0.8.0 (2026-12-04, owner go-ahead on the medical and biomechanics review; with KB 0.7.0).**
Every stored estimate computed by an earlier engine or knowledge base is stale by the rule
above and is recomputed only by `POST /load/recompute`; nothing is reinterpreted silently.
- Formula change: strength entries are measured in sets (section 4). Recomputing a strength
  session changes its region values unless every set had ten reps. No other entry changes.
- Aggregation change: `ewma_7` and `ewma_28` skip days that are not logged (sections 2 and
  6.6). **These two existing fields changed meaning**: the same history gives different, usually
  higher, values than under 0.7.0. They are computed at read time and never stored.
- Output-shape additions, all additive: `ewma_settling_days`, `ewma_days_fed` (6.6); the muscle
  view on the weekly and session responses (6.17); `by_session_type`, `hard_days`, `rest_days`
  (6.18); `sites` (15); `strength` (16); `StructureLoad.display` (13.7);
  `WeeklyTennisCounts.serves_estimate_note` (9.4); `ActivityFactors.base_unit` may be `sets`.
- Recovery summaries (section 11.2, impl spec E6): the headline is the mean of the last 7
  days (at least 3 values) and the range is the 10th to 90th percentile of the 28 days before
  those 7 (at least 7 values); new fields `week_mean`, `week_n`, `min_week_n`, `as_of`,
  `week_start`, `range_label`, `precision`, `count_unit` and the descriptor value
  `not_enough_nights`. **The existing fields `usual_low`, `usual_high`, `baseline_median`,
  `n`, `baseline_start`, `baseline_end`, `difference`, `difference_pct` and `descriptor`
  changed meaning** (the band is wider, the window sits 7 days earlier, and the comparison is
  of the 7-day mean, not the latest value). `RecoverySummary` is computed at read time and
  never stored, so no stored value changes meaning and there is no further bump.
- Not changed: session-RPE load (section 1), monotony and strain, the comparisons of 6.7 and
  6.9, the all-types region fields, the regional and structure references, the surface
  modifier, the side split, serve totals. The all-types fields stay for older clients; the app
  shows the muscle view instead.

### 6.2 Per-activity factors
`RegionalLoadResult.activity_factors` records, for every mapped activity (in activity order), the
numbers section 4 used: `base_unit`, `base_units`, `intensity` and whether it was defaulted,
`intensity_multiplier`, `unit_scale`, `mapping_confidence`, `mapping_factor`,
`scaled_units = base_units x intensity_multiplier x unit_scale`, and the activity's confidence
(after the mapping factor and the defaulted-intensity penalty). From engine 0.3.0 the factors also
carry `surface`, `surface_multipliers` (section 7.4) and `dominant_side_share` (section 8.2),
null on rows stored by older engines. Unmapped activities have no factors; they are listed in
`unmapped` with a reason. An activity estimated from an AI profile has no factors either: its
numbers are in `ai_estimates` (section 14.7). The explanation text shown to athletes is the fixed string
(`FORMULA_TEXT`, `load_engine/explain.py`) of section 7.4.

### 6.3 Per-session confidence and source
`confidence = sum(value x confidence) / sum(value)` over the session's exposures (value-weighted
mean); null when nothing was mapped. It qualifies the regional estimate, not the session-RPE load.
- `session_rpe_confidence` (engine 0.3.2, `session_rpe.session_rpe_confidence`, a pure function
  of the `ParsedSession`) = the session's parse `overall_confidence` when `duration_min` and
  `session_rpe` are both present, else null (there is then no session-RPE load to qualify). Both
  inputs are athlete-reported session-level fields, so the load inherits the parser's confidence
  in the session as a whole; no mapping factor or intensity penalty applies, because section 1
  uses neither the knowledge base nor the activity breakdown. An RPE of 0 is present (load 0 AU,
  confidence still the parse confidence). Its source is the estimate's `source`. The UI shows it
  next to the session load instead of "Confidence not available".
- `source` (`estimate_source`): the least certain source among the session's inputs, i.e. the
  maximum of the session's own `source` and every activity's `source` in the order
  `reported < wearable < video < ai_estimated`; a session without activities inherits its own
  source. Region exposures inside `regional` carry confidence only; their source is the
  estimate's. Every stored estimate therefore has both a confidence and a source (CLAUDE.md
  rule 3). An activity estimated from an AI profile carries its own `source: "ai_estimated"`
  in `ai_estimates[]` and enters this maximum as `ai_estimated`, so an estimate with any AI
  part has `source` `ai_estimated`, the least certain value (section 14.8).
- Weekly `source` (`WeeklySummary.source`, engine 0.2.2): the least certain source among the
  week's session estimates, i.e. the maximum of `sessions[].source` in the same order
  `reported < wearable < video < ai_estimated`; null for a week without sessions. Only the
  week's own sessions count: history (sessions before the week) feeds the EWMA and comparison
  descriptors and never influences the source. Each session reference (section 6.11) carries
  its estimate's `source`, so the UI can show which session made the week less certain. The
  weekly numbers therefore also carry both a confidence and a source.

### 6.4 Week, daily totals, completeness
A week is the 7 days `start .. start+6`. For each day: `session_rpe_load` = sum of the day's
session-RPE loads (a session with no load, i.e. missing duration or RPE, contributes 0 but still
counts as a session), `sessions` = number of sessions on that date, `logged = sessions > 0`.
`total_session_rpe_load` is the sum of the 7 daily totals. `days_logged` = number of logged days;
`completeness = days_logged / 7` (unrounded; the UI rounds). Missing days are reported, not
imputed: they count as **0 AU** in every formula below.

### 6.5 Monotony and strain
Section 3 applied to the 7 daily totals (missing days = 0). `monotony` is **null** when the
population SD is 0: every day equal, including an empty week; `strain` is then null too.

### 6.6 EWMA at week end
**Engine 0.8.0.** `ewma_7` / `ewma_28` are the last values of section 2's average over the
athlete's days up to the week end, fed day by day (`fed_daily_series`, `load_engine/
aggregate.py`). Each day is treated in exactly one way:

| day | what the average is fed | why |
|---|---|---|
| Logged, at least one session has a session-RPE load | the sum of those loads (a second session without a load adds 0) | the known training of the day |
| Logged, but no session has a session-RPE load (duration or effort missing) | nothing: skipped | training happened and its size is unknown; neither 0 nor a guess. Counted in `sessions_without_load` (6.14) |
| Rest day (marked by the athlete, no session, not after today) | 0 | known rest is information |
| Not logged (no session, no rest mark, not after today) | nothing: skipped | missing information is not rest |
| After today in the athlete's timezone (a future day) | nothing: never fed, whatever is dated or marked on it | it has not happened |

A session wins over a rest mark on the same day. The series starts at the first fed day (the
earliest day with a session-RPE load or a rest mark), which is the seed. The values are null
when no day was fed. Because a skipped day leaves the average where it was, the averages do
**not** decay across a gap in logging: after three weeks without entries they still show the
last value, and the disclosure counts below are what tells the reader. This is option (b) of
section 6.16, chosen by the owner on 2026-12-04; until 0.8.0 every day without a session was
fed as 0.

`weekly_summary(..., rest_dates=, today=)` takes the rest marks and today; `GET /load/weekly`
passes the athlete's rest marks of their whole history and today in their timezone in every
view (own, shared, reports, the fact pack), so the two averages are the same number wherever
they appear. Without the two arguments only days with a session-RPE load are fed.

Disclosure, unchanged and kept: `coverage.ewma_7_days_not_logged` and
`coverage.ewma_28_days_not_logged` (section 6.16) count the not-logged days among the 7 and 28
days ending at the week end; they now count days that were skipped, where they used to count
days read as 0. New: `ewma_days_fed` = how many days were fed up to the week end, and
`ewma_settling_days` = 42 (`EWMA_SETTLING_DAYS`): a client calls the averages "still settling"
while `ewma_days_fed` is below it (six weeks; review section 4.1). A presentation length, not
a threshold on load. Tests: `tests/test_engine_0_8_0_rolling.py`.

### 6.7 Comparison descriptors
`change_pct(current, previous) = (current - previous) / previous x 100`, null when `previous` is
null or 0.
- `change_vs_previous_week_pct`: `previous` = total of `start-7 .. start-1`; null when that week has
  no logged day, and (via the 0 rule) when it has sessions but no session-RPE load.
- `change_vs_4_week_average_pct`: `previous` = mean of the totals of the 4 weeks before `start`
  (`start-28..start-22`, ..., `start-7..start-1`) **that have at least one logged day and a
  session-RPE total above 0** (engine 0.3.2); null when none has. Unlogged weeks are excluded
  rather than counted as 0 so that gaps in logging do not masquerade as a rise in load. A logged
  week whose total is 0 (every session logged without duration or RPE) is excluded for the same
  reason: it is missing data, not rest, and averaging it in as 0 would lower the baseline and
  inflate the change (before 0.3.2 it was a 0 term). A week of true rest has no sessions and is
  already excluded as unlogged.
- These week-level rules apply to session-RPE load only. Region baselines (section 6.9) keep the
  "at least one logged day" rule, because a session without RPE still has exposures; serve
  baselines (section 9.2) are counts and keep it too.
These are the "this week vs your 4-week average" descriptors of section 2, never a ratio labelled
as risk.

### 6.8 Sport mix
Per sport present in the week: `session_rpe_load` = sum of that sport's session loads and
`pct = load / total_session_rpe_load x 100` (a sport whose sessions carry no load shows 0 %).
Empty when the weekly total is 0. Sorted by load descending, then sport id.

### 6.9 Regional totals and contributors
For every region with a positive exposure in the week, summed from the sessions' exposures:
- `total` = sum of the region's exposure values; `by_load_type` = the same sum per load type;
- `confidence` = value-weighted mean of the region's exposure confidences;
- `top_contributors` = one entry per `canonical_id`, `value` = sum of that activity's
  contributions across all sessions and load types, `pct = value / total x 100`,
  `sessions` = distinct sessions it appeared in, `name` from the knowledge base (the id itself if
  the current KB no longer has it). A contributor from an AI profile has `provenance: "ai"`,
  an `ai:` reference as its `canonical_id` and the fixed name "Activity estimated by AI"
  (section 14.7); every other contributor has `provenance: "table"`. All contributors are
  returned, sorted by value descending then id; the UI truncates. Because total, load-type split and contributors are three views of the same
  contributions, `sum(by_load_type) = sum(contributor values) = total` and percentages sum to 100
  up to float noise (no re-normalisation).
- `sessions` = distinct sessions with any exposure in the region;
- `by_day` = the region's total on each of the week's 7 days (section 6.12);
- `change_vs_previous_week_pct` and `change_vs_4_week_average_pct` (engine 0.2.4) = section
  6.7's `change_pct(current, previous)` applied to the region's weekly totals, with the same
  windows and null rules as the week-level fields. `current` = the region's `total`. A
  region's total over a baseline week is the sum of its exposure values from the sessions dated
  in that week (the number `by_day` would sum to for that week); a session without a
  session-RPE load still contributes its exposures (section 6.12). "Logged" is the week-level
  rule: at least one session dated in the week, whatever its load or exposures.
  - `change_vs_previous_week_pct`: `previous` = the region's total over `start-7 .. start-1`;
    null when that week has no logged day, and (via the 0 rule) when the region's total there
    is 0, including a region absent from that week (the region was first loaded this week).
  - `change_vs_4_week_average_pct`: `previous` = mean of the region's totals over the 4 weeks
    before `start` **that have at least one logged day**; null when none has, or when the mean
    is 0. A logged week in which the region has no exposure contributes 0 to the mean (the
    athlete logged training that did not load it); unlogged weeks are excluded for the same
    reason as in section 6.7 (a gap in logging must not read as a rise). Because "logged"
    ignores the session-RPE load, a baseline week of RPE-less sessions with exposures gives a
    region baseline even though the week-level `previous` is 0 (null delta) and, from engine
    0.3.2, that week is excluded from the week-level 4-week mean.
  - `by_load_type_change_vs_previous_week_pct` (engine 0.3.2): the previous-week descriptor per
    load type. For each load type present in the region this week (`by_load_type`) or in the
    previous week, `change_pct(this week's value, previous week's value)`, a load type absent
    from one side counting 0 there. Keys sorted. Null for every key when the previous week has
    no logged day; null for a load type whose previous value is 0 (first loaded this week);
    -100.0 for a load type that dropped to zero. A region that dropped to zero (below) has
    `by_load_type = {}` and -100.0 for each of last week's load types. No 4-week variant (the
    Body screen's load-type filter only needs "vs last week"). Example: shoulder last week
    muscular 40, tendon 20, impact 10; this week muscular 60, tendon 20, joint 5 ->
    `{impact: -100.0, joint: null, muscular: 50.0, tendon: 0.0}`.
  Like the week-level descriptors these are "vs your 4-week average" comparisons, never a
  ratio labelled as risk.
- `surface_adjusted` (engine 0.3.1) = true when at least one of the week's contributions to the
  region came from an activity whose stored surface multiplier (section 7.4,
  `ActivityFactors.surface_multipliers`, matched to the contribution by `activity_index`) **for
  that exposure's load type** is not 1.0. Per load type, not "any multiplier of the activity":
  footwork on clay adjusts ankle_foot, foot and shin (impact; foot and shin from KB 0.5.0) but
  not the quadriceps (deceleration, 1.0 from engine 0.3.2) or the calves (muscular, tendon),
  whose numbers are the same as on a hard court.
  False when the modifier did not apply (no surface, non-tennis entry, a row without factors),
  on `hard`, `indoor_hard`, `carpet` (from engine 0.3.2) and `other` (every multiplier 1.0), and
  for a zero-total region. History never
  sets it. `WeeklySummary.surface_adjusted` = any region's `surface_adjusted`. It lets the week
  views show "includes a surface adjustment (expert estimate, not yet reviewed)" next to a region,
  not only in the explain sheet; it is a disclosure flag, never a risk signal.
- **Regions that dropped to zero (engine 0.3.0).** A region with a positive total over the
  previous week (`start-7 .. start-1`) and no exposure in the current week is listed too, with
  `total = 0.0`, `by_load_type = {}`, `top_contributors = []`, `sessions = 0`, `by_day` = seven
  entries of `0.0`, `confidence = null`, `side_split = null` (section 8) and `surface_adjusted = false`. Its deltas follow
  the rules above unchanged: `change_vs_previous_week_pct = -100.0` (the previous week is logged
  and its region total is positive by construction), and `change_vs_4_week_average_pct = -100.0`
  as well (the previous week is one of the logged baseline weeks, so the mean is positive). Only
  the previous week triggers a listing: a region last loaded two to four weeks ago and in neither
  the current nor the previous week is not listed. Before 0.3.0 such regions were omitted. Zero-total regions do not change
  any invariant: they add 0 to the weekly confidence weights, and every sum identity above holds
  with empty lists. Schema note: `RegionSummary.sessions` relaxes from `ge=1` to `ge=0` and
  `confidence` is already nullable (`schemas/load.py`, changed with the 0.3.0 code).
  The copy says the region "had no logged load this week", never that it "recovered" or is
  "rested".
Regions are sorted by total descending, then region id (so zero-total regions come last, by id). The weekly `confidence` is the
value-weighted mean of the region confidences over the region totals (null with no regions).
`unmapped` lists every session's unmapped activities with the session id and date so the UI can
offer "help us understand this drill"; `stale_estimates` counts the week's stale inputs.

### 6.10 Determinism and validation
Inputs are sorted by `(session_date, session_id)` and every list output has a defined order, so the
same inputs give byte-identical JSON (AC2.1). For a session with an AI-estimated activity the
stored AI profile is one of those inputs (section 14). `weekly_summary` raises `ValueError` instead of
silently filtering when a week session falls outside `start..start+6`, a history session is not
before `start`, or a session id appears twice. No rounding happens in the engine.

### 6.11 Session references and reason codes
`WeeklySummary.sessions` lists every session of the week (`WeeklySessionRef`: `session_id`,
`session_date`, `sport`, `session_rpe_load`, `confidence`, `source` (the stored estimate's, see
section 6.3; from engine 0.2.2), `stale` and `unmapped`, that session's number of unmapped
activities), ordered by `session_date` then `session_id`, so the UI can link a
day, a region or an unmapped item back to the session it came from; by construction
`len(sessions) = sum(days[].sessions)`, `sum(sessions[].unmapped) = len(unmapped)`,
`sum(sessions[].session_rpe_load or 0) = total_session_rpe_load` and the stale flags count up to
`stale_estimates`. Every unmapped activity (`RegionalLoadResult.unmapped[]` and
`WeeklySummary.unmapped[]`) carries, next to its human `reason` text, a stable `reason_code`:
`no_match` (the parser gave no `canonical_id`), `unknown_id` (the id is not in the current
knowledge base) or `missing_quantity` (no value for the KB entry's base unit: minutes,
sets x reps or count). Under `AI_ESTIMATE_POLICY=unmatched` or `always` a `no_match` or `unknown_id` item
also carries `ai_state` and `ai_reason_code` (section 14.11), and each session reference carries
`ai_estimated_activities`, the number of its activities estimated from an AI profile (they are
counted neither in `unmapped` nor as matched). The code is what the UI switches on; the text may be reworded without a
version bump. Estimates stored before 0.2.1 have no `reason_code` in their JSON, so
`UnmappedActivity` derives it from the text prefix on load (`reason_code_from_text` in
`schemas/load.py`) until the stale row is recomputed.

### 6.12 Per-region daily totals
`RegionSummary.by_day` (engine 0.2.3) lists, for every region of section 6.9, the region's total
on each of the 7 days `start .. start+6` (`RegionDay`: `date`, `total`), in the same order and
with the same dates as `WeeklySummary.days`:
`by_day[i].total = sum of the region's exposure values from the sessions dated days[i].date`.
A day without sessions, or whose sessions have no exposure in that region, is **0.0**, never
missing (section 6.4: missing days are reported, not imputed); a session without a session-RPE
load still contributes its exposure. The series is summed from the same exposures as `total`,
`by_load_type` and `top_contributors` (four views of the same contributions), so
`sum(by_day[].total) = total` up to float noise, and stale inputs are included exactly as they
are in `total`. The UI builds the week heatmap from one summary and the 28-day region chart from
four consecutive weekly summaries. Like every other output it is a relative descriptor of
exposure in AU, not a risk indicator.

### 6.13 Window load (engine 0.3.1)
`window_load(inputs, first, last) -> WindowLoad` (`load_engine/aggregate.py`, schema in
`schemas/load.py`) sums session-RPE load over any inclusive date window `first .. last`, for
callers such as the pre-tournament brief's 7- and 28-day windows that are not calendar weeks:
- the sessions dated in the window are selected; sessions outside it are **filtered**, not
  rejected (unlike `weekly_summary`, section 6.10), because the caller passes everything it
  loaded and the window selects;
- `total_session_rpe_load` = `sum(daily_series(window sessions, first, last))` (section 6.4
  rules: a missing load counts 0 AU);
- `sessions` = sessions in the window; `sessions_with_load` = those with a session-RPE load;
- `confidence` = section 6.3's value-weighted mean over **all** the window's exposures
  (`sum(value x confidence) / sum(value)`), null when nothing in the window was mapped;
- `source` = the least certain session source (section 6.3 order), null for an empty window;
- `start`, `end`, `unit: "AU"`, `label: "Estimated"`.
`ValueError` when `last < first` or a session id appears twice. Inputs are sorted by
`(session_date, session_id)`, so the result does not depend on input order. A relative descriptor,
never a risk indicator; it adds no new formula (sections 1, 6.3 and 6.4 applied to a window).

### 6.14 Disclosure fields on the weekly response (2026-12-02)
`GET /load/weekly` adds four fields to `WeeklySummary` that say what the week's numbers rest on.
They are counts and a date, set by the endpoint (`services/load.py`, like `previous_week`); the
engine's own `weekly_summary` output leaves them null. No formula, factor, aggregation rule or
engine output changes, so `ENGINE_VERSION` stays 0.5.1 and no stored estimate becomes stale.
Reason: docs/research/app-data-audit.md findings B1, B3 and C1.
- `sessions_without_load`: the week's sessions whose `session_rpe_load` is null (section 1: no
  duration or no session RPE). Such a session adds 0 AU to the daily and weekly totals,
  monotony and strain, while its day still counts in `days_logged`; from engine 0.8.0 the
  rolling averages skip a day whose sessions all lack a load (section 6.6). The number is
  reported, never imputed.
- `four_week_baseline_weeks` and `four_week_logged_weeks`: `baseline_week_counts(history, start)`
  (`load_engine/aggregate.py`, pure, counts only). The first counts the weeks that enter the
  weekly total's mean of section 6.7 (logged and total above 0); the second the weeks that enter
  the region means of section 6.9 and the serve mean of section 9.2 (any session logged). The
  two differ when a logged week has no session-RPE load. A client labels the comparison with
  the count ("your average of the 2 logged weeks in the last 4") and says there is nothing to
  compare with when it is 0.
- `first_session_date`: the earliest session date up to the week's end, which is where the EWMA
  series of section 2 is seeded. The 28-day EWMA carries its seed for a long time (about 14%
  of the first day's load after 28 fed days, about 5% after 42), so the client marks the
  rolling averages as still settling until `ewma_days_fed` reaches `ewma_settling_days` (42;
  engine 0.8.0, section 6.6).

Display rules that follow from sections 6.3 and 6.6 (frontend, 2026-12-02):
- The week's `confidence` is the value-weighted mean of the region confidences. It is shown
  beside regional values only. Session-RPE numbers (weekly total, daily totals, EWMA, sport mix,
  per-session load) show their `source` and the logging completeness instead. The field is
  never dropped from a payload and stays in "How was this calculated?".
- While the shown week is the current, unfinished one, no percentage against the previous week
  or the 4-week baseline is shown (for the total, the regions or the serves): the days that
  have not happened yet count as 0, so the comparison would be a part-week against a full week.
  The stored and returned values are unchanged.
- Monotony and strain (section 3) are computed and returned as before but are not shown on any
  screen (evidence graded weak: docs/research/athlete-load-monitoring-evidence.md sections 1
  and 4) and, since 2026-12-04, are not in the Ask Zamor fact pack either
  (docs/research/medical-biomechanics-review.md sections 2.1 and 7; docs/COACH_QA.md).
- Regional exposure (section 4) is described as what it is: an estimate, from expert-set
  weights per activity, of how much each region was involved. It has its own scale, does not
  add up to the session load and is not a measurement.

### 6.15 Regional reference: what levels and colours are compared with (2026-12-02)
Until this date a region's level was its value over the largest region of the same week, so
every week with any training had a region at the top of the scale
(docs/research/app-data-audit.md A3). The denominator is now the athlete's own recent history.

`regional_reference(week, history, start)` (`load_engine/aggregate.py`, pure and deterministic)
looks at the shown week and at those of the 4 weeks before it that have a logged session (the
"logged" rule of section 6.9: at least one session dated in the week) and returns
`RegionalReference`:
- `weeks`: how many of those 4 earlier weeks are logged (0..4);
- `region`: the largest weekly total of any single mapped region (`whole_body` excluded);
- `region_day`: the largest single-day total of any single mapped region;
- `whole_body`: the largest weekly total of `whole_body`;
- `by_load_type` / `whole_body_by_load_type`: the same maxima per load type.
Because the shown week is always included, no value of the shown week exceeds its reference.
Only maxima of stored exposures are taken: no exposure value, weight or formula changes, the
band cut-offs are unchanged, and `ENGINE_VERSION` stays 0.5.1. `GET /load/weekly` sets
`WeeklySummary.regional_reference` (the engine's own `weekly_summary` output leaves it null) and
`GET /load/sessions/{id}` returns the reference of the Monday-to-Sunday week that contains the
session.

Display rules (frontend, `lib/load/reference.ts`):
- level and colour = value / reference with the existing cut-offs (very high >= 75%, high >=
  50%, moderate >= 25%, low > 0, rest 0), on the body map, the 3D body, the heat map (day cells
  against `region_day`, week cells against `region`), the dots and the pills; whole body against
  `whole_body`; under a load-type filter against `by_load_type`.
- With `weeks` 0 there is no completed logged week to refer to: regions are compared with each
  other and the screen says "Colours compare your regions with each other until you have a full
  week logged."
- Regional values are not printed as AU figures: they are an expert-set estimate on their own
  scale (section 4, audit A4). Simple shows the level word; Detailed shows the share of the
  reference rounded to the nearest 5% ("about 60%", "under 5%", "0%"). Load types and
  contributors of one region are shown as shares of that region, rounded the same way. Session
  load, the weekly total and the daily totals (section 1) stay exact AU. The raw values are
  unchanged in every API response and appear in "How was this calculated?" as "region units".
- The wording is descriptive ("compared with your highest region in this week or the last 4
  weeks"): the reference is the athlete's own history, never a limit, a target or a threshold.

### 6.16 Day states and logging coverage: a day not logged is not a rest day (2026-12-02)
Until this date a rest day, a day that was not logged and a day that had not happened yet were
all 0 AU and could not be told apart (docs/research/app-data-audit.md B2;
docs/research/athlete-load-monitoring-evidence.md sections 10 and 11). Nothing in this section
imputes a value or changes how anything is summed: a rest day and a day not logged both still
add 0 AU to the daily and weekly totals, the comparisons, monotony and strain (and, until
engine 0.8.0, the EWMA; from 0.8.0 a rest day is fed as 0 and a not-logged day is skipped,
section 6.6). `ENGINE_VERSION` stayed 0.5.1 for this section; no stored estimate became stale.

The athlete can mark a day as a rest day (`rest_days`, docs/DATA_MODEL.md; `PUT` / `DELETE
/rest-days/{date}`, docs/API.md). `load_engine/coverage.py` (pure: no clock, no database) then
puts every day in exactly one state, `day_state(day, has_session, is_rest_day, today)`:
- `logged`: at least one session is dated on the day (also when the session has no duration or
  RPE, section 6.14; also when the day is ahead of today). A session wins over a rest mark.
- `upcoming`: no session and the day is after `today` in the athlete's timezone.
- `rest`: no session, not after today, and the athlete marked it.
- `not_logged`: no session, not after today, no mark. Missing information, not rest.

`GET /load/weekly` (the athlete's own view only) sets `days[].state` and
`WeeklySummary.coverage` (`week_coverage`, counts only):
- `days_elapsed` (days of the week not after today), `days_logged`, `rest_days`,
  `days_not_logged`, `days_upcoming`; the four state counts add up to 7;
- `completeness` = (elapsed days with a session + rest days) / `days_elapsed`; null before the
  week starts. The engine's own `WeeklySummary.completeness` (`days_logged / 7`) is unchanged;
- `previous_week_days_not_logged`, `four_week_days_not_logged`: not-logged days in the week
  before `start` and in the 28 days before `start`, the windows behind the two comparisons of
  section 6.7;
- `ewma_7_days_not_logged`, `ewma_28_days_not_logged`: not-logged days among the 7 and the 28
  days ending at `end`.
The window counts (`days_not_logged`) run from the athlete's first session date (days before
they started logging are not "not logged") and stop at today; they are null when the athlete
has no session or the window lies wholly before the first one. The engine's own
`weekly_summary` output, shared views, the weekly narrative and the Ask Zamor fact pack carry
no states and no coverage.

Display rules (frontend, `lib/load/coverage.ts`; docs/DESIGN.md section 16.11): each day shows
its state in words; the logging line names rest days, days not logged and days still to come;
where a total, a comparison or a rolling average includes days not logged the screen says how
many. The wording is neutral: no streak, no reminder, nothing about days "missed".

**EWMA and missing days: decided 2026-12-04, option (b), engine 0.8.0 (section 6.6).** The
text below is the earlier state, kept for the record: under engines before 0.8.0 the EWMA of
section 2 read every day without a session as 0, so a run of days not logged pulls both averages
down exactly as real rest would. Options, none implemented: (a) keep the arithmetic and
disclose the count (this batch); (b) skip not-logged days (carry the previous EWMA value
forward), which treats them as "unknown" but lets an old value persist through a long gap; (c)
restart the series after a gap of N not-logged days and show "still settling" again; (d) stop
showing the averages while more than a set share of the window is not logged. (b) to (d) change
returned values, so each needs an `ENGINE_VERSION` bump and the owner's decision; none imputes
a load.

### 6.17 Muscle view: muscular exposure only, with its own reference (engine 0.8.0)
The body estimate the app shows is the **muscle view** (`load_engine/muscle_view.py`, pure):
per region, the sum of the stored exposures of load type `muscular`, and nothing else. Joint,
tendon, impact, deceleration and neuromuscular exposure are not part of it, and `whole_body`
is never listed. Reason: the weights for those load types were never an estimate of what a
tendon, joint or bone received, and showing them on an anatomy picture said they were
(docs/research/medical-biomechanics-review.md 3.1, 4.2, 4.3). Nothing is recomputed: the view
reads the same stored exposures as section 6.9, so a row's `value` equals that region's
`by_load_type["muscular"]`.

- `GET /load/weekly` sets `muscle_view` (`MuscleView`): `load_type` (`muscular`), `regions[]`
  (`region_id`, `name`, `value`, `confidence`, `sessions`, `by_day[7]`; value desc, then id;
  only regions with a value above 0), `reference`, `confidence`, `source`, `unit` (`AU`),
  `label` (`Estimated`). Row confidence = value-weighted mean of the region's muscular
  exposure confidences; the view's confidence = value-weighted mean over its rows; `source` =
  the least certain source among the week's sessions (section 6.3). Carried in shared views
  under the same `load` category as `regions`.
- `reference` (`MuscleReference`: `weeks`, `region`, `region_day`) is the view's **own**
  reference, built like section 6.15 from muscular exposures only: the largest weekly value of
  any single region (and the largest single-day value) in the shown week and in those of the 4
  weeks before it that have a logged session; `weeks` counts those earlier weeks. Levels are
  derived from `value / reference.region` exactly as today (section 6.15's bands; the client's
  `lib/load/levels.ts`). It is never the all-types reference, which is larger.
- `GET /load/sessions/{id}` sets `muscle_view` for one session: its muscular exposures per
  region (no `by_day`: that is a weekly aggregate; `sessions` 1), with the reference of the Monday-to-Sunday week that
  holds the session (null where that week cannot be read, as for `regional_reference`).
- The all-types fields (`regions`, `regional_reference`, `previous_week.regions`,
  `structures`, `structure_reference`) are unchanged and stay for older clients.
Tests: `tests/test_engine_0_8_0_blocks.py`, `tests/test_load_api_0_8_0.py`.

### 6.18 Session types, hard days and rest days (engine 0.8.0)
`load_engine/session_types.py` (pure). Sums and counts of what was logged; no limit, no target
and no wording about either. Set by `GET /load/weekly` for the athlete's own view only (they
are derived from activity kinds and effort ratings, which are `training` data): elsewhere
`by_session_type` is empty and `hard_days` / `rest_days` are null.

`by_session_type`: always five rows, in the order `court`, `match`, `gym`, `conditioning`,
`other`, each with `session_rpe_load` (AU), `minutes` and `sessions`. The type comes from the
activity kind: `sport_drill` -> `court` (sport drills and point play; point play is a
`sport_drill` entry), `match` -> `match`, `strength` -> `gym`, `conditioning` ->
`conditioning`, `mobility` / `recovery` / `other` -> `other`. A session is shared out between
the types of its activities:
- every activity states minutes above 0: each activity weighs its minutes;
- otherwise (any activity without minutes): each activity weighs the same (equal parts);
- no activities: the whole session is `other`.
`session_rpe_load` of a type = sum over sessions of the session's session-RPE load x its share
(a session without a load adds 0 AU), so the five add up to `total_session_rpe_load`.
`minutes` = the session's `duration_min` x the share; for a session without a duration, the
minutes its activities of that type state themselves. `sessions` = sessions with at least one
activity of the type: a session with several types counts once in each, so the five can add
up to more than the week's sessions. The split is a bookkeeping rule, not a measurement of how
hard each part was: session-RPE is one rating for the whole session.

`hard_days` = the number of days of the week with at least one session whose effort rating is
7 or more (`HARD_EFFORT_RPE`, `load_engine/logged.py`). `rest_days` = the days marked as rest
(the same number as `coverage.rest_days`, section 6.16). Plain counts. The cut at 7 is an
expert choice for counting ("very hard" on the 0 to 10 scale), not a limit.

## 7. Surface modifier (Phase 4, engine 0.3.0)

**Status: `expert_estimate`, not yet reviewed by a sport scientist.** The values below are coarse
placeholders (steps of 0.1). Engine 0.3.0 chose them from general reasoning about court
construction and movement; engine 0.3.2 revised them after a literature review
(`docs/research/phase4-tennis-loading.md`) and states an evidence grade per row in section 7.3.
No reference may be added without verification. They are shown in
the UI with "expert estimate, not yet reviewed" (PROGRESS.md decision 2026-10-10). Like every
other factor, they describe relative exposure, not forces, and never injury risk.

### 7.1 Scope
The modifier applies to an activity when **both** hold:
- the activity's knowledge-base entry has `sport: tennis` (the KB entry's sport, not the
  session's: a strength exercise logged inside a tennis session is not modified, a tennis
  footwork drill is), and
- the session has a `surface` (`ParsedSession.surface`, the session-level field).
Otherwise the multiplier is **1.0** for every load type (absent surface, non-tennis entry). The
surface of a match record (Phase 4 matches) does not override the session surface in 0.3.0.

### 7.2 Formula
For a mapped activity with section 4's `scaled_units`, for every `(region, load_type, weight)`
of its KB entry:
```
exposure = scaled_units x surface_multiplier[surface][load_type] x weight
```
i.e. the multiplier scales `scaled_units` per load type before the region weight is applied.
`scaled_units` itself (and `ActivityFactors.scaled_units`) stays surface-free so section 4 and
6.2 keep their meaning. A multiplier is never 0, so an exposure that was positive stays positive.

### 7.3 Multipliers (`SURFACE_MULTIPLIER`, engine constant, not KB data)
Any load type not listed in a row is 1.0. `hard` is the baseline. Engine 0.3.2 revised the table
after a literature review (`docs/research/phase4-tennis-loading.md`): clay and grass deceleration
1.1 -> 1.0 and carpet impact 0.9 -> 1.0; clay and grass impact stay 0.9. Each row states its
evidence grade. Not yet reviewed by a sport scientist (pre-launch checklist).

| surface | impact | deceleration | muscular, joint, tendon, rotational, neuromuscular, metabolic, repetition |
|---|---|---|---|
| `hard` | 1.0 | 1.0 | 1.0 |
| `indoor_hard` | 1.0 | 1.0 | 1.0 |
| `clay` | 0.9 | 1.0 | 1.0 |
| `grass` | 0.9 | 1.0 | 1.0 |
| `carpet` | 1.0 | 1.0 | 1.0 |
| `other` | 1.0 | 1.0 | 1.0 |

Rationale per value:
- **Only `impact` is modified (engine 0.3.2).** In the tennis KB entries `impact` occurs only on
  lower-limb regions (knee, calves, ankle_foot and, from KB 0.5.0, shin and foot), so the
  multiplier touches ground interaction
  and nothing else (the KB 0.5.0 `hand` weights of tennis entries deliberately carry no
  `impact`, and a test enforces the rule). `joint`, `tendon` and `muscular` also carry
  shoulder, elbow and forearm weights in the same entries, so modifying them would change upper-limb exposure for a surface
  reason; they stay 1.0. `metabolic`, `repetition` and `rotational` differ between surfaces
  mainly through rally length and stroke rate, which the intensity multiplier (activity
  intensity or RPE) already carries; scaling them again would double count, and would also
  wrongly scale per-serve units of count-based entries (`tennis_serve_practice`).
- `hard` = 1.0: the reference surface the v0 KB weights were written for.
- `indoor_hard` = 1.0 everywhere: same court construction as `hard`; indoor conditions (no wind,
  often faster) affect ball speed and rally length, carried by intensity, not ground interaction.
- `clay` impact 0.9 (**weak evidence**): a loose granular top layer over a compliant base; one
  conference abstract reports lower peak vertical force on clay than on acrylic (Strauss et al.
  2009, ISB abstract: acrylic 2.0 BW, clay 1.8 BW, grass 1.7 BW). A single abstract, so the
  reduction is kept small.
- `clay` and `grass` deceleration 1.0 (**studies conflict**; 1.1 until engine 0.3.1): Ponzano &
  Gollin (2017) report decelerations about 37 % more frequent on hard courts, while Starbuck et
  al. (2017) describe longer braking with a lower loading rate on clay. The direction of the net
  effect on `deceleration` exposure depends on how the load type is defined (count, magnitude or
  loading rate), so it stays neutral until a sport scientist defines it.
- `clay` metabolic, repetition and rotational 1.0: longer rallies on clay already raise session
  RPE (and the activity intensity), which section 1 and the intensity multiplier carry; a clay
  multiplier on these load types would double count.
- `grass` impact 0.9 (**weak evidence**): natural turf is compliant; same abstract as clay
  (Strauss et al. 2009: grass 1.7 BW vs acrylic 2.0 BW).
- `carpet` impact 1.0 (**no player-level evidence**; 0.9 until engine 0.3.1): Stiles & Dixon
  (2006) found no difference in player impact loading between carpet and acrylic, so cushioning
  under textile surfaces is not assumed to reach the player. `carpet` deceleration 1.0: traction
  varies widely between products, so no direction is assumed.
- `other` = 1.0: unknown construction, so no adjustment (same as an absent surface, but recorded
  in the explain factors as `other`).

### 7.4 Confidence and explain factors
- **Confidence is unchanged** by the surface: the surface is reported by the athlete, and the
  multiplier's own uncertainty is disclosed through its `expert_estimate` status. A penalty would
  make a clay session look less certain than the same session with no surface given.
- `ActivityFactors` gains `surface` (the session's surface when the modifier applied, else null)
  and `surface_multipliers` (`load_type -> multiplier` for **every** load type in the activity's
  KB regions, including 1.0 entries, keys sorted; null when the modifier did not apply). So a
  tennis activity on `other` shows `surface: "other"` with all multipliers 1.0, and a strength
  activity in a clay session shows `surface: null`.
- The fixed explanation text becomes `exposure = base_units x intensity_multiplier x unit_scale x
  surface_multiplier x weight (surface_multiplier: tennis activities only, 1.0 otherwise);
  session load = duration_min x session_rpe`.
- Contributions carry the surface-adjusted values, so every section 6.9 / 6.12 identity
  (`sum(by_load_type) = sum(contributors) = sum(by_day) = total`) still holds.
- Weekly visibility (engine 0.3.1): `RegionSummary.surface_adjusted` and
  `WeeklySummary.surface_adjusted` (section 6.9) mark the regions, and the week, whose estimated
  exposure includes a multiplier other than 1.0, so the week and region views can disclose the
  adjustment and its "expert estimate, not yet reviewed" status outside the explain sheet.

### 7.5 Edge cases (tests in 0.3.0)
No surface; surface on a non-tennis entry; tennis entry with no impact weights (identical
numbers on every surface from engine 0.3.2); `other` and `carpet` (all 1.0); same input + KB + engine = byte-identical output;
scaling duration scales exposure linearly on every surface.

## 8. Dominant/non-dominant split (Phase 4)

**Status: `expert_estimate`, not yet reviewed by a sport scientist.** The per-activity shares are
knowledge-base data (`dominant_side_share`, filled by the knowledge-curator for KB 0.2.0); this
section only defines how the engine uses them. The split is a relative descriptor of where the
estimated exposure falls; it is **never** labelled as risk, imbalance or a problem.

### 8.1 Inputs
- `ActivityDefinition.dominant_side_share` `s` in [0.5, 1.0] (0.5 = symmetric, 1.0 = dominant side
  only), optional. The loader only allows it on entries whose `regions` contain at least one of
  `UPPER_LIMB_REGIONS = {shoulder, upper_arm, elbow, forearm_wrist, hand}`
  (`app/knowledge/models.py`; `upper_arm` and `hand` joined with KB 0.5.0 / engine 0.5.1: they
  are parts of the same arm, so a one-sided stroke loads them on the same side, and leaving them
  out would show a split for the elbow but none for the hand that holds the racket) and,
  from engine 0.3.1, only on entries with `sport: tennis` (section 8.2 ignores it elsewhere, so a
  share on another entry would be silently unused; `app/knowledge/loader.py` rejects it).
- `athletes.handedness` (`left` | `right` | null), passed to the aggregation as an input
  argument. It is **not** stored in the per-session estimate: the split numbers do not depend on
  it (it only names the dominant side and switches the split on), so changing handedness never
  makes an estimate stale.
- `ParsedActivity.side` is ignored in Phase 4 (open question for the sport-scientist review).

### 8.2 Per-session factor
`ActivityFactors.dominant_side_share` = the KB entry's `s` when the entry's `sport` is `tennis`,
else null. It is recorded at compute time so a stored estimate explains itself and a KB change
reaches it only through the `kb_version` staleness rule.

### 8.3 Formula
For each upper-limb region `r` and each contribution `c` (activity `i`, value `v`, activity
confidence `conf_i`) to any load type of `r` within the scope (a session, or all sessions of a
week):
```
if s_i is not null:  dominant += s_i x v ;  non_dominant += (1 - s_i) x v
else:                unsplit  += v
dominant + non_dominant + unsplit = region total        (totals unchanged)
dominant_pct = dominant / (dominant + non_dominant) x 100
confidence   = sum(v x conf_i) / sum(v)   over the contributions with a share
```
`SideSplit` = `{dominant_side, dominant, non_dominant, unsplit, dominant_pct, confidence}`, unit
AU, labelled "Estimated" (`schemas/load.py`; computed in `load_engine/side.py`). The share and
the activity confidence come from the stored `ActivityFactors` (section 8.2), matched to the
contribution by `activity_index`; a contribution without factors (a pre-0.3.0 row) is unsplit. `dominant_pct` is the value-weighted mean share of the split part only;
`unsplit` (strength work, bilateral drills, entries without a share) is reported next to it, not
folded in.

`side_split` is **null** when handedness is null, when `r` is not an upper-limb region, or when
`dominant + non_dominant = 0` (no contribution with a share, which includes a zero-total region of
section 6.9). Surface (section 7) does not touch upper-limb load types, so the split is
surface-independent.

### 8.4 Where it appears
- Weekly: `RegionSummary.side_split` for shoulder, upper_arm, elbow, forearm_wrist and hand
  (upper_arm and hand from engine 0.5.1), over the week's
  contributions (history is not split).
- Session: `side_split_for_session(regional, handedness)` (`load_engine/side.py`), a pure
  function over a stored `RegionalLoadResult` plus handedness, gives the same `SideSplit` per
  upper-limb region for the session detail (only regions with a split, keys sorted; empty
  without handedness). It needs no knowledge base: the shares are the stored factors.
  Served as `SessionLoadExplanation.side_split` (`GET /load/sessions/{id}`) and shown on the
  session explain sheet with the section 8.5 descriptor.

### 8.5 Descriptor
"About N% of this estimated tennis load was on your dominant (right) side", where N =
`dominant_pct` rounded to the nearest 5 at the presentation layer (the shares are coarse; the
engine does not round). Shown with its confidence and the "expert estimate, not yet reviewed"
flag. Forbidden in copy: "imbalance", "risk", "overload", "asymmetry problem" or any suggestion
that a split is good or bad.

### 8.6 Edge cases (tests)
Handedness null; region with only unsplit contributions; mixed shared and unshared activities
(`dominant + non_dominant + unsplit = total`); `s = 0.5` gives 50/50; `s = 1.0` gives
`non_dominant = 0`; left vs right handedness gives identical numbers with a different
`dominant_side`; non-upper-limb regions never carry a split.

## 9. Serve totals (Phase 4)

A **reported count**, unit `serves` (not AU, not an estimate of load), shown as a training-volume
descriptor. **Never labelled as risk** or compared with a "safe" number.

### 9.1 Per-session serve count (engine 0.3.0)
`RegionalLoadResult.serve_count: int` (0 when none) = sum over the session's activities of:
- `count`, for every activity with `canonical_id = tennis_serve_practice` and a `count`. The
  `count_unit` is not checked: `count` is that entry's base unit, so it counts serves by
  definition (the vocabulary fast path writes `count_unit: "reps"`, PARSER_CONTRACT.md);
- `count`, for every activity with `canonical_id = tennis_match` and a `count` whose
  `normalize_alias(count_unit)` is `serve` or `serves` (a match's `count` may count games or
  points, so the unit must say serves);
- nothing for any other activity (including `tennis_point_play`; open question for the sport-scientist review).
`SERVE_ACTIVITY_IDS = {tennis_serve_practice, tennis_match}` is an engine constant. An activity
is counted whether or not it was mapped (e.g. a match with `count: 40, count_unit: "serves"` but
no duration is `missing_quantity` for exposure yet still contributes 40 serves), because the
count is reported, not derived. A stored row from before 0.3.0 has no `serve_count`; it reads as 0
and is stale (section 6.1), so it is recomputed.
Next to the count, the row stores `serve_confidence` (count-weighted mean of the counted
activities' parser `confidence`) and `serve_source` (least certain `source` of the counted
activities, section 6.3 order), both null when `serve_count = 0`, so the weekly confidence and
source of 9.2 can be computed from stored rows alone (weighting each session's
`serve_confidence` by its `serve_count` gives the count-weighted mean over all counted
activities).

### 9.2 Weekly serve totals
`WeeklySummary.serves`:
- `total` = sum of `serve_count` over the week's sessions; `by_day` = seven daily sums (0 on days
  without serves, same dates as `days`); `sessions` = sessions with `serve_count > 0`;
- `change_vs_previous_week_pct` and `change_vs_4_week_average_pct` = section 6.7's
  `change_pct(current, previous)` with `current = total` and the same windows and null rules as
  the region deltas of 6.9: previous-week `previous` = the serve total over `start-7 .. start-1`,
  null when that week has no logged day or its total is 0; 4-week `previous` = the mean of the
  serve totals of the 4 weeks before `start` **that have at least one logged day** (a logged week
  without serves is a 0 term; unlogged weeks are excluded), null when none is logged or the mean
  is 0;
- `confidence` = count-weighted mean of the counted activities' parser `confidence`, null when
  `total = 0`; `source` = the least certain source among the counted activities (section 6.3
  order), null when `total = 0`. The session's own `source` does not count here: serves are
  the activities' reported counts.
- Shape (`WeeklyServes`, `schemas/load.py`): `{total, by_day: [{date, total}] x 7, sessions,
  change_vs_previous_week_pct, change_vs_4_week_average_pct, confidence, source, unit:
  "serves", label: "Reported"}`.
Descriptor: "N serves this week, M% more/fewer than your average of the last 4 weeks" (the Phase 2
baseline wording). Determinism and validation as section 6.10.

### 9.3 Edge cases (tests)
No serves in the week (total 0, null deltas when the baseline is 0); serve practice without a
count (unmapped, 0 serves); a match `count` in games (not counted); unit spelling "Serves" or
"serve" (counted); stale pre-0.3.0 rows (0, stale).

### 9.4 Weekly tennis counts: sets, match minutes, and a labelled serve estimate (2026-12-02)
`WeeklySummary.tennis` (`WeeklyTennisCounts`), computed by `load_engine/tennis_counts.py` (pure)
from stored rows and set by `GET /load/weekly` for the athlete's own view only. Counts beside
the load, never AU, never compared with a limit: no published serve limit for tennis exists
(docs/research/athlete-load-monitoring-evidence.md, tennis section, source [30]). The engine's
own `weekly_summary` output is unchanged; `ENGINE_VERSION` stays 0.5.1.
- `sets` = the number of set scores in the week's stored match scores (`matches.score`, the
  normalised format of docs/API.md "Matches"): `6-4 7-6(5)` is 2; `6-4 2-1 ret` is 2 (the set
  that was stopped was started); `ret`, `w/o` or no score is 0. `matches` and
  `matches_without_score` say how many matches stand behind it and how many gave no sets.
  Stated by the athlete; nothing is guessed for a match without a score.
- `match_minutes` = the sum of `duration_min` over the week's activities with `canonical_id =
  tennis_match`; `match_activities_without_minutes` counts those with no duration (0 minutes);
  `match_minutes_source` = the least certain `source` among the counted activities (section 6.3
  order), so a duration the parser assumed is not presented as stated.
- `serves_estimated_from_sets`: per session, when the session has sets and **no** stated serve
  count on any of its match activities (section 9.1's rule), `sets x 40`; summed over the week,
  with `sets_behind_serve_estimate` and `serves_per_set_assumed = 40`. The 40 is a population
  default (43 +/- 8 serves per set for professionals, 39 +/- 8 for juniors, singles; the source
  proposes about 40 as a unit) and is `expert_estimate`, not reviewed by a sport scientist.
  Doubles is not distinguished: the match format is not stored. The athlete's stated count
  always wins: one stated match serve count in a session switches the estimate off for that
  session. The estimate is **never added into** `serves.total` (section 9.2), which stays the
  stated count; its deltas are unchanged. It carries `serves_estimate_confidence` (a fixed 0.5
  placeholder, not a measured accuracy), `serves_estimate_source` (`reported`: its input is the
  reported sets) and the label "Estimated"; all null / 0 when there is nothing to estimate.
- `previous_week_sets` / `previous_week_match_minutes`: the same two counts for the week before
  `start`, null when that week has no session. Shown only for a completed week.
- `games_played` (2026-12-04, migration 0030) = the sum of `matches.games_played` over the
  week's matches: the number the athlete entered by hand on each match (docs/API.md "Matches").
  It is never worked out from a score, so a match without an entered number adds 0 and is
  counted in `matches_without_games`. Doubles and singles games are summed together.
  `previous_week_games_played` is the same sum for the week before, null when that week has no
  session. A count beside the load: it is not AU, feeds no estimate and is compared with no
  limit. Additive fields with defaults; no engine number changed and `ENGINE_VERSION` stays
  0.8.0.
Engine 0.8.0: `serves_estimate_note` is the fixed sentence served with the estimate
(`SERVES_ESTIMATE_NOTE`): "Assumes about 40 serves per set. Counts per set vary a lot between
players and are usually lower in women's matches." The default stays 40 for every athlete; no
number changed (docs/research/medical-biomechanics-review.md 2.3).

Not captured (would need a parser prompt and schema change, and so a paid re-run of the parser
eval): the match format (best of 3 or 5, singles or doubles, tiebreak formats), a number of sets
stated without a score ("played two sets"), first and second serves, and an explicit session
type. See docs/PROGRESS.md, 2026-12-02 batch 2.

## 10. Planning and digest (Phase 5)

Implemented in `load_engine/planning.py` (schemas in `schemas/load.py`). Pure functions over a
planned `ParsedSession`, stored estimates and weekly summaries; no new formula: sections 1, 4,
6.3 and 6.7 applied to new inputs. Every output is a relative descriptor in AU labelled
"Estimated", with confidence, source, `kb_version` and `engine_version`. **Nothing here is a
compliance score, a judgement of the plan or the athlete, or a risk indicator.**

### 10.1 Engine version
No `ENGINE_VERSION` bump: the functions below add derived, read-time outputs and change no
formula, factor, aggregation rule or the shape of any stored or weekly output, so no stored
estimate becomes stale and recomputing one gives identical JSON. (0.3.1 bumped for `window_load`
together with new `WeeklySummary` fields; the new fields drove that bump.) The outputs carry the
current `ENGINE_VERSION` so a later formula change is traceable.

### 10.2 Planned vs actual
`planned_vs_actual(planned: ParsedSession, actual: LoadEstimate | SessionLoadInput, kb)
-> PlannedVsActual`.
- **Planned side**, computed with the same engine as a logged session:
  `planned_regional = compute_regional_exposure(planned, kb)` (section 4, incl. the surface
  modifier of section 7) and `planned_session_rpe_load = duration_min x session_rpe` (section 1;
  null when either is missing, `planned_session_rpe_load()` in the module). Confidences: section
  6.3 (`planned_confidence` = value-weighted mean of the planned exposures;
  `planned_session_rpe_confidence` = the plan's `overall_confidence` when both inputs are
  present). The planned confidence qualifies how the plan was interpreted, **not** how likely it
  is to be followed. `planned_source` = section 6.3's least certain source among the planned
  activities, with `reported` as the session-level source (a `ParsedSession` carries none).
- **Actual side**: the logged session's stored estimate as given (`session_rpe_load`,
  `regional`, `confidence`, `source`; `session_rpe_confidence` from a `LoadEstimate`, null from a
  `SessionLoadInput`, which does not carry it). `actual_stale` is true when the stored row is
  flagged stale or was computed with another `kb_version` (or, for a `LoadEstimate`, another
  `engine_version`) than the planned side; the caller should recompute it first so both sides
  use the same model.
- **Session level**: `session_rpe_load_difference = actual - planned` and
  `session_rpe_load_change_pct = change_pct(actual, planned)` (section 6.7: null when planned is
  0); both null when either load is null.
- **Regions**: every region with a positive total on either side (`region_totals`), each with
  `planned`, `actual` (0.0 when absent on that side), `difference = actual - planned`,
  `change_pct(actual, planned)` (null when planned is 0, i.e. the region was not in the plan;
  -100 when the logged session did not load a planned region), and each side's value-weighted
  confidence (null when that side is 0). Sorted by `max(planned, actual)` descending, then
  region id. `planned_regional` is returned in full so the explain sheet can show the planned
  factors and unmapped planned activities (listed with their reason codes, never dropped).
- Identities (tested): `difference = actual - planned` per region; the region planned and
  actual values sum to the two estimates' region totals; an identical plan and log give 0
  differences; scaling the planned duration scales the planned values linearly.
Copy describes the comparison ("estimated about 20% more than planned"), never "missed",
"failed" or "exceeded a limit".

### 10.3 Coach exception digest
`digest_entries(weekly_by_athlete: Mapping[str, WeeklySummary], *, threshold_pct=30.0)
-> list[DigestEntry]`; `week_observations(week, *, threshold_pct=30.0)` gives one athlete's
observations. The caller decides who is included (grants with `load` and the `digest` option,
for every owner; minors' grants are also guardian-approved; decision 2026-10-11 item 8, amended
in Phase 5 review round 1); the engine only describes. Each athlete
is compared **with their own history only**, through fields `weekly_summary` already computed:

| Code | Listed when | `pct` / `count` | Fixed template |
|---|---|---|---|
| `total_above_4_week_average` | `change_vs_4_week_average_pct > threshold` | pct | "Estimated weekly total about N% above their average of the last 4 weeks" |
| `total_below_4_week_average` | `change_vs_4_week_average_pct < -threshold` | pct | "... about N% below their average of the last 4 weeks"; when the week's total is 0: "No estimated weekly load logged this week, below their average of the last 4 weeks" |
| `region_above_previous_week` | region `change_vs_previous_week_pct > threshold` | pct | "{Region}: estimated exposure above the previous week" |
| `region_below_previous_week` | region `change_vs_previous_week_pct < -threshold` | pct | "{Region}: estimated exposure below the previous week"; for a region that dropped to zero (section 6.9): "{Region}: no estimated exposure logged this week, after some the previous week" |
| `few_days_logged` | `days_logged < 3` | count = days_logged | "{n} of 7 days logged this week" |
| `stale_estimates` | `stale_estimates > 0` | count | "{n} of this week's estimates use an older model version" |

- "Beyond" is strict: `|pct| > threshold_pct`. A null change (no baseline, section 6.7 / 6.9)
  is never listed. At most 3 regions, by `|pct|` descending, then region id.
- N (weekly total only) = `|pct|` rounded half up to a whole percent (`floor(|pct| + 0.5)`), in
  the sentence only; `pct` keeps the unrounded engine value. `{Region}` is the KB body-region
  name. **Region sentences carry no percentage** (owner decision 2026-12-04,
  `docs/research/medical-biomechanics-review.md` steps 1-2: the regional split is an estimate,
  so a precise "about 40%" would overstate it): only "above" / "below the previous week". The
  region observation's `pct` field is unchanged and still selects (`|pct| > threshold`) and
  orders the at most 3 regions. Until 2026-12-04: "{Region}: estimated exposure about N% above
  the previous week".
- Order inside an entry is fixed: total, regions, few days, stale. Entries are sorted by
  `athlete_ref` (never by size of change, so the digest is not a ranking); athletes without
  observations are omitted. Each entry carries the week's `start`/`end`, `confidence`, `source`,
  `kb_version`, `engine_version`, `threshold_pct`, unit AU, label "Estimated".
- **The threshold (default 30 %) is a presentation descriptor**: it selects which relative
  changes are shown as "worth reviewing" in a short list. It is not derived from injury
  literature, is not a risk threshold, and must never be presented as a safe/unsafe boundary.
  The ACWR caveat of section 2 applies: no ratio is labelled as risk.
- The sentences are fixed templates, never AI-written; every rendering (all templates x all KB
  region names) passes `app.safety.language.find_violations` and contains no risk, alarm or
  advice words (tests in `backend/tests/test_digest.py`).
- `ValueError` when `threshold_pct` is not > 0 (including NaN).

### 10.4 Edge cases (tests: `test_planning.py`, `test_digest.py`)
Plan without duration or RPE (null session load, defaulted intensity penalty); logged session
without load; planned RPE 0 (0 AU, null change); unknown and unmatched planned activities;
regions only on one side; stale actual; `SessionLoadInput` as actual; empty week after history
(-100 total plus "0 of 7 days"); no history (no total observation); threshold boundary
(exactly 50 % with threshold 50 is not listed); more than 3 regions; dropped-to-zero region;
empty mapping; input-order independence.

## 11. Wearable reconciliation, recovery metrics and response analyses (Phase 6, engine 0.4.0; WHOOP/Garmin additions 0.5.0)

Implemented in `load_engine/reconcile.py`, `recovery.py` and `associations.py` (output models are
engine-local frozen Pydantic models in those modules). Pure functions: no I/O, clock, randomness,
LLM or database. **Status: every rule, weight, window, threshold and band in this section is an
expert default, not yet reviewed by a sport scientist (pre-launch checklist).** Nothing here is
an injury-risk indicator, a readiness score, a verdict or advice.

### 11.1 Reconciliation (AC6.2)

**Invariant: imported workouts never count toward load on their own.** The weekly and window
aggregations (`weekly_summary`, `window_load`, section 6) accept only logged sessions
(`SessionLoadInput`); they have no parameter for a workout. The matcher only suggests links and
never produces or changes a load, so weekly and session numbers are byte-identical before and
after an import until the athlete confirms something (tested:
`tests/test_engine_reconcile.py`). A workout reaches the load model only through:
- **Add as session** (`wearable_session_inputs(workout, rpe)`): `session_date` = the workout's
  local date, `duration_min = (end - start)` in minutes (`duration_source: wearable`), the
  athlete's session RPE (required, `rpe_source: reported`), `session_rpe_load = duration x RPE`
  (section 1, same function, same validation), `source` = the least certain input source
  (section 6.3 order) = `wearable`, `confidence = 0.9` (expert default: device duration has
  auto-detected start/stop and pause uncertainty; the RPE is a structured entry, so no parse
  uncertainty applies).
- **Link with the wearable duration** (`linked_duration_choice(session_duration, session_rpe,
  workout, use_wearable_duration=...)`): with `False` (the default choice) the session keeps its
  reported duration and the load is exactly the logged `duration x RPE` (linking alone changes
  nothing); with `True` the duration (and so the load) comes from the workout,
  `duration_source: wearable`. Null load when the chosen duration or the RPE is missing.

**Families.** A workout's family comes from a fixed mapping of normalized workout types
(`WORKOUT_TYPE_FAMILY`; `normalize_workout_type` strips `HKWorkoutActivityType` /
`EXERCISE_TYPE_` and converts to snake case; unknown types are `other`): tennis; racket_other
(badminton, squash, racquetball, table tennis, pickleball, padel); strength (traditional and
functional strength training, weightlifting, core training); running (incl. treadmill); cycling
(incl. stationary, hand cycling); walking (incl. hiking); hiit (HIIT, mixed cardio, cross
training, jump rope, boot camp, calisthenics); mobility (yoga, pilates, flexibility, mind and
body, stretching, cooldown, preparation and recovery); swimming (pool, open water); other.

Engine 0.5.0 adds WHOOP API v2 `sport_name` values (lowercase, spaces or underscores) and Garmin
activity types (uppercase). `normalize_workout_type` lowercases and turns any run of
non-alphanumerics into one underscore, so `functional fitness`, `functional_fitness` and
`FUNCTIONAL_FITNESS` are the same key; every mapping key is a fixed point of the normalizer
(tested). Names shared across sources (`tennis`, `running`, `cycling`, `walking`, `hiking`,
`yoga`, `pilates`, `stretching`, `swimming`, `padel`, `pickleball`, `squash`, `badminton`,
`weightlifting`, `strength_training`) map once, to the families above. New keys:

| Key (source) | Family |
|---|---|
| `powerlifting` (WHOOP) | strength |
| `treadmill_running`, `trail_running` (Garmin) | running |
| `indoor_cycling` (Garmin), `spin` (WHOOP) | cycling |
| `hiit` (WHOOP, Garmin), `functional_fitness` (WHOOP), `cardio` (Garmin) | hiit |
| `lap_swimming`, `open_water_swimming` (Garmin) | swimming |
| `activity` (WHOOP generic), `other` (Garmin), `rowing` (WHOOP) | other |

`functional_fitness` is mixed strength and conditioning, so it joins hiit (compatible with
conditioning, strength and running sessions); `cardio` matches Apple's `mixed_cardio`. Rowing
stays `other`, as Apple Health's rowing already was (there is no rowing family). Any other type
is `other`. Expert defaults, pending sport-scientist review like the rest of this table.
A logged session's families (`session_families`) are the session sport's family (tennis,
running, strength, swimming) plus one per activity with a known `canonical_id`
(`activity_family`: KB sport tennis/running/strength/swimming first, then kind strength ->
strength, kind mobility/recovery -> mobility, movement pattern `cycling` -> cycling, kind
conditioning -> conditioning, else other); unknown or missing ids add nothing; a session with no
family at all is `{other}`.

Compatibility table (accepted as an **expert default**, not yet reviewed by a sport scientist;
orchestrator decision 2026-10-11):

| Workout family | Compatible session families |
|---|---|
| tennis | tennis |
| racket_other | tennis |
| strength | strength, conditioning |
| running | running, conditioning |
| cycling | cycling, conditioning |
| walking | running |
| hiit | conditioning, strength, running |
| mobility | mobility |
| swimming | swimming |
| other | other |

**Eligibility** (all required): same local date (the caller computes each date in the athlete's
timezone; `local_date_of(instant, tzinfo)` is the pure helper, so DST and midnight edges follow
the timezone rules); compatible family (any overlap between the row's set and the session's
families); and, **when the session has a start time**, a start within 90 min (`|workout start -
session start| <= 90`, inclusive) or overlapping intervals (`workout.start <= session_end and
session.start <= workout.end`, `session_end = start + duration`, or the start itself when the
duration is unknown). Instants are compared as absolute times, so mixed UTC offsets are exact.

**Score** = points / 10 (integer points, so ties are exact):

| Reason code | Points | When |
|---|---|---|
| `same_local_date` | 2 | always (required) |
| `compatible_activity_family` | 2 | always (required) |
| `same_activity_family` | 1 | the workout family is itself one of the session's families |
| `start_within_90_min` | 3 | session start known and within 90 min |
| `time_overlap` | 1 | session start known and the intervals overlap |
| `duration_similar` | 1 | session duration known and `|workout - session| <= 0.3 x session` |

So a session without a start time can score at most 0.6 (duration is the weaker reason) and a
full match scores 1.0. Reasons are listed in the table's order.

**One-to-one, deterministic.** Already-linked workouts and sessions are excluded. All eligible
pairs are sorted by (score desc, start gap asc with an unknown gap last, session id, workout id)
and taken greedily: a pair is skipped when its workout already has a suggestion or its session
was already suggested. Each workout therefore gets at most one suggestion and each session is
suggested to at most one workout; a workout that loses its best session falls back to its next
eligible one. Output (`WorkoutMatch`: `workout_id`, `suggestion` {`session_id`, `score`,
`reasons`, `start_gap_min`} or null, `engine_version`) lists every unlinked workout ordered by
(start, workout id); input order never changes the result. `ValueError` for duplicate ids, naive
datetimes or `end < start`. The unique constraints in the database remain the enforcement of
confirmed links; the engine's one-to-one rule only keeps suggestions consistent with them.

### 11.2 Recovery baselines (AC6.3)

`recovery_summary(metric, values, *, as_of=None) -> RecoverySummary` for `resting_hr` (bpm), `hrv_sdnn` (ms),
`hrv_rmssd` (ms, engine 0.5.0) and `sleep_min` (min), one value per date (`RecoveryValue`: date, value >= 0 and finite, source,
confidence; duplicate dates raise, the caller reduces a day to one value). **Sleep is dated by
the wake-up date** (confirmed 2026-10-11): the night of 9 to 10 Oct is the 10 Oct value, which is
also what makes `daily_load_vs_next_day_sleep` (section 11.3) pair a day with the night after it.
Signature since 2026-12-04: `recovery_summary(metric, values, *, as_of=None)`. `as_of` is the
last day of the 7-day window; the backend passes the athlete's today, and without it the date of
the most recent value is used. Values after `as_of` are ignored.

**Changed 2026-12-04 (engine 0.8.0; owner go-ahead on the medical and biomechanics review,
sections 3.8 and 4.6; impl spec E6).** Until then the latest single value was compared with the
25th to 75th percentile of the 28 days before it, which by construction put about half of all
ordinary days outside the band. Now:
- **7-day window** = `as_of - 6 .. as_of` (7 calendar days, inclusive). `week_n` = values in
  it. **Headline** `week_mean` = their arithmetic mean, when `week_n >= 3`
  (`MIN_WEEK_VALUES`); otherwise null and the descriptor is `not_enough_nights` (no
  comparison; confidence and source are the latest value's).
- **Baseline window** = the 28 calendar days before the 7-day window,
  `as_of - 34 .. as_of - 7` (older values ignored). `n` = values in it. The two windows do not
  overlap: a week that shifted would otherwise widen the range it is compared with (7 of 28
  values is more than the 10% tail).
- **Not enough data** when `n < 7` (`MIN_BASELINE_VALUES`) and there is a headline: no median,
  range or difference; descriptor `not_enough_data`; confidence = the lowest confidence among
  the 7-day values.
- **Median** of the baseline values; **range** = 10th to 90th percentile (`LOW_PERCENTILE`,
  `HIGH_PERCENTILE`; fields `usual_low` / `usual_high`), about 8 in 10 of those days. Both by
  linear interpolation between closest ranks (Hyndman & Fan 1996 type 7, the default of R,
  NumPy and `PERCENTILE.INC`): sort ascending, `h = (n - 1) p`,
  `q = x[floor h] + (h - floor h)(x[floor h + 1] - x[floor h])` (the median is `p = 0.5`).
  Example: 48, 49, ..., 55 (n = 8): 10th `h = 0.7` -> 48.7; 90th `h = 6.3` -> 54.3. The range
  is reported whenever `n >= 7`, also when the week has too few values.
- **Range label** (`RANGE_LABEL`, field `range_label`): "the range most of your last 28 days
  fell in". "Your last 28 days" are the baseline window's 28 days, which end the day before
  the 7 days being averaged. Never "your usual range" (review 3.8) and no longer "the middle
  half" (that named the 25th-75th band).
- `difference = week_mean - median`, `difference_pct = difference / median x 100` (null when the
  median is 0).
- **Descriptor**: `above_usual` when the 7-day mean is above the 90th percentile, `below_usual`
  when below the 10th, else `within_usual` (boundaries inclusive), compared on the values the
  sentence shows (`presentation_value`: whole bpm / ms half up; sleep to the nearest 15 minutes
  half up), for every metric. So the word always agrees with the shown numbers: a sleep mean of
  442 min with a 90th percentile of 440 shows "7 h 15 min" against "... to 7 h 15 min" and is
  `within_usual`, not "above". The `week_mean`, `latest_value`, `usual_low`, `usual_high`,
  `difference` fields stay unrounded.
- **Confidence** (with a comparison) = `min(confidence of the baseline and the 7-day values)
  x min(1, n / 14)`: the weakest input bounds it, and a range from 7 values gets half the
  weight of one from 14 or more. **Source** = the least certain source among the values used
  (section 6.3 order); `wearable` for imported data.
- **Precision** (`METRIC_PRECISION`, field `precision`): `lower` for `hrv_sdnn`, `standard` for
  the others. Apple Health samples SDNN through the day in short readings, so single values
  scatter more than an overnight RMSSD; the client labels the card "Less precise; trend only".
  The computation is the same. **Counting word** (`METRIC_COUNT_UNIT`, field `count_unit`):
  `days` for `hrv_sdnn`, `nights` for the others.
- Shape: `{metric, unit, precision, count_unit, as_of, week_start, week_n, min_week_n: 3,
  week_mean, latest_date, latest_value, baseline_start, baseline_end, n, min_n: 7,
  baseline_median, usual_low, usual_high, range_label, difference, difference_pct, descriptor,
  sentence, source, confidence, label: "Measured", engine_version}`. Empty input: `week_n = 0`,
  `n = 0`, the values null, `not_enough_data`.
- **Fixed templates** (`TEMPLATES`; values rounded half up to whole bpm / ms at this
  presentation step only; sleep rounded half up to the nearest 15 minutes and shown as
  `7 h 15 min`, `7 h` or `45 min`, because consumer sleep time is within about an hour of the
  laboratory at best (review section 4.6); dates as `10 Oct 2026`; counts as "6 nights",
  "1 night", or "3 days" for SDNN. The returned numbers are never rounded):
  - within / above / below: "Over the 7 days to {date} your {label} averaged {value} (from
    {N nights}), within (above, below) the range most of your last 28 days fell in ({low} to
    {high})."
  - not enough data: "Over the 7 days to {date} your {label} averaged {value} (from
    {N nights}). There are {n} values in the 28 days before that; the range needs at least 7."
  - not enough nights: "Not enough nights (days) this week for a 7-day average of your
    {label}: {week_n} of the 7 days to {date} have a value; it needs at least 3."
  - empty: "No {label} values have been imported yet."
  Labels: "resting heart rate", "heart rate variability (SDNN)", "heart rate variability
  (RMSSD)", "sleep duration". The templates are shared; each metric's label makes its sentences
  its own, and both HRV labels name their statistic, so an RMSSD sentence can never read as
  SDNN (decision for J1, 2026-10-12). No readiness
  score, no good/bad or "recovered" wording, no advice; every rendering passes
  `app.safety.language.find_violations` (tests in `tests/test_engine_recovery.py`). Because the
  comparison uses the rounded values, a mean shown with the same number as a range bound is
  always "within".
- Thresholds (7 days and 3 values, 28 days and 7 values, the two percentiles) are expert
  defaults, pending a sport scientist's review.

**Two HRV metrics, never mixed (engine 0.5.0).** Apple Health reports HRV as SDNN (standard
deviation of the beat-to-beat intervals); WHOOP and Garmin report RMSSD (root mean square of
successive differences). They are different statistics on different scales, so they are separate
metrics: `hrv_sdnn` and `hrv_rmssd` each have their own series, 7-day mean, range and
sentence. No conversion between them, no combined baseline.

**One source per metric (engine 0.5.0).** When several source apps report the same metric, the
summary uses one source's series: `select_recovery_source(values_by_source, *, metric,
latest_date) -> SourceSelection | None`.
- Candidates: every source app with at least one value of `metric` (the caller passes one
  metric's values per source; empty mapping or all-empty -> `None`).
- Rank by the number of **distinct dates** in the 28 days up to and including `latest_date`
  (`latest_date - 27 .. latest_date`; later values ignored), most first; ties by the fixed order
  `whoop`, `garmin`, `apple_health`, `health_connect`, then any other source app alphabetically
  (`SOURCE_PRIORITY`, `source_priority_key`). Gaps simply count fewer days; duplicate dates count
  once. Input order (of sources and values) never changes the result.
- Output: `{metric, source_app, reason, days, window_start, window_end, other_sources,
  engine_version}`; `reason` is `only_source`, `most_days` (strictly more days than the runner-up)
  or `tie_break_order`; `other_sources` lists every other candidate in rank order (shown as "also
  from"; their values stay stored).
- The caller then runs `recovery_summary` (and any section 11.3 analysis) on the chosen source's
  series only. The rule is chosen per metric, so resting HR may come from one app and sleep from
  another. Rationale: the source with more recent days gives the steadier baseline; the fixed
  order makes ties deterministic (the order itself is the integrations plan's default 3,
  orchestrator decision 2026-10-12; expert default, not a quality ranking).

### 11.3 Response analyses (AC6.5)

`association(analysis_id, x, y) -> Association` over a fixed catalogue (`CATALOGUE`). `x` and `y`
are keyed by date (daily) or week start (weekly); the catalogue's lag pairs `x[key]` with
`y[key + lag]`, sorted by key; keys without a partner are skipped, never imputed.

| Id | x | y | Period, lag | Minimum n |
|---|---|---|---|---|
| `weekly_load_vs_next_week_soreness` | weekly session-RPE total | mean overall soreness check-in (1-7) of the following week | week, +7 days | 12 |
| `daily_load_vs_next_day_sleep` | daily session-RPE total | sleep_min dated the next day (the night after) | day, +1 | 30 |
| `daily_load_vs_next_day_resting_hr` | daily session-RPE total | resting HR the next day | day, +1 | 30 |
| `weekly_load_vs_weekly_fatigue` | weekly session-RPE total | mean fatigue rating (1-7 check-in) of the same week | week, 0 | 12 |

(The wellness check-in has no energy scale; fatigue is the existing 1-7 field. The caller decides
which weeks and days count, e.g. logged weeks only, as in section 6.7.) Minimums were 8 weeks /
20 days until 2026-12-04; raised by owner decision (medical and biomechanics review, sections
3.9 and 4.7): with 8 pairs |rho| >= 0.5 arises from pure noise in 21.6% of comparisons (exact
enumeration, reproduced for this change), and the 5% critical value at n 8 is 0.738.

**Recovery series (engine 0.5.0).** The resting HR and sleep series are the series of the source
app chosen by `select_recovery_source` for that metric (section 11.2); the backend passes it and
the engine never merges sources. No analysis uses HRV; if one is added it is metric-specific
(`hrv_sdnn` or `hrv_rmssd`, never a mixed series) and gets its own catalogue id.

- **Spearman's rho** = Pearson correlation of average ranks (ties share the mean of their
  positions): `rho = sum((rx - m)(ry - m)) / sqrt(sum((rx - m)^2) sum((ry - m)^2))`, `m = (n + 1) / 2`,
  sums with `math.fsum` so the result does not depend on pair order. Undefined (null) when either
  series is constant or n < 2. Spearman C. (1904), Am J Psychol.
- **Status**: `not_enough_data` when `n < min_n` (no rho exposed); `constant_series` when rho is
  undefined; else `shown`.
- **Chance threshold** (2026-12-04). A tendency is described only when `|rho| >=
  critical_rho(n)`, the two-sided alpha = 0.05 critical value of Spearman's rho for n pairs;
  otherwise the result is still `shown` but with the "no clear pattern" sentence, strength
  `no_clear_pattern` and no direction. n 5 to 30: `SPEARMAN_CRITICAL_05`, the published table
  (Zar J.H. 1972, J Am Stat Assoc 67:578-580; Zar, Biostatistical Analysis, Table B.20, column
  alpha(2) = 0.05): 12: 0.587, 13: 0.560, 14: 0.538, 15: 0.521, 16: 0.502, 17: 0.487, 18:
  0.471, 19: 0.460, 20: 0.447, 21: 0.436, 22: 0.425, 23: 0.416, 24: 0.407, 25: 0.398, 26: 0.390,
  27: 0.383, 28: 0.375, 29: 0.368, 30: 0.362 (5 to 11: 1.000, 0.885, 0.785, 0.738, 0.700,
  0.648, 0.618). n 5 to 18 were re-derived from the exact null distribution over all n! rank
  orders: the smallest attainable `|rho|` with P <= 0.05, truncated to 3 decimals so the
  threshold selects exactly the exact rejection set (2026-12-04: n 6, 7, 16, 17, 18 had been
  rounded up to 0.886, 0.786, 0.503, 0.488, 0.472, which reported the attainable critical values
  0.88571, 0.78571, 0.50294, 0.48775 and 0.47162 as no clear pattern; e.g. n 16 with sum d^2 = 338
  gives rho 0.50294, P = 0.0493, now a tendency); 19 to 30 are Zar's approximations, checked only
  by simulation (P between 0.048 and 0.0501);
  **the table must be checked against the published source before launch**. n > 30: `r = t /
  sqrt(n - 2 + t^2)` with `t` the 0.975 quantile of Student's t on n - 2 degrees of freedom,
  from the Cornish-Fisher expansion (Abramowitz and Stegun 26.7.5, terms to 1/df^4; matches
  published t tables to 4 decimals for df >= 28), e.g. n 31: 0.355, n 60: 0.254, n 100: 0.197.
  This is an approximation: the false-positive rate under no association is about 5%, not exactly
  5% (Monte Carlo: 0.0506 at n 31 to 35, 0.0503 at n 60).
  n < 5: never (infinite threshold). The threshold assumes no ties; rho itself is tie-corrected.
  Four fixed analyses, no search across pairs, so no multiple-comparison correction.
- **Strength** (field only; not in the sentence since 2026-12-04): `no_clear_pattern` when below
  the chance threshold; otherwise the `|rho|` band < 0.3 `weak`, < 0.5 `moderate`, >= 0.5
  `clear`, with a floor of `weak` (a significant |rho| < 0.1 is possible only at n >= 385).
  No strength words anywhere user- or model-facing: the Ask Zamor fact pack sends `pattern`
  "a tendency" (any strength other than `no_clear_pattern`) or "no clear pattern", plus
  `direction` when present; `STRENGTH_WORDS` ("a weak / moderate / stronger tendency") was
  removed on 2026-12-04, so the model can never say more than the screen. Bands are
  expert defaults, **pending sport-scientist review**. **Direction**: rho > 0 "higher", < 0
  "lower"; none for `no_clear_pattern`.
- **Source and confidence** (CLAUDE.md rule 3; orchestrator decision 2026-10-11). The caller may
  pass `x_source` / `y_source` (default `reported`) and `x_confidence` / `y_confidence`.
  `source` = the least certain of the two (section 6.3 order), always present. A series without a
  given confidence counts **0.8** when its source is `reported` (athlete self-report) and **1.0**
  otherwise. When `status` is `shown`:
  `confidence = min(c_x, c_y) x min(1, n / (2 x min_n))`, so a result at exactly the minimum
  sample gets half the series confidence and full weight needs twice the minimum (24 weeks, 60
  days). Null when not shown (`not_enough_data`, `constant_series`). Example: weekly load and
  soreness both self-reported, 12 weeks: `0.8 x min(1, 12 / 24) = 0.4`. Expert default.
- Shape: `{analysis_id, period, x_description, y_description, n, min_n, status, rho, strength,
  direction, first, last, sentence, caveat, source, confidence, label: "Association",
  engine_version}`. No p-values, confidence intervals or predictions; `n` is shown with every
  result.
- **Fixed templates** (examples; one per analysis in `CATALOGUE`):
  - tendency (2026-12-04, review section 4.7; "heavier" = higher estimated session-RPE load; no
    strength adjective; n is the number of pairs, which need not be consecutive, hence "Across
    {n} weeks in your log" rather than "Over your last {n} weeks"):
    "Across {n} weeks in your log, heavier weeks tended to be followed by {more|less} soreness on
    your check-ins (the 1-7 soreness rating)."; "Across {n} days in your log, heavier days tended
    to be followed by {more|less} sleep that night."; "Across {n} days in your log, heavier days
    tended to be followed by a {higher|lower} resting heart rate the next day."; "Across {n}
    weeks in your log, heavier weeks tended to come with {more|less} fatigue on your check-ins
    (the 1-7 fatigue rating)."
  - no clear pattern (also below the chance threshold): "In your data, there was no clear
    pattern between weekly estimated load and the following week's soreness check-ins ({n}
    weeks)."; "... daily estimated load and the following night's sleep duration ({n} days).";
    "... daily estimated load and the next day's resting heart rate ({n} days)."; "... weekly
    estimated load and fatigue check-ins in the same week ({n} weeks)."
  - not enough data: "Not shown yet: {n} {weeks|days} have both values, and at least {min_n} are
    needed."
  - constant: "Not shown: one of the two values was the same in all {n} {weeks|days}, so there
    is no pattern to describe."
  - caveat (the `caveat` field of every result, 2026-12-04, review section 4.7): "A pattern in
    your own log, not proof of cause; it may change." (until 2026-12-04: "This describes your
    past data only. It does not show that one causes the other.")
  No causal verbs (causes, leads to, because, results in, drives, due to), no "will", no
  prediction; every rendering passes the safety checker (tests in
  `tests/test_engine_associations.py`; the caveat names causation only to deny it).

## 12. Region coverage, KB 0.5.0

**Status: `expert_estimate`, not yet reviewed by a sport scientist.** This section records which
body regions the model has and why. Region weights describe estimated relative exposure; they
are not forces or tissue stress, and nothing here diagnoses, predicts injury or says a region is
at risk.

### 12.1 Region list
21 regions plus `whole_body` (`backend/knowledge_base/body_regions.yaml`). KB 0.5.0 added five so
that the body map is covered from the neck down:

| id | display name | what it stands for | added |
|---|---|---|---|
| `neck` | Neck | cervical spine and neck muscles | 0.5.0 |
| `shoulder` | Shoulder | | |
| `upper_arm` | Upper arm (biceps and triceps) | elbow flexors and extensors | 0.5.0 |
| `elbow` | Elbow | | |
| `forearm_wrist` | Forearm and wrist | forearm muscles and the wrist joint | |
| `hand` | Hand and fingers | grip, finger joints, ball and implement contact | 0.5.0 |
| `upper_back` | Upper back and scapular muscles | | |
| `chest` | Chest | | |
| `trunk_obliques` | Trunk and obliques | | |
| `lumbar` | Lower back | | |
| `hip_glutes` | Glutes and hip abductors | | |
| `hip_adductors` | Adductors and groin | | |
| `hip_flexors` | Hip flexors | | |
| `quadriceps` | Quadriceps | | |
| `hamstrings` | Hamstrings | | |
| `knee` | Knee (incl. patellar tendon) | | |
| `calves` | Calves | | |
| `shin` | Shin (tibialis anterior and tibia) | front of the lower leg | 0.5.0 |
| `achilles` | Achilles tendon | | |
| `ankle_foot` | Ankle (was "Ankle and foot") | the ankle joint; **the id is unchanged** | renamed 0.5.0 |
| `foot` | Foot (incl. plantar fascia) | sole, plantar fascia, foot muscles, toes | 0.5.0 |
| `whole_body` | Whole body (systemic) | metabolic and global neuromuscular demand | |

Region ids are permanent: stored estimates and soreness entries reference them, so `ankle_foot`
kept its id and only its display name changed. A soreness entry logged on `ankle_foot` before
0.5.0 is now shown as "Ankle" (the athlete may have meant the foot; entries are not migrated).

The list follows the body areas of the IOC consensus statement on recording and reporting injury
and illness in sport (Bahr R. et al., 2020, Br J Sports Med 54(7):372-389), which separates
neck, shoulder, upper arm, elbow, forearm, wrist, hand, lower leg, ankle and foot. The model
keeps its own finer split of the thigh, hip and lower leg by muscle group, because exposure is
described per muscle group there, and merges forearm with wrist.

### 12.2 How the new regions get exposure
Section 4 is unchanged: `exposure = scaled x weight[region][load_type]`. Weights are **not
normalised** across regions, so adding a region to an activity adds that region's exposure and
changes no other region. Rules used for KB 0.5.0:
- **Existing weights stay**, except `ankle_foot` `impact`, which is shared with `foot` so that
  the two sum to the old weight, the foot taking the larger part (0.8 -> 0.4 + 0.4; 0.6 -> ankle
  0.2 + foot 0.4; 0.4 -> 0.2 + 0.2). `ankle_foot` `joint` and `deceleration` stay on the ankle.
  Exceptions are listed in the KB CHANGELOG.
- **`foot`**: `impact` (ground contact), `tendon` (plantar fascia at push-off and in hops),
  `repetition` (soccer ball contacts), `muscular` (swim kick). Tennis entries that had no
  `impact` weight before 0.5.0 carry their foot weight as `deceleration` (braking foot plants),
  so the same tennis entries respond to the surface modifier as before (section 7).
- **`shin`**: `impact` (tibial loading in running and landing) and `muscular` (tibialis anterior
  at foot strike, in braking and in kicking).
- **`hand`**: `muscular` (grip), `repetition`, `joint` (fingers) and, outside tennis, `impact`
  (volleyball contacts, catching). Tennis entries carry no `impact` on the hand, so the surface
  modifier (section 7.3) still reaches lower-limb regions only.
- **`upper_arm`**: `muscular` and `repetition`; `tendon` for throwing and pitching.
- **`neck`**: `muscular`, `joint` and `repetition`, mainly swimming; low weights for the tennis
  serve and overhead, volleyball, golf, soccer and the overhead press.
A new region's weights are on the same scale as the entry's other regions and do not exceed the
entry's main regions. Running and cycling entries carry no arm, hand or neck weights.

### 12.3 Sources
These informed **which structures a movement involves**, not the numbers; every weight is an
expert estimate. Checked by web search on 2026-12-01 unless marked.
- Region list: Bahr R. et al. (2020), "International Olympic Committee consensus statement:
  methods for recording and reporting of epidemiological data on injury and illness in sport
  2020", Br J Sports Med 54(7):372-389. (Publication checked; the body-area list is cited from
  memory and should be confirmed against the full text.)
- Tennis upper arm and grip: Morris M., Jobe F.W., Perry J., Pink M., Healy B.S. (1989),
  "Electromyographic analysis of elbow function in tennis players", Am J Sports Med
  17(2):241-247 (triceps and pronator teres in the serve, elbow flexors in the forehand, wrist
  extensors in every stroke).
- Throwing and overhead sports: Escamilla R.F., Andrews J.R. (2009), "Shoulder muscle recruitment
  patterns and related biomechanics during upper extremity sports", Sports Med 39(7):569-590
  (biceps and triceps activity in throwing, the tennis serve and the volleyball spike).
- Softball: Rojas I.L. et al. (2009), "Biceps activity during windmill softball pitching", Am J
  Sports Med 37(3):558-565 (higher biceps activity in the windmill pitch than in an overhand
  throw).
- Running, shin: Meardon S.A. et al. (2021), "Peak and per-step tibial bone stress during walking
  and running in female and male recreational runners", Am J Sports Med. Uphill and faster
  running are reported to raise internal tibial loading in treadmill studies (found in the same
  search; no single paper cited).
- Kicking: Lees A., Asai T., Andersen T.B., Nunome H., Sterzing T. (2010), "The biomechanics of
  kicking in soccer: a review", J Sports Sci 28(8):805-817.
- Volleyball hand: Bere T. et al. (2015), "Injury risk is low among world-class volleyball
  players: 4-year data from the FIVB Injury Surveillance System", Br J Sports Med
  49(17):1132-1137. Used only to decide that finger contacts belong on `hand`; the model makes
  no injury statement.
- Swimming: front-crawl EMG reviews describe elbow flexors in the catch and triceps in the push
  phase; no specific paper was verified, and the neck weights (breathing rotation, sighting,
  extension in butterfly and breaststroke) rest on general knowledge of the strokes.
- Strength lifts (grip on `hand`, triceps and elbow flexors on `upper_arm`) and plantar fascia
  loading at push-off rest on general anatomy; no specific paper was verified.

### 12.4 Not added
- **Head and face**: the only body area of the mesh without a region. Exposure there is contact
  (ball, ground, another player), which the model does not estimate from training logs.
- **Thoracic spine** and **abdomen**: present as body areas in the IOC list; here they stay
  within `upper_back` and `trunk_obliques`.
- **Wrist as its own region**: stays merged in `forearm_wrist`; splitting it would mean renaming
  an id that stored data references.
- **Hip joint** and **thigh as one area**: the existing muscle-group regions already cover them.

### 12.5 Open questions for the sport-scientist review
Whether the ankle/foot impact split should conserve the old weight or give the foot the full
weight (per-region demand would argue for the latter; conserving avoids raising the lower-leg
total by a naming change); whether `impact` is the right load type for tibial loading; neck
weights for the swimming strokes; `hand` `impact` for volleyball and catching; whether soccer
heading deserves more than the lowest neck weight; grip weights for lifts when straps are used.

## 13. Per-structure estimates (engine 0.6.0, KB 0.6.0)

**Status: `expert_estimate`, not yet reviewed by a sport scientist. No validated method exists
for splitting training load between the muscles of a region.** What follows shares a region's
estimate out between the region's muscles, tendons, fascia and ligaments using knowledge-base
shares that are expert estimates pending a sport scientist's review. The results are relative AU
on the regional scale. They are not forces, not tissue stress and not measurements, and nothing
here diagnoses, predicts injury or says a structure is at risk. Owner decision 2026-12-03
(docs/PROGRESS.md "Decisions"): each muscle and tendon on the Detailed 3D view gets its own
estimate instead of its region's level; the owner was told there is no validated method behind
it.

### 13.1 What is computed
For each region, each contribution to it (section 4 records which activity produced how much) is
shared out between the region's structures. Nothing is added or removed: **the structures of a
region always sum to the region's total**, for a session and for a week. A region's value, its
load types, its comparisons and its reference (sections 6.9 and 6.15) are unchanged.
`whole_body` is systemic and has no structures.

### 13.2 Structures and base shares (`knowledge_base/structures.yaml`)
114 structures in the 21 mapped regions, with the ids, names, kinds (`muscle`, `tendon`,
`fascia`, `ligament`) and regions of the anatomy model (`tools/anatomy/structures.json`). Each
has a `base_share`; the shares of one region sum to 1.0.
- **Muscles (`share_basis: volume`)**: in proportion to `volume_cm3` (one side, measured from
  the anatomy model), over the part of the region that is not hand-set, rounded to 4 decimals.
  Volume as a stand-in for a muscle's share is an expert assumption: larger muscles can produce
  more force, but volume does not say how much a muscle works in a given movement.
- **Hand-set (`share_basis: expert_estimate`)**, in steps of 0.1, each with an evidence note:
  the five structures drawn by hand on the model, whose volume there is a placeholder and is not
  used (`latissimus_dorsi` 0.4, `rectus_abdominis` 0.4, `patellar_tendon` 0.4,
  `quadriceps_tendon` 0.3, `plantar_fascia` 0.4), and every tendon, fascia and ligament, whose
  volume says nothing about how much force passes through it (`iliotibial_band` 0.2,
  `long_plantar_ligament` 0.1, `achilles_tendon` 1.0). The knee region is mostly tendon, so its
  one muscle is hand-set too (`popliteus` 0.1). The Achilles region has one structure, which
  carries the whole region.

The loader rejects an unknown region, a structure on `whole_body`, a mapped region without a
structure, shares of a region that do not sum to 1.0 (tolerance 1e-6), a volume-based share
that is not a muscle or is not in proportion to its volume (tolerance 0.001), and a hand-set
share without an evidence note.

### 13.3 Emphasis per movement pattern (`knowledge_base/movement_patterns.yaml`)
A movement pattern may carry `structure_emphasis`: structure id -> factor. The only factors are
**0.5** (involved less than its base share), **1.5** (more) and **2.0** (much more)
(`STRUCTURE_EMPHASIS_FACTORS`); a structure a pattern does not list has factor 1.0. Examples:
`squat` gives the three vasti 1.5 and `rectus_femoris` 0.5; `sprint` gives
`biceps_femoris_long_head` 2.0; `overhead_serve_throw` gives the four rotator cuff muscles 2.0;
`striking` gives `extensor_carpi_radialis_brevis` 2.0; `landing` gives `patellar_tendon` 2.0.
32 of the 33 patterns carry a map (`isometric_hold` does not: a hold can be of anything). Each
map has an evidence note; every one is `expert_estimate` from general functional anatomy, and
none cites a study. A factor only moves estimate between the structures of one region, so a
factor on the only structure of a region (the Achilles tendon) changes nothing and is recorded
for completeness.

### 13.4 Formula (`load_engine/structures.py`, pure and deterministic)
```
amount(region, activity)   = sum of the activity's contributions to the region, all load types
emphasis(activity, s)      = mean over the activity's movement patterns of the pattern's factor
                             for structure s (1.0 where the pattern does not list s)
share(activity, s)         = base_share(s) x emphasis(activity, s)
                             / sum over the region's structures s' of base_share(s') x emphasis(activity, s')
value(s)                   = sum over activities of amount(region, activity) x share(activity, s)
share_of_region(s)         = value(s) / region total
```
- All load types of the region are summed before the split; structures have no load-type
  breakdown.
- An activity with several patterns takes the plain mean of their factors, so a factor is
  diluted in an activity that mixes many patterns (a match), and applies in full to a
  single-pattern exercise (a back squat).
- A contribution whose activity the current knowledge base does not have (a stale row), and an
  exposure stored without contributions, use the base shares (emphasis 1.0).
- A contribution with provenance `ai` uses the stored AI profile's own factor for the
  structure (0.5, 1.5 or 2.0; 1.0 when not listed) as its emphasis (section 14.7).
- Contributions are scaled to the stored exposure value, so the structures of a region sum to
  the region's total whatever a stored row holds.
- A region id without structures (`whole_body`, or an id the knowledge base lacks) gives no
  rows. Structures with value 0 are not listed.
- Week: the amounts of the week's sessions are added per region and activity, then split.
  Rows are ordered by value descending, then structure id.

### 13.5 Confidence and source (CLAUDE.md rule 3)
`confidence(s) = region confidence x STRUCTURE_SPLIT_CONFIDENCE`, with
`STRUCTURE_SPLIT_CONFIDENCE = 0.5` (an engine constant, an expert choice and not a measured
value): the split is an extra, unvalidated step on top of the region estimate, so a structure is
never reported with more than half the region's confidence. The region confidence is the
value-weighted mean of the region's exposure confidences (the rule of section 6.9; for a session
over its own exposures). `source` is the source of the estimate the region came from: the
week's source for a week (section 6.3), the session estimate's source for a session.

### 13.6 Structure reference
`structure_reference(week, history, start, kb)` is built exactly like the regional reference of
section 6.15: it looks at the shown week and at those of the 4 weeks before it that have a
logged session, and returns `StructureReference`:
- `weeks`: how many of those 4 earlier weeks are logged (0..4; the same number as
  `regional_reference.weeks`);
- `structure`: the largest weekly value of any single structure in those weeks.
Because the shown week is included, no structure of the shown week exceeds the reference. A
client scales a structure's colour as `value / structure` with the cut-offs of section 6.15.
The reference is the athlete's own history, never a limit, a target or a threshold.

### 13.7 Where it appears
- `GET /load/weekly`: `structures` (one row per structure with a value above 0: `structure_id`,
  `region_id`, `value`, `share_of_region`, `confidence`, `source`) and `structure_reference`.
  Both are set by the endpoint; the engine's own `weekly_summary` output leaves them empty and
  null. The shared weekly view carries them under the same `load` category as `regions`.
- `GET /kb/structures`: the catalogue (id, name, kind, region).
- `session_structures(regional, kb, source=...)` does the same for one session; no endpoint
  returns it yet.
- **Engine 0.8.0: every row carries `display: "group"`.** The split is still computed and
  returned, but a client shades a structure by its muscle group (`region_id`, with the group's
  value from the muscle view of section 6.17), so all structures of a group share one shade;
  the row's own `value` and `share_of_region` are not shown as a per-muscle number or shade.
  Reason: the shares are unvalidated and the per-muscle picture claimed a precision the method
  does not have (docs/research/medical-biomechanics-review.md 3.2). Tendon, fascia and
  ligament structures are not shaded from the estimate at all; those tissues are described by
  the counts of section 15.
- Nothing is stored: no table, column or stored JSON holds a structure value.

### 13.8 Worked example
Back squat, 5 x 5, intensity high, parser confidence 0.8 (KB entry: base unit sets, unit scale
3.0 from KB 0.7.0, mapping confidence moderate, one movement pattern `squat`, quadriceps
`muscular` 1.0). Section 4: scaled = 5 x 1.3 x 3.0 = 19.5, quadriceps = 19.5 x 1.0 = 19.5,
confidence = 0.8 x 0.75 = 0.6. (Until KB 0.7.0 the entry was in reps at 0.3 and the same
session gave 25 x 1.3 x 0.3 = 9.75; the shares below are the same.)

| structure | base share | `squat` factor | base x factor | share | value |
|---|---|---|---|---|---|
| `rectus_femoris` | 0.2516 | 0.5 | 0.12580 | 0.1008 | 1.965 |
| `vastus_lateralis` | 0.3639 | 1.5 | 0.54585 | 0.4372 | 8.526 |
| `vastus_medialis` | 0.2020 | 1.5 | 0.30300 | 0.2427 | 4.733 |
| `vastus_intermedius` | 0.1825 | 1.5 | 0.27375 | 0.2193 | 4.276 |
| sum | 1.0000 | | 1.24840 | 1.0000 | 19.500 |

Each structure's confidence is 0.6 x 0.5 = 0.3 and its source is the session's. The region's
value (19.5) is unchanged. Had the squat been one of two patterns of an activity and the other
pattern listed none of these muscles, the factors would be the means (0.75 for rectus femoris,
1.25 for each vastus) and the shares closer to the base shares.

### 13.9 Limits and open questions for the sport-scientist review
- Volume is not activation, and a single share per muscle cannot follow technique, load,
  fatigue or the individual. The numbers order the structures of a region plausibly; they do
  not measure them.
- Tendons, fascia and ligaments have hand-set shares in steps of 0.1 with no data behind them.
- Structures that the anatomy model does not list (for example the internal oblique, the
  transversus abdominis, the multifidus) have no share; their part of a region goes to the
  listed structures of that region.
- A structure belongs to exactly one region. A muscle that crosses two regions (the long head
  of the triceps at the shoulder, the gastrocnemius at the knee) is only counted where it is
  listed.
- A region with few listed structures gives each of them a large part: after a back squat the
  largest single structure is `longissimus_thoracis` (0.67 of the lower back, which lists three
  structures), ahead of `gluteus_maximus` and `vastus_lateralis`. Values are comparable within a
  region; across regions they also reflect how finely the anatomy model divides each region.
- Left and right are not split per structure (the side split of section 8 stays per region).
- Open: whether the mean over an activity's patterns should be weighted; whether
  `STRUCTURE_SPLIT_CONFIDENCE` should differ for hand-set structures; whether any structure
  should be shown at all for regions whose shares are entirely hand-set (knee, foot in part).

## 14. AI estimates for activities the knowledge base does not know (ADR 0003, rulebook 0.3.0)

**Status: no validated method exists for estimating regional load from a text description, by
a model or by a person. Every constant in this section is set by us and not validated.** The
values are relative estimates in AU on the regional scale of section 4. They are not forces,
not tissue stress and not measurements, and nothing here diagnoses or says a region is at
risk. Owner decision 2026-12-03 (`docs/decisions/0003-ai-load-estimator.md`,
`docs/research/ai-load-rules-proposal.md` section 10, decisions D1 to D12). Background:
`docs/research/ai-load-rules-sport-science.md` and `ai-load-rules-model-precision.md`.

Code: `load_engine/ai_profile.py` (rulebook constants, checks, merge, confidence, arithmetic;
pure and deterministic), `load_engine/regional.py` (`_ai_estimate`), `parser/estimator/` (the
provider call, docs/PARSER_CONTRACT.md "Estimator contract"), `services/ai_estimates.py`
(storage and scheduling, docs/DATA_MODEL.md "AI activity profiles"). `RULEBOOK_VERSION =
"0.3.0"` (0.1.0 was the rulebook before policy `always`, section 14.16; 0.3.0 adds the `sets`
row of the unit-scale table, section 14.3, with prompt 1.2.0 and schema 1.1.0: the prompt
gains that table row and the words "or sets", the schema the enum value; no other rule or
wording changed, and no model call was made for it); it is bumped whenever a level anchor, a constant, a check or the combination rule
changes. The fields this adds to the stored output (`ai_estimates`, `provenance`, `ai_state`)
came with `ENGINE_VERSION` 0.7.0 (section 6.1), an output-shape change only. Tests:
`tests/test_ai_profile.py`, `test_ai_regional.py`, `test_estimator_prompt.py`,
`test_estimator_client.py`, `test_estimator_service.py`, `test_ai_estimates_api.py`.

### 14.1 Scope and policy
- `AI_ESTIMATE_POLICY=off` (the default, D9): no estimator call is made, no profile row is read
  or written, and every estimate is exactly what the table gives (sections 1 to 13).
- `AI_ESTIMATE_POLICY=unmatched` (D2): an activity the table does not know may get a regional
  estimate from a stored AI profile. "Does not know" means the activity has no `canonical_id`
  (`no_match`) or one the current knowledge base lacks (`unknown_id`). An activity the table
  knows uses its table entry alone under this policy, also when its quantity is missing
  (`missing_quantity` stays the table's reason and no call is made).
- `AI_ESTIMATE_POLICY=always` (owner decision of 2026-12-04): everything `unmatched` does,
  and in addition an activity the table knows is sent to the estimator. Such an activity keeps
  the table's dose, unit scale and modifiers; its levels may move by at most one from the
  table's, and it falls back to the table alone when there is no usable profile. Section
  14.16. Sections 14.2 to 14.13 describe an activity the table does not know, under either
  policy.
- What the model decides: for one activity, an involvement level 0 to 5 per body region and
  load type, a unit-scale class, the nearest table activity and how well it fits, and an
  emphasis for some structures. Each comes from a fixed set.
- What code decides: every number. The engine applies the formula of section 4 to the
  athlete's stated dose with the stored levels as weights (D1, D4). The model also returns its
  own numbers; they are compared with the engine's and never stored as an estimate.
- Session-RPE load, EWMA, monotony, strain, serve counts, the surface modifier and the
  dominant-side split are not touched by any of this.

### 14.2 What is sent and what comes back
One request per activity, separate from the parse call (D12). It carries one activity
descriptor (D11): the activity's name as the athlete wrote it (cleaned, at most 120
characters), the session's sport, the activity kind, the base unit and its amount, the stated
minutes, sets, reps, count and count unit, the stated kilograms, the effort rating (the
activity's, else the session's), and the intensity band with where it came from (`stated`, `from_rpe`, `assumed`).
Never the athlete's name, id, age, the date, notes, soreness text or the session's other
activities. The system prompt is the rulebook text and the fixed lists rendered from the loaded
knowledge base; the user message adds the five nearest table activities with their levels.

One answer (`EstimatorSample`) holds, in generation order: what the model understood the
activity to be; whether it cannot estimate it and why; the reference activity (`anchor_id`,
or `none`) and its fit (`exact`, `close`, `none`); the inputs it says it used
(`stated_inputs`: base unit, amount, intensity band and source, unit-scale class); the levels
(`regions[]`: region, load type, level, rule, a short basis); structure emphasis
(`structures[]`); its own numbers (`model_values[]`) and its top regions (`ranked_regions[]`).
The model is never asked how confident it is (D8).

The intensity band is resolved by the program before the call with the rule of section 4
(activity intensity > activity RPE > session RPE > default moderate), so the model does not
choose it.

### 14.3 Dose and unit-scale classes
The dose is the athlete's own stated quantity; nothing is invented (D7).
- Base unit of an unmatched activity: `minutes` when a duration is stated, else `reps` (sets x
  reps) when both are stated, else `count` when a count is stated. With none of the three the
  activity is not described to the estimator and stays not estimated (`missing_quantity`).
- `base_units` = `duration_min`, or `sets x reps`, or `count`; `sets` for a table strength
  activity (rulebook 0.3.0).
- Intensity multiplier: the table of section 4 (very_low 0.5, low 0.75, moderate 1.0, high
  1.3, very_high 1.6).
- Unit scale: the model picks a class, the program maps it to a number (`UNIT_SCALE`):

| base unit | very_low | low | standard | high |
|---|---|---|---|---|
| minutes | 0.3 | 0.6 | 1.0 | 1.2 |
| reps | 0.1 | 0.2 | 0.3 | 0.5 |
| sets | 1 | 2 | 3 | 5 |
| count | 0.1 | 0.15 | 0.3 | 0.6 |

  The values are picked from the range the knowledge base's entries already use for that base
  unit (minutes 0.2 to 1.3, count 0.1 to 0.6; reps 0.1 to 0.5 until KB 0.7.0), so a profile
  stays on the table's scale. `sets` (rulebook 0.3.0) is the `reps` row x 10, the same
  conversion the knowledge base's strength entries got (section 4): it is the unit of a table
  strength activity under policy `always` (section 14.16). An activity the table does not know
  never gets `sets`: a stored activity states sets and reps together, so it keeps `reps`. Set by us, not validated. The class asks how demanding one base unit of the
  activity is compared with one minute of moderate continuous work.

The dose is not part of the stored profile. A later edit of minutes, sets, reps, count or
effort recomputes in the engine from the same profile, with no new call. A change of base
unit (for example minutes removed and a count left) is a different profile.

Not built from the proposal's section 3.5: "hard sets" for strength work and the scaling by
`count / expected count`. Reps are `sets x reps`, as for a table entry.

### 14.4 Involvement levels and which rule a level comes from
A level is an integer 0 to 5 for one cell (region x load type). Its weight is `level / 5`:
0, 0.2, 0.4, 0.6, 0.8, 1.0, the weight steps the knowledge base uses (`LEVEL_WEIGHT`, D4).
The anchors the model is given (set by us; the "worked indirectly" step follows the finding
that indirect work counts about half of direct work, see the sport-science report):

| Level | Muscular and neuromuscular load types | Tendon, joint, impact, deceleration, rotational |
|---|---|---|
| 5 | prime mover, worked close to its limit | top of the published loading index for that tissue |
| 4 | prime mover | upper part of the index |
| 3 | worked directly but not the main mover, or worked indirectly | middle of the index |
| 2 | assisting or stabilising | lower part of the index |
| 1 | slight | slight |
| 0 | not involved (the cell is left out) | not involved (the cell is left out) |

The prompt also says: `metabolic` belongs to `whole_body` only and an activity of 10 minutes
or more has a `whole_body` `metabolic` level above 0; `repetition` is for a region that
repeats one action many times; levels describe the activity, not the amount done. These three
are instructions to the model; no check enforces them.

Every cell names the rule its level came from (`rule`), the first that applies:
1. `published_exact`: published measurements exist for this exact exercise and region.
2. `analogy`: the level is taken from the named reference activity, adjusted by at most the
   allowed distance (section 14.6).
3. `resistance_rule`: a resistance exercise not in the table: the muscle group the exercise is
   built around is level 4, others that move the load through the range are level 2, those
   that only hold position are level 1.
4. `expert`: none of the above; the model's best placement on the anchors.

The rule sets the evidence part of confidence (section 14.8). The program cannot verify that
published data exist for an activity the table lacks, so `published_exact` counts no higher
than `analogy` and the claim is recorded (`published_claim_capped`).

Reference activity (`anchor_id`, `anchor_fit`): `exact` is the same activity under another
name, `close` the same kind of movement with a clear difference, `none` nothing close. The
levels of a reference activity are its table weights x 5, rounded.

### 14.5 Combining samples
One estimate draws `ESTIMATOR_SAMPLES` answers (default 3), one after the other. A sample that
fails transport, the stop-reason check, the schema or the checks of section 14.6 is drawn once
more (at most 2 calls per sample). When fewer than that many valid answers exist, the estimate
fails (section 14.11).

Extra samples (D5): when any cell's level differs by 2 or more between the samples
(`EXTRA_SAMPLE_RANGE`), or the samples disagree on whether the activity can be estimated,
`ESTIMATOR_EXTRA_SAMPLES` more are drawn (default 2). Those that pass join the merge; the
agreement factor then takes the extra-samples penalty whether or not the extra draws passed.
When fewer extra answers than asked for could be drawn (a provider failure, rejected answers
or the daily cap), an `agreement` / `extra_samples_incomplete` event records how many were
expected and how many arrived; the merge uses what there is.

Merge (`combine_samples`), over the valid samples:
- The activity **cannot be estimated** when at least half of the valid samples say so, or when
  no cell survives the merge.
- **Level per cell**: the median over the samples that gave an estimate, counting 0 for a
  sample that omits the cell; with an even number of samples the lower middle value. A cell
  whose median is 0 is dropped. Cells are ordered by the knowledge base's region order, then
  its load-type order.
- **Rule per cell**: the most common rule among the samples that listed the cell; a tie goes
  to the weaker claim (`expert`, then `resistance_rule`, `analogy`, `published_exact`).
- **Structure emphasis**: for each structure of an involved region that any sample listed, the
  median over the samples, counting 1.0 for a sample that does not list it (lower middle for an
  even count); kept only when it is not 1.0.
- **Unit-scale class**: the median class in the order very_low, low, standard, high (lower
  middle for an even count).
- **Reference activity**: the most common fit, a tie going to the weaker one (`none`, then
  `close`, `exact`); then the most common `anchor_id` among the samples with that fit, a tie
  going to the first id in alphabetical order. Without an id the fit is `none`.
- **Agreement** (`SampleAgreement`): over the cells any sample gave a level above 0,
  `identical_share` = the share of cells with the same level in every sample, and `max_range`
  = the largest spread in any cell.

The same samples always give the same profile. The merged profile is validated once more
against the loaded knowledge base (`validate_profile`: known ids, no repeated cell, structures
inside the involved regions, emphasis in {0.5, 1.5, 2.0}, unit scale equal to the table value
of its class, reference activity and fit consistent); a profile that fails is a failed
estimate.

### 14.6 Checks on a sample
`check_sample` runs on every answer, in this order. A sample that answers `cannot_estimate`
is accepted as such and nothing else is checked.

| Check | What the program does | Effect |
|---|---|---|
| Reference activity | An `anchor_id` the knowledge base lacks is dropped (`unknown_anchor`); a fit without an id becomes `none` (`fit_without_anchor`); an id with fit `none` is dropped | recorded |
| Ids | A level row with an unknown region or load type is dropped (`unknown_cell`); a repeated cell keeps the highest level, with the rule of the row that gave it (`duplicate_cell`) | more than 2 dropped rows (`MAX_DROPPED_ROWS`, structures included) fails the sample |
| Range | A level outside 0 to 5 is clamped (`level_clamped`) | counts as a clamp |
| Bound around the reference | With fit `exact` no cell may sit more than 1 level from the reference activity's level, with `close` more than 2 (`ANCHOR_BOUND`); no bound for `none`. Applied to every cell either side names: a cell the sample left out but the reference has is raised to the lower edge of the bound, and a cell the reference lacks is capped at the bound (`level_bounded`) | counts as a clamp |
| Structures | An unknown structure, or one whose region has no level above 0, is dropped. An emphasis outside {0.5, 1, 1.5, 2} is moved to the nearest allowed value (`emphasis_clamped`) | drop counts toward the 2 dropped rows; a moved emphasis counts as a clamp |
| Plausibility | No region with a level above 0 (`no_region`); more than 14 regions at level 2 or above (`MAX_REGIONS_AT_LEVEL_2`, `too_many_regions`) | fails the sample |
| Dose | The stated base unit, amount and intensity are compared with the dose that was sent (`base_unit_mismatch`, `base_units_mismatch`, `intensity_mismatch`) | recorded; the program's dose is used |
| Arithmetic (D1) | Each of the model's numbers is compared with `stated base_units x intensity multiplier x unit scale x level / 5`, computed from the model's own stated inputs and the levels as returned (clamped to 0 to 5, before the bound). Rows with an unknown region or load type take no part, so no model-written string reaches a check event. A difference above 2% of the recomputed value (`ARITHMETIC_TOLERANCE`), or a missing number for a cell with a level, is a mismatch (`value_mismatch`, `value_missing`) | recorded and counted; the model's number is never used |
| Ranking | The model's top 5 regions are compared, as a set, with the top 5 recomputed from the same numbers, known ids only (`top_regions_differ`) | recorded |
| Evidence | A `published_exact` claim on any cell (`published_claim_capped`) | recorded; the cap of section 14.8 applies |
| Wording | Before the checks, the model's free text (`understood_as`, `cannot_estimate_reason`, each `basis`) passes the safety-language checker; a field that fails is blanked (`text_blanked`) | recorded |

Dose, arithmetic and ranking mismatches do not fail a sample and do not change confidence in
rulebook 0.2.0. They are stored as check events (codes, ids and numbers only, never text) and
counted on the estimate (`arithmetic_mismatches`).

### 14.7 Formula for AI activities and structure emphasis
For an unmatched activity with a stored profile (`_ai_estimate`), exactly the formula of
section 4 with the profile in place of a knowledge-base entry:
```
base_units  = duration_min | sets x reps | count     (per the profile's base_unit)
scaled      = base_units x intensity_multiplier x unit_scale(base_unit, class)
exposure    = scaled x level / 5                     (per region and load type)
```
- Intensity is resolved from the session as stored, by the rule of section 4.
- No surface modifier and no dominant-side share: a profile carries neither, so an
  AI-estimated activity never adds to a side split (section 8).
- Each exposure joins the session's exposures as a contribution with `provenance: "ai"` and a
  `canonical_id` of the form `ai:<profile id>` (an opaque reference to the stored profile,
  never the athlete's words and never a knowledge-base id, which cannot contain a colon).
  Sums per region and load type, `region_totals` and the weekly aggregation of section 6 treat
  it like any other contribution.
- The activity is listed in `RegionalLoadResult.ai_estimates[]` (`AiActivityEstimate`: the
  dose, intensity, unit scale, `scaled_units`, every level with its weight, rule, value and
  confidence, the ranking, the versions and model, sample count, agreement, clamps and
  arithmetic mismatches) and not in `unmapped` or `activity_factors`.
- **Ranking** (`rank_regions`): regions by their sum over load types, largest first, then by
  id. A region shares the rank of the group above it when its value is at least 90% of that
  group's top value (`RANK_TIE_PCT = 10`); otherwise its rank is its position. Regions at 0
  are not ranked.
- **Structures** (section 13): for a contribution with provenance `ai`, the emphasis of
  section 13.4 is the profile's own factor for the structure (0.5, 1.5 or 2.0; 1.0 when not
  listed) instead of the mean over movement patterns. Everything else in section 13 is
  unchanged: base shares, renormalisation, and the structures of a region summing to the
  region.
- In weekly contributors (section 6.9) an AI contribution is named with the fixed text
  "Activity estimated by AI" and carries `provenance: "ai"`.

### 14.8 Confidence
Computed in code; the model's own confidence is never asked for (D8).
```
agreement_factor   = 0.6 + 0.4 x identical_share        (x 0.8 when extra samples were taken)
clamp_factor       = max(0.8 ^ clamps, 0.2)             (clamps summed over the valid samples)
profile_confidence = fit_factor x agreement_factor x clamp_factor
cell confidence    = evidence(rule) x profile_confidence x activity.confidence
                     x (0.8 if intensity defaulted)
```
- `fit_factor` (`FIT_FACTOR`): exact 0.9, close 0.75, none 0.5.
- `evidence(rule)` (`EVIDENCE_CONFIDENCE`): `published_exact` 0.6, `analogy` 0.4,
  `resistance_rule` 0.3, `expert` 0.3, each capped at 0.4 (`UNVERIFIED_EVIDENCE_CAP`), so
  `published_exact` counts 0.4 in practice.
- `profile_confidence` is stored with the profile and does not depend on the dose.
  `activity.confidence` is the parser's confidence in the activity; 0.8 is the
  defaulted-intensity penalty of section 4.
- The activity's own confidence (`AiActivityEstimate.confidence`) is the value-weighted mean
  of its cells' confidences. In an exposure that also holds table contributions, the exposure
  confidence is the value-weighted mean over all of them (section 4).
- The highest value a cell can reach is 0.4 x 0.9 = 0.36. A structure's confidence is again
  multiplied by 0.5 (section 13.5).
- Source: every `AiActivityEstimate` carries `source: "ai_estimated"`, and a session estimate
  with any AI-estimated activity has `source` `ai_estimated` (`compute_estimate` adds it to
  the sources of section 6.3, where it is the least certain). The week's `source` follows,
  because it is the least certain of its sessions'.

Not part of confidence in rulebook 0.2.0: arithmetic, dose and ranking mismatches.

### 14.9 Stale rule
Section 6.1's rule (`kb_version` or `engine_version` differs) is extended (`is_stale`). A
stored row whose estimate has AI parts carries `estimator_version`, the string
`rules-<rulebook>+prompt-<prompt>+schema-<schema>` (currently
`rules-0.3.0+prompt-1.2.0+schema-1.1.0`), and `estimator_model`. Such a row is also stale when
its `estimator_version` differs from the current one (`current_estimator_version()` in
`services/load.py`). The current one is that string while the policy is `unmatched` or
`always`, and the
literal `off` while the policy is off, so switching the policy off marks
every row with AI parts stale and Recompute rebuilds it from the table alone. A row without AI
parts has no `estimator_version` and never becomes stale through the estimator.

A change of the model id or the effort setting does not change `estimator_version`, so it
does not mark rows stale; it changes the profile key (section 14.10), and the next time such a
row is recomputed the activity is scheduled for a new estimate.

### 14.10 Storage, reuse, scheduling and the daily cap
- **One profile per athlete and activity description.** The key is a SHA-256 over the
  normalised name (lowercase words and digits), the session's sport, the activity kind and the
  base unit, with the knowledge-base, rulebook, prompt and schema versions, the model id, the
  effort and the two sample counts. Never the dose. The same activity described the same way
  reuses the stored profile and costs no call (D5); any of the listed items changing is a new
  key and a new estimate. A new knowledge-base version therefore means every unmatched
  activity is estimated again.
- **When an estimate is scheduled.** Only by a session write (create, either PATCH, and the
  import link, unlink and add actions that change a session) and by Recompute, and only for an
  unmatched activity with a stated quantity and no stored profile. Accepting a planned
  session (`POST /planning/proposals/{id}/accept`) creates a session and counts as a write. The write stores the
  session's estimate at once with the activity listed as `pending`. A read never schedules.
- **When it runs.** After the response, as a background task in the API process (D6): the
  athlete's pending profiles are run oldest request first, each claimed so two workers never
  run the same one, each outcome stored on its own. Then every session of the athlete that
  holds an unmatched activity with one of those keys is recomputed, so a new profile reaches
  every session that describes the activity the same way.
- **Recompute** (D4): under policy `unmatched` it also rewrites current rows that still list a
  `no_match` or `unknown_id` activity and schedules their estimates, most recent sessions
  first.
- **Daily cap** (`ESTIMATOR_DAILY_CALL_CAP`, default 60 provider calls per athlete and UTC
  day; each sample is one call). An estimate is scheduled only while the calls used or
  reserved today plus `ESTIMATOR_SAMPLES + ESTIMATOR_EXTRA_SAMPLES` (5 by default) fit under
  the cap; an estimate still in flight reserves that many. With the defaults that is at most
  12 new estimates a day. One estimate can use up to twice its reservation when samples have
  to be drawn again; its run is given whatever the cap still allows and stops when that is
  used up. Stored profiles never count. 0 schedules nothing.
- **Waiting times.** An estimate still in flight after `ESTIMATOR_PENDING_TIMEOUT_SECONDS`
  (default 900) is taken as lost (a restart loses a running task) and may be scheduled again
  by the next session write or Recompute. A failed estimate may be scheduled again after
  `ESTIMATOR_RETRY_AFTER_SECONDS` (default 3600). A `cannot_estimate` answer is kept and not
  asked again under the same key.

### 14.11 States and reasons
An unmatched activity without a usable profile stays in `unmapped` with its table reason
(`no_match` or `unknown_id`) and, under policy `unmatched`, an `ai_state`:

| `ai_state` | `ai_reason_code` | Meaning |
|---|---|---|
| `pending` | null | An estimate is scheduled or running |
| `not_estimated` | `missing_quantity` | No stated minutes, sets x reps or count; no call is made (D7) |
| `not_estimated` | `cannot_estimate` | The model answered that the text is not a physical activity it can place |
| `not_estimated` | `check_failed` | Too few valid answers and at least one was rejected by the schema or the checks, or the merged or stored profile does not validate against the loaded knowledge base |
| `not_estimated` | `provider_failed` | Too few valid answers and provider failures were the only cause (a call failed, timed out, was refused or cut off, or no key is configured), or a scheduled estimate did not come back within the pending timeout |
| `not_estimated` | `daily_cap` | The athlete's daily cap was reached, or (on a read, with nothing stored) the cap would not allow scheduling now |
| `not_estimated` | `not_requested` | No estimate has been requested yet and the cap would allow one: what a read sees before the next session write or Recompute |
| null | null | The policy is off, or the row was stored before it |

When fewer than `ESTIMATOR_SAMPLES` answers are valid, the failure is `daily_cap` if the call
budget ran out; otherwise `check_failed` if any answer was rejected by the schema or the
checks, or if no provider call failed; and `provider_failed` only when provider failures were
the sole cause. In every one of these cases the activity adds nothing to any
region (D6): no table value and no model value stands in for it.

A stored row that lists an activity as `pending` is reported as `not_estimated` /
`provider_failed` once the row's `computed_at` is older than
`ESTIMATOR_PENDING_TIMEOUT_SECONDS` (`row_to_estimate`). This happens at read time only; the
stored row is left as it is.

### 14.12 Where it appears
- Stored: `load_estimates.regional` (`ai_estimates[]`, contributions with `provenance`,
  `unmapped[].ai_state` / `ai_reason_code`), `load_estimates.estimator_version` /
  `estimator_model`, and the table `ai_activity_profiles` (docs/DATA_MODEL.md).
- `GET /load/sessions/{id}`: per activity `estimate_state` (`table`, `ai_estimated`,
  `ai_pending`, `not_estimated`), `not_estimated_reason` and `ai` (the `AiActivityEstimate`);
  the fixed formula text gains the sentence for AI-estimated activities when the session has
  any.
- `GET /load/weekly`: `sessions[].ai_estimated_activities`, `unmapped[].ai_state` /
  `ai_reason_code`, contributors with `provenance`.
- `POST /load/recompute`: `ai_estimates_scheduled`, `ai_estimates_deferred`.
- `POST /load/preview` never uses AI profiles.
Details: docs/API.md "Load endpoints".

### 14.13 Worked example
"Sled push", 20 minutes, session RPE 7, parser confidence 0.9, no table match. The athlete
stated minutes, so the base unit is minutes; RPE 7 gives intensity high (multiplier 1.3, not
defaulted). Three samples pass the checks. All three give `quadriceps` muscular 4,
`hip_glutes` muscular 4, `calves` muscular 2 and `whole_body` metabolic 3, rule `analogy`,
fit `close`, class `standard`; one also gives `trunk_obliques` muscular 1. Assume no cell
sits outside the bound of 2 levels around the reference activity, so nothing is clamped.

- Merge: the medians are 4, 4, 2 and 3; `trunk_obliques` has median 0 and is dropped.
  Agreement: 5 cells, 4 identical, `identical_share` 0.8, `max_range` 1, so no extra samples.
- Values: scaled = 20 x 1.3 x 1.0 = 26. Quadriceps 26 x 0.8 = 20.8, glutes 20.8, calves
  26 x 0.4 = 10.4, whole body 26 x 0.6 = 15.6.
- Ranking: `hip_glutes` and `quadriceps` rank 1 (equal values, ordered by id), `whole_body`
  rank 3 (15.6 is below 90% of 20.8), `calves` rank 4.
- Confidence: agreement factor 0.6 + 0.4 x 0.8 = 0.92; profile confidence 0.75 x 0.92 x 1.0 =
  0.69; each cell 0.4 x 0.69 x 0.9 = 0.2484. A structure of these regions gets 0.1242.
- The athlete later corrects the duration to 30 minutes: scaled = 39, quadriceps 31.2, from
  the same stored profile, with no new call.

### 14.14 Constants (rulebook 0.3.0)
All in `load_engine/ai_profile.py` unless noted. Status of every one: set by us, not
validated.

| Constant | Value | Used for |
|---|---|---|
| `MAX_LEVEL`, `LEVEL_WEIGHT` | 5; level / 5 | weight of a level (the knowledge base's weight steps) |
| `EMPHASIS_VALUES` | 0.5, 1.0, 1.5, 2.0 | allowed structure emphasis (1.0 is neutral and not stored) |
| `UNIT_SCALE` | table in 14.3 | unit scale per base unit and class (picked from the range the table uses) |
| `EVIDENCE_CONFIDENCE` | published_exact 0.6, analogy 0.4, resistance_rule 0.3, expert 0.3 | evidence part of confidence |
| `UNVERIFIED_EVIDENCE_CAP` | 0.4 | cap on the evidence part under policy `unmatched` |
| `FIT_FACTOR` | exact 0.9, close 0.75, none 0.5 | fit to the reference activity |
| `ANCHOR_BOUND` | exact 1, close 2, none unbounded | largest distance, in levels, from the reference; the `exact` value is also the bound for a table activity under `always` (14.16) |
| `ARITHMETIC_TOLERANCE` | 0.02 | relative tolerance between the model's number and the recomputed one |
| `EXTRA_SAMPLE_RANGE` | 2 | level spread that triggers extra samples |
| `AGREEMENT_FLOOR` | 0.6 | agreement factor when no cell is identical across samples |
| `EXTRA_SAMPLES_PENALTY` | 0.8 | factor when extra samples were taken |
| `CLAMP_PENALTY`, `CLAMP_PENALTY_FLOOR` | 0.8 per clamp, floor 0.2 | penalty for clamped or bounded values |
| `MAX_DROPPED_ROWS` | 2 | more dropped rows than this fails a sample |
| `MAX_REGIONS_AT_LEVEL_2` | 14 | more regions than this at level 2 or above fails a sample |
| `RANK_TIE_PCT` | 10 | regions within this share of a group's top value share its rank |
| `RANKED_TOP` | 5 | how many top regions the ranking check compares |
| `ATTEMPTS_PER_SAMPLE` (`parser/estimator/service.py`) | 2 | calls per sample slot (one retry) |
| `MAX_REFERENCES` (`parser/estimator/prompt.py`) | 5 | nearest table activities sent with the request |
| `MAX_NAME_CHARS` (`parser/estimator/prompt.py`) | 120 | longest activity name sent |
| Intensity multipliers, defaulted-intensity penalty 0.8 | section 4 | reused unchanged |
| `STRUCTURE_SPLIT_CONFIDENCE` 0.5 | section 13.5 | reused unchanged |

Operator settings (sample counts, cap, timeouts, model, effort): docs/DEPLOYMENT.md "AI load
estimator".

### 14.15 What is not validated, and what is not built
- No validated method exists for this estimate. Published laboratory methods disagree with
  each other for the same tissue and movement, and people differ; the evidence supports a
  coarse ordering of regions, not fine numbers (`docs/research/ai-load-rules-proposal.md`
  section 2).
- The level anchors, the rule order, the unit-scale table and every confidence constant are
  ours. A sport scientist has not reviewed them.
- Repeatability has not been measured. The proposal's targets (identical level in at least 97%
  of cells, ICC at least 0.95 with three samples) are targets, not results.
- Accuracy against experts is unknown until the panel of D10 has rated sessions. Until then
  the public wording is: estimated by an AI model under written rules; repeatable; not
  validated against experts.
- The published-order check (the order of exercises by tendon load) has not been run.
- Policy `always` is built (section 14.16) and is as unvalidated as the rest: the evaluation
  of the proposal's section 6 has not been run and no expert panel has rated anything.
- Not built: hard sets; the `count / expected count` scaling; the 0.8
  evidence level for a published per-action load with a stated count (it cannot occur for an
  activity the table lacks); a surface modifier or side share for AI-estimated activities; any
  retention job for stored profiles.
- These conditions are what D9 requires before the policy is switched on for real users
  (docs/DEPLOYMENT.md).

### 14.16 Policy `always`: activities the table knows
Owner decision of 2026-12-04 (ADR 0003, amendment): with `AI_ESTIMATE_POLICY=always` every
logged activity with a stated quantity is sent to the estimator, also one the knowledge base
knows. The default stays `off`. **Nothing here is validated against experts, and the
evaluation of the proposal's section 6 has not been run.** Activities the table does not know
are handled exactly as under `unmatched` (sections 14.1 to 14.13). This section is about an
activity the table knows. Code: `regional._table_adjustment`, `check_sample(...,
required_anchor=)`, `services/ai_estimates.py` (`covers_table_activities`, `descriptor_for`,
`profile_key`), prompt rule T. Tests: `tests/test_ai_estimates_always.py`.

**What the estimator may change, and what it may not.** For a table activity the stored
profile can only move involvement levels, each by at most one level from the table's:
```
table_level = round(table weight x 5)            (0 for a cell the entry does not have)
level       = the profile's level for the cell   (0 when the profile leaves the cell out)
if |level - table_level| > 1:  level = table_level
weight      = the table's own weight             when level == table_level
            = level / 5                          when the level moved
```
- A cell that does not move keeps the table's own weight, so **a profile that confirms the
  table changes no number**.
- A cell the entry lacks can be added at level 1 (weight 0.2) at most. A cell at table level 1
  can drop to 0 and then gives no exposure.
- Everything else stays the table's: the base unit and dose, the entry's `unit_scale`, the
  intensity band resolved by the program (section 4), the surface modifier (section 7), the
  dominant-side share (section 8), the mapping factor. The model's `unit_scale_class` is
  ignored for a table activity. The exposure formula is section 4's, with the adjusted
  weights.
- The activity stays a table activity: it is in `activity_factors` (with `ai_adjustment`),
  its contributions keep `provenance: "table"` and the entry's `canonical_id`, it is not in
  `ai_estimates`, and its structures are split by the movement patterns' emphasis (section
  13). The profile's structure emphasis is not used for a table activity.
- The profile is applied only when its reference activity is this entry with fit `exact` and
  its base unit is the entry's; otherwise the table's numbers stand.

**Request and checks.** The descriptor is built in the entry's base unit (no descriptor, and
no call, when the athlete did not state the quantity that entry needs) and carries `table_id`
and the stated `load_kg`. The matched entry is the first of the reference activities. Rule T
of the prompt tells the model to list every cell of the entry at the table's level unless
what the person wrote (the name, sets, reps, kilograms, count, stated effort) gives a
specific reason to place this session's version one level higher or lower. The program does
not rely on that instruction: in `check_sample` the reference is forced to the table entry
with fit `exact` whatever the model answered (`anchor_forced` when it answered otherwise), so
the bound of 1 level of section 14.6 applies to every cell (each bounded cell counts as a
clamp); an answer of `cannot_estimate` is invalid (`refused_table_activity`); and the limit
of 14 regions at level 2 or above does not apply, because the entry itself may be broader.
Samples are drawn and merged as in section 14.5.

**Confidence and source.** When at least one cell moved, the activity's confidence (section
4: parser confidence x mapping factor x defaulted-intensity penalty) is multiplied by the
profile's confidence factor of section 14.8 (at most 0.9, the `exact` fit factor). When
nothing moved, confidence is the table's. The session estimate's `source` becomes
`ai_estimated` only when the session has an AI-estimated activity or an adjustment that moved
a level; a profile that confirms the table leaves the source as it was. `estimator_version`
and `estimator_model` are set whenever a profile was applied, moved or not, so the stale rule
of section 14.9 covers such rows.

**Profile key.** For a table activity the key of section 14.10 also holds the entry's id and
the stated sets, reps and kilograms: a different sets x reps or weight is a different
question and a new estimate. Minutes, counts and effort are not in the key and only rescale.

**When there is no usable profile.** A table activity is never listed as unmapped and never
gets an `ai_state`. While its estimate is scheduled or running, after it failed, when the cap
deferred it, or when the athlete's quantity is missing, `ai_adjustment` is null and the
numbers are the table's alone. Nothing in the response says which of these it is.

**Recompute** under `always` also rewrites every current row that holds a table activity
without an `ai_adjustment` and schedules its estimate, most recent sessions first, within the
daily cap.

**What is recorded.** `ActivityFactors.ai_adjustment` (`AiAdjustment`): `profile_ref`,
`changed[]` (`region_id`, `load_type`, `table_level`, `level`; empty when the samples
confirmed the table), `model`, the three versions, `sample_count`, `agreement`, `clamps`. The
fixed formula text gains "; for a table activity checked by AI, a level may differ from the
table's by at most one" whenever a session has an AI estimate or an adjustment.

**Example.** Back squat, 5 x 5 at 140 kg, intensity high, parser confidence 0.8 (section
13.8: scaled = 19.5, quadriceps muscular weight 1.0, value 19.5, confidence 0.6). Suppose the
stored profile keeps every cell of the entry at the table's level and adds `forearm_wrist`
muscular at level 1, with all samples agreeing and nothing clamped (profile confidence 0.9 x
1.0 x 1.0 = 0.9). Quadriceps stays 19.5 with the table's weight. The added cell is 19.5 x 0.2
= 3.9. The activity's confidence becomes 0.6 x 0.9 = 0.54 for all its cells, and the
session's source becomes `ai_estimated`. Had the profile added nothing, every number,
the confidence and the source would be the table's.

**Limits of this policy, stated plainly.**
- The estimator does not estimate intensity. The intensity band comes from the athlete's
  stated intensity or effort rating by the program's rule, for table and non-table activities
  alike, and for a table activity the unit scale is the table's too.
- For a table activity the estimator refines which regions and load types are involved, by
  one level per cell at most. It does not change the split between muscles and tendons inside
  a region.
- An activity without a stated quantity gets no estimate, under any policy (D7).
- The one-level bound, the forced reference and the rule that an unmoved cell keeps its table
  weight are ours and not validated. Whether a moved level is closer to what an expert would
  say is unknown until the panel of D10 has rated sessions; the repeatability run and the
  published-order check of the proposal's section 6 have not been run either.
- Cost: every distinct description of a table activity (name, sets, reps, kilograms) is a
  new estimate of 3 to 5 calls or more, within `ESTIMATOR_DAILY_CALL_CAP` per athlete and
  day (12 new estimates with the defaults). Activities past the cap keep the table's numbers
  until a later write or Recompute.

## 15. Sites: joints, tendons and bone as plain counts (engine 0.8.0, KB 0.7.0)
**Expert-set, not reviewed by a sport scientist.** The muscle view (section 6.17) says nothing
about tendon, joint or bone. For those the app shows no estimate at all, only counts of what
the athlete logged, grouped by site (docs/research/medical-biomechanics-review.md 3.1, 4.2).
`load_engine/sites.py` (pure) computes them; which activities feed which count is data, in
`knowledge_base/sites.yaml`, validated by the loader. A site has no AU, no level, no share, no
colour and no comparison beyond two numbers: this week and the last completed week. No count
is a limit and none is described as too much or too little.

`GET /load/weekly`, own view only (the counts come from activities, matches and the profile):
`sites[]`, each `{id, name, facts[]}`, each fact `{key, label, value, unit, basis,
previous_week_value}`.
- `basis`: `stated` (a count or profile answer the athlete gave), `estimated` (the one
  labelled estimate: match serves from sets, section 9.4) or `logged` (summed from the log).
- `previous_week_value`: the same count over `start-7 .. start-1`; null when that week has no
  logged session, and for text.
- A count is listed when it is above 0 this week or last week; a site without a count is
  omitted. Profile text is listed only beside a count and only when the profile has a value.

| site | facts (`key`: what is counted) |
|---|---|
| `shoulder_elbow` Shoulder and elbow (racket arm) | `serves_counted`: stated serves (9.1). `match_serves_estimated`: sets x 40 for matches without a stated count (9.4), kept separate. `serve_overhead_minutes`: minutes of `tennis_serve_practice` and `tennis_overhead_drill`. |
| `wrist` Wrist | `court_minutes`: minutes of tennis activities of kind `sport_drill` or `match`. `backhand`, `playing_hand`: profile text. |
| `lower_back` Lower back | `serves_counted`, `match_serves_estimated`, `sets_played` (sets in the entered match scores), `hard_back_strength_sets`: hard sets of strength entries whose patterns include `squat` or `hinge`. |
| `hip_groin` Hip and groin | `match_and_movement_minutes`: minutes of activities of kind `match` and of `tennis_side_to_side_drill`, `tennis_footwork_drill`, `tennis_point_play`. |
| `knee` Knee (front) | `jump_landing_minutes`: minutes of activities whose patterns include `jump` or `landing`. `running_distance`: metres. `hard_lower_body_strength_sets`: hard sets of strength entries with `squat`, `hinge`, `lunge_split`, `eccentric_knee_flexion` or `hip_adduction`. |
| `shin_foot` Shin and foot | `running_distance`. `court_minutes_<surface>`: court minutes per session surface (`hard`, `indoor_hard`, `clay`, `grass`, `carpet`, `other`, `surface_not_stated`). |
| `achilles_calf` Achilles and calf | `running_distance`. `footwork_sprint_jump_minutes`: minutes of activities with `sprint`, `jump`, `landing` or `skipping_hops`, and of `tennis_footwork_drill`. |

Measures (`sites.yaml` `measure`): `serves_counted` = sum of section 9.1's `serves_of`;
`serves_estimated` = section 9.4's per-session estimate; `sets_played` = `sets_in_score`;
`minutes` = sum of `duration_min` over the selected activities (an activity without minutes
adds 0); `minutes_by_surface` = the same per session surface; `distance` = sum of
`activities.reported_distance_m` (entered by hand, migration 0029; an activity without a distance adds
0); `hard_sets` = sum of `sets` over the selected activities that were hard (section 16.2).
Running distance selects activities whose patterns include `jog` or `sprint`, and any activity
whose sport is running. Selection (`feeds`): an activity is counted once when it matches any
selector; inside a selector every key given must match; `sports` is the knowledge-base
entry's sport, or the session's sport for an activity the knowledge base does not know;
`movement_patterns` and `activity_ids` only match activities the knowledge base knows.

Limits, stated plainly: the selectors are tennis-first; minutes of a drill say nothing about
how many jumps or direction changes it held; distance exists only where the athlete typed it;
the choice of sites and of what feeds them is not validated. Tests:
`tests/test_engine_0_8_0_blocks.py`.

## 16. Strength dose as logged (engine 0.8.0)
`load_engine/strength_dose.py` (pure). `GET /load/weekly`, own view only: `strength`
(`WeeklyStrength`). Reported counts in sets, reps and kilograms. **Volume load is never
converted to AU**, never enters a load estimate and is never compared with a limit; the
regional estimate of a strength entry is section 4's (sets only).

### 16.1 Per lift
Every activity of kind `strength` in the week is one entry of a lift. A lift the knowledge
base knows is grouped by its `canonical_id` and named from it; any other is grouped by its
normalised name and keeps the athlete's own words (own view only). Per lift:
- `sets` = sum of the stated sets; `reps` = sum of `sets x reps` over the entries stating both;
- `heaviest_kg` = the largest stated weight (null when none is stated);
- `volume_load_kg` = sum of `sets x reps x kg` over the entries that state all three; the
  others are counted in `entries_without_volume` and add nothing, so a partial figure says so;
- `hard_sets` (16.2); `entries`;
- `previous_week`: the same counts over `start-7 .. start-1`; null when that week has no
  logged session; zeros for a lift absent from a logged week.
Lifts logged in either week are listed, by this week's volume load desc, then sets desc, then
name. The block also carries the week's `sets`, `volume_load_kg`, `hard_sets`,
`previous_week_logged`, `previous_week_sets`, `previous_week_volume_load_kg`,
`previous_week_hard_sets`, `hard_effort_from` (7), `unit` (`kg`) and `label` (`Reported`).

Example: back squat 4 x 5 at 100 kg (effort 8) and 3 x 10 at 60 kg (no rating, session effort
5): sets 7, reps 20 + 30 = 50, heaviest 100 kg, volume load 2000 + 1800 = 3800 kg, hard sets 4.

### 16.2 Hard sets
An entry is hard (`is_hard`, `load_engine/logged.py`) by the first rating that exists: its
stated intensity (`high` or `very_high`), else its own effort rating (7 or more), else the
session's effort rating (7 or more); with no rating it is not hard. All sets of a hard entry
are hard sets: effort is rated per entry, not per set. The cut at 7 is an expert choice for
counting, not a limit. Tests: `tests/test_engine_0_8_0_blocks.py`.
