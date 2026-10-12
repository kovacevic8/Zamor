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
acute:chronic workload. Series must be gap-free (rest days = 0).

**We do not present an acute:chronic ratio as an injury-risk indicator.** The ACWR's predictive
validity is disputed (e.g. Impellizzeri F.M. et al., 2020–2021 critiques). Comparisons are shown as
"this week vs your 4-week average" descriptors only.

## 3. Monotony and strain
Monotony = mean daily load / SD of daily load over 7 days (population SD); undefined (null) when
SD = 0. Strain = weekly total x monotony. Foster C. (1998), "Monitoring training in athletes with
reference to overtraining syndrome", Med Sci Sports Exerc.

## 4. Regional exposure (v0)
For each activity with a known `canonical_id`:
```
base_units  = duration_min | sets x reps | count     (per the KB entry's base_unit)
scaled      = base_units x intensity_multiplier x unit_scale
exposure    = scaled x weight[region][load_type]
confidence  = activity.confidence x mapping_factor x (0.8 if intensity defaulted)
```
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
`ENGINE_VERSION = "0.5.0"` (`load_engine/__init__.py`). 0.2.0 marked the aggregation outputs and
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
recomputed, never silently reinterpreted.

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

### 6.2 Per-activity factors
`RegionalLoadResult.activity_factors` records, for every mapped activity (in activity order), the
numbers section 4 used: `base_unit`, `base_units`, `intensity` and whether it was defaulted,
`intensity_multiplier`, `unit_scale`, `mapping_confidence`, `mapping_factor`,
`scaled_units = base_units x intensity_multiplier x unit_scale`, and the activity's confidence
(after the mapping factor and the defaulted-intensity penalty). From engine 0.3.0 the factors also
carry `surface`, `surface_multipliers` (section 7.4) and `dominant_side_share` (section 8.2),
null on rows stored by older engines. Unmapped activities have no factors; they are listed in
`unmapped` with a reason. The explanation text shown to athletes is the fixed string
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
  rule 3).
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
`ewma_7` / `ewma_28` are the last values of section 2's EWMA over the gap-free daily series from
the athlete's earliest logged day before `start` (or `start` itself when there is no history) to
the week end (rest days = 0). Null only when the athlete has no session at all; a week without
sessions after some history still has a (decaying) value.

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
  the current KB no longer has it). All contributors are returned, sorted by value descending then
  id; the UI truncates. Because total, load-type split and contributors are three views of the same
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
  footwork on clay adjusts ankle_foot (impact) but not the quadriceps (deceleration, 1.0 from
  engine 0.3.2) or the calves (muscular, tendon), whose numbers are the same as on a hard court.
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
same inputs give byte-identical JSON (AC2.1). `weekly_summary` raises `ValueError` instead of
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
sets x reps or count). The code is what the UI switches on; the text may be reworded without a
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
  lower-limb regions (knee, calves, ankle_foot), so the multiplier touches ground interaction
  and nothing else. `joint`, `tendon` and `muscular` also carry shoulder, elbow and forearm
  weights in the same entries, so modifying them would change upper-limb exposure for a surface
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
  `UPPER_LIMB_REGIONS = {shoulder, elbow, forearm_wrist}` (`app/knowledge/models.py`) and,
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
- Weekly: `RegionSummary.side_split` for shoulder, elbow and forearm_wrist, over the week's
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
| `region_above_previous_week` | region `change_vs_previous_week_pct > threshold` | pct | "{Region}: estimated exposure about N% above the previous week" |
| `region_below_previous_week` | region `change_vs_previous_week_pct < -threshold` | pct | "{Region}: estimated exposure about N% below the previous week"; for a region that dropped to zero (section 6.9): "{Region}: no estimated exposure logged this week, after some the previous week" |
| `few_days_logged` | `days_logged < 3` | count = days_logged | "{n} of 7 days logged this week" |
| `stale_estimates` | `stale_estimates > 0` | count | "{n} of this week's estimates use an older model version" |

- "Beyond" is strict: `|pct| > threshold_pct`. A null change (no baseline, section 6.7 / 6.9)
  is never listed. At most 3 regions, by `|pct|` descending, then region id.
- N = `|pct|` rounded half up to a whole percent (`floor(|pct| + 0.5)`), in the sentence only;
  `pct` keeps the unrounded engine value. `{Region}` is the KB body-region name.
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

`recovery_summary(metric, values) -> RecoverySummary` for `resting_hr` (bpm), `hrv_sdnn` (ms),
`hrv_rmssd` (ms, engine 0.5.0) and `sleep_min` (min), one value per date (`RecoveryValue`: date, value >= 0 and finite, source,
confidence; duplicate dates raise, the caller reduces a day to one value). **Sleep is dated by
the wake-up date** (confirmed 2026-10-11): the night of 9 to 10 Oct is the 10 Oct value, which is
also what makes `daily_load_vs_next_day_sleep` (section 11.3) pair a day with the night after it.
- **Latest** = the value with the latest date. **Window** = the 28 calendar days before it,
  `latest - 28 .. latest - 1` (the latest day excluded; older values ignored). `n` = values in
  the window.
- **Not enough data** when `n < 7`: no baseline, range or difference; descriptor
  `not_enough_data`; confidence = the latest value's confidence.
- **Baseline** = median of the window values; **usual range** = 25th to 75th percentile, both
  by linear interpolation between closest ranks (Hyndman & Fan 1996 type 7, the default of R,
  NumPy and `PERCENTILE.INC`): sort ascending, `h = (n - 1) p`,
  `q = x[floor h] + (h - floor h)(x[floor h + 1] - x[floor h])` (the median is `p = 0.5`).
- `difference = latest - median`, `difference_pct = difference / median x 100` (null when the
  median is 0).
- **Descriptor**: `above_usual` when `latest > p75`, `below_usual` when `latest < p25`, else
  `within_usual` (boundaries inclusive), compared on unrounded values.
- **Confidence** = `min(confidence of the window values and the latest) x min(1, n / 14)`: the
  weakest input bounds it, and a baseline from 7 values gets half the weight of one from 14 or
  more. **Source** = the least certain input source (section 6.3 order); `wearable` for
  imported data.
- Shape: `{metric, unit, latest_date, latest_value, baseline_start, baseline_end, n, min_n: 7,
  baseline_median, usual_low, usual_high, difference, difference_pct, descriptor, sentence,
  source, confidence, label: "Measured", engine_version}`. Empty input: everything null, `n = 0`,
  `not_enough_data`.
- **Fixed templates** (`TEMPLATES`; values rounded half up to whole bpm / ms / minutes at this
  presentation step only, sleep shown as `7 h 20 min`, dates as `10 Oct 2026`):
  - within / above / below: "Your {label} on {date} was {value}, within (above, below) your usual
    range of {low} to {high} over the last 28 days."
  - not enough data: "Your {label} on {date} was {value}. There are {n} values in the 28 days
    before it; a usual range needs at least 7."
  - empty: "No {label} values have been imported yet."
  Labels: "resting heart rate", "heart rate variability (SDNN)", "heart rate variability
  (RMSSD)", "sleep duration". The templates are shared; each metric's label makes its sentences
  its own, and both HRV labels name their statistic, so the existing SDNN sentences are
  unchanged and an RMSSD sentence can never read as SDNN (decision for J1, 2026-10-12). No readiness
  score, no good/bad or "recovered" wording, no advice; every rendering passes
  `app.safety.language.find_violations` (tests in `tests/test_engine_recovery.py`). Because the
  comparison uses unrounded values, a value just outside the range can display with the same
  rounded number as the range bound.

**Two HRV metrics, never mixed (engine 0.5.0).** Apple Health reports HRV as SDNN (standard
deviation of the beat-to-beat intervals); WHOOP and Garmin report RMSSD (root mean square of
successive differences). They are different statistics on different scales, so they are separate
metrics: `hrv_sdnn` and `hrv_rmssd` each have their own series, baseline, usual range and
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
| `weekly_load_vs_next_week_soreness` | weekly session-RPE total | mean overall soreness check-in (1-7) of the following week | week, +7 days | 8 |
| `daily_load_vs_next_day_sleep` | daily session-RPE total | sleep_min dated the next day (the night after) | day, +1 | 20 |
| `daily_load_vs_next_day_resting_hr` | daily session-RPE total | resting HR the next day | day, +1 | 20 |
| `weekly_load_vs_weekly_fatigue` | weekly session-RPE total | mean fatigue rating (1-7 check-in) of the same week | week, 0 | 8 |

(The wellness check-in has no energy scale; fatigue is the existing 1-7 field. The caller decides
which weeks and days count, e.g. logged weeks only, as in section 6.7.)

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
- **Strength** from `|rho|`: < 0.1 "no clear pattern", < 0.3 "a weak tendency", < 0.5 "a moderate
  tendency", >= 0.5 "a stronger tendency" (strength key `clear`). The top band says "stronger",
  not "clear", because samples are small (8 weeks / 20 days) and a high |rho| there can still be
  noise (safety review 2026-10-11). Thresholds and wording are expert defaults, **pending
  sport-scientist review**. **Direction**: rho > 0 "higher", < 0 "lower" (sleep: "more" /
  "less"); none for "no clear pattern".
- **Source and confidence** (CLAUDE.md rule 3; orchestrator decision 2026-10-11). The caller may
  pass `x_source` / `y_source` (default `reported`) and `x_confidence` / `y_confidence`.
  `source` = the least certain of the two (section 6.3 order), always present. A series without a
  given confidence counts **0.8** when its source is `reported` (athlete self-report) and **1.0**
  otherwise. When `status` is `shown`:
  `confidence = min(c_x, c_y) x min(1, n / (2 x min_n))`, so a result at exactly the minimum
  sample gets half the series confidence and full weight needs twice the minimum (16 weeks, 40
  days). Null when not shown (`not_enough_data`, `constant_series`). Example: weekly load and
  soreness both self-reported, 8 weeks: `0.8 x min(1, 8 / 16) = 0.4`. Expert default.
- Shape: `{analysis_id, period, x_description, y_description, n, min_n, status, rho, strength,
  direction, first, last, sentence, caveat, source, confidence, label: "Association",
  engine_version}`. No p-values, confidence intervals or predictions; `n` is shown with every
  result.
- **Fixed templates** (examples; one per analysis in `CATALOGUE`):
  - tendency: "In your data, weeks with higher estimated load tended to be followed by weeks with
    {higher|lower} soreness ratings ({strength}, {n} weeks)."; "... days with higher estimated
    load tended to be followed by nights with {more|less} sleep ({strength}, {n} days)."; "...
    followed by days with a {higher|lower} resting heart rate ..."; "... weeks with higher
    estimated load tended to be weeks with {higher|lower} fatigue ratings ...".
  - no clear pattern: "In your data, there was no clear pattern between weekly estimated load
    and the following week's soreness ratings ({n} weeks)." (and per analysis).
  - not enough data: "Not shown yet: {n} {weeks|days} have both values, and at least {min_n} are
    needed."
  - constant: "Not shown: one of the two values was the same in all {n} {weeks|days}, so there
    is no pattern to describe."
  - caveat under every result: "This describes your past data only. It does not show that one
    causes the other."
  No causal verbs (causes, leads to, because, results in, drives, due to), no "will", no
  prediction; every rendering passes the safety checker (tests in
  `tests/test_engine_associations.py`; the caveat names causation only to deny it).
