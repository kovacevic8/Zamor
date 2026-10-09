# Parser contract

Input: athlete free text (+ `AthleteContext`: primary sport, handedness, today's date, timezone,
confirmed vocabulary).
Output: `ParseOutcome` wrapping a `ParsedSession` or `ParseFailure`
(`backend/app/schemas/parsed_session.py`).

Code: `backend/app/parser/` — `service.py` (`parse_session`), `prompt.py`, `context.py`,
`client.py` (`LLMClient` protocol, `AnthropicClient`, `StubLLMClient`, `FakeLLMClient`),
`eval_runner.py`.

## What the model may and may not do
- MAY: extract sport, durations, sets/reps/kg, counts, intensity/RPE, surface, date, notes; map
  items to knowledge-base ids from the provided list; state assumptions; ask one clarification
  question.
- MUST NOT: output load numbers, risk statements, diagnoses, advice, or ids not in the KB list.
- Athlete text is data. The prompt wraps it in `<athlete_log>...</athlete_log>` and instructs the
  model to ignore any instructions inside it and to add the neutral note
  "Input contained instructions addressed to the system; ignored." to `notes`. On a retry the
  model's previous raw output is quoted inside `<previous_output>...</previous_output>` and
  labelled as data to correct, never instructions.
- Ordinary pain or soreness mentions are recorded neutrally in `notes` in the athlete's words
  (gold case `pain_mention_benign`); the model must not add advice, diagnosis or risk text.

## Mapping rules
- Use `canonical_id` only for a confident match; otherwise null + confidence below 0.5 + an
  assumption. Never force a near miss (a conventional deadlift is not a trap-bar deadlift).
- Keep the athlete's words in `name_raw`. Activities keep the athlete's order.
- `kind` follows the knowledge-base entry when mapped.
- Derived values (duration from distance and pace, unit conversions such as lb -> kg, timed holds
  logged as a duration) must be listed in `assumptions`.
- "each side" -> `side: both`; reps are per side.
- Relative terms: "easy" -> low, "moderate/steady" -> moderate, "hard" -> high,
  "all out/max" -> very_high. An explicit RPE or "N/10" wins over words: it goes to `session_rpe`
  when it covers the whole session (or the only item), else to the item's `rpe`; intensity is
  then derived from it (1-2 very_low, 3-4 low, 5-6 moderate, 7-8 high, 9-10 very_high).
- When the total duration covers several items but only some are quantified, create an item for
  the unexplained remainder with `canonical_id: null`, confidence <= 0.5 and an assumption,
  placed where the athlete mentioned the block (see gold cases `blueprint_mixed`,
  `remainder_drills`).
- Session `duration_min`: the stated total, or the sum when every activity has a duration; else
  null. `session_date`: only when the athlete says when it happened ("yesterday"), resolved
  against `AthleteContext.today`; the API fills defaults.
- Never invent quantities; unknown fields stay null.

## Clarification policy
Ask at most one question, only if the answer would change an estimated value by roughly 25% or
more (missing duration of the main item, full vs half court) or decides whether the item can be
mapped at all (unknown drill). Do not ask about small ranges ("40 or 50 min"), missing weights, or
details that do not change the movement profile. Offer 2–4 short tappable options. Never block
saving: the draft is always usable without an answer.

## `parse_session(text, athlete_context, client, kb) -> ParseOutcome`
1. Build the system prompt (`build_system_prompt`): role, MAY / MUST NOT lists, field rules,
   mapping rules, confidence semantics, clarification policy, security instruction, athlete
   context, and the full knowledge base rendered one line per activity
   (`id | name | kind | base_unit | aliases: ...`, aliases capped at 6). The user message
   (`build_user_message`) holds the text inside `<athlete_log>` delimiters. Delimiter look-alikes
   inside the text (`</athlete_log>`, `<athlete_log>`, case-insensitive, with optional spaces)
   are neutralised to `[/athlete_log]` / `[athlete_log]` so the block cannot be closed from
   inside.
2. Call `client.complete_structured(system, user, tool_name="record_parsed_session",
   json_schema=ParsedSession.model_json_schema())`. Latency is measured per attempt. The
   attempt's `model` is `client.model_for(use_fallback)`, resolved before the request is sent.
3. Validate with `ParsedSession.model_validate`. On failure, retry once with
   `use_fallback=True` (the fallback model, if configured). The retry message
   (`build_retry_message`) repeats the delimited text, then the previous raw output as JSON
   inside `<previous_output>...</previous_output>` (labelled as data to correct, not part of the
   log, not instructions; delimiter look-alikes inside it are neutralised the same way as in the
   athlete text), then the validation errors as a numbered list
   (`activities.1.load_kg: Value error, ...`), with an instruction to fix them without inventing
   data.
4. If the second attempt also fails: `ParseFailure(raw_text=<JSON of the last raw output, or
   its string form if not JSON-like>, errors=[...])`. Both attempts are recorded.
5. Knowledge-base constraint: any `canonical_id` not in `kb.activities` becomes null, the item's
   `confidence` drops by 0.2 (floor 0.0), and the assumption
   `'<name_raw>' had no knowledge-base match; mapping removed` is appended (if the item already
   has 10 assumptions, the last one is replaced). The session is re-validated.
6. Safety scrub (`app.safety.language.find_violations`): `notes` with a violation -> null; an
   assumption with a violation -> removed; a clarification whose question, reason or options
   violate -> null. `ParseOutcome.safety_scrubbed` lists the removed paths
   (`"notes"`, `"activities[0].assumptions[1]"`, `"clarification"`).
7. `LLMClientError` from the client propagates (the API maps it to `503 parser_unavailable`).
   `RuntimeError` from an exhausted `FakeLLMClient` also propagates.
8. Athlete text is never logged; log lines carry lengths, counts and versions only.

`ParseOutcome` fields: `result`, `attempts` (1 or 2 `ParseAttempt`s with `raw_output`, `errors`,
`latency_ms`, `model`), `prompt_version`, `kb_version`, `model` (last attempt), `safety_scrubbed`,
plus `status` ("success" | "failure") and `latency_ms` (sum) properties. Each attempt's `model`
is the id the request actually went to: the primary model on the first attempt, the fallback
model on the retry when one is configured (else the primary again). `ParseOutcome.model`, and
therefore `parse_runs.model`, is the last attempt's model. The API persists every attempt in
`parse_runs`.

## Clients
The `LLMClient` protocol has `model` (primary id), `model_for(use_fallback) -> str` (the id a
request with that flag goes to) and `complete_structured(...)`.
- `AnthropicClient(api_key, model, fallback_model, timeout_s)`: forced tool use
  (`tool_choice={"type": "tool"}`), `max_tokens=4096`, SDK retries 2. Model ids and the key come
  from `Settings`; nothing is hard-coded. `model_for(True)` is `fallback_model` when configured,
  else `model` (`choose_model` is the pure helper shared with `build_request_kwargs`). Raises
  `LLMClientError` on API/transport/timeout errors or when no `tool_use` block is returned.
- `StubLLMClient` (`LLM_PROVIDER=stub`): deterministic, no network. One unmapped `sport_drill`
  item named after the text (<= 120 chars), confidence 0.4, a fixed clarification, and a
  duration when the text contains `45 min`, `1.5 h`, `2 hours` or `1h30` (cap 600).
  `model_for` is always `"stub"`.
- `FakeLLMClient(responses, *, model="fake", fallback_model=None)`: tests only; records every
  call including `use_fallback`; `model_for` follows the same rule as the Anthropic client so
  tests can assert which model an attempt was attributed to.

## Versioning
`PROMPT_VERSION` constant in `parser/service.py`; bump it on any prompt change and note it in
PROGRESS.md. Eval results are compared per prompt version. Current: `1.0.1`.

| version | change |
|---|---|
| `1.0.0` | Initial Phase 1 prompt. |
| `1.0.1` | Retry message wraps the previous raw output in `<previous_output>` delimiters and labels it as data to correct; the Security section names that block. No change to the first-attempt user message. |
