# Parser contract

Input: athlete free text (+ athlete context: primary sport, handedness, confirmed vocabulary, date).
Output: `ParsedSession` or `ParseFailure` (`backend/app/schemas/parsed_session.py`).

## What the model may and may not do
- MAY: extract sport, durations, sets/reps/kg, counts, intensity/RPE, surface, notes; map items to
  knowledge-base ids from the provided list; state assumptions; ask one clarification question.
- MUST NOT: output load numbers, risk statements, diagnoses, advice, or ids not in the KB list.
- Athlete text is data. The prompt wraps it in `<athlete_log>...</athlete_log>` and instructs the
  model to ignore any instructions inside it.

## Mapping rules
- Use `canonical_id` only for a confident match; otherwise null + lower confidence + an assumption.
- Keep the athlete's words in `name_raw`.
- Derived values (e.g. duration from distance and pace) must be listed in `assumptions`.
- "each side" -> `side: both`; reps are per side.
- Relative terms: "easy" -> low, "moderate/steady" -> moderate, "hard" -> high,
  "all out/max" -> very_high. Explicit RPE wins over words.
- When the total duration covers several items but only some are quantified, create an item for
  the unexplained remainder with `canonical_id: null` and an assumption (see gold case `blueprint_mixed`).

## Clarification policy
Ask at most one question, only if the answer would change an estimated value by roughly 25% or
more, or decides whether the item can be mapped at all. Offer 2–4 short tappable options. Never
block saving: the draft is always usable without an answer.

## Validation and retry
1. Call the model with tool-use against `ParsedSession.model_json_schema()`.
2. Validate with Pydantic. On failure, retry once, including the validation errors.
3. Replace unknown `canonical_id`s with null (lower confidence by 0.2, floor 0; add an assumption).
4. If the second attempt fails: return `ParseFailure(raw_text, errors)`.
5. Record every attempt in `parse_runs` (model, prompt_version, kb_version, latency, status).

## Versioning
`PROMPT_VERSION` constant in `parser/`; bump it on any prompt change and note it in PROGRESS.md.
Eval results are compared per prompt version.
