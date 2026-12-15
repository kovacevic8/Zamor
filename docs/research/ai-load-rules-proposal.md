# AI load estimate: proposed rulebook and plan

*Written 2026-12-03 for the owner. Nothing here is implemented. It combines three pieces of work:*

- `docs/research/ai-load-rules-sport-science.md` (what sport science supports; proposed rules; worked examples; references)
- `docs/research/ai-load-rules-model-precision.md` (how to get repeatable, checkable numbers from a model; API facts; evaluation design)
- the code-impact map (summarised in section 7)

## 1. The owner's decision

2026-12-03: when a session is logged, an AI model is asked which body parts from a fixed list were used and what the estimated load on each is, following written mathematical rules; the results are ranked. The AI returns the numbers. The owner asked for the rules to be "as precise as humanly possible".

This reverses `CLAUDE.md` rule 1 ("The LLM never computes load") and ADR 0001. Neither has been edited yet.

## 2. What the research found

1. **No validated method exists.** No published study estimates muscle, tendon or joint load from a text description, by a model or by a person. Laboratory methods disagree with each other by a factor of 1.6 to 2 for the same tendon in the same movement, and people differ by 15 to 30%.
2. **The evidence supports coarse ordering, not fine numbers.** The best-supported constants are few: session load = minutes × effort rating (Foster 2001); a muscle worked indirectly counts about half of one worked directly (Pelland and colleagues, 67 training studies); published loading indexes rank exercises for the Achilles tendon, patellar tendon and kneecap joint.
3. **A model cannot be made repeatable by a setting.** Current Anthropic models accept no temperature or seed. In published tests of hosted models, identical answers across ten runs ranged from 0% to 46%. The same sentence will give different numbers on different days unless the result is stored and reused.
4. **Free numbers from a model are worse than anchored levels.** Models clump on round values, anchor on their own earlier numbers, and their stated confidence is near chance. Disagreement between repeated samples is a better signal of uncertainty.
5. **Experts disagree too.** Unstructured expert ratings can agree very poorly (ICC as low as 0.14); experts rank better than they scale. The yardstick has to be built before the AI can be judged against it.

**Consequence.** "As precise as humanly possible" means: the model judges *what was involved and how much, on a coarse anchored scale*; it also returns its numbers; a program recomputes every number from the model's stated inputs and the written rules, and the stored value is the checked one. Precision comes from the rules and the checks, not from the model's arithmetic.

## 3. The rulebook (version 0.1, proposed)

### 3.1 Fixed lists
- 21 body regions plus whole body (`backend/knowledge_base/body_regions.yaml`).
- 9 load types (muscular, joint, tendon, rotational, deceleration, impact, neuromuscular, metabolic, repetition).
- 114 muscles, tendons, fascia and ligaments, each in one region (`structures.yaml`).

### 3.2 Inputs the model must state before any value
Per activity: what it understood the activity to be; the closest reference activity in the table of 80 and how well it fits (exact, close, none); minutes; effort rating; sets, reps, kg; counts (serves, jumps, throws, km); intensity band and where it came from (stated, or assumed). Anything assumed is marked assumed.

### 3.3 Session load (published method)
`session load = minutes × effort rating (0 to 10)`, in AU. Unchanged.

### 3.4 Involvement level per region and load type
Six levels, 0 to 5, equal to weights 0, 0.2, 0.4, 0.6, 0.8, 1.0. This is the scale the existing table already uses, so old and new estimates stay comparable. Anchors:

| Level | Muscular | Tendon, joint, impact |
|---|---|---|
| 5 | prime mover, worked close to its limit | top of the published loading index for that tissue |
| 4 | prime mover | upper part of the index |
| 3 | worked directly but not the main mover; or indirect (the "half" of Pelland) | middle of the index |
| 2 | assisting or stabilising | lower part of the index |
| 1 | slight | slight |
| 0 | not involved | not involved |

Where a published index or study exists for the exact exercise, the level comes from it. Where it does not, the level is set by analogy and marked as such. Every cell names the rule it used.

### 3.5 Dose
- Timed activity: minutes.
- Strength: hard sets (a set counts 1.0 when within 3 reps of failure, 0.5 at 4 to 5 reps, 0.25 for a warm-up; set by us), not kilograms.
- Counted actions: when a count is given, the region the action stresses is scaled by `count ÷ expected count`, limited to between 0.5 and 2 (limit set by us).
- Intensity: effort rating of the activity, else of the session, else moderate (marked assumed).

### 3.6 Region value
`value = dose × intensity factor × unit scale × level weight` per region and load type; a region's total is the sum over load types, as the engine does today. Regions are on their own scale and are not forced to add up to the session load: adding an arm exercise must not lower the leg values.

### 3.7 Muscles and tendons inside a region
The region's value is split by each structure's base share × an emphasis the model picks from {0.5, 1, 1.5, 2}. Structures of a region always add up to the region. No evidence supports any within-region split; this stays labelled as such.

### 3.8 Ranking
Regions sorted by value. Values within 10% of each other share a rank. Muscles and tendons are ranked only inside their own region.

### 3.9 Confidence (computed by the program, not taken from the model)
Evidence level of the rule used (published per-action load with a stated count 0.8; published data for the exact exercise 0.6; by analogy 0.4; set by us 0.3) × how well the reference activity fits × agreement between repeated samples × penalties for assumed inputs. Structures: × 0.5.

### 3.10 Constants and their status
Every constant is listed in the sport-science report with "from <source>" or "set by us, not validated". Most level assignments, the hard-set fractions, the count limits and the confidence values are set by us.

## 4. How the model is asked

1. The parse call stays as it is.
2. A second call, the estimate, one per activity, with the rulebook, the fixed lists and the closest reference activities.
3. Three samples; the middle level per cell is used. If samples differ by two levels or more, two more are taken and confidence drops.
4. The result is stored and reused: the same activity described the same way always returns the same numbers.
5. The athlete does not wait: the session saves with the table-based estimate where one exists, and the AI estimate attaches when ready.

## 5. Checks the program runs on every answer

All ids exist; values in range; dose agrees with what the athlete wrote; every number recomputed from the model's stated inputs and compared with the model's own numbers (2% tolerance); for an activity that is in the table, the model may move at most one level from the table without a stated reason; ranking recomputed; sample agreement; wording check. If a check fails: reuse a stored result, else the table, else "not estimated".

Stored with every estimate: source `ai_estimated`, confidence, model id, rulebook, prompt and schema versions, every raw sample, what was clamped.

## 6. How we would prove it

- **Repeatability:** 60 activities × 10 fresh calls. Targets: identical level in at least 97% of cells and ICC at least 0.95 with three samples. These are proposed targets, not measured values.
- **Against published data:** the order of exercises by tendon load must agree with the published order.
- **Against experts:** 30 sessions first, to measure how well experts agree with each other; then 120 sessions rated blind by 3 to 5 sport scientists or physios. Target: the AI agrees with the panel at least as well as one expert does.
- **On every change of model, prompt or rule:** the same frozen set is rerun before release.

## 7. What it touches

- Rules and docs: `CLAUDE.md` rule 1, ADR 0001, the parser contract, the load model, the data model, the API doc, six roadmap criteria, the privacy text, the Science page and the landing page.
- Code: a new estimator module and its own table; provenance on every region value; the "stale" rule; recompute becomes a paid job; shared views; about twenty tests that today assert the model returns no numbers or that results are identical.
- Found on the way: the current parser call uses a forced tool choice that the newer models reject, and the parser's model is past its earliest retirement date. Both need fixing whatever is decided here.

## 8. Costs (estimates from assumed token counts)

Per estimate, three samples: about $0.006 on the smallest current model, $0.13 on the middle one, $0.25 on the largest. Which one is good enough is decided by the evaluation in section 6. Building the expert panel costs sport-scientist time. Model versions are retired about once a year, which forces a rerun of the evaluation.

## 9. Decisions needed from the owner

1. **What "the AI returns the numbers" means in storage.** Recommended: the model returns levels *and* its numbers; the program recomputes and stores the checked number. Alternative: store the model's number as returned (not repeatable, not checkable).
2. **Scope.** AI estimate for every activity with the table as reference (recommended end state), or first only for activities the table does not know (smallest first step, about 14% of activities).
3. **Body parts.** Regions and structures both (recommended: regions with values, structures as an emphasis), or regions only.
4. **Past sessions.** Leave as they are, or re-estimate the last five weeks so levels stay comparable (recommended).
5. **Model tier and a cost ceiling per session.**
6. **Expert panel.** Whether to recruit sport scientists to rate sessions; without it there is repeatability but no measure of accuracy.
7. **Public wording.** The Science page would say that an AI model estimates body-part load under written rules and that no validated method exists.
8. **Privacy text** (`legal/privacy.md`) needs a new purpose line; the owner and counsel own that text.

## 10. Decisions (2026-12-03)

The owner delegated the decisions in section 9 ("Make all of the decisions"). They are recorded here and are the specification for the build. Each can be reversed by a setting or a later version.

| # | Decision | Why |
|---|---|---|
| D1 | **The stored value is the checked value.** The model returns anchored levels and its own numbers; the program recomputes every number from the model's stated inputs with the existing engine formula; a mismatch beyond 2% is recorded and the program's number is stored. | A model's raw number is neither repeatable nor checkable. |
| D2 | **First release: the AI estimates only activities the table of 80 does not know** (policy `unmatched`). The table stays the source for the activities it covers. Policy `always` (AI for every activity, bounded by the table) is not built until the evaluation in section 6 passes. | Fixes the real gap (about 14% of activities, often the longest block) without moving every stored number onto an unvalidated estimate. |
| D3 | **Regions carry levels (0 to 5 per region and load type); muscles and tendons carry an emphasis** from {0.5, 1, 1.5, 2}. Structures still add up to their region. | Nothing supports a finer split. |
| D4 | **One scale.** AI levels use the table's weights (0, 0.2 … 1.0) and the same engine formula, so old and new weeks are comparable and no history needs re-scaling. Past sessions get an AI estimate for their unmatched activities when the athlete presses Recompute, most recent first. | Keeps the four-week reference valid. |
| D5 | **Model: `claude-sonnet-5-5`, three samples, middle level per cell; two more samples if any cell differs by two levels or more.** Stored per athlete and reused: the same activity described the same way returns the same numbers and costs nothing the second time. The evaluation decides whether the smallest model is good enough. | Repeatability comes from storage and sampling, not from a setting. |
| D6 | **The athlete never waits.** The session saves at once; the AI estimate attaches in the background. If the call fails or a check fails, the activity stays "Not recognised yet". | The save step must not depend on a provider. |
| D7 | **Nothing is invented.** No stated minutes, sets or count means no estimate for that activity, as today. Editing minutes or effort afterwards rescales in the program, with no new call. | Same rule as the parser. |
| D8 | **Confidence is computed by the program** (evidence level × fit to the nearest table activity × agreement between samples × penalties for assumed inputs), never taken from the model. Source is `ai_estimated`. | Stated model confidence is near chance. |
| D9 | **Shipped switched off by default** (`AI_ESTIMATE_POLICY=off`), switched on in the owner's preview. It goes on for real users after: the repeatability run passes, the published-order check passes, counsel approves the new privacy line. | A reversible rollout. |
| D10 | **Expert panel: yes, before policy `always`.** Thirty sessions first to measure how well experts agree, then 120. Until then the Science page says: estimated by an AI model under written rules; repeatable; not validated against experts. | Without a panel there is repeatability but no measure of accuracy. |
| D11 | **What is sent:** one activity descriptor (name as written, sport, kind, minutes, effort, counts). Never the athlete's name, age, date, notes or soreness text. | Less than the parse call already sends. |
| D12 | **The parser call is not changed in this work.** Its forced tool choice and its ageing model need a migration with a paid evaluation run; that is a separate task. | Keeps this change testable without spending on the parser evaluation. |

Still the owner's: recruiting the panel, the privacy policy text, and approving any paid evaluation run.
