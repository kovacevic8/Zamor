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
