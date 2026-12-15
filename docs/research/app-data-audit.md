# App data audit: what Zamor computes and shows today

Date: 2026-12-01. Read-only audit of the code as it stands (engine `0.5.1`, knowledge base
`0.5.0`, parser prompt `1.3.1`). No file other than this one was changed. Nothing was run
except read-only scripts that counted knowledge-base entries.

Paths are relative to the repo root. "Engine" is `backend/app/load_engine/`, "KB" is
`backend/knowledge_base/`. Where the docs and the code could differ, the code was taken as the
ground truth; the two agreed everywhere checked.

Contents

1. Metric inventory
2. Accuracy findings (most serious first)
3. Noise findings
4. Gaps
5. Constraints to respect
6. What was not verified

---

## 1. Metric inventory

### 1.1 The two different "AU" scales

Everything below rests on one fact that the UI does not make clear. The app has two unrelated
quantities, both labelled AU:

| | Session-RPE load | Regional exposure |
|---|---|---|
| Formula | `duration_min * session_rpe` (`load_engine/session_rpe.py:18`) | `base * multiplier * definition.unit_scale`, then `scaled * factor * weight` (`load_engine/regional.py:181`, `:216`) |
| Inputs | session duration, session RPE (0-10) | per-activity minutes, or sets x reps, or count; intensity band; KB `unit_scale`; KB weight per region and load type; tennis surface |
| Source of the constants | Foster 2001, a published method | every constant is an in-house `expert_estimate` |
| Typical size | 60 min at RPE 6 = 360 | 60 min rally at moderate = 72 on quadriceps |
| Relation | none: regional exposure is **not** a share of the session load, is not normalised, and does not sum to it |

Weekly total, daily bars, deltas, EWMA, monotony, strain and sport mix use the first scale.
The body map, heat map, region lists, region deltas, side split and planned-vs-actual regions
use the second.

### 1.2 Per-session quantities

| Quantity | Exact formula (file:line) | Inputs and units | Missing-input behaviour |
|---|---|---|---|
| Session load | `return duration_min * session_rpe` (`session_rpe.py:18`); called only when both are present (`services/load.py:104-108`) | minutes x CR-10 RPE = AU | `None` when duration or RPE is missing. No default RPE, no default duration. |
| Session-load confidence | `return float(session.overall_confidence)` (`session_rpe.py:30`) | the LLM parser's self-reported `overall_confidence` (0-1) | `None` when duration or RPE is missing |
| Activity base units | `duration_min`, or `float(activity.sets * activity.reps)`, or `float(activity.count)` by the KB entry's `base_unit` (`regional.py:113-120`) | minutes, reps, count | `None` -> activity is `unmapped`, reason `missing_quantity`, contributes 0 everywhere (`regional.py:167-176`) |
| Activity intensity | activity `intensity` > activity `rpe` > session RPE > `MODERATE` (`regional.py:100-110`) | RPE bands `<=2 very_low, <=4 low, <=6 moderate, <=8 high, else very_high` (`regional.py:87-97`) | defaults to moderate, flagged `intensity_defaulted` |
| Intensity multiplier | `very_low 0.5, low 0.75, moderate 1.0, high 1.3, very_high 1.6` (`regional.py:27-33`) | unitless | - |
| Scaled units | `scaled = base * multiplier * definition.unit_scale` (`regional.py:181`) | "coarse equivalent of one minute of moderate work" (KB README) | - |
| Surface multiplier | clay and grass `impact` 0.9, all else 1.0; tennis KB entries only (`regional.py:43-50`, `:185-192`) | unitless | 1.0 with no surface or a non-tennis entry |
| Region x load-type exposure | `value = scaled * factor * weight` (`regional.py:216`), summed over activities (`:233`) | KB weight in [0, 1], steps of 0.2 | - |
| Region total | sum of the region's exposures **over all load types** (`regional.py:244`) | AU (regional scale) | - |
| Activity confidence | `confidence = activity.confidence * mapping_factor`, then `*= 0.8` if intensity defaulted (`regional.py:182-184`); mapping factor `low 0.5, moderate 0.75, high 0.9` (`:35-39`) | parser's per-activity confidence (LLM self-report, or 0.9 on the saved-vocabulary path, `parser/vocabulary.py:146`) | - |
| Exposure confidence | value-weighted mean of the contributing activities' confidence (`regional.py:234`) | - | - |
| Session (regional) confidence | `sum(e.value * e.confidence) / total` over exposures (`aggregate.py:67-76`) | - | `None` when nothing mapped |
| Source | least certain of session and activity sources, order `reported < wearable < video < ai_estimated` (`aggregate.py:79-83`) | - | session's own source |
| Serve count | serve practice `count`; match `count` only if `count_unit` is serve(s) (`regional.py:72-84`) | serves (a reported count, not AU) | 0 |
| Dominant-side split (session) | `dominant += share * value; non_dominant += (1 - share) * value`; `dominant_pct = dominant / split * 100` (`side.py:41-52`) | KB `dominant_side_share` (tennis entries only, `regional.py:209`); athlete handedness | `None` without handedness or without any share |
| Stale flag | `kb_version != current_kb or engine_version != current_engine` (`aggregate.py:64`) | - | - |

### 1.3 Weekly quantities (`weekly_summary`, `aggregate.py:558-654`)

A week is `start .. start+6`; the server accepts any `start` (`api/routes/load.py:41-66`). The
frontend sends the device-local Monday (`frontend/src/lib/load/week.ts:26-32`, `:46-48`).

| Quantity | Exact formula (file:line) | Missing-data rule |
|---|---|---|
| Daily load | sum of the day's session loads (`aggregate.py:110-113`) | a session with no load adds `0.0` (`_load_of`, `aggregate.py:86-88`) but still makes the day "logged" (`:119`) |
| Weekly total | `total = float(sum(loads))` (`aggregate.py:585`) | unlogged days and RPE-less sessions are both 0 |
| Days logged, completeness | `days_logged = sum(1 for day in days if day.logged)`; `completeness=days_logged / WEEK_DAYS` (`aggregate.py:586`, `:636`) | a rest day and an unlogged training day are indistinguishable |
| Monotony | `fmean(daily_loads) / sd`, `sd = pstdev(daily_loads)` over the 7 daily totals (`rolling.py:40-43`) | `None` when SD is 0; unlogged and future days count as 0 |
| Strain | `float(sum(daily_loads)) * monotony` (`rolling.py:51`) | `None` when monotony is `None` |
| EWMA 7 / EWMA 28 | `lam = 2.0 / (span_days + 1)`; `load * lam + (1.0 - lam) * result[-1]`, seeded `result = [float(daily_loads[0])]` (`rolling.py:23-26`); spans 7 and 28 (`aggregate.py:39-40`); series runs from the athlete's first logged day to the week's last day (`aggregate.py:590-594`) | `None` only with no session at all |
| Change vs previous week | `(current - previous) / previous * 100.0` (`aggregate.py:59`); previous = total of `start-7..start-1` if it has a session (`:176-183`, `:596`) | `None` when the previous week has no session or totals 0 |
| Change vs 4-week average | same `change_pct`; baseline = `fmean` of those of the 4 previous weeks that have a session **and** a total above 0 (`aggregate.py:600-607`) | `None` when none qualifies. With one qualifying week the "4-week average" is that one week. |
| Sport mix | `pct=load / total * 100.0` per session sport (`aggregate.py:269-278`) | empty when total is 0 |
| Region weekly total, by load type, by day, contributors | sums of the stored exposures (`aggregate.py:399-406`); contributor `pct=amount / total * 100.0` (`:427`) | regions with no exposure are absent, except "dropped to zero" regions (`:459-479`) |
| Region confidence | `weighted_conf[region] / total` (`aggregate.py:440`) | - |
| Region change vs previous week / 4-week average | `change_pct` on region totals (`aggregate.py:408-412`); 4-week baseline = mean over the **logged** weeks (a logged week without that region counts 0) | `None` when the previous total is 0 or no week is logged |
| Per-load-type change vs previous week | `load_type_changes` (`aggregate.py:229-243`) | `None` for a load type new this week |
| Weekly confidence | value-weighted mean of the **region** confidences (`aggregate.py:540-546`) | `None` with no regions. It does not qualify the session-RPE total. |
| Weekly source | least certain session source (`aggregate.py:549-555`) | `None` for an empty week |
| Weekly serves, deltas | sums of `serve_count`; `change_pct` vs previous week and vs mean of logged weeks (`aggregate.py:291-337`) | - |
| Weekly side split | section 1.2 formula over the week's contributions (`aggregate.py:450-454`) | - |
| `surface_adjusted` | true when a contribution used a multiplier other than 1.0 (`aggregate.py:394-398`) | - |
| Stale count | `sum(1 for session in week if session.stale)` (`aggregate.py:647`) | - |
| Window load (7 / 28 days, tournament brief) | `float(sum(daily_series(inside, first, last)))` (`aggregate.py:168`) | missing load counts 0; `sessions_with_load` reported alongside (`:170`) |

No acute:chronic ratio is computed anywhere in the engine. `ewma_7` and `ewma_28` are returned
as two separate numbers.

### 1.4 Levels and colours (frontend only)

`loadLevel(value, max)`: `share = value / max`; `>= 0.75` very high, `>= 0.5` high, `>= 0.25`
moderate, otherwise low; exactly 0 is rest (`frontend/src/lib/load/levels.ts:34-45`). `max` is
the largest of the 21 mapped regions in the same period and filter
(`frontend/src/lib/load/regionValues.ts:122`, `:130`). The backend has no level, threshold or
colour.

| Where a level or colour is derived | `max` it is relative to | file:line |
|---|---|---|
| Body figure (flat), "Carrying the most", stat cards, level pill, region dots | largest of the 21 regions in that one week, under the active load-type filter; `whole_body` excluded | `frontend/src/lib/load/regionValues.ts:122`, `:130` |
| 3D body | continuous `relative = value / maxValue`, floored at 0.04 | `frontend/src/components/load/BodyMap.tsx:388`, `:463`; `Body3D.tsx:168` |
| Heat map (7 days, or 4 weeks) | largest cell of the whole grid (global, not per row or column) | `frontend/src/components/load/Heatmap.tsx:48-50`, `:117` |
| 28-day region chart, day bars, day strip | largest day in the shown series (no level words) | `RegionHistoryCard.tsx:58`; `WeekBars.tsx:31-48` |

Colour tokens in the app theme (`frontend/src/app/app.css:41-45`): rest `#1f6b49` dark green,
low `#2fa36b` green, moderate `#c9cf4a` yellow-green, high `#f0b03c` amber, very high `#e5533d`
**red**. The CSS comment calls it "Relative to the athlete's own week, never a verdict"
(`app.css:36-40`).

Confidence words (frontend only): `>= 0.8` High, `>= 0.5` Medium, else Low
(`frontend/src/components/ui/ConfidenceBadge.tsx:6-10`); dots are 3 / 2 / 1
(`ConfidenceDots.tsx:5`, `:19-22`). The percentage is only in a tooltip.

Change wording (frontend only): rounded to the nearest 5; under 5 % reads "about the same"
(`frontend/src/lib/load/format.ts:89`, `:107`, `:134-139`). AU values are rounded to whole
units with `Math.round` (`format.ts:48`); monotony to one decimal (`format.ts:52-55`).

### 1.5 Planning and coach digest (`load_engine/planning.py`)

| Quantity | Formula (file:line) |
|---|---|
| Planned session load | `session_rpe_load(planned.duration_min, planned.session_rpe)` (`planning.py:38-42`); `None` when either is missing |
| Planned regional exposure | the same `compute_regional_exposure` on the plan (`planning.py:81`) |
| Difference, change | `actual - planned` (`planning.py:63-66`, `:101`); `change_pct(actual, planned)` (`:102`, `:122-124`) |
| Digest threshold | `DEFAULT_DIGEST_THRESHOLD_PCT = 30.0`, at most 3 regions, "few days" below 3 (`planning.py:143-148`); strict `abs(pct) > threshold_pct` (`:176-177`) |
| Digest percentage in the sentence | `math.floor(abs(pct) + 0.5)` (`planning.py:173`) |

### 1.6 Wellness, soreness, recovery, associations

| Quantity | Formula (file:line) | Scale and defaults |
|---|---|---|
| Wellness check-in | four integers: `sleep_quality`, `fatigue`, `stress`, `soreness` (`schemas/wellness.py:14-39`) | 1-7 each; "1 = worst, 7 = best for sleep; 1 = none, 7 = extreme for the others" (`schemas/wellness.py:15`) |
| Wellness 28-day mean | `sum(values) / days` over the 28 days before the date (`services/wellness.py:75-91`) | `None` under 3 logged days (`:39`) |
| "vs your usual" | `abs(value - mean) <= 0.5` -> "about your usual", else above / below (`services/wellness.py:94-102`) | fixed tolerance 0.5 on a 1-7 scale |
| Soreness entry | region id, severity 0-10, kind `soreness` or `pain` (`schemas/soreness.py:19-52`) | - |
| Pain guidance | pain entry `>= 7` in the last 7 days, or pain on 3 consecutive dates in that window (`services/soreness.py:47-52`, `:90-111`) | one fixed sentence (`:40-43`) |
| Recovery baseline (wearable resting HR, HRV SDNN, HRV RMSSD, sleep minutes) | median and 25th-75th percentile of the 28 days before the latest value (`recovery.py:33`, `:218-220`); `difference_pct = difference / median * 100.0` (`:242`) | needs 7 values (`:35`, `:197`) |
| Recovery confidence | `min(v.confidence for v in values) * min(1.0, n / FULL_CONFIDENCE_VALUES)`, 14 (`recovery.py:37`, `:150`) | - |
| Association (4 fixed analyses) | Spearman rho on lagged pairs (`associations.py:207-228`); minimum pairs `{"week": 8, "day": 20}` (`:41`); bands 0.1 / 0.3 / 0.5 (`:44-50`) | not shown under the minimum |
| Association confidence | `base_confidence * min(1.0, n / (2 * min_n))` (`associations.py:319`); a self-reported series defaults to 0.8 (`:251`) | - |
| Wearable-created session | duration from the device, RPE from the athlete, `WEARABLE_SESSION_CONFIDENCE = 0.9` (`reconcile.py:412`) | - |

Wellness and soreness feed **no load number**. Their only computed uses are the two weekly
associations (weekly mean soreness and fatigue, `services/insights.py:75-88`), the weekly
narrative facts and the pain guidance rule.

### 1.7 Where each number is displayed

Frontend paths below are under `frontend/src/`. "Simple" and "Detailed" are the per-screen
toggle; `.app-detail-only` is hidden in Simple (`app/app.css:856`), and the first render is
always Simple (`lib/load/useViewMode.ts:17-48`). `/week` redirects to `/trends`.

| Number | Screen and mode | Visible label and claim (quoted) | file:line |
|---|---|---|---|
| Weekly total | Today and Trends, both modes | "WEEKLY TOTAL · est."; info: "Every session's load this week added up. Each session is its RPE × minutes." | `components/load/LoadStat.tsx:11`, `:89`; `lib/load/method.ts:25` |
| Change vs last week | Today and Trends, both modes (pill); again in Trends Detailed | "Above last week · +10%" / "About the same as last week"; without a baseline "No previous week to compare with yet" or "Last week had no load to compare with" | `components/load/OverallLoadCard.tsx:10-13`, `:73-81`; `components/load/WeekSummary.tsx:26-27` |
| Last week's total | Today Detailed | "Last week: 630 AU, from 1 session" | `OverallLoadCard.tsx:16-18`, `:64-70` |
| Change vs 4-week average | Today and Trends, Detailed | "About 20% below your average of the last 4 weeks."; nothing when null | `OverallLoadCard.tsx:101-111` |
| Daily loads | Today Detailed (bars, no numbers), Trends Detailed (numbers) | "Load per day (AU)", "Highest day this week", "Average per day"; "Daily totals in AU. – means nothing was logged that day." | `components/load/WeekBars.tsx:31-74`; `WeekStrip.tsx:58`, `:67-69` |
| Days logged / completeness | Detailed only | "N of 7 days logged", "P% complete", "Days with nothing logged count as 0 in this week's numbers." | `components/load/CompletenessIndicator.tsx:25-50` |
| "Briefing" | Today Detailed | "**N sessions** on N days this week." "Latest: date, sport." | `components/today/BriefingCard.tsx:14-45` |
| Monotony | Trends Detailed | "Monotony"; "How even the week was: a ratio of the average day to the day-to-day spread. Blank when every day was the same." (null actually prints "Not available") | `WeekSummary.tsx:64-90`; `lib/load/format.ts:53` |
| Strain | Trends Detailed | "STRAIN · est."; "Weekly total x monotony." | `WeekSummary.tsx:64-90` |
| EWMA 7 / 28 | Trends Detailed | "Rolling daily average (7 days)" / "(28 days)"; "Per day, over about the last 7/28 days. Recent days count more." | `WeekSummary.tsx:92-115` |
| Sport mix | Trends Detailed | "By sport", AU and % | `WeekSummary.tsx:117-140` |
| Per-session load | Trends Detailed; session detail | integer AU or "Not available"; "Session load · est."; "Duration x session RPE, as you logged them." | `components/load/WeekSessionsList.tsx:47-48`; `components/session/SessionLoadCard.tsx:92-101` |
| Region totals | Today (body, "All regions"), Body, region sheet, session card (top 5) | integer AU; info: "Each matched activity's load is shared across body regions by the weights in its knowledge-base entry, then added up for the period." | `components/load/BodyMap.tsx:407-443`; `RegionList.tsx:97-127`; `lib/load/method.ts:27` |
| Region level | Today and Body, both modes ("Carrying the most": top 4, word and colour, no number); stat cards; region sheet | "Each level is relative to your other regions this week." | `components/today/CarryingMost.tsx:30-50`; `components/load/RegionStatCards.tsx:87-90`; `RegionDetail.tsx:100` |
| Whole body | Today Detailed, Body both | "WHOLE BODY (SYSTEMIC) · est."; "Metabolic and overall neuromuscular demand; not tied to one region."; info: "The part of each session's load that is not tied to one body region, added up." | `BodyMap.tsx:640-648`; `lib/load/method.ts:30` |
| Region change vs last week / 4 weeks | Body Detailed list, region sheet, Trends "Biggest changes" (both modes) | "+40% vs last week", "about 20% above your average of the last 4 weeks", "no estimate last week" | `RegionList.tsx:28-68`; `BiggestChanges.tsx` |
| Heat map | Trends, both modes | 21 x 7 (or x 4 weeks) integer AU cells on level colours; "Levels are relative to the largest cell in the grid. Every cell prints its value in AU." | `Heatmap.tsx:44`, `:139-153` |
| Region 28-day chart | region sheet | "Average of the N days shown: X AU"; "Largest day: N AU." | `RegionHistoryCard.tsx:57-59`, `:150-160` |
| Load-type split, contributors | region sheet | "N AU · P%" per load type and per activity | `RegionDetail.tsx:142`, `:181-185` |
| Side split | region sheet, session explain | "About 75% of this tennis load was on your dominant (right) side", rounded to 5; badge "Expert estimate, not yet reviewed" | `lib/tennis/side.ts:15-22`; `components/tennis/SideSplitCard.tsx:34-36` |
| Serves | Trends | "A count from your log, not a load estimate."; "+15% vs last week"; "About 20% fewer than your average of the last 4 weeks" | `lib/tennis/serves.ts:16-31` |
| Confidence | next to almost every number | High / Medium / Low word or 1-3 dots | section 1.4 |
| Explain sheet | one tap from any number | amount, "Intensity: X (assumed \| from what you logged), xM", unit scale, scaled units, match level, "Confidence: NN%", raw "Engine formula:", KB and engine versions | `lib/load/explain.ts:102-140`, `:251-274`; `components/load/ExplainPanel.tsx` |
| Weekly narrative | Trends Detailed | "Your week in words"; "Written by AI from your logged sessions and check-ins" | `components/load/NarrativeCard.tsx:20` |
| Check-in | Today | hint "1 = very low · 7 = very high" for all four ratings; after saving "Today's check-in: 5 · 3 · 2 · 4" and "Sleep: about your usual · Fatigue: above your usual" | `lib/phase3/copy.ts:28`, `:62-67`; `components/today/CheckinCard.tsx:130-134` |
| Wellness table | You | raw integers and "28-day mean" to one decimal | `components/you/WellnessTable.tsx:26-28`, `:108-118` |
| Soreness | Body | "{Soreness\|Pain} · N of 10"; "0 = none · 10 = very intense"; body map shows only an "i" marker where guidance applies | `components/soreness/SorenessList.tsx:38-42`; `lib/phase3/copy.ts:33`; `BodyMap.tsx:436-440` |
| Recovery | Recovery | latest value, "within your usual range of {low} to {high} over the last 28 days", sparkline without axes; median and difference are returned but not shown | `components/recovery/RecoveryCard.tsx`; `lib/recovery/format.ts:8-24` |
| Associations | Insights | strength word ("a weak / a moderate / a stronger tendency"), n, confidence word, caveat; rho is not shown | `components/insights/AssociationCard.tsx:21-35` |
| Plans | Plans | "Sport · N min · Session RPE N · Surface"; after logging, "Planned session load" / "Logged session load" in AU and "About N% more/less than planned" | `lib/planning/summary.ts:12-17`; `components/planning/PlannedVsActualCard.tsx:52-69`; `lib/planning/copy.ts:187-207` |
| Coach digest | Coach | fixed sentences; "Lists changes larger than 30% against each athlete's own history. The cut-off only keeps the list short." | `lib/planning/copy.ts:259-270` |
| Tournament brief | Tournament | "Last 7 days: 4 sessions, 1,240 AU, 2 matches"; "Last 28 days on clay: 180 min" | `backend/app/services/tournaments.py:342-366` |
| Equipment | You / tennis | "Restrung 12 hours of tennis ago" (`Math.round(min/60)`) | `lib/tennis/equipment.ts:20-48` |
| Ask Zamor | Ask | AI answer with citation chips ("label · date") | `lib/ask/copy.ts:51-59` |

History rows and "Recent sessions" show date, sport, minutes and activity count only: no load,
RPE or confidence (`components/session/SessionListItem.tsx:19-33`).

There is no readiness score, recovery score, risk level or acute:chronic ratio on any screen.
A search of the frontend for `ewma|acwr|acute|chronic` matches only `WeekSummary.tsx`,
`lib/load/explain.ts`, demo data and fixtures. Monotony and strain are, however, in the Ask
Zamor fact pack (`backend/app/services/coach_facts.py:146-147`), so they can appear in AI
answers.

---

## 2. Accuracy findings

Worked examples use the constants quoted in section 1; they are arithmetic on the code, not
measurements.

### A. Structural problems in what the numbers mean

**A1. Regional exposure is described as a share of session load; it is not.**
The info text says "Each matched activity's load is shared across body regions"
(`frontend/src/lib/load/method.ts:27`), "This session's load shared across body regions"
(`:35`) and, for whole body, "The part of each session's load that is not tied to one body
region" (`:30`); the 3D hint says "the more of this week's load it carried"
(`components/load/Body3D.tsx:92`). The engine computes exposure from per-activity minutes, reps
or counts and never touches the session load (`regional.py:181`, `:216`); `whole_body` is an
ordinary KB region with its own weights. Both scales print "AU" and "· est." side by side
(`components/session/SessionLoadCard.tsx:92` and `:123`). The accurate wording exists only
inside the explain sheet (`lib/load/explain.ts:107-112`).

**A2. A region's total depends on how many load types the KB entry lists for it.**
The region total sums across load types (`regional.py:244`). In `tennis_serve_practice` the
shoulder has four load types summing to 3.2 and the trunk two summing to 1.6
(`knowledge_base/activities/tennis.yaml:16`, `:19`). In `basketball_game` the knee has four
(`joint 0.6, tendon 0.8, impact 0.8, deceleration 0.8`, `basketball.yaml:58`) and is the top
region at 3.0. The body map ranking and colours therefore partly reflect how finely a region
was annotated, not only how demanding the activity is for it. Adding a load type to a region
raises its total without anything about the training changing.

**A3. The level words and colours are relative to the week's largest region, so every
non-empty week has a red "Very high" region.**
`share = value / max` (`lib/load/levels.ts:40`) with `max` from the same week
(`regionValues.ts:122`). One 20-minute mini-tennis session in a week gives a red forearm
labelled "Very high". The heat map always has at least one "V. high" cell (global grid
maximum, `Heatmap.tsx:48-50`). Red is `#e5533d` (`app/app.css:45`). The qualifier
"relative to your other regions this week" is missing on the stat cards
(`RegionStatCards.tsx:87-90`), is hidden in Body Simple, and does not name an active
load-type filter. `docs/SAFETY_AND_LANGUAGE.md:13` asks for load to be described against the
athlete's **own history**; the levels compare regions with each other inside one week and say
nothing about history. Two weeks cannot be compared by colour at all, except in the 4-week
grid, where the scale is global across the four weeks.

**A4. Regional values are printed to the whole AU although every input is coarse.**
All 163 evidence notes in the KB are `expert_estimate`; weights take five values (0.2 to 1.0),
`unit_scale` is a judgement per entry, and the intensity multiplier has five steps. The UI
prints integers everywhere (`lib/load/format.ts:48`); the week heat map alone prints 147 of
them, and "Type of load" and "What built it" add a percentage to each
(`RegionDetail.tsx:142`, `:181-185`). The percentage changes are honestly rounded to 5; the
absolute values are not.

**A5. The confidence number is mostly the LLM's self-report times a coarse constant, and it
can never read "High" for a regional number.**
`confidence = activity.confidence * mapping_factor` (`regional.py:182`). `activity.confidence`
is whatever the parser model wrote (prompt guidance only, `parser/prompt.py:406-409`), or 0.9
on the saved-phrase path. No KB entry has `mapping_confidence: high` (50 moderate, 30 low), so
the factor is at most 0.75 and the regional, session and weekly confidence can never reach the
0.8 that the UI calls "High" (`ConfidenceBadge.tsx:6-10`). With a parser confidence of 0.9 the
result is 0.675 ("Medium") for a moderate entry and 0.45 ("Low") for a low entry, for every
athlete and every week. It does not include uncertainty in the weights, `unit_scale`, the
intensity multipliers or the athlete's RPE, and I found no code that raises it after the
athlete confirms or corrects an activity (`services/sessions.py:309-337` writes the patched
fields only). In practice it reports which KB entries were used, not how accurate the number
is.

**A6. The regional confidence is shown beside session-RPE numbers it does not describe.**
`week.confidence` is the mean of the region confidences (`aggregate.py:540-546`). It is passed
as the confidence of the weekly total (`OverallLoadCard.tsx:57`, `WeekSummary.tsx:39`), last
week's total (`OverallLoadCard.tsx:69`), monotony, strain, both rolling averages
(`WeekSummary.tsx:74`, `:83`, `:100`, `:109`), the sport mix (`:121`) and the tournament brief
windows (`aggregate.py:158-164`). The per-session list shows the regional confidence next to
the session load (`WeekSessionsList.tsx:47-48`). The only disclosure is one line inside the
explain sheet (`lib/load/explain.ts:132-133`). The correct field, `session_rpe_confidence`, is
used only on the session card and the plan comparison.

### B. Missing data standing in silently

**B1. A session without RPE or duration counts as 0 AU but as a logged day.**
`_load_of` returns `0.0` (`aggregate.py:86-88`) and the day is `logged` (`:119`). The weekly
total, the deltas, both EWMAs, monotony and strain are all understated or distorted, and the
week reads as complete. Both fields are marked "optional" at review
(`components/session/SessionFields.tsx:76`, `:90`) and nothing there says the session will
have no load. After saving, the session card says "Add a duration and a session RPE to
estimate the session load." (`SessionLoadCard.tsx:27-28`), but Today and Trends show nothing:
a logged zero-load day prints "0" in the day strip, the same as rest. The rule is stated only
inside the explain sheet (`lib/load/explain.ts:139`). The 4-week mean excludes a week whose
total is 0 (`aggregate.py:600-606`) but not a week where some sessions lack RPE.

**B2. Unlogged days, rest days and future days are all 0.**
There is no rest-day record, so `completeness` cannot tell "rested" from "did not log". For
the current week the days that have not happened yet are 0 as well: on a Wednesday, "vs last
week" compares three days with seven, and monotony and strain are computed over a week that is
4/7 empty. Nothing in the frontend prorates or labels a week in progress (the only use of
`isCurrentWeek` is the week selector label, `components/load/WeekSelector.tsx:19`,
`lib/load/weekLabel.ts:7`). Simple mode shows no completeness at all.

**B3. "Average of the last 4 weeks" can be one week.**
The baseline is the mean of whichever of the four previous weeks qualify
(`aggregate.py:600-607`); the response carries no count of weeks used, and the copy always
says "your average of the last 4 weeks" (`lib/load/format.ts:165`). In an athlete's second
week it is "vs last week" shown twice under two names. Region baselines use a different rule
from the week total (any logged week counts, a missing region is 0, `aggregate.py:408-412`),
so the two "4-week" figures on one screen are not built the same way.

**B4. Session RPE is applied to every activity that has no intensity of its own.**
Priority is activity intensity, then activity RPE, then session RPE (`regional.py:100-110`).
A two-hour session at RPE 8 gives the 20-minute warm-up rally the "high" multiplier 1.3. The
parser is told to derive item intensity from the session RPE when there is one item
(`parser/prompt.py:46-49`). Per-activity RPE never affects the session load, and no copy says
so. When no RPE exists at all, "moderate" is assumed; that is flagged only in the explain
sheet as "(assumed)" (`lib/load/explain.ts:268`).

**B5. Intensity is a five-step function with jumps of up to 30 %.**
RPE 6 gives 1.0 and RPE 7 gives 1.3 (`regional.py:27-33`, `:87-97`): one RPE point changes
regional exposure by 30 % while the session load changes by 17 %. Half-point RPEs are accepted
but fall into the same bands.

**B6. An activity missing its base quantity contributes nothing, and is mislabelled.**
A mapped activity without minutes (or sets and reps, or a count) is dropped from the regional
estimate (`regional.py:167-176`). When a session has a total duration and several unquantified
items, the parser is told never to split the total (`parser/prompt.py:60-61`), so those items
add no exposure although the session load exists. The activity card looks normal; the explain
sheet files it under "Not matched" (`components/load/ExplainPanel.tsx:66-72`, `:150-160`),
and unmapped activities are listed only on Body.

### C. Rolling numbers

**C1. EWMA is seeded with the first logged day and has no warm-up.**
`result = [float(daily_loads[0])]` (`rolling.py:24`). With lambda 2/29 the first day still
carries `(27/29)^27`, about 14 %, of the 28-day value four weeks later. An athlete who starts
with a 600 AU session and logs nothing else shows a "28-day rolling daily average" of about
87 AU a month later. The values are shown from day one with no notice
(`WeekSummary.tsx:92-115`). The label "Rolling daily average (28 days)" suggests a 28-day
window; the series actually runs over the whole history (`aggregate.py:590-594`).

**C2. Monotony is undefined exactly when the week is most monotonous, and constant for a
one-session week.**
Seven identical days give SD 0 and `None` (`rolling.py:41-42`), printed "Not available"
(the hint says "Blank"). A week with a single session always gives `1 / sqrt(6)`, about 0.4,
whatever the load, so strain is then a fixed 0.41 x the total. With unlogged days as 0 the
value mostly measures how many days were logged. It is shown to one decimal with a confidence
badge that belongs to the regions (A6).

**C3. No ratio is shown; the two EWMAs sit side by side.**
No acute:chronic ratio exists in the engine or the UI (section 1.3, 1.7), which matches
`docs/LOAD_MODEL.md:18-20`. The wording is neutral. The risk is only that a reader divides the
two numbers; C1 makes that unreliable in the first two months.

### D. Knowledge base

**D1. Coverage.** 80 entries: tennis 10, strength 10, basketball 8, baseball/softball 8,
swimming 8, running 7 (+4 run entries in conditioning), soccer 7, golf 7, volleyball 7,
conditioning 6, mobility 2. 61 use minutes, 10 reps, 9 a count. `Sport` also has
`track_field` and `cycling` (`schemas/common.py:21-22`) with no entry beyond `easy_bike`.
Not present: a generic tennis session or lesson, doubles, lunges, hip thrust, rows, calf
raises, any core work other than Pallof press and Copenhagen plank, plyometrics or box jumps,
medicine-ball throws, hard cycling, rowing. Anything outside the list is `no_match` and adds
no exposure, while still adding session load.

**D2. Strength ignores the weight on the bar.** Base units are `sets * reps`
(`regional.py:116-118`); `load_kg` is stored and displayed but used nowhere in the engine
(the KB says so itself, `knowledge_base/activities/strength.yaml:22`). At RPE 8, 5x5 back
squats at 140 kg give `25 * 1.3 * 0.3 = 9.75` on quadriceps; 3x20 bodyweight squats give
`60 * 1.3 * 0.3 = 23.4`. An hour of rallying at moderate gives 72 on the same region. The
relative size of gym and court work rests entirely on `unit_scale` 0.3.

**D3. Side handling is a population constant, tennis only.** `dominant_side_share` is used
only for tennis entries (`regional.py:209`); throwing, pitching, volleyball, golf and
basketball entries have the intended share only in prose notes (KB `CHANGELOG.md`, 0.4.0).
The value does not depend on the athlete's backhand (one- or two-handed) and the parsed
`side` field is ignored (`docs/LOAD_MODEL.md:474`). Lower-limb sides are not modelled. The
sentence "About 75% of this tennis load was on your dominant side" restates the KB constant
weighted by minutes; it carries no information from the athlete beyond which drills were done.

**D4. Surface.** Only clay and grass change anything: `impact` x 0.9 for tennis entries
(`regional.py:43-50`), graded "weak evidence" from one conference abstract
(`docs/LOAD_MODEL.md:409-412`). Several tennis entries have no `impact` weight on most
regions, so the visible effect is small. No equipment modifier exists.

**D5. Counts.** Serve practice is `count * 0.15` (`tennis.yaml:13`), also scaled by the
intensity multiplier. Serves inside a match or point play add no extra shoulder exposure; a
match's serve count is counted for the serves card only when the unit says serves
(`regional.py:81-84`), and point play never (`docs/LOAD_MODEL.md:541`).

### E. Sport-specific external load the parser sees but the engine drops

| Data | Parser | Stored | Used in a number |
|---|---|---|---|
| Distance and pace | converted to a duration (`parser/prompt.py:376-377`) | not stored on sessions or activities | no |
| Wearable distance, average and max heart rate | imported | `wearable_workouts.distance_m`, `avg_hr`, `max_hr` (`db/models.py:897-899`) | no |
| Weight lifted | `load_kg` | `activities.load_kg` (`db/models.py:286`) | no |
| Sets x reps | yes | `activities.sets`, `reps` | base units for strength entries only |
| Serve and other counts | `count`, `count_unit` | `activities.count`, `count_unit` | base units for the 9 count entries; serves card |
| Side | `side` | `activities.side` | no |
| Per-activity RPE | `rpe` | `activities.rpe` | intensity band only |
| Surface | session `surface` | `sessions.surface` | impact x 0.9 on clay and grass; minutes per surface in the tournament brief |
| Match score, result, opponent level, self rating | `extras.matches` | `matches` table (`db/models.py:545-550`) | result counts for the previous tournament only; no match format (best of 3 or 5), set or game count |
| Weather | bands | `sessions.temperature_band`, `humidity_band`, `indoor` | no |
| String tension, racket | manual | `equipment.details` JSON | no; "hours since restrung" counts **all** tennis minutes after the event, identical for every racket (`services/equipment.py:60-80`) |
| Session start time | not parsed | no column ("sessions have no start time yet", `services/imports.py:845`) | no |

### F. Weeks and time zones

- The server aggregates whatever 7 days the client asks for (`api/routes/load.py:56-66`). The
  client uses the **device's** Monday (`lib/load/week.ts:26-32`); a hand-edited URL gives a
  week starting on any weekday.
- Session dates default to today in the athlete's **profile** time zone
  (`services/sessions.py:201-204`), while the frontend's "today" and week boundaries come from
  the device (`components/auth/validation.ts:112-117`). A travelling athlete can see a session
  land in a different day or week from the one the screen calls "today".
- Insights and the weekly wellness means use ISO Monday weeks in the profile time zone
  (`services/insights.py:43-46`, `:81`).
- Past weeks still say "relative to your other regions **this week**"
  (`components/today/CarryingMost.tsx:50`).

### G. Wellness, soreness, recovery, insights

**G1. The check-in scales have no anchors and opposite directions.** One hint, "1 = very low ·
7 = very high" (`lib/phase3/copy.ts:28`), covers four ratings where 7 is good for sleep and bad
for the other three (`schemas/wellness.py:15`). After saving, the values print as "5 · 3 · 2 ·
4" without labels (`CheckinCard.tsx:130-134`).

**G2. "vs your usual" uses a fixed +-0.5 on a 1-7 integer scale after three days.** With
integer ratings and a mean such as 4.4, a 5 is "above your usual" and a 4 is "about your
usual" (`services/wellness.py:39-41`, `:94-102`). The tolerance does not use the athlete's own
spread.

**G3. Two soreness scales.** Overall soreness is 1-7 in the check-in; regional soreness and
pain are 0-10. The insight "weekly load vs next week's soreness" uses the 1-7 check-in value
only (`services/insights.py:75-88`) and its title does not say which.

**G4. Regional soreness is collected and compared with nothing.** The Phase 2 calibration plan
names next-day regional soreness as the check on the regional model
(`docs/LOAD_MODEL.md:44-47`). No code compares `soreness_entries` with regional exposure; the
body map shows only a guidance marker.

**G5. Associations can read "a stronger tendency" on 8 pairs.** Minimum 8 weeks or 20 days
(`associations.py:41`); `|rho| >= 0.5` is the top band (`:44-50`). With n = 8 a rho of 0.5 is
well within chance. The weekly x series includes partly logged weeks as they are
(`services/insights.py:49-59`). The displayed confidence is `0.8 * min(1, n / 16)` for
self-reported series (`associations.py:251`, `:319`): a sample-size ramp, not a statistical
measure.

**G6. Recovery.** Median and interquartile range over 28 days from one source app, sensible
and labelled "Measured". The confidence is again a sample-size ramp (`recovery.py:150`). The
band and the sparkline can cover different 28-day windows when the latest value is not today
(reported by the frontend review; not re-checked).

### H. AI text

**H1. The weekly narrative's numbers are not checked.** `backend/app/parser/narrative.py`
validates the schema, the cited session ids and the safety word list (`:154-175`, `:208-216`,
`:230-235`); "never invent or recompute numbers" and "round percentages to the nearest 5" are
prompt instructions only (`parser/narrative_prompt.py:35`, `:38`). CLAUDE.md rule 1 is kept in
the sense that the model is given engine numbers, but nothing stops it misquoting one.

**H2. Ask Zamor checks numbers loosely.** Each number must equal some number in the cited
facts within 1e-6 (`parser/coach_qa/numbers.py:51`), with no key or unit matching
(`:322-331`), so a session count can pass as an AU value. The fact pack includes monotony and
strain (`services/coach_facts.py:146-147`) with the weaknesses in C2.

### I. Smaller defects

- "Largest day: 1 AU" is printed for a region with no load in 28 days (`max = Math.max(1, …)`,
  `RegionHistoryCard.tsx:58`, `:157-160`).
- The 28-day region average is labelled with "(confidence for this week)"
  (`RegionHistoryCard.tsx:150-154`).
- "Biggest changes" ranks by absolute percentage with no minimum size, so 1 AU to 3 AU
  outranks 400 to 600, and a region that dropped to zero (-100 %) tends to top the list
  (`lib/load/regionValues.ts:166-171`).
- The duration error says "between 1 and 600 minutes" but 0.5 passes
  (`lib/session/activityForm.ts:57-67`).
- Stale copy: "The brighter a region glows" (`Body3D.tsx:92`) and "This week in solid blue"
  (`RegionHistoryCard.tsx:158`) no longer match the green-to-red theme.
- The coach digest prints whole percentages ("about 137%", `planning.py:173`) while every
  athlete-facing change is rounded to 5.

---

## 3. Noise findings

Frontend paths are under `frontend/src/`.

1. **The same 21 region values up to five times on Today Detailed**: the body tooltips, the
   "All regions" grid (`components/load/BodyMap.tsx:407-443`), "Carrying the most"
   (`components/today/CarryingMost.tsx:30-50`), the three stat cards
   (`components/load/RegionStatCards.tsx`) and "All 21 regions"
   (`components/today/BodyThisWeek.tsx:139`, `:150`).
2. **Stat cards "Most loaded / Next highest / Least loaded"** repeat rows 1 and 2 of
   "Carrying the most"; "Least loaded" is the smallest non-zero region, usually a trivial
   value (`lib/load/regionValues.ts:156-163`).
3. **The "Briefing" card** restates the session count and days logged already on the screen,
   plus the latest session (`components/today/BriefingCard.tsx:14-45`). Days logged appears
   three times on Today Detailed; Trends shows "N of 7 days logged", "P% complete" and a bar
   for one fact (`components/load/CompletenessIndicator.tsx:31-33`).
4. **Week vs last week up to three times on Trends Detailed** (pill, "Last week:" line,
   "Compared with your history", `components/load/WeekSummary.tsx:26-27`); the 4-week sentence
   twice; daily totals twice (strip and selected-day line, `TrendsScreen.tsx:203-214`).
5. **The 147-cell heat map of integer AU** (`components/load/Heatmap.tsx`), given A2 to A4.
6. **Strain**: the product of two numbers shown beside it (`WeekSummary.tsx:64-90`).
   **Monotony** under C2.
7. **Confidence badges and dots on nearly every row.** With A5 they are almost always
   "Medium" or "Low" and vary little; the session detail carries four or more with unlabelled
   subjects, two of which are the same parse value
   (`components/session/SessionDetailScreen.tsx:426-429`, `SessionLoadCard.tsx:96`).
8. **"Type of load" and "What built it"** print AU and % per row for nine in-house load types
   (`components/load/RegionDetail.tsx:142`, `:181-185`).
9. **Two legends for one scale** on Body Detailed (heat-scale "Low/High" bar and level
   swatches); the "relative to your other regions" sentence twice.
10. **"All regions 21" tile** prints a constant as a statistic (`BodyMap.tsx:663`).
11. **KB and engine version footers** on Today, Body, Trends, the session card, Insights,
    Recovery, Digest and the plan comparison, and again inside the explain sheet
    (`components/load/BodyScreen.tsx:376-378`, `SessionLoadCard.tsx:154-156`,
    `ExplainPanel.tsx:167`).
12. **Explain sheet internals**: "Scaled units", "Confidence: NN%" and the raw "Engine
    formula:" string (`lib/load/explain.ts:251-274`).
13. **The weekly narrative** re-words numbers already on Trends, with model-chosen rounding
    and no numeric check (H1).
14. **Side-split sentence** (D3) and **equipment hours** (same figure for every racket;
    30-89 minutes reads "1 hour", `lib/tennis/equipment.ts:20-48`).
15. **Recovery card** states the latest value three times and the usual range twice;
    **association card** states n twice.
16. **Decorative**: the "Activity → Movements → Body parts → Load" line on review
    (`components/session/SessionReview.tsx:395-397`), `components/ask/AssistantWave.tsx`,
    per-activity "Reported by you" badges, the hardcoded "Detailed ·" eyebrow on the region
    sheet (`RegionDetail.tsx:96`).
17. **Serve percentage changes** computed from one or two sessions (`lib/tennis/serves.ts`).
18. **Weather bands and sport mix** are recorded or shown and feed nothing.

---

## 4. Gaps

### 4.1 Supported by data that already exists (no schema change)

| What a serious athlete or coach would expect | Existing tables and fields |
|---|---|
| Session load, RPE and duration on the history and recent-session rows | `load_estimates.session_rpe_load`, `sessions.session_rpe`, `sessions.duration_min` |
| Weekly volume in plain units: minutes on court, minutes per sport, sessions, matches | `sessions.duration_min`, `sessions.sport`, `matches` |
| Minutes per activity type (serve, rally, points, match, gym) per week | `activities.canonical_id`, `activities.duration_min` |
| Strength volume: sets x reps x kg per lift and per week, heaviest set | `activities.sets`, `reps`, `load_kg` |
| Serve counts per session and week (exists), and counts for the other eight count-based entries (pitches, sprints, golf swings) | `activities.count`, `count_unit` |
| Minutes and matches per surface (exists only inside the tournament brief) | `sessions.surface`, `matches.surface` |
| Match record: results, scores, by surface and opponent level, self rating over time | `matches.result`, `score`, `opponent_level`, `self_rating`, `surface` |
| RPE and duration trends (mean session RPE per week, hard-day count) | `sessions.session_rpe`, `duration_min` |
| A count of sessions missing RPE or duration, shown on the weekly total | `load_estimates.session_rpe_load IS NULL`; `WeeklySessionRef.session_rpe_load` is already in the weekly response |
| The number of weeks behind a "4-week average" | computable in `aggregate.py:600-607`; needs an output field only |
| Wellness trends over time against the athlete's own range | `wellness_checkins` |
| Regional soreness beside regional exposure for the same region | `soreness_entries.region_id` and the weekly `regions[]` share ids |
| Wearable duration, distance and heart rate on a linked session | `wearable_workouts.duration_min`, `distance_m`, `avg_hr`, `max_hr`, `linked_session_id` |
| Recovery median and difference from it | already returned (`baseline_median`, `difference`, `difference_pct`), not rendered |
| Planned vs done per week (minutes, sessions, load) | `planned_sessions.plan`, `accepted_session_id` |

An engine output-shape change bumps `ENGINE_VERSION` and `docs/LOAD_MODEL.md`
(`docs/LOAD_MODEL.md:76-80`), but none of the rows above needs a migration.

### 4.2 Not supported without schema or contract changes

- **Distance, pace, elevation, splits** for a logged session: no column; the parser discards
  them after deriving a duration (`ParsedActivity` has `extra="forbid"`,
  `schemas/parsed_session.py:31`).
- **Session start time**, so two sessions on one day cannot be ordered and recovery time
  between sessions is unknown.
- **Explicit rest days or "nothing to log"**, so completeness cannot separate rest from a gap.
- **Match format and volume**: best of 3 or 5, sets and games played, tiebreaks, singles or
  doubles, time on court per match. `matches.score` is a free string.
- **Per-athlete facts that change the model**: backhand type, body mass, strength reference
  values (so `load_kg` could be relative), training age, playing position.
- **Lower-limb side** and any side split outside tennis.
- **Heart-rate based internal load** (time in zones, TRIMP): only workout averages are stored.
- **Stroke or serve counts in matches**, ball speed, or any sensor-derived tennis load.
- **Which racket was used in a session** (equipment is not linked to sessions).
- **Availability**: training missed through illness or injury as its own record in the load
  model (the Phase 7b `records` table exists but the engine does not read it).
- **Per-athlete calibration** of weights or `unit_scale` (planned in
  `docs/LOAD_MODEL.md:44-47`, not built).

---

## 5. Constraints to respect

From `CLAUDE.md` ("Non-negotiable rules") and `docs/SAFETY_AND_LANGUAGE.md`.

1. **The LLM never computes load** (`CLAUDE.md:15-17`). Every number comes from
   `backend/app/load_engine/`. Any new metric (strength volume, minutes per surface) belongs
   there as a pure function. The narrative and Ask Zamor may only repeat engine numbers; H1
   and H2 are where this is weakest today.
2. **No medical or diagnostic claims** (`CLAUDE.md:18-20`; `SAFETY_AND_LANGUAGE.md:6-10`): no
   diagnosis, injury prediction, prevention promise, treatment advice, "danger zone" or red
   "risk" meters. Load is never shown as exact physiology: "Always 'Estimated ... (AU)'"
   (`SAFETY_AND_LANGUAGE.md:10`). Note that since Phase 7b the app prints "· est." and moved
   the word "Estimated" into the info panel (`frontend/src/lib/load/method.ts:1-7`).
3. **Load is described relative to the athlete's own history**
   (`SAFETY_AND_LANGUAGE.md:13`), with "estimated", "associated with", "worth reviewing".
   This limits absolute thresholds: a fixed "high load" cut-off or a population norm is out;
   a comparison with the athlete's own baseline is in. The current red "Very high" (A3) sits
   uneasily with the "no red risk meters" rule.
4. **Every estimate carries confidence and a source** (`CLAUDE.md:21-22`): `reported`,
   `wearable`, `video`, `ai_estimated`. The fields cannot be dropped from stored or returned
   estimates. How often and where they are displayed is a design choice; removing the fields
   is not.
5. **KB changes are versioned** (`CLAUDE.md:23-24`): any edit under
   `backend/knowledge_base/` bumps `version.yaml` and adds a `CHANGELOG.md` line; never
   fabricate citations; weights stay in coarse steps (KB `README.md`, rules 1-3). Region ids
   are permanent (rule 6). Engine formula or output-shape changes bump `ENGINE_VERSION` and
   update `docs/LOAD_MODEL.md`; stored rows become stale and are recomputed, not reinterpreted.
6. **Contracts before code** (`CLAUDE.md:25-26`): schema or API changes update the matching
   doc in the same change.
7. **Tests define done** (`CLAUDE.md:27-28`): `make check` must pass; no test may be deleted
   or weakened. Copy changes run through `backend/tests/test_safety_copy.py` and the checker
   in `backend/app/safety/language.py`.
8. **Pain guidance** (`SAFETY_AND_LANGUAGE.md:16-17`): severe (>= 7/10) or persistent (3+
   consecutive days, same region) pain suggests a qualified professional, without naming a
   condition. This rule must stay.
9. **AI text** passes the language checker; on violation the fallback plus the underlying
   data is shown (`SAFETY_AND_LANGUAGE.md:18-19`); answers cite the sessions they rely on.
10. **Privacy and minors** (`CLAUDE.md:30-31`; `SAFETY_AND_LANGUAGE.md:49-72`): private by
    default; per-category revocable grants through `authorize()`; no free text in shared
    payloads; wellness, soreness, journal and cycle data never reach coach views without an
    explicit grant; no adult access to a minor's data without a guardian grant; no coach to
    minor messaging; **no weight-loss, calorie-restriction or body-composition targets for
    minors**, which bears on adding body mass (gap 4.2). Comparisons are with the athlete's own
    history only; the digest is "not a ranking" (`docs/LOAD_MODEL.md:650-652`).
11. **The split and serves copy rules** (`docs/LOAD_MODEL.md:519-520`, `:530-531`): never
    "imbalance", "risk", "overload" or a "safe" number.
12. **Only build the current phase** (`CLAUDE.md:8`); a refocus is a roadmap decision to
    record in `docs/ROADMAP.md` and `docs/PROGRESS.md`.

---

## 6. What was not verified

- The engine, KB, schemas, load route and services for load, wellness, soreness and insights
  were read directly. The frontend screens, the narrative, Ask Zamor, tournaments, equipment
  and planning services were read by two delegated reviews; I re-checked the colour tokens,
  the confidence thresholds, the explain-sheet disclosure lines, the heat-map maximum and the
  `week.confidence` call sites. Other frontend line numbers are as those reviews reported
  them.
- Not opened: `docs/DESIGN.md`, `docs/API.md`, `docs/PROGRESS.md`, the demo data, the public
  landing page, `sharing/GuardianScreen.tsx`, and `reconcile.py` beyond its constants.
- `docs/DATA_MODEL.md` and `docs/PARSER_CONTRACT.md` were skimmed; column facts come from
  `backend/app/db/models.py`.
- Nothing was run against a database, so no claim here is about real athletes' data; the
  worked examples are arithmetic on the constants.
- Whether the parser model actually returns varied confidence values (A5) was not measured;
  the finding is about what the formula can produce.
- I did not find where an athlete's manual correction changes an activity's `confidence`;
  `ActivityPatch` has a `confidence` field (`schemas/session.py:156`), and whether the
  frontend ever sends it was not checked.
- Whether "Zamor doesn't store your questions or answers" (`frontend/src/lib/ask/copy.ts:18-19`)
  holds was checked only against the `coach_qa_audit` columns (`db/models.py:1039-1052`),
  which hold counts, status and timings and no text.
