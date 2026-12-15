# Getting precise, repeatable and auditable load numbers out of a language model

Research report, 2026-12-03. Scope: the owner decision of 2026-12-03 that the AI model itself
returns the per-region and per-structure load numbers for each logged session, following a
written rulebook. Question: how to make those numbers as accurate, repeatable and auditable as
possible, and how to prove it.

No code or other document was changed. This report conflicts with current project rules; see
section 9.

How the evidence was gathered:
- Anthropic documentation pages were fetched on 2026-12-03 and are quoted from the fetched text.
- Papers were read by two research passes through a page-fetch tool that returns an extract of
  the page, not the raw PDF. Each reference in section 11 says "full text read", "abstract only"
  or "not read". Numbers from tables (Atil et al. especially) should be spot-checked against the
  PDF before they are quoted outside this report.
- Repository facts come from the files named in the text.

---

## 1. Summary

**The recommendation in one paragraph.** Ask the model for the judgement, not the arithmetic. For
each activity the model returns a coarse, anchored profile: which regions are involved, a level
0 to 5 per region and load type, a small set of structure emphasis factors, the dose inputs it
read from the text, and the rule and anchor it applied. It may also return its own computed
numbers. The program recomputes every number from those stated inputs with the rulebook's
formulas, checks the model's arithmetic against its own, range-checks everything, takes the
median of three samples, and stores the result under a key so the same activity always returns
the same numbers. Known activities keep their knowledge-base entry as the anchor; the model may
move away from it only in bounded steps with a stated reason. The existing deterministic engine
stays as the calculator and as the fallback when the model fails.

**Why not "just ask for the numbers":**

| Finding | Evidence | Consequence |
|---|---|---|
| Identical calls do not return identical answers, and there is no setting that makes them | Anthropic glossary: "Even with temperature set to 0, the results will not be fully deterministic". `temperature`, `top_p`, `top_k` are removed on current models. There is no seed parameter in the documentation read. Atil 2024: identical raw output on 0 to 46% of items over 10 runs for GPT-4o on several tasks at temperature 0 with a seed | Repeatability has to be engineered in the program: coarse levels, median of samples, stored results |
| Free numbers clump and anchor on each other | Stureborg 2024: 1 to 100 scores pile up at 70 to 100 with peaks at round values; scores given together correlate 0.979 against 0.315 for humans. Gondara 2026: a 0 to 100 scale carries 7 to 12 usable levels | Use 6 anchored levels, not decimals. Do not trust a second decimal |
| Models make arithmetic slips; programs do not | Chen 2022: moving the computation into code raised accuracy by about 12 points on average, more on financial data | The program does every multiplication and sum |
| The model's own confidence is not informative | Xiong 2024: stated confidence sits at 80 to 100% in multiples of 5; AUROC 55 to 63, near chance | Confidence is computed by the program from sample agreement, anchor match and clamps |
| Nobody has validated this task | No study found of an LLM estimating per-muscle or per-region training load, or MET from free text. Experts themselves agree poorly on unstructured ratings (ICC 0.14, and -0.08 to 0.25 in two 2026 studies) | A gold standard must be built, and the expert ceiling measured first |

**Repeatability target.** A stored estimate is returned unchanged every time (100% by
construction). On fresh calls with the store bypassed: single-call ICC(3,1) for region scores of
at least 0.90, median-of-three at least 0.95, and at least 90% of cells at exactly the same level.
These are design targets, not measured values; section 8.4 says how to measure them.

**What changes in the code path** (found while checking the documentation):
- The current client forces a tool call (`tool_choice: {"type": "tool"}`,
  `backend/app/parser/client.py`). That returns a 400 on Claude Opus 5.5, Sonnet 5.5 and
  Fable 5.2. The new call should use `output_config.format` with a JSON schema.
- The parser's model, `claude-haiku-4-5-20251001`, is listed as "Not sooner than October 15,
  2026" for retirement. That date has passed; it is still Active, but a deprecation notice can
  now arrive with 60 days' warning.

---

## 2. Evidence on LLM numeric judgement

### 2.1 Test-retest variability across identical calls

| Study | Setting | Result |
|---|---|---|
| Atil et al. 2024 | 5 models, temperature 0, fixed seed, 10 runs, 8 tasks | Accuracy varied by up to 15% across runs. GPT-4o identical raw output across 10 runs: 46.0% (navigation), 36.8% (logical deduction), 0.0% (college maths), 4.6% (accounting). Identical parsed answer: 99.6%, 99.6%, 50.0%, 66.7%. Shorter outputs were more stable |
| Franc et al. 2024 | GPT-4, START triage from text vignettes, 391 vignettes x 9 prompts x 10 repeats | Accuracy 63.9%. Only 49.3% of prompt-vignette pairs gave the same class in all 10 trials. Repeat-call noise was 14% of total variation; prompt wording 4.1% |
| Haldar and Hockenmaier 2025 | 3 open models as judges, 3 runs, temperature 0.6 | Intra-rater Krippendorff alpha 0.33 to 0.79 (SummaC), 0.27 to 0.56 (MT-Bench). One model gave the same judgement on all 3 runs in 61.3% of cases |
| Stureborg et al. 2024 | GPT-4 scoring summaries | Self-agreement alpha 0.587, below human inter-annotator 0.659 |
| Hackl et al. 2023 | GPT-4, temperature 0, rubric 1 to 5, same prompt over 14 weeks | ICC 0.999 within April to June; 0.944 when a July run is compared. Average-measures ICC on a test set with deliberately extreme answers, so inflated |
| Jung et al. 2025 | GPT-4o and 4o-mini scoring clinical reasoning, each scored twice | Test-retest ICC about 0.76 to 0.87; best for the large model at low temperature |
| Lee 2026 | GPT-4.1, Claude Sonnet 4.6, Gemini 2.5 Flash, exercise prescriptions, temperature 0, 20 repeats | GPT-4.1 produced 100% unique texts; Gemini 27.5% unique |
| Schroeder and Wood-Doughty 2024 | Local 7 to 8B models, 100 replications | At temperature 0 with a fixed seed on local hardware, reliability was 1. At temperature 0.25 to 1.0 it was 0.42 to 0.80 |

Reading: on hosted APIs a single call is one draw from a distribution. The parsed, short,
categorical part of an answer is far more stable than the raw text. The triage study is the
closest analogue to this project (apply a written rule set to a text description, return a
class) and found run-to-run noise larger than prompt-wording noise.

### 2.2 Prompt wording, order, scale, anchoring, round numbers

- **Scale format.** Stureborg 2024: on a 1 to 100 scale, 64,000 predictions fell mostly between
  70 and 100 with peaks at 60, 70, 80, 90, 95. A 1 to 10 scale agreed best with humans (Kendall
  tau 0.428, against 0.383 for 1 to 100 and 0.339 for 1 to 5 stars). Li et al. 2026: pooled
  human-LLM ICC 0.853 on 0 to 5, 0.805 on 0 to 10, 0.840 on 0 to 100. Gondara et al. 2026
  (abstract): "A 0-100 scale is worth only 7-12 equally used levels". Liu et al. 2023 (G-Eval):
  models "usually only output integer scores, even when the prompt explicitly requests decimal
  values".
- **Anchoring within one answer.** Stureborg 2024: when several attributes are scored in one
  call, the second score follows the first (r = 0.979 for GPT-4, 0.315 for humans), and
  agreement with humans falls with position in the output (tau 0.400 first, 0.359 third). Their
  recipe: coarse scale, one attribute per generation.
- **Wording and order.** Jo et al. 2026 (abstract): changing one element of the rating scale
  shifts normalised scores by about 0.10 and changes the category of about 20% of texts; rubric
  prompting did not reduce this. Sclar et al. 2024 (abstract): formatting-only changes moved
  accuracy by up to 76 points on one small model. Pezeshkpour and Hruschka 2023 (abstract):
  reordering multiple-choice options moved accuracy by 13 to 75%.
- **Anchoring on hints.** Lou and Sun 2024 (abstract, no numbers): models follow biased numeric
  hints, and "ignore the anchor" instructions were insufficient.

Reading: a prompt is a measuring instrument. Any change to wording, order or scale is a change
of instrument and needs a new version number and a re-run of the evaluation. A list of 21 region
scores in one free answer will be internally anchored; the mitigation available here is coarse
levels tied to written anchors and reference entries, plus a per-activity (short) output.

### 2.3 Arithmetic

- Chen et al. 2022 (Program of Thoughts): writing the computation as a program and running it
  beat step-by-step reasoning on every data set tested (GSM8K 63.1 to 71.6; FinQA 40.4 to 64.5;
  about 12 points on average). A calculator bolted onto reasoning gave "only mild improvement"
  (GSM8K 65.4): the gain comes from the program owning the whole computation.
- Deng et al. 2023: few-shot GPT-4 multiplied two 4-digit numbers correctly 4% of the time
  without written steps and 77% with them; 5-digit: 0% and 44%.
- No paper was found that measures multi-step arithmetic reliability of 2025 to 2026 frontier
  models. The evidence is from 2022 to 2024 models. Current models are much stronger, but "much
  stronger" is not "never wrong", and a program costs nothing.

### 2.4 Temperature, structured output, reasoning, model size

- **Temperature.** It is no longer a choice on this API (section 4.2). Where it could be varied,
  lower temperature did not make hosted models repeatable (Atil 2024), and Li 2026 found
  agreement "largely insensitive to temperature" between 0.1 and 1.0. Miller 2024 (Anthropic):
  "Do not lower the sampling temperature just to shrink variance"; resample instead.
- **Structured output.** Tam et al. 2024 reported large drops under JSON constraints on
  reasoning tasks (GPT-3.5 on GSM8K 76.6 to 49.3) and gains on classification. The paper's own
  analysis traces much of the drop to key order: the answer key came before the reason key in
  100% of the failing responses. A vendor rebuttal (Kurt, dottxt, not peer reviewed) re-ran one
  model with matched prompts and found no drop (0.77 against 0.78). Kumar et al. 2026 (abstract
  only) report that reasoning-first schemas match free-form accuracy and answer-first schemas
  lose it. Reading: constrained output is safe when the inputs and basis come before the number
  in the schema, and when the model can reason before the constrained part.
- **Reasoning.** No controlled study was found that measures the same model with thinking on
  and off for run-to-run consistency of numeric scores. Cross-model comparisons (Haldar 2025)
  are confounded with model family.
- **Model size.** Jung et al. 2025: model size was the dominant factor; human-LLM ICC under
  0.20 for the small model and 0.41 to 0.57 for the large one (human-human 0.45). Xiong 2024:
  larger models are better calibrated (ECE 18.0 against 37.7). Counterpoint, Atil 2024: GPT-4o
  was less repeatable in raw output than GPT-3.5 on several tasks. Bigger is more accurate; it
  is not automatically more repeatable.

### 2.5 LLMs as estimators in neighbouring domains

| Study | Task | Agreement |
|---|---|---|
| Hua et al. 2025 (NutriBench) | Carbohydrate grams from a text meal description, 12 models | Best model within 7.5 g on 66.8% of meals, MAE 8.61 g. On a 72-meal subset: nutritionists unaided 42.5%, with look-up 59.7%, GPT-4o 60.6%. Error grows with the number of items and the quantity |
| Chen et al. 2025 (abstract) | Symptom severity score from interview transcripts, 409 patients | Concordance 0.84, ICC 0.73 against clinicians |
| Franc et al. 2024 | START triage class from text | 63.9% correct, 32.9% over-triage |
| Kim and Jo 2024 | Essay scoring against a rubric | QWK 0.567 (GPT-4, rubric); 0.776 with pairwise comparison instead of absolute scoring |
| Kucia et al. 2026 | Essay scoring, holistic against multi-trait rubric | QWK 0.53 to 0.60 holistic; 0.24 to 0.41 multi-trait. Longer rubric prompts did worse for traits |
| O'Hara et al. 2025 (not read, search snippet) | Nutrients from meal photographs | ICC against dietitians 0.31 to 0.67 |
| Wu et al. 2026 (systematic review, 52 reports) | LLM exercise prescriptions | Only 5 of 52 reports stated model settings and 17 of 52 the number of repetitions; one inter-rater ICC of 0.79 |

**Not found:** any study of an LLM estimating muscle activation, per-muscle or per-region
training load, or MET from free text, against EMG, modelling or experts. This project would be
producing the first such validation for its own use.

Reading: for a "text description to physiological number" task the realistic expectation is
roughly unaided-professional accuracy with errors that grow with session complexity, and
agreement in the "moderate to good" band (ICC 0.5 to 0.85), not "excellent".

---

## 3. Techniques that measurably improve precision and consistency

| Technique | Evidence | Verdict for this project |
|---|---|---|
| Anchored levels instead of free numbers | Coarse scales match or beat fine ones (Stureborg 2024, Li 2026); 7 to 12 usable levels on 0 to 100 (Gondara 2026). Rubrics alone give mixed results (Kim and Jo 2024, Kucia 2026, Jo 2026) | Use. Six levels (0 to 5) that map to the knowledge base's existing weight steps 0, 0.2 ... 1.0. Tie each level to named reference activities, not to adjectives |
| Model returns inputs and rule; code recomputes | Program of Thoughts: about +12 points (Chen 2022). No frontier-model study | Use. This is the core of the design |
| Few-shot anchors from a reference table | Anthropic "Increase output consistency": examples are "more effective than abstract instructions"; retrieval "to ground Claude's responses in a fixed information set". NutriBench: look-up lifted nutritionists from 42% to 60% | Use. The knowledge-base entry for the activity, or its nearest neighbours, is put in the request |
| Decomposition: classify first, then quantify | CheckEval (Lee 2025, abstract): binary checklist questions raised agreement between evaluator models by 0.45 and lowered variance. Anthropic: "Chain prompts for complex tasks" | Use. Stage 1 parse (exists). Stage 2: which regions, then level per region and load type. Arithmetic is stage 3, in code |
| Self-consistency: several samples, take the median, flag disagreement | Majority vote over 3 runs: +1.2 to +2.5 points of balanced accuracy (Haldar 2025). Miller 2024: going from 1 to 2 samples cut variance by a third in his example. Limit: repeated samples are correlated (ICC 0.50 to 0.93), so ten ratings are worth 1.07 to 1.81 independent ones (Zhang and Martinez 2025, abstract) | Use with k = 3. It removes sampling noise, not the model's systematic error. Disagreement is the best available uncertainty signal (Xiong 2024: AUROC 73.0 from 5-sample consistency against 55 for stated confidence) |
| Constrained output and JSON schema | Guaranteed schema-valid output (Anthropic). Accuracy risk only with answer-first schemas (Tam 2024) | Use `output_config.format`. Put inputs and basis before values; mark every field required |
| Tool use so the model calls a calculator | A calculator added to reasoning gave little (Chen 2022); the gain is in code owning the computation | Not needed. One round trip more, and the same result is obtained by recomputing after the call |
| Retrieval of reference entries | As "few-shot anchors" above | Use. Deterministic retrieval by `canonical_id`, then by movement pattern and sport |
| Caching results | Not a research question; it is the only way to get exact repeatability on a non-deterministic service | Use. Content-addressed store keyed on the normalised activity, rule version, prompt version and model |
| Versioning prompt and rule set | Model behaviour drifts between versions (Chen, Zaharia and Zou 2023: one task fell from 84% to 51% between two GPT-4 versions). TRIPOD-LLM items 6a, 6c, 7c, 18 require model, settings, date and re-reporting on update | Use. Already the project's habit (`PROMPT_VERSION`, `kb_version`, `engine_version`) |
| Verbalised confidence | Poorly calibrated: 80 to 100% in multiples of 5, AUROC near chance (Xiong 2024). Better than token probabilities on some tasks (Tian 2023, abstract) | Do not gate on it. Store it; compute the reported confidence in code |
| Pairwise comparison instead of absolute scoring | QWK 0.567 to 0.776 (Kim and Jo 2024) | Use inside the rubric: "at least as demanding on the shoulder as reference X, less than reference Y" is how a level is defined |
| Calibration against human labels | LLM-Rubric (Hashemi 2024, abstract): a small calibration layer halved RMS error | Later. Needs the gold set first; then a per-level correction table can be fitted and versioned |

---

## 4. Anthropic API specifics (documentation fetched 2026-12-03)

### 4.1 Structured outputs

- `output_config: {format: {type: "json_schema", schema: ...}}` returns JSON in the text block.
  "Structured outputs guarantee schema-compliant responses through constrained decoding."
  Available on every current model. `strict: true` on a tool gives the same guarantee for tool
  inputs.
- **Not supported in the schema:** numeric constraints (`minimum`, `maximum`, `multipleOf`),
  string length limits, array limits other than `minItems` 0 or 1, recursion,
  `additionalProperties` other than `false`. So ranges are checked by the program, never by the
  schema.
- **Complexity limits:** at most 24 optional parameters and 16 union-typed parameters (for
  example `["number", "null"]`) across the request; a further internal limit gives 400 "Schema is
  too complex for compilation". The current `ParsedSession` has many nullable fields; the new
  schema should make every field required and use explicit sentinel values.
- **Property order:** "required properties appear first, followed by optional properties", in
  schema order. With all fields required, the schema order is the generation order, which is how
  "inputs and basis before the number" is enforced.
- **Enum casing** is not guaranteed; compare ids case-insensitively (the project's ids are
  lowercase snake case, so this is cheap).
- **Not guaranteed valid** when `stop_reason` is `refusal` or `max_tokens`. Both must be checked
  before parsing. "A property that asks for the model's thinking or step-by-step reasoning might
  lead to a `reasoning_extraction` refusal. Ask for a short explanation instead."
- **With thinking:** "Grammars apply only to Claude's direct output, not to tool use calls, tool
  results, or thinking tags ... allowing Claude to think freely while still producing structured
  output in the final response." This removes the main risk found by Tam 2024.
- First use of a schema compiles a grammar (extra latency once); compiled grammars are cached 24
  hours from last use. Changing `output_config.format` invalidates the prompt cache.
- Works with the Batch API, streaming and token counting. Incompatible with citations.

### 4.2 Temperature, seed, determinism

- Deprecations page: `temperature`, `top_p`, `top_k` are "Removed in API version `2026-10-21`"
  (400 error); on earlier API versions a non-default value returns 400 on Claude 4.7 and later
  models. Recommended replacement: "Omit and use prompting to guide model behavior."
- Glossary: "Even with temperature set to 0, the results will not be fully deterministic, and
  identical inputs might produce different outputs across API calls."
- No seed parameter appears in any page read for this report.
- Model ids: "Each Claude model ID identifies a pinned version of the model ... Anthropic does
  not update the weights or configuration of an existing model ID." But: "the serving
  infrastructure around the model can change over time ... Occasionally, infrastructure updates
  produce minor differences in observable behavior even when the model ID and weights have not
  changed."

Consequence: there is no API setting that gives repeatability. A pinned model id fixes the
weights, not the output. Only a stored result is exactly repeatable.

### 4.3 Thinking and forced tool use

| Model | Thinking | Forced `tool_choice` (`any` / `tool`) | Default effort |
|---|---|---|---|
| `claude-fable-5-2` | Always on | 400 | high |
| `claude-opus-5-5` | Always on | 400 | medium |
| `claude-sonnet-5-5` | Adaptive; cannot be set to disabled | 400 | high |
| `claude-haiku-5-5` | Adaptive, on by default | Accepted, but the response then has no thinking | medium |

Sources: Models overview (thinking, default effort) and pricing page (the tool-use token table
has no "any, tool" figure for Opus 5.5 and Sonnet 5.5), both fetched; the 400 on forced tool
choice and the Haiku 5.5 behaviour are from Anthropic's migration reference bundled with the
developer tooling, not re-fetched.

Consequence: use `output_config.format` for the estimate, not a forced tool call. Thinking stays
on; depth is set with `output_config.effort`. The current parser's forced tool call
(`build_request_kwargs`) will fail the day its model is moved to Sonnet 5.5 or Opus 5.5.

### 4.4 Prompt caching for the rulebook

- Minimum cacheable prefix: 512 tokens on Haiku 5.5, Sonnet 5.5, Opus 5.5 and Fable 5.2 (4,096
  on Haiku 4.5). A 3 to 6 thousand token rulebook caches on all current models.
- Lifetime 5 minutes (write 1.25x input price) or 1 hour (write 2x); a read refreshes the
  lifetime at no charge. Read price: 0.1x input on Haiku 5.5, 0.05x on Sonnet 5.5 and Opus 5.5,
  0.025x on Fable 5.2.
- Order is tools, then system, then messages; a change earlier invalidates everything after it.
  Changing effort or the output schema can invalidate the cache, so both must be constant per
  rule-set version.
- Concurrent first requests do not share a write: send the first sample, wait for its response
  to start, then send the other samples.
- The repository already places a breakpoint after the fixed rules (`cached_system_blocks`).

### 4.5 Batch API for re-computation

- 50% off input and output; combinable with prompt caching (use the 1-hour lifetime).
- Up to 100,000 requests or 256 MB per batch; most finish within 1 hour; expire at 24 hours;
  results kept 29 days; results in any order, matched by `custom_id`.
- Supports structured outputs. Does not support `stream`, `speed`, `fallbacks`, `max_tokens: 0`.
- **Not eligible for zero data retention**: "29-day retention; async storage required." Requests
  and results sit on Anthropic's side for up to 29 days unless the batch is deleted through the
  API after processing.

### 4.6 Model pinning and retirement

- All current ids are pinned snapshots. "For publicly released models, Anthropic gives at least
  60 days' notice before retirement." After retirement the API returns 404.
- Committed dates: Haiku 5.5 not sooner than 2027-10-07; Sonnet 5.5 2027-09-28; Opus 5.5
  2027-09-22; Fable 5.2 2027-11-09. Haiku 4.5: "Not sooner than October 15, 2026" (passed).
- Consequence: the estimating model will be retired roughly once a year. Every estimate must
  record the model id, and the evaluation must be re-run on the replacement before switching
  (section 8.5). Old estimates cannot be regenerated on a retired model.

### 4.7 Cost and latency

Prices per million tokens (pricing page): Haiku 5.5 $0.10 in / $0.50 out (prompts up to 100k
tokens); Sonnet 5.5 $2 / $10; Opus 5.5 $4 / $20; Fable 5.2 $8 / $40. Thinking tokens are billed
as output.

Estimate for one estimation call. Assumptions, to be replaced by measured `usage` figures:
cached prefix 8,000 tokens (rulebook 5,000, region and structure catalogue and anchors 3,000);
600 uncached input tokens; 4,000 output tokens including thinking.

| Model | Warm call | Cold call (5-minute cache write) | Three samples, warm | Batch, single call | Per athlete per month (20 sessions, 3 samples, no result store hits) |
|---|---|---|---|---|---|
| Haiku 5.5 | $0.002 | $0.003 | $0.006 | $0.001 | $0.13 |
| Sonnet 5.5 | $0.042 | $0.061 | $0.13 | $0.021 | $2.50 |
| Opus 5.5 | $0.084 | $0.12 | $0.25 | $0.042 | $5.00 |
| Fable 5.2 | $0.17 | $0.25 | $0.50 | $0.083 | $10.00 |

Output tokens are 95% of the cost. The result store of section 7.3 removes most calls for
athletes who repeat their training (the same serve practice, the same lifts).

Latency: the documentation gives only a relative ranking (Haiku "Fastest", Sonnet "Fast", Opus
and Fable "Moderate") and says it depends on prompt length, output length and effort. No
absolute figure was found. It must be measured in the evaluation (p50, p95). The design in
section 7 does not make the athlete wait for it.

### 4.8 Data handling

- "Retained data is never used for model training without your express permission."
- Fable 5.2 is a Covered Model: it requires 30-day retention of prompts and outputs and is not
  available under zero data retention.
- Zero data retention is a contract arrangement requested through sales; structured outputs and
  prompt caching are eligible, the Batch API is not.
- "If a chat or session is flagged, Anthropic may retain inputs and outputs for up to 2 years."
- The standard commercial retention period is on a separate policy page that was not read.

---

## 5. Validation design

### 5.1 What "accurate" can mean here

There is no instrument that measures "load on the left infraspinatus from a tennis session".
`docs/LOAD_MODEL.md` section 13 already says no validated method exists for splitting load
between the muscles of a region. So accuracy is agreement with two imperfect references:

1. **Published measurements for single exercises** (objective, narrow).
2. **A panel of sport scientists and physiotherapists** (broad, noisy).

Both must be reported separately, with the panel's own agreement shown beside the AI's.

### 5.2 Objective anchors

| Anchor | What it gives | Limits |
|---|---|---|
| Scattone Silva et al. 2024: patellar tendon loading index for 35 exercises, three tiers (decline single-leg squat 0.747 ... 20 cm step up 0.187) | A published rank order for the `knee` region and `patellar_tendon` | 20 adults, modelled, abstract only read |
| Baxter et al. 2021: Achilles tendon load, 0.5 to 7.3 bodyweights across exercises | Rank order for `achilles` | 8 adults; per-exercise values not read |
| Sancho et al. 2023: Achilles forces in 12 rehabilitation exercises | Second rank order for `achilles` | Abstract only |
| Shoulder EMG: Reinold 2004 and 2007, Escamilla and Andrews 2009 (tennis serve and volley 40 to 113% MVIC; serratus anterior about 75% in serve and volleys) | Within-study ordering of muscles and exercises for `shoulder`, `upper_back` | See below |
| Hip EMG: Boren 2011 (gluteus medius 103% in side plank abduction ... ), Distefano 2009, Contreras 2015 (hip thrust against squat) | Within-study ordering for `hip_glutes`, `quadriceps`, `hamstrings` | See below |
| %MVIC bands: low 0 to 20, moderate 21 to 40, high 41 to 60, very high over 60 (Edwards 2017, restated by Riek 2023) | A published four-band scale to map onto levels | The often-cited origin (Digiovine 1992) could not be confirmed |
| 2024 Adult Compendium (Herrmann 2024): 1,114 activities with MET values | Anchor for `whole_body` metabolic demand | Individual values not read |

EMG limits (Vigotsky et al. 2018, full text): heterogeneity and movement "preclude the deduction
of muscle force from normalized sEMG signals"; "Comparing sEMG signals between different
exercises that do not control for these variables should be avoided." Standard deviations are
about half the mean (Reinold 2007: middle deltoid 77 +/- 44% MVIC). Dynamic values exceed 100%
(Contreras 2015 peaks of 216%). So EMG anchors are used for **rank order within one study and
for coarse bands only**, never as a cross-study number the AI must hit.

The anchor set is small (perhaps 80 to 150 exercise-structure pairs) and covers single
exercises, not mixed sessions. It tests the level assignment, not the dose arithmetic.

### 5.3 Expert panel

- **Measure the ceiling first.** Unstructured expert ratings can be nearly unrelated to each
  other: ICC(2,3) = 0.139 (Choi 2026), -0.08 to 0.25 (Bayala 2026), against 0.68 to 0.79 in
  more structured tasks (Fu 2026, Wu 2026). The panel must use the same anchored levels and the
  same written anchors as the model.
- **Experts rank better than they scale.** Final-year physiotherapy students ranked 16
  exercises by patellar tendon force with Kendall tau 0.617 against a model, and systematically
  overestimated magnitude (Hagen 2023, conference abstract). Validate ranking and level
  separately.
- **Protocol** (COSMIN 2020, Koo and Li 2016): raters blind to each other and to the AI; same
  written session text and the same parsed structure the model sees; region level 0 to 5 per
  activity and for the session; top five regions ranked; a subset rated twice two weeks apart for
  the experts' own test-retest. One Delphi-style round to settle the anchor wording before the
  main rating.
- **Structures.** Rating 114 structures for each session is not feasible. Rate structures on a
  subset of single-exercise activities only, within region, and rely on the published anchors.
- **Input noise.** Session RPE itself has test-retest ICC from 0.55 to 0.95 and coefficients of
  variation of 28 to 39% in controlled retests (Haddad 2017, Wallace 2014, Scott 2013).
  Validate the mapping from a fixed parsed session to numbers; then run a sensitivity analysis
  with RPE moved by one band.

### 5.4 Statistics

| Question | Statistic | Source |
|---|---|---|
| Do the experts agree (ceiling)? | ICC, two-way random, absolute agreement, single rater and mean of k, judged on the 95% interval; Kendall's W on rankings | Koo and Li 2016; Shrout and Fleiss 1979 |
| AI level against panel mean | ICC two-way mixed, absolute agreement; Lin's concordance coefficient; weighted kappa on levels | Koo and Li 2016; Lin 1989; COSMIN 2020 |
| Bias and spread | Bland-Altman mean difference and limits of agreement with intervals | Bland and Altman 1986, 1999 |
| AI against one expert, fairly | Leave-one-out: each expert against the mean of the others, compared with the AI against the same mean | Inference from the expert-ceiling evidence |
| Region ranking | Kendall tau-b; top-3 and top-5 overlap; tie-aware rank-biased overlap | Hagen 2023 precedent; Webber 2010; Corsi and Urbano 2024 |
| Repeatability of the AI | ICC(3,1) absolute agreement across fresh runs; typical error (within-item SD); share of cells with identical level; tau between runs | Koo and Li 2016; Hopkins 2000; COSMIN 2020 |
| Uncertainty | Standard errors clustered on session (cells within a session are not independent), or cluster bootstrap | Miller 2024: clustered errors "can be over three times as large as naive standard errors" |
| Version change | Paired differences on the frozen set, with a pre-declared margin | Miller 2024 |
| Reporting | Model id, settings, date of inference, annotator agreement, re-report on update | TRIPOD-LLM 2025 items 6a, 6c, 7c, 8b, 18; GRRAS 2011 |

Koo and Li bands (for the interval, not the point): under 0.5 poor, 0.5 to 0.75 moderate, 0.75
to 0.9 good, over 0.9 excellent.

### 5.5 Sample sizes

| Goal | Raters | Sessions needed | Source |
|---|---|---|---|
| Show ICC above 0.7 when it is truly 0.8, 90% power | 3 | 110 | Mondal et al. 2024, Table 5 |
| Same | 5 | 85 | Computed from the Walter formula as given in Mondal 2024 |
| Same, 80% power | 3 | 80 | Computed |
| Estimate ICC near 0.8 within +/- 0.1 | 3 | 36 | Computed from the Bonett formula |
| Minimum for any reliability study | 3 | 30 | Koo and Li 2016 |
| Repeatability | 3 or more trials | about 50 items | Hopkins 2000 |
| Limits of agreement within +/- 0.34 SD | - | 100 | Bland, sample-size note |

Recommendation: **120 sessions rated by 3 to 5 blinded experts**, drawn to be heterogeneous
(all ten sports, single-exercise and mixed sessions, light to maximal, known and unknown
drills), preceded by a **30-session pilot** whose only purpose is to measure expert agreement
and fix the anchor wording. If the pilot's single-expert ICC is under 0.5, the rating protocol
is changed before any money is spent on the main set.

### 5.6 How the existing evaluation extends

Today (`evals/parser/`, `backend/app/parser/eval_runner.py`, `make eval-parser`):
- 84 gold cases in `gold.jsonl`, one JSON object per line, validity enforced in `make check` by
  `backend/tests/test_eval_gold_set.py`, and a round trip through the fake client.
- A paid live run, sequential, **one call per case**, scored field by field with tolerances,
  exit code 0 only above thresholds (canonical id 85%, numeric 90%), results recorded per prompt
  version in `docs/PROGRESS.md`.
- No repeated calls, no confidence intervals, no expert-derived labels.

Extension, same shape:
- `evals/load_rules/anchors.jsonl`: one line per published anchor (exercise, structure or
  region, study, within-study rank or band, citation). Free to build; checkable today.
- `evals/load_rules/gold.jsonl`: one line per rated session: the input text, the frozen
  `ParsedSession`, each expert's levels and ranking (rater ids anonymised), the panel mean.
- `evals/load_rules/repeat.jsonl`: 60 activities for the repeatability run.
- Runner options: `--repeats K` (fresh calls, store bypassed), `--model`, `--effort`,
  `--samples`. Output: the statistics of 5.4 with clustered bootstrap intervals, cost and
  latency percentiles, and every guard-rail event (clamp, arithmetic mismatch, refusal).
- Offline tests in `make check`: gold and anchor files are valid; every id exists in the
  knowledge base; a fake client replaying stored model answers reproduces the stored numbers
  byte for byte (this is the regression test for the recompute code).
- The exit code follows the thresholds of section 8.3. Results are recorded per rule-set
  version, prompt version and model id.

---

## 6. Where a model-returned number is better, where it is worse

| | Model-returned | Hand-set table (today) |
|---|---|---|
| Unknown drills | Estimates something sensible by analogy. Today an unmapped activity contributes no regional load at all (`unmapped` list) | Nothing until a curator adds an entry |
| Context in the text ("light", "to failure", "one-arm", "paused", "on sand") | Can read it and shift levels | Only what the schema captures: one intensity band, one surface |
| Variants and combinations (a drill that is half serve, half footwork) | Can blend | One entry per id; nearest id wins |
| Coverage of 114 structures | Has broad anatomical knowledge; can vary emphasis per exercise | 32 hand-written emphasis maps with three factor values |
| Repeatability | A draw from a distribution; needs samples and a store | Exact |
| Drift | Changes when the model is replaced (about yearly) or the serving stack changes | Changes only when someone edits the file |
| Explainability | A stated basis that may be a rationalisation | The entry and the formula are the explanation |
| Arithmetic | Can slip | Cannot |
| Auditability | Only if everything is stored | Free |
| Cost and latency | Cents and seconds per activity | None |
| Validity | Unvalidated | Also unvalidated ("expert placeholders", `docs/LOAD_MODEL.md` section 4) |
| Failure modes | Refusal, timeout, truncated output, a plausible wrong answer | Missing entry |

The last two rows matter most. Neither approach is validated today. The model's advantage is
coverage and context; the table's advantage is that it is the same tomorrow. A model that
returns free decimals for 135 quantities gives up the table's advantages and gains precision
only in appearance.

**The design that keeps both:** the model does what a knowledge curator does, at request time. It
writes (or adjusts) an entry-shaped profile for the activity in the table's own coarse vocabulary.
The deterministic engine then computes every number from that profile, exactly as it does from
a hand-written entry. Hand-written entries remain the anchors and the first choice. The model's
profile is stored, versioned and reused, so it behaves like a table entry from then on.

---

## 7. Recommended design

### 7.1 Call pattern

1. **Parse** (exists): text to `ParsedSession`. Unchanged, except that its model and its forced
   tool call need the migration noted in section 4.3.
2. **Look up** each activity's profile in the result store (7.3). A hit ends here: no model call.
3. **Estimate** each activity without a stored profile, one request per activity, three samples.
   - Model: start the evaluation on `claude-opus-5-5`, the documentation's stated starting point,
     and test `claude-sonnet-5-5` and `claude-haiku-5-5` on the same frozen set. Use the
     cheapest model that passes the thresholds of 8.3 and is not worse than Opus 5.5 by more
     than the pre-declared margin. One model for all production estimates: mixing models is
     mixing raters.
   - Thinking on (it cannot be turned off on Opus 5.5). Effort: sweep low, medium, high in the
     evaluation; start at medium. Effort is part of the versioned configuration.
   - No sampling parameters (not accepted). No forced tool call. `output_config.format` with the
     schema of 7.2.
   - System prompt: the rulebook, the region, load-type and structure catalogues, the level
     anchors. Fixed per rule-set version and cached. User message: the activity descriptor and
     the retrieved reference entries.
   - Send sample 1; when its response has started, send samples 2 and 3 (cache hit).
   - Why per activity: shorter outputs are more stable (Atil 2024); errors grow with the number
     of items (NutriBench); profiles are reusable across sessions and athletes.
4. **Combine**: per cell, the median level of the three samples. If any cell's range is 2 levels
   or more, or the samples disagree on whether a region is involved at all, take two more
   samples (five in total), use the median, and lower the confidence.
5. **Compute** every number in the program (7.4), using the session's dose.
6. **Do not block the athlete.** The session is saved at once with the existing deterministic
   estimate for known activities. The model's profile is attached when ready. If the model call
   fails, the deterministic estimate stands.

### 7.2 Response schema

All fields required; no nullable types; ids are enums from the knowledge base. Order matters:
inputs and basis first, values last.

**Request (user message), per activity:**

| Field | Content |
|---|---|
| `activity` | `name_raw` (flattened as the parser already does), `canonical_id` or `"none"`, `kind`, `sport`, `side`, stated modifiers |
| `dose` | sets, reps, load in kg, duration, count and unit, intensity band and where it came from (stated, from RPE, defaulted) |
| `surface` | as parsed |
| `references` | the knowledge-base entry for `canonical_id` if any; otherwise the 3 to 5 nearest entries by movement pattern and sport, each with its regions and weights |

**Response, per activity:**

| Field | Type | Meaning |
|---|---|---|
| `activity_understood_as` | short string | One line: what the model takes the activity to be |
| `anchor_id` | enum of activity ids, or `"none"` | The reference entry the profile starts from |
| `anchor_fit` | `exact`, `close`, `loose`, `none` | How well the anchor matches |
| `movement_patterns` | list of pattern ids | From the fixed list of 33 |
| `dose_basis` | `{base_unit, base_units, intensity_band, intensity_source}` | The inputs the model read; the program compares them with the parse |
| `regions` | list of `{region_id, load_type, level, delta_from_anchor, rule_id, basis}` | `level` 0 to 5; `delta_from_anchor` in -2..+2 (0 when no anchor); `rule_id` names the rulebook rule applied; `basis` is at most 200 characters and names the fact used, not a chain of reasoning. Only cells with level above 0 |
| `structures` | list of `{structure_id, emphasis, rule_id, basis}` | `emphasis` one of 0.5, 1.0, 1.5, 2.0. Only structures that differ from 1.0 |
| `dominant_side_share` | one of 0.5, 0.55 ... 1.0 | Upper-limb regions only; 0.5 when not applicable |
| `model_values` | list of `{region_id, load_type, value}` | The model's own computed exposure per cell, by the rulebook formula. Checked, never stored as the estimate |
| `ranked_regions` | list of region ids | The model's own top five. Checked against the computed ranking |
| `stated_confidence` | `low`, `moderate`, `high` | Stored as an input only |
| `cannot_estimate` | boolean plus short reason | True when the text does not describe a physical activity |

Session level and whole-athlete level have no model fields: the program builds them from the
activity rows.

Level definition in the rulebook (indicative; the anchors are the definition):

| Level | Weight | Anchor wording |
|---|---|---|
| 0 | 0.0 | Not meaningfully involved |
| 1 | 0.2 | Stabilises or assists lightly (reference: neck in a serve) |
| 2 | 0.4 | Clear secondary involvement (reference: knee and calves in a serve) |
| 3 | 0.6 | Major contributor, not the limiting one (reference: elbow in a serve) |
| 4 | 0.8 | Primary driver (reference: shoulder muscular demand in a serve) |
| 5 | 1.0 | The defining demand of the activity (reference: quadriceps in a back squat; trunk rotation in a serve) |

The weights are the knowledge base's existing 0.2 steps, so a model profile and a hand-written
entry are interchangeable in the engine.

### 7.3 Result store

- Key: hash of (normalised activity descriptor without dose, modifiers, sport, side, surface
  class, rule-set version, prompt version, schema version, model id, effort, sample count).
  Dose is not in the key: the profile does not depend on it; the arithmetic does.
- Value: the combined profile, every raw sample, and the metadata of 7.6.
- A profile is immutable. A new rule-set version, prompt version or model id produces a new row;
  the old one is kept.
- An athlete-specific confirmed mapping (the existing vocabulary) wins over a stored profile.

### 7.4 What the program computes

Using `docs/LOAD_MODEL.md` section 4 unchanged:

```
weight(region, load_type) = level / 5
scaled                    = base_units x intensity_multiplier x unit_scale     (unit_scale from the anchor entry,
                                                                                or from the rulebook's table per base_unit and kind)
exposure(region, lt)      = scaled x surface_multiplier x weight
structure value           = section 13.4, with the profile's emphasis factors
region ranking            = regions by total, then id
```

The structures of a region still sum to the region. The session and week totals, EWMA, monotony
and strain are untouched.

### 7.5 Checks after every call

| Check | Rule | On failure |
|---|---|---|
| Transport and stop reason | `stop_reason` is `end_turn`; not `refusal`, not `max_tokens` | Retry once; then fall back |
| Schema | Parses and validates in Pydantic (the API does not enforce ranges) | Retry once with the errors, as the parser does; then fall back |
| Ids | Every region, load type, structure, pattern and anchor id exists; case-insensitive match; a structure belongs to a region that has a non-zero level | Drop the row, record the event; more than 2 dropped rows fails the sample |
| Ranges | `level` in 0..5; `emphasis` in the allowed set; `delta_from_anchor` in -2..+2 and consistent with the anchor's weight; `dominant_side_share` in 0.5..1 | Clamp to the range, record a clamp event, lower confidence |
| Anchor bound | With `anchor_fit` `exact`, no cell more than 1 level from the entry; `close`, 2 levels | Clamp to the bound, record |
| Dose agreement | `dose_basis` equals the parse (units, count, band) | Use the parse; record a mismatch |
| Arithmetic | Each `model_values` entry within 2% of the recomputed value | Use the recomputed value; record. A mismatch rate above 5% in a week is an alert |
| Ranking | `ranked_regions` equals the computed top five as a set | Use the computed ranking; record |
| Monotonic rules | More dose never gives less exposure; a higher intensity band never gives less; `whole_body` metabolic level is not 0 for an activity of 10 minutes or more | These hold by construction in code; they are property tests on the code, and sanity checks on the profile |
| Plausibility | At least 1 region; at most 14 regions at level 2 or more; a lower-limb-only pattern set has no upper-limb level above 2 without a stated rule | Fail the sample |
| Sample agreement | Section 7.1 step 4 | Extra samples; lower confidence |
| Safety language | `basis` and `activity_understood_as` pass `backend/app/safety/language.py`; they are never shown to users without it | Scrub; record |

**Fallback order:** stored profile; fresh model profile; knowledge-base entry through the
existing engine; nothing (the activity is listed as not estimated, as `unmapped` is today). The
fallback used is recorded in `method`.

### 7.6 What is stored with every estimate

`source` stays one of the four values of CLAUDE.md rule 3. A hand-written entry computed by the
engine keeps today's source; anything whose levels came from the model is `ai_estimated`.

| Field | Content |
|---|---|
| `source`, `confidence` | Required by rule 3 |
| `method` | `kb_entry`, `ai_profile_anchored`, `ai_profile_unanchored`, `fallback_kb_after_ai_failure` |
| `model_id`, `effort`, `api_version`, `sdk_version` | As sent |
| `rule_set_version`, `prompt_version`, `schema_version`, `kb_version`, `engine_version` | Five versions, all recorded |
| `request_hash`, `profile_key` | Hash of the exact request; store key |
| `samples` | Every raw response in full, the response id, token usage, latency, stop reason |
| `combined_profile` | The median profile actually used |
| `events` | Clamps, dropped rows, arithmetic mismatches, dose mismatches, retries |
| `sample_agreement` | Share of cells identical across samples; largest range |
| `computed_at`, `inference_date` | Timestamps |

**Confidence, computed by the program:** start from the parser's activity confidence; multiply
by an anchor factor (exact 0.9, close 0.75, loose 0.6, none 0.5, in line with the existing
mapping factors); multiply by 0.8 when intensity was defaulted (existing rule); multiply by a
sample-agreement factor (1.0 when all cells agree, down to 0.6); multiply by 0.8 per clamp
event, floor 0.2. Structures keep the existing extra factor of 0.5. These factors are
placeholders of the same kind as today's and belong in the rulebook with a version.

### 7.7 Re-computation policy

- **Rule arithmetic changes** (multipliers, unit scales, formulas) and no level anchors change:
  recompute from stored profiles in code. No model call. Deterministic.
- **Level anchors, the rulebook's wording, the schema or the prompt change:** new rule-set
  version. Run the evaluation. Regenerate profiles through the Batch API (half price); old
  profiles are kept; estimates are marked stale and replaced, as `kb_version` changes are
  handled today.
- **Model change** (retirement or choice): treated exactly like a prompt change, plus the
  non-inferiority test of 8.5 before the switch.
- A week never mixes rule-set versions silently: the weekly response already discloses stale
  estimates, and should disclose mixed versions the same way.
- History is not rewritten without a record: the previous estimate, its versions and its raw
  samples stay retrievable for "how was this calculated?".

### 7.8 Privacy and minors

- **Send the minimum.** The estimation call receives one activity descriptor: the athlete's
  words for that activity (already flattened and delimited by the parser's code), structured
  quantities, sport, side, surface. It does not need and must not receive: name, account or
  athlete id, date of birth or age, team, location, the session date, the free-text `notes`
  field, pain or wellness text, other activities of the session.
- Because profiles are keyed on the activity and not the athlete, most calls carry no
  athlete-specific information at all, and many athletes share one stored profile.
- The parse call still sees the whole free text. That is unchanged by this decision, but it is
  where a minor's own words (including pain mentions) go to the provider. This deserves the same
  review as before, not a new one.
- No age flag is sent. The estimate does not depend on it, and sending it would identify the
  text as a minor's.
- Batch re-computation stores requests and results at the provider for up to 29 days and is
  outside zero data retention. With athlete-free activity descriptors this is acceptable; with
  full session text it would not be for minors without a decision by the owner and counsel.
  Delete each batch through the API after its results are stored.
- Fable 5.2 requires 30-day retention; another reason not to use it for this call.
- Stored raw model responses contain the activity wording. They follow the retention rules of
  `parse_runs` (`docs/DATA_MODEL.md`): scrubbed on the same schedule.
- Whether the provider's terms place conditions on processing minors' data through the API was
  not checked in this research. It belongs with counsel, next to
  `docs/research/phase5-privacy-safeguarding.md`.
- A model-written `basis` is AI text. It is shown only after the safety language check, and
  never as advice.

---

## 8. Evaluation plan and pass thresholds

### 8.1 Stages

| Stage | What | Cost | Gate |
|---|---|---|---|
| 0 | Offline: schema, recompute code, guard rails, fake-client round trips, property tests | None | `make check` |
| 1 | Anchor set from published studies (section 5.2) | Curation time | Thresholds A |
| 2 | Repeatability run: 60 activities x 10 fresh calls, per candidate model and effort | A few dollars on Sonnet or Opus | Thresholds R |
| 3 | Pilot panel: 30 sessions, 3 experts | Expert time | Expert ICC measured; anchors fixed |
| 4 | Main panel: 120 sessions, 3 to 5 experts, AI run with production settings | Expert time; about $30 to $100 of API on Opus 5.5 | Thresholds P |
| 5 | Regression on every change of model, prompt, rulebook or schema | As stage 2 plus stage 4's AI side | Thresholds C |

### 8.2 What the thresholds are and are not

They are proposed acceptance criteria. Nothing in the literature says an LLM meets them on this
task; the nearest measured values are test-retest ICC 0.76 to 0.87 (Jung 2025) and rank
agreement of tau 0.62 for trained humans (Hagen 2023). If a threshold is missed, the response is
to coarsen the scale, raise the sample count, tighten the anchor bound or narrow where the model
is used; not to relax the threshold after seeing the result.

### 8.3 Thresholds

**R. Repeatability** (fresh calls, store bypassed, per activity; cells are region x load type):

| Measure | Single call | Median of three |
|---|---|---|
| ICC(3,1), absolute agreement, on region totals | at least 0.90, lower 95% bound at least 0.85 | at least 0.95 |
| Cells with identical level across runs | at least 90% | at least 97% |
| Cells within one level | at least 99% | 100% of anchored activities |
| Typical error (within-cell SD) | at most 0.35 level | at most 0.20 level |
| Kendall tau-b between runs, region ranking | at least 0.90 | at least 0.95 |
| Top-5 region set identical | at least 85% of activities | at least 95% |
| Stored-result repeatability | - | 100%, byte-identical |

**A. Anchors:**
- Tendon rank order against Scattone Silva 2024 and Baxter 2021: Kendall tau at least 0.70; no
  exercise more than one tier from its published tier.
- EMG within-study orderings: the muscle the study found most active is at the model's highest
  emphasis in its region in at least 85% of exercise cases.
- %MVIC band against level band: weighted kappa at least 0.60, reported, not a gate at first.

**P. Panel** (AI median-of-three against the panel mean):
- Region level ICC, absolute agreement: point at least 0.80, lower 95% bound at least 0.70.
- And not worse than a single expert: AI-against-rest minus the mean expert-against-rest ICC,
  lower bound above -0.05.
- Weighted kappa on levels at least 0.60.
- Bland-Altman: absolute mean difference at most 0.25 level; limits of agreement inside +/- 1.5
  levels.
- Ranking: mean Kendall tau-b at least 0.60 against the panel ranking; at least 2 of the panel's
  top 3 regions in the AI's top 3 in at least 85% of sessions.
- Unknown drills reported separately from known ones; the thresholds apply to each.
- Structures: reported on the single-exercise subset; no gate until the pilot shows experts can
  agree at that grain.

**C. Change control:**
- On the frozen panel set, the new configuration's ICC against the panel mean is not lower than
  the current one's by more than 0.03 (lower bound of the paired, session-clustered difference).
- Repeatability thresholds R still met.
- Share of cells that change level against the current configuration is reported; above 15% it
  needs an owner decision, because athletes' histories will visibly shift.
- Guard-rail event rate (clamps, arithmetic mismatches, refusals) not higher than before.

**Operations, continuous:** weekly canary of 20 fixed activities with fresh calls (drift from
serving changes, which the documentation says can happen without a model id change); alert on
any R threshold; alert on arithmetic mismatch above 5%, refusal above 0.5%, fallback above 2%.

### 8.4 Measuring repeatability

1. Fix 60 activities: 30 with a knowledge-base entry, 30 without; all sports; three intensity
   bands.
2. For each, make 10 fresh calls with production settings, store bypassed, spread over at least
   three days and two times of day.
3. Compute the R table for single calls. Then form all medians of three from the ten and compute
   the R table again.
4. Report with intervals from a bootstrap over activities. Report anchored and unanchored
   activities separately: the second group is where variance will sit.
5. Repeat on every change (stage 5) and monthly.

### 8.5 Model replacement

At least 60 days before a retirement date, or when a cheaper model is a candidate: run stages 2
and 4 (AI side only) on the frozen sets with the candidate; apply thresholds C; if it passes,
regenerate profiles by batch under a new configuration version; keep both versions readable.
Pre-writing this protocol is the same idea as a predetermined change control plan in regulated
AI software.

---

## 9. Conflicts with current project rules

The owner's decision reverses documented rules. None was edited for this report.

| Where | Says | Needs a decision |
|---|---|---|
| `CLAUDE.md` rule 1 | "The LLM never computes load." | Rewrite. Under this design: the model sets profile levels; the program computes every number |
| `docs/decisions/0001-deterministic-load-engine.md` | LLM converts language to structure; the engine computes every number | A new decision record that supersedes or amends it |
| `docs/PARSER_CONTRACT.md`, `TOOL_DESCRIPTION` in `client.py` | "never load numbers" | Stays true for the parse call; a second contract is needed for the estimation call |
| `docs/LOAD_MODEL.md` sections 4, 6.10, 13 | Same inputs and versions give byte-identical output | Still true given a stored profile; the profile itself becomes a versioned input |
| `docs/DATA_MODEL.md` `load_estimates` | `kb_version`, `engine_version` | Add rule-set, prompt and model versions and the profile key |
| CLAUDE.md rule 3 | Confidence and source on every estimate | Kept; `ai_estimated` now applies to regional numbers, which changes what users are told (`docs/DESIGN.md` section 16.10 wording) |

---

## 10. Weakest points and open risks

1. **No ground truth.** Agreement with experts is the best available proxy, and experts may not
   agree with each other at the muscle level. The pilot may show that structure-level numbers
   cannot be validated at all. The honest product statement then stays "relative estimate".
2. **Precision is not accuracy.** The design can make the numbers highly repeatable. That makes
   a systematic error repeat perfectly. Samples from one model are correlated, so the median
   does not correct bias.
3. **The repeatability thresholds are untested.** No study reports ICC 0.90 for single LLM calls
   on a task like this. They may need coarser levels or tighter anchor bounds to reach.
4. **Anchoring cuts both ways.** Reference entries stabilise the output and also pull it towards
   today's unreviewed expert placeholders. The model will mostly reproduce the table where the
   table exists. That is the intent for repeatability and a limit on any accuracy gain.
5. **Model retirement about once a year** forces re-validation and visible shifts in history.
   Old profiles cannot be regenerated on a retired model.
6. **Serving changes without an id change** can shift behaviour. The weekly canary detects it;
   nothing prevents it.
7. **The stated basis is not an explanation of the computation inside the model.** It is useful
   for audit and for spotting nonsense, and it should not be presented to users as "why".
8. **Evidence age and reading depth.** Most reliability studies used 2023 to 2024 models and
   other tasks. Several references were read as abstracts only, and all through an extracting
   fetch tool. Latency was not measurable from documentation. Cost figures rest on assumed token
   counts.
9. **Refusals.** Newer models decline some requests through safety classifiers; training text
   with injury words could trigger one. The rate must be measured; the fallback covers it.
10. **Owner expectation.** "As precise as humanly possible" is met by this design in the sense of
    repeatable, checked and auditable. It does not mean more decimal places. Showing more than
    two significant figures, or structure values without their confidence, would overstate what
    is known.
11. **Schema limits.** A response with up to 135 cells and the 24-optional and 16-union limits
    argue for the sparse, all-required schema above; whether the full schema compiles within the
    internal grammar limit has to be tried.

---

## 11. References

Read status: **FT** full text read through a fetch tool; **ABS** abstract or record only;
**DOC** documentation page fetched 2026-12-03; **NR** not read (search snippet or blocked);
**REPO** file in this repository.

### Anthropic documentation (DOC)

- Structured outputs. https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- Pricing. https://platform.claude.com/docs/en/about-claude/pricing
- Model deprecations. https://platform.claude.com/docs/en/about-claude/model-deprecations
- Models overview. https://platform.claude.com/docs/en/about-claude/models/overview
- Model IDs and versioning. https://platform.claude.com/docs/en/about-claude/models/model-ids-and-versions
- Glossary (Temperature). https://platform.claude.com/docs/en/about-claude/glossary
- Increase output consistency. https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/increase-consistency
- Batch processing. https://platform.claude.com/docs/en/build-with-claude/batch-processing
- Prompt caching (first 100,000 characters). https://platform.claude.com/docs/en/build-with-claude/prompt-caching
- API and data retention. https://platform.claude.com/docs/en/manage-claude/api-and-data-retention
- Migrating to API version 2026-10-21 (fetched; sampling section cited through the deprecations page). https://platform.claude.com/docs/en/api/migration-2026-10-21
- Forced tool choice and thinking behaviour per model: Anthropic migration reference bundled with the developer tooling (not re-fetched from the web).

### LLM reliability and technique

- Atil B, et al. 2024. Non-Determinism of "Deterministic" LLM Settings. arXiv:2408.04667. https://arxiv.org/abs/2408.04667 FT
- Haldar R, Hockenmaier J. 2025. Rating Roulette: Self-Inconsistency in LLM-As-A-Judge Frameworks. Findings of EMNLP 2025; arXiv:2510.27106. https://arxiv.org/html/2510.27106 FT
- Schroeder K, Wood-Doughty Z. 2024. Can You Trust LLM Judgments? Reliability of LLM-as-a-Judge. arXiv:2412.12509. https://arxiv.org/html/2412.12509 FT
- Stureborg R, Alikaniotis D, Suhara Y. 2024. Large Language Models are Inconsistent and Biased Evaluators. arXiv:2405.01724. https://arxiv.org/html/2405.01724 FT
- Hackl V, et al. 2023. Is GPT-4 a reliable rater? Frontiers in Education. https://www.frontiersin.org/journals/education/articles/10.3389/feduc.2023.1272229/full FT
- Song Y, et al. 2024. The Good, The Bad, and The Greedy. arXiv:2407.10457. https://arxiv.org/abs/2407.10457 ABS
- Franc JM, et al. 2024. Repeatability, reproducibility and accuracy of ChatGPT-4 in START triage. J Med Internet Res 26:e55648. https://pmc.ncbi.nlm.nih.gov/articles/PMC11474136 FT
- Liu Y, et al. 2023. G-Eval. arXiv:2303.16634. https://arxiv.org/abs/2303.16634 FT
- Gondara L, et al. 2026. The Format is the Filter. arXiv:2610.17158. https://arxiv.org/abs/2610.17158 ABS
- Li, Zhao, Dong, et al. 2026. Grading Scale Impact on LLM-as-a-Judge. arXiv:2601.03444. https://arxiv.org/html/2601.03444v1 FT
- Jo, Kim, Hee. 2026. Change the Number, Change the Answer. arXiv:2610.22187. https://arxiv.org/abs/2610.22187 ABS
- Li, Dou, Shao, Chen, Hu. 2025. Evaluating Scoring Bias in LLM-as-a-Judge. arXiv:2506.22316. https://arxiv.org/abs/2506.22316 ABS
- Sclar M, et al. 2024. Quantifying Language Models' Sensitivity to Spurious Features in Prompt Design. ICLR 2024; arXiv:2310.11324. https://arxiv.org/abs/2310.11324 ABS
- Pezeshkpour P, Hruschka E. 2023. Large Language Models Sensitivity to The Order of Options. arXiv:2308.11483. https://arxiv.org/abs/2308.11483 ABS
- Lou J, Sun Y. 2024. Anchoring Bias in Large Language Models. arXiv:2412.06593. https://arxiv.org/abs/2412.06593 ABS
- Chen W, et al. 2022. Program of Thoughts Prompting. TMLR 2023; arXiv:2211.12588. https://arxiv.org/abs/2211.12588 FT
- Gao L, et al. 2022. PAL: Program-aided Language Models. arXiv:2211.10435. https://arxiv.org/abs/2211.10435 ABS
- Deng Y, et al. 2023. Implicit Chain of Thought Reasoning via Knowledge Distillation. arXiv:2311.01460. https://ar5iv.labs.arxiv.org/html/2311.01460 FT
- Gambardella A, Iwasawa Y, Matsuo Y. 2024. Language Models Do Hard Arithmetic Tasks Easily and Hardly Do Easy Arithmetic Tasks. arXiv:2406.02356. https://arxiv.org/abs/2406.02356 ABS
- Tam ZR, et al. 2024. Let Me Speak Freely? arXiv:2408.02442. https://arxiv.org/html/2408.02442 FT
- Kurt W. Say What You Mean: A Response to "Let Me Speak Freely" (vendor blog, not peer reviewed). https://blog.dottxt.ai/say-what-you-mean.html FT
- Kumar, Kanishka, Mandora. 2026. Structure Tax. AACL-IJCNLP 2026. https://aclanthology.org/2026.aacl-long.209/ ABS
- Wang X, et al. 2023. Self-Consistency Improves Chain of Thought Reasoning. ICLR 2023; arXiv:2203.11171. https://arxiv.org/abs/2203.11171 ABS
- Zhang, Martinez. 2025. Quantifying and Correcting Measurement Error in LLM-Generated Classifications. arXiv:2510.23874. https://arxiv.org/abs/2510.23874 ABS
- Lee Y, et al. 2025. CheckEval. EMNLP 2025; arXiv:2403.18771. https://arxiv.org/abs/2403.18771 ABS
- Hashemi H, et al. 2024. LLM-Rubric. ACL 2024; arXiv:2501.00274. https://arxiv.org/abs/2501.00274 ABS
- Kim S, Jo M. 2024. Is GPT-4 Alone Sufficient for Automated Essay Scoring? arXiv:2407.05733. https://arxiv.org/html/2407.05733v1 FT
- Kucia, Chakraborty, Wroblewska. 2026. LLM Essay Scoring Under Holistic and Analytic Rubrics. arXiv:2604.00259. https://arxiv.org/html/2604.00259 FT
- Xiong M, et al. 2024. Can LLMs Express Their Uncertainty? ICLR 2024; arXiv:2306.13063. https://arxiv.org/html/2306.13063 FT
- Tian K, et al. 2023. Just Ask for Calibration. EMNLP 2023; arXiv:2305.14975. https://arxiv.org/abs/2305.14975 ABS
- Chen L, Zaharia M, Zou J. 2023. How is ChatGPT's behavior changing over time? arXiv:2307.09009. https://arxiv.org/abs/2307.09009 ABS
- Jung, Lu, Benker, Darici. 2025. How Model Size, Temperature, and Prompt Style Affect LLM-Human Assessment Score Alignment. arXiv:2509.19329. https://arxiv.org/html/2509.19329 FT
- Miller E. 2024. Adding Error Bars to Evals. arXiv:2411.00640. https://arxiv.org/html/2411.00640 FT; summary https://www.anthropic.com/research/statistical-approach-to-model-evals FT

### LLMs as estimators in neighbouring domains

- Hua A, et al. 2025. NutriBench. arXiv:2407.12843. https://arxiv.org/html/2407.12843v6 FT
- O'Hara C, et al. 2025. An Evaluation of ChatGPT for Nutrient Content Estimation from Meal Photographs. Nutrients 17(4):607. https://www.mdpi.com/2072-6643/17/4/607 NR
- Chen, Horga, Escola. 2025. Using Large Language Models to Measure Symptom Severity in Patients At Risk for Schizophrenia. arXiv:2508.10226. https://arxiv.org/abs/2508.10226 ABS
- Lee K. 2026. Cross-Model Consistency of AI-Generated Exercise Prescriptions. Int J Med Inform 220:106594; arXiv:2604.19598. https://arxiv.org/abs/2604.19598 ABS
- Wu J, et al. 2026. Large language model-generated exercise prescriptions and training plans: a systematic review. J Sports Sci Med 25:1078-1108. https://www.jssm.org/jssm-25-1078.xml-Fulltext FT
- Choi M, et al. 2026. J Clin Med 15(6):2457. doi:10.3390/jcm15062457 ABS
- Bayala YLT, et al. 2026. BMC Sports Sci Med Rehabil 18:584. doi:10.1186/s13102-026-01995-0 ABS
- Fu Y, et al. 2026. Healthcare 14(15):2389. doi:10.3390/healthcare14152389 ABS

### Reliability statistics and sample size

- Koo TK, Li MY. 2016. A guideline of selecting and reporting intraclass correlation coefficients. J Chiropr Med 15(2):155-63. https://pmc.ncbi.nlm.nih.gov/articles/PMC4913118/ FT
- Shrout PE, Fleiss JL. 1979. Intraclass correlations. Psychol Bull 86(2):420-8. PMID 18839484 ABS
- Bland JM, Altman DG. 1986. Lancet 1(8476):307-10. PMID 2868172 ABS
- Bland JM, Altman DG. 1999. Stat Methods Med Res 8(2):135-60. PMID 10501650 ABS
- Bland JM. Sample size for a study of agreement between two methods. https://www-users.york.ac.uk/~mb55/meas/sizemeth.htm FT
- Lin LI. 1989. A concordance correlation coefficient. Biometrics 45(1):255-68. PMID 2720055 ABS
- Weir JP. 2005. J Strength Cond Res 19(1):231-40. PMID 15705040 ABS
- Hopkins WG. 2000. Measures of reliability in sports medicine and science. Sports Med 30(1):1-15. PMID 10907753 ABS; https://www.sportsci.org/resource/stats/precision.html FT
- Kottner J, et al. 2011. GRRAS. J Clin Epidemiol 64(1):96-106. PMID 21130355 ABS
- Mokkink LB, et al. 2020. COSMIN Risk of Bias tool for reliability and measurement error. BMC Med Res Methodol 20:293. https://pmc.ncbi.nlm.nih.gov/articles/PMC7712525/ FT
- Walter SD, Eliasziw M, Donner A. 1998. Stat Med 17(1):101-10. PMID 9463853 ABS
- Bonett DG. 2002. Stat Med 21(9):1331-5. PMID 12111881 ABS; formula checked against https://rdrr.io/cran/presize/man/prec_icc.html FT
- Mondal D, et al. 2024. Review of sample size determination methods for the ICC. Stat Methods Med Res 33(3):532-553. https://pmc.ncbi.nlm.nih.gov/articles/PMC10981208/ FT
- Zou GY. 2012. Stat Med 31(29):3972-81. PMID 22764084 ABS
- Lu MJ, et al. 2016. Int J Biostat 12(2). PMID 27838682 ABS
- Webber W, Moffat A, Zobel J. 2010. A similarity measure for indefinite rankings. ACM TOIS 28(4). https://people.eng.unimelb.edu.au/ammoffat/abstracts/wmz10acmtois.html ABS
- Corsi M, Urbano J. 2024. The treatment of ties in rank-biased overlap. arXiv:2406.07121. https://arxiv.org/abs/2406.07121 ABS
- Gallifant J, et al. 2025. The TRIPOD-LLM reporting guideline. Nat Med 31(1):60-69. https://pmc.ncbi.nlm.nih.gov/articles/PMC12104976/ FT (first part)
- FDA. Predetermined Change Control Plan for AI-Enabled Device Software Functions. https://www.fda.gov/regulatory-information/search-fda-guidance-documents/marketing-submission-recommendations-predetermined-change-control-plan-artificial-intelligence (landing page only)

### Sport science anchors and input noise

- Hagen M, et al. 2023. Can graduating physiotherapy students accurately estimate patellar tendon force? World Physiotherapy Congress. https://world.physio/congress-proceeding/can-graduating-physiotherapy-students-accurately-estimate-patellar-tendon ABS (conference abstract in full)
- Scattone Silva R, et al. 2024. Patellar tendon load progression during rehabilitation exercises. Med Sci Sports Exerc 56(3):545-52. PMID 37847102 ABS
- Baxter JR, et al. 2021. Exercise progression to incrementally load the Achilles tendon. Med Sci Sports Exerc 53(1):124-30. PMID 32658037 ABS
- Sancho I, et al. 2023. Achilles tendon forces during rehabilitation exercises. Phys Ther Sport 60:26-33. PMID 36640640 ABS
- Edwards PK, et al. 2017. J Orthop Sports Phys Ther 47(12):931-944. PMID 28704624 ABS
- Riek LM, et al. 2023. Top Spinal Cord Inj Rehabil 29(2):43-55. https://pmc.ncbi.nlm.nih.gov/articles/PMC10208257/ FT
- Reinold MM, et al. 2004. J Orthop Sports Phys Ther 34(7):385-94. PMID 15296366 ABS
- Reinold MM, et al. 2007. J Athl Train 42(4):464-9. https://pmc.ncbi.nlm.nih.gov/articles/PMC2140071/ FT
- Escamilla RF, Andrews JR. 2009. Shoulder muscle recruitment patterns during upper extremity sports. Sports Med 39(7):569-90. PMID 19530752 ABS
- Kibler WB, et al. 2007. Br J Sports Med 41(11):745-9. https://pmc.ncbi.nlm.nih.gov/articles/PMC2465270/ FT
- Boren K, et al. 2011. Int J Sports Phys Ther 6(3):206-23. https://pmc.ncbi.nlm.nih.gov/articles/PMC3201064/ FT
- Distefano LJ, et al. 2009. J Orthop Sports Phys Ther 39(7):532-40. PMID 19574661 ABS
- Contreras B, et al. 2015. J Appl Biomech 31(6):452-8. PMID 26214739 ABS
- Vigotsky AD, et al. 2018. Interpreting signal amplitudes in surface electromyography studies. Front Physiol 8:985. https://pmc.ncbi.nlm.nih.gov/articles/PMC5758546/ FT (first part)
- Herrmann SD, et al. 2024. 2024 Adult Compendium of Physical Activities. J Sport Health Sci 13(1):6-12. PMID 38242596 ABS
- Haddad M, et al. 2017. Session-RPE method for training load monitoring. Front Neurosci 11:612. https://pmc.ncbi.nlm.nih.gov/articles/PMC5673663/ FT
- Wallace LK, et al. 2014. J Strength Cond Res 28(8):2330-7. PMID 24662229 ABS
- Scott TJ, et al. 2013. J Strength Cond Res 27(1):270-6. PMID 22450253 ABS
- Foster C, et al. 2001. J Strength Cond Res 15(1):109-15. PMID 11708692 ABS

### Repository (REPO)

- `backend/app/parser/client.py`, `service.py`, `prompt.py`, `eval_runner.py`
- `backend/app/core/config.py` (`parser_model`, `parser_fallback_model`)
- `backend/app/schemas/parsed_session.py`
- `backend/knowledge_base/body_regions.yaml`, `structures.yaml`, `movement_patterns.yaml`, `load_types.yaml`, `activities/tennis.yaml`, `version.yaml`
- `docs/LOAD_MODEL.md` sections 4, 6.9, 6.10, 13; `docs/PARSER_CONTRACT.md`; `docs/DATA_MODEL.md`; `docs/PROGRESS.md` (Decisions, live eval records); `docs/decisions/0001-deterministic-load-engine.md`
- `evals/parser/README.md`, `evals/parser/gold.jsonl`
- `CLAUDE.md`

### Looked for and not found

- Any study of an LLM estimating muscle activation, per-muscle load or training load from text.
- Any validation of LLM MET or energy-expenditure estimates from free text against the Compendium.
- A controlled study of thinking on against off for run-to-run consistency of numeric scores.
- A measurement of single-run against k-run-mean ICC for an LLM scoring a continuous quantity.
- A study of multi-step arithmetic reliability, or of the gain from code delegation, on 2025 to 2026 frontier models.
- A seed or determinism parameter in the Anthropic API documentation.
- Absolute latency figures per model in the Anthropic documentation.
- A published inter-rater ICC for experts rating exercises by load across many muscles.
