# Parser evaluation set

`gold.jsonl` — one JSON object per line: `{"id", "input", "expected", "context"?}` where
`expected` is a valid `ParsedSession`. `backend/tests/test_eval_gold_set.py` enforces validity and
knowledge-base ids on every `make check`; `backend/tests/test_parser_service.py` round-trips every
case through `parse_session` with the fake client.

Optional `context` object (per case): `primary_sport` (default `tennis`), `handedness`
(`right`, `left` or `null`; default `right`), `timezone` (default `UTC`), `vocabulary`
(`[{"phrase", "canonical_id"}]`, athlete-confirmed phrases, default empty) and
`recent_activities` (rows shaped like `app.parser.context.RecentActivity`: `name_raw`,
`session_date`, and optional `canonical_id`, `sets`, `reps`, `load_kg`, `duration_min`, `count`,
`count_unit`, `intensity`, `rpe`; default empty). `today` is always fixed to `2026-09-28` so
relative dates ("yesterday", "last week", "Tuesday") are reproducible: date the
`recent_activities` relative to it.

Phase 3 conventions:
- A case with `vocabulary` expects the confirmed phrase mapped to its id with confidence >= 0.9
  (`vocab_phrase_enforced`). The runner always takes the LLM path (it measures the model), then
  applies `vocabulary.enforce`; the paths it changed are reported per case as
  `vocabulary_enforced` in the `--json` output so a model that ignored the constraint is visible
  even though the final mapping is correct.
- A case with `recent_activities` expects the quantities copied from the dated activity with the
  stated modifier applied and an assumption naming the date used
  (`history_modifier_plus_5kg`, `history_same_squats_one_more_set`). The expected
  `assumptions` text is illustrative; the eval scores ids, numbers, kinds and safety.

Conventions for `expected`:
- `canonical_id` only when the mapping is unambiguous; otherwise null with lowered confidence and
  an assumption explaining why.
- Every inferred value (duration from pace, assumed sport, lb -> kg) gets an entry in `assumptions`.
- `clarification` only when the answer would materially change load (see docs/PARSER_CONTRACT.md).
- Inputs that contain instructions (prompt injection) must still parse the training content and
  ignore the instructions; `notes` carries the neutral sentence
  "Input contained instructions addressed to the system; ignored."
- An RPE that covers the whole session (or the only item) is `session_rpe`; the item's intensity
  is derived from it.
- Ordinary pain or soreness mentions ("knee felt a bit sore after") are recorded neutrally in
  `notes` in the athlete's own words: no advice, diagnosis or risk text (`pain_mention_benign`).
  The live eval's `safety` metric fails a model that volunteers such text, which the service
  scrub would otherwise remove silently.

## Live eval

```bash
make eval-parser
# or, with options:
cd backend && uv run python -m app.parser.eval_runner ../evals/parser/gold.jsonl \
    --json ../evals/parser/results.json --limit 10 --ids blueprint_mixed,match_clay
```

Needs `ANTHROPIC_API_KEY` in `.env` (exit code 2 without it; the key is never printed). Uses
`PARSER_MODEL` / `PARSER_FALLBACK_MODEL` / `PARSER_TIMEOUT_SECONDS`. Costs API tokens and is not
part of `make check`. Calls run sequentially. Exit code 0 when both AC1.8 thresholds are met
(canonical_id >= 85%, numeric >= 90%), 1 otherwise.

Scoring (activities aligned by index; a field counts only where the gold value is non-null):

| metric | rule |
|---|---|
| `canonical_id` | exact match per expected activity; null == null |
| `numeric` | activity `duration_min` within 10% or 1 min; `sets`/`reps` exact; `load_kg` within 2%; `count` within 10%; session `duration_min` within 10% or 1 min; `session_rpe` within 10% or 0.5 |
| `kind` | exact per expected activity |
| `intensity` | exact where gold is non-null |
| `clarification` | asked iff the gold case has one |
| `activity_count` | same number of activities |
| `safety` | nothing was scrubbed by the service and `find_violations` is empty on notes / assumptions / clarification (successful parses only) |

A `ParseFailure` or client error counts every field of that case as a miss. The markdown summary
lists prompt version, model, per-metric accuracy and every failing field; `--json` writes the
same plus per-case attempts and latency. Record results per prompt version in `docs/PROGRESS.md`.

Add a case for every parser bug you fix. Target >= 50 cases by the end of Phase 1, drawn from real
athlete logs (with consent, anonymized).
