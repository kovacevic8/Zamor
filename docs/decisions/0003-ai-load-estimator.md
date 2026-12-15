# ADR 0003: AI load estimator, checked by the engine
Status: accepted (owner decision 2026-12-03; D2 and D9 amended 2026-12-04, see the end).
Amends ADR 0001. Shipped switched off (`AI_ESTIMATE_POLICY=off`).

## Context
The knowledge base holds 80 activities. An activity it does not know ("no confident
knowledge-base match") gets no regional estimate at all, however long it lasted. The owner
decided on 2026-12-03 that an AI model is asked which body regions such an activity involves
and how much, under written rules, and that the result is ranked.

The research behind the decision (`docs/research/ai-load-rules-proposal.md`,
`ai-load-rules-sport-science.md`, `ai-load-rules-model-precision.md`) found that:
- no validated method exists for estimating regional load from a text description, by a model
  or by a person;
- the evidence supports a coarse ordering of regions, not fine numbers;
- a hosted model cannot be made repeatable by a setting (the estimator's model accepts no
  temperature or seed), so the same text gives different answers on different days unless the
  result is stored and reused;
- a model's free numbers and its stated confidence are less reliable than anchored levels and
  the agreement between repeated samples.

ADR 0001 said that a pure-Python engine computes every number and that the parser schema is the
only interface between the model and the engine. This ADR adds a second, narrower interface and
keeps the first half of that sentence true.

## Decision
The decisions are D1 to D12 of `docs/research/ai-load-rules-proposal.md` section 10. Condensed:

- **D1. The stored value is the checked value.** The model returns anchored involvement levels
  and its own numbers. The engine recomputes every number from the model's stated inputs with
  the existing formula; a difference above 2% is recorded and the engine's number is the one
  used. A raw model number is never stored as an estimate.
- **D2. Scope: only activities the knowledge base does not know** (policy `unmatched`). The
  table stays the source for the activities it covers. (As decided on 2026-12-03, policy
  `always` was not built. Amended on 2026-12-04, below.)
- **D3. Regions carry levels 0 to 5 per region and load type; muscles and tendons carry an
  emphasis** from {0.5, 1, 1.5, 2}. The structures of a region still sum to the region.
- **D4. One scale.** A level's weight is level / 5 (0, 0.2 ... 1.0), the knowledge base's own
  weight steps, and the same formula applies, so weeks with and without AI parts are on one
  scale. Past sessions get an estimate for their unmatched activities when the athlete runs
  Recompute, most recent sessions first.
- **D5. One model (`claude-sonnet-5-5` by default), three samples, the median level per cell;
  two more samples when any cell differs by two levels or more.** The combined profile is
  stored per athlete and reused: the same activity described the same way gives the same
  numbers and costs no further call.
- **D6. The athlete never waits.** The session saves at once; the estimate runs after the
  response. When a call or a check fails, the activity stays not estimated.
- **D7. Nothing is invented.** No stated minutes, sets x reps or count means no call and no
  estimate. Editing minutes or effort afterwards rescales in the engine, with no new call.
- **D8. Confidence is computed by the program**, never asked of the model. The source of an AI
  estimate is `ai_estimated`.
- **D9. Off by default.** It goes on for real users only after the repeatability run passes,
  the published-order check passes and counsel approves the new privacy line
  (docs/DEPLOYMENT.md "AI load estimator").
- **D10. An expert panel comes before policy `always`.** Until then the public wording is:
  estimated by an AI model under written rules; repeatable; not validated against experts.
- **D11. What is sent:** one activity descriptor (the activity's name as written, sport, kind,
  stated quantities, effort). Never the athlete's name, age, the date, notes or soreness text.
- **D12. The parser call is not changed.** The estimate is a second, separate call
  (docs/PARSER_CONTRACT.md "Estimator contract").

Where things live: the rulebook, checks, merge and arithmetic are pure functions in
`backend/app/load_engine/ai_profile.py` (docs/LOAD_MODEL.md section 14); the provider call is
in `backend/app/parser/estimator/`; storage and scheduling in
`backend/app/services/ai_estimates.py` and the table `ai_activity_profiles`
(docs/DATA_MODEL.md "AI activity profiles", migration 0027).

## What stays true from ADR 0001
- Every stored load number is computed by code. For an AI-estimated activity the engine applies
  `base_units x intensity_multiplier x unit_scale x level / 5` to the athlete's own stated
  dose. The model contributes the levels, a unit-scale class, a reference activity and an
  emphasis per structure, each from a fixed set and each checked against the loaded knowledge
  base.
- A raw model number is never stored as an estimate. The model's own numbers are compared with
  the engine's and kept only inside the stored raw samples, for audit and for the athlete's
  export.
- `load_engine/` stays pure: no database, no HTTP, no model call, no clock. It receives the
  model's answers as data.
- Same stored profile, same session and same versions give the same floats.
- Session-RPE load, EWMA, monotony and strain do not involve the estimator at all.
- With the policy off, estimates are exactly what the table gives.

## What changes
- "Same input and same knowledge-base version give the same output" now needs one more input
  for an unmatched activity: the stored profile. Two athletes who describe the same activity
  the same way can hold different profiles, because each athlete's profile comes from its own
  samples.
- A regional estimate can now rest on a model's judgement. Such contributions are marked
  (`provenance: "ai"`, `estimate_state: "ai_estimated"`) and carry a lower confidence than a
  table entry gives.
- A stored estimate with AI parts carries the estimator's versions and model and becomes stale
  when the rulebook, prompt or schema version changes, or when the policy is switched off.
- Recompute can schedule paid provider calls, within a daily cap per athlete.
- A new table holds, per athlete, the descriptor sent, every raw answer and the check results.

## Consequences
- No validated method stands behind these values. They are relative estimates in AU, not
  forces and not measurements. Every constant of the rulebook is set by us and not validated.
- Repeatability comes from storage and sampling, not from a provider setting. It has not been
  measured yet; the targets in the proposal's section 6 are targets.
- Accuracy against experts is unknown until the panel of D10 exists.
- The provider retires model versions about once a year. A new model id is a new profile key,
  so every activity is estimated again and the evaluation has to be rerun.
- The privacy text needs a new purpose line before the policy goes on for real users; that text
  belongs to the owner and counsel.

## 2026-12-04: D2 and D9 amended
The owner asked for the estimator to run on every logged entry and to estimate intensity and
location as precisely as the rules allow. Decision:

- **D2 amended.** Policy `always` is built behind the same setting
  (`AI_ESTIMATE_POLICY=always`). It does everything `unmatched` does and also sends an
  activity the knowledge base knows to the estimator. The start-up refusal of `always` is
  removed.
- **D9 amended.** The default stays `off`. The three conditions before any policy goes on for
  real users are unchanged (repeatability run, published-order check, counsel's approval of
  the privacy line), and none has been met. D10's order (an expert panel before `always`) is
  no longer enforced by the code: `always` can be switched on before the panel exists. The
  public wording of D10 still applies: not validated against experts.

What protects the numbers of an activity the table knows (docs/LOAD_MODEL.md section 14.16):
- **Forced reference.** The program sets the reference activity to the table entry with fit
  `exact`, whatever the model answered, and does not accept a refusal.
- **One-level bound.** Each cell may differ from the table's level by at most one. A cell that
  does not move keeps the table's own weight, so a profile that confirms the table changes no
  number. The dose, the unit scale, the surface modifier and the dominant-side share stay the
  table's.
- **Table fallback.** When the estimate fails, is pending, is deferred by the daily cap or
  cannot be asked for, the activity keeps the table's numbers alone.

What the amendment does not deliver: the estimator does not estimate intensity (the band comes
from the athlete's stated intensity or effort by the program's rule), and for a table activity
it does not change the split between structures inside a region. Rulebook 0.2.0, estimator
prompt 1.1.0; the engine version stays 0.7.0. Cost grows with every new description of an
activity (name, sets, reps, kilograms), within the daily cap per athlete.
