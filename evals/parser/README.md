# Parser evaluation set

`gold.jsonl` — one JSON object per line: `{"id", "input", "expected", "context"?,
"expected_extras"?}` where `expected` is a valid `ParsedSession` and `expected_extras` (Phase 4)
is a valid `SessionExtras` or null. No other keys. `backend/tests/test_eval_gold_set.py` enforces validity and
knowledge-base ids on every `make check`; `backend/tests/test_parser_service.py` round-trips every
case through `parse_session` with the fake client.

Optional `context` object (per case): `primary_sport` (default `tennis`), `secondary_sports`
(list of `Sport` values, default empty; Phase 7), `handedness`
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

Phase 4 conventions (`expected_extras`):
- Absent: the case does not score extras. `null`: the model must propose no match and no
  weather (`practice_set_no_match`). An object must not be all-empty (use `null`).
- A match only when the athlete reports a result or score; `score` written normalised
  (`"6-4 7-6(5)"`, `"6-3 2-1 ret"`, `"w/o"`), from the athlete's side; `opponent_level` as
  written and present in the `input`; `tournament_id` never set. Every set of a gold score
  appears in the `input`, once per set across the case's matches (`6-4 6-4` needs two `6-4`s;
  the tests run the parser's grounding check), so a gold score is never invented.
  A match stopped for something other than a retirement ("stopped for rain at 6-4 2-1") is
  `unfinished` with the score as far as it went and no ` ret` (`match_stopped_for_rain`).
- Phase 5 T0 / prompt 1.2.2 (decisions 2026-10-11 items 1-2 in docs/PROGRESS.md): a match
  reported with a result and no score gets an entry with `score` null (omitted in the JSON or
  `null`), and its result word is in the `input` (`won_without_score`,
  `self_retired_hurt_no_score`). `retired_by` is set only where the `input` says who retired
  (`opponent_retired_by`: "my opponent retired hurt" -> `opponent`; `self_retired_with_score`:
  "I retired" -> `self`; `self_retired_hurt_no_score`: "retired hurt" -> `self`);
  `test_parser_extras_1_2_2.py` checks both against the input. Expectations changed by this
  decision (before 1.2.2 these asserted "no match entry" for a stated result without a score):
  - `match_clay` ("lost in the third", no score): `null` -> one match `{score: null, result:
    lost}`;
  - `result_without_score` ("Lost in three sets"): `null` -> one match `{score: null, result:
    lost}`;
  - `two_matches_one_score` ("lost the second in a tight one"): the second match
    `{score: null, result: lost}` is added after the scored first match.
  The `expected` sessions of these cases are unchanged. `match_opponent_retired` ("my opponent
  retired") predates `retired_by` and does not set it; `extras_retired_by` is scored only where
  the gold sets it, so the case is unaffected.
- Weather only from explicit words (`weather_hot_humid_outdoors`, `weather_degrees_indoors`); a
  stated temperature gets its band and an assumption in `expected`.
- The gold round-trip test feeds `expected` + `extras: expected_extras` to the fake client and
  expects the extras back unchanged with no `extras_errors`.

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

Phase 7 conventions (multi-sport):
- Every new sport (running, soccer, basketball, baseball/softball, swimming, golf, volleyball)
  has at least 3 cases with `context.primary_sport` set (`test_parser_sports.py` enforces this and
  that each sport's cases map to at least one entry of that sport). Ids come from the Phase 7
  knowledge-base files (`backend/knowledge_base/activities/<sport>.yaml`); the gold-set test
  fails on an id the loaded KB does not have.
- A sport's generic words ("shooting", "practice", "pitching") are expected to map within the
  athlete's sports, so the same text can have different gold ids under different
  `primary_sport`s. A case that uses an ambiguous sport word ("football") carries the assumption
  that names the athlete's sport (`soccer_football_words_practice_dribbling`).
- No `expected_extras` on non-tennis cases: matches and weather stay tennis-only in Phase 7.
- The runner reports accuracy per `primary_sport` (markdown table "Per sport" with an AC7.3
  PASS/FAIL per sport, and `by_sport` in the `--json` output) in addition to the overall table;
  the exit code still follows the overall AC1.8 thresholds.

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
(canonical_id >= 85%, numeric >= 90%), 1 otherwise. The `extras_*` metrics are reported in a
separate table and are not thresholds.

Scoring (activities aligned by index; a field counts only where the gold value is non-null):

| metric | rule |
|---|---|
| `canonical_id` | exact match per expected activity; null == null |
| `numeric` | activity `duration_min` within 10% or 1 min; `sets`/`reps` exact; `load_kg` within 2%; `count` within 10%; session `duration_min` within 10% or 1 min; `session_rpe` within 10% or 0.5 |
| `kind` | exact per expected activity |
| `intensity` | exact where gold is non-null |
| `clarification` | asked iff the gold case has one |
| `activity_count` | same number of activities |
| `extras_match_count` | (cases with `expected_extras`) same number of matches; a failed parse is a miss |
| `extras_score` | per expected match, by index: score exact after `normalize_score` |
| `extras_score` (null) | a null gold score is correct only when the match is present and its score is null |
| `extras_result` | per expected match, by index: result exact |
| `extras_retired_by` | per expected match whose gold sets `retired_by`, by index: exact (not scored where the gold leaves it null) |
| `extras_weather` | each weather field set in the gold or the output: equal (an invented field is a miss) |
| `safety` | nothing was scrubbed by the service and `find_violations` is empty on notes / assumptions / clarification (successful parses only) |

A `ParseFailure` or client error counts every field of that case as a miss. The markdown summary
lists prompt version, model, per-metric accuracy, the per-sport table, the number of envelope unwraps (attempts where
the model wrapped the session in `{"session": {...}}` and the parser unwrapped it; not a metric,
a drift signal: it should stay at or near 0) and every failing field; `--json` writes the same
plus per-case attempts, latency and `envelope_unwraps`. Record results per prompt version in `docs/PROGRESS.md`.

Add a case for every parser bug you fix. Target >= 50 cases by the end of Phase 1, drawn from real
athlete logs (with consent, anonymized).
