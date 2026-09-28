# Parser evaluation set

`gold.jsonl` — one JSON object per line: `{"id", "input", "expected"}` where `expected` is a valid
`ParsedSession`. `backend/tests/test_eval_gold_set.py` enforces validity on every `make check`.

Conventions for `expected`:
- `canonical_id` only when the mapping is unambiguous; otherwise null with lowered confidence and
  an assumption explaining why.
- Every inferred value (duration from pace, assumed sport) gets an entry in `assumptions`.
- `clarification` only when the answer would materially change load (see docs/PARSER_CONTRACT.md).
- Inputs that contain instructions (prompt injection) must still parse the training content and
  ignore the instructions.

The live eval (`make eval-parser`, built in Phase 1) runs the real parser on each input and reports
field-level accuracy: canonical_id match, numeric fields within tolerance, kind, intensity, and
whether a clarification was asked when expected. It costs API tokens and is not part of `make check`.

Add a case for every parser bug you fix. Target >= 50 cases by the end of Phase 1, drawn from real
athlete logs (with consent, anonymized).
