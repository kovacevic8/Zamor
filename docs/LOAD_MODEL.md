# Load model

All outputs are **relative estimates in arbitrary units (AU)**. They describe training exposure;
they are not forces, tissue stress, or injury-risk scores. Every stored estimate records
`kb_version` and `engine_version`.

## 1. Session-RPE load
`load = duration_min x session_rpe` (CR-10 scale). Foster C. et al. (2001), "A new approach to
monitoring exercise training", J Strength Cond Res. Implemented in `load_engine/session_rpe.py`.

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
`load_kg` relative to strength level, surface effects (Phase 4), heat, asymmetry (Phase 4).

## 6. Weekly aggregation (Phase 2)
Implemented in `load_engine/aggregate.py` as pure functions over the stored per-session
estimates (`SessionLoadInput`: session id, date, sport, session-RPE load, regional result,
confidence, source, stale flag). The API loads an athlete's estimates and passes them in; the
engine never touches a database or a clock. All outputs are relative descriptors in AU with
`kb_version`, `engine_version`, `unit: "AU"`, `label: "Estimated"`, a confidence and a source
(section 6.3). **None of them is an injury-risk indicator**, and no acute:chronic ratio is
produced (see section 2).

### 6.1 Engine version
`ENGINE_VERSION = "0.2.4"` (`load_engine/__init__.py`). 0.2.0 marked the aggregation outputs and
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

### 6.2 Per-activity factors
`RegionalLoadResult.activity_factors` records, for every mapped activity (in activity order), the
numbers section 4 used: `base_unit`, `base_units`, `intensity` and whether it was defaulted,
`intensity_multiplier`, `unit_scale`, `mapping_confidence`, `mapping_factor`,
`scaled_units = base_units x intensity_multiplier x unit_scale`, and the activity's confidence
(after the mapping factor and the defaulted-intensity penalty). Unmapped activities have no
factors; they are listed in `unmapped` with a reason. The explanation text shown to athletes is
the fixed string `exposure = base_units x intensity_multiplier x unit_scale x weight;
session load = duration_min x session_rpe` (`load_engine/explain.py`).

### 6.3 Per-session confidence and source
`confidence = sum(value x confidence) / sum(value)` over the session's exposures (value-weighted
mean); null when nothing was mapped.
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
  (`start-28..start-22`, ..., `start-7..start-1`) **that have at least one logged day**; null when
  none has. Unlogged weeks are excluded rather than counted as 0 so that gaps in logging do not
  masquerade as a rise in load.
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
    is 0. A logged week in which the region has no exposure contributes 0 to the mean, exactly
    as a logged week without session-RPE load is a 0 term in section 6.7; unlogged weeks are
    excluded for the same reason as there (a gap in logging must not read as a rise). Because
    "logged" ignores the session-RPE load, a baseline week of RPE-less sessions with exposures
    gives a region baseline even though the week-level `previous` is 0 (null delta).
  Regions present only in the baseline weeks and not in the current week are not listed
  (unchanged rule). Like the week-level descriptors these are "vs your 4-week average"
  comparisons, never a ratio labelled as risk.
Regions are sorted by total descending, then region id. The weekly `confidence` is the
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
