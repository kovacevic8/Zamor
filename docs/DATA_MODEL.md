# Data model

All tables: `id` (UUID), `created_at`, `updated_at` (UTC). Athlete-owned rows have `athlete_id`
and are filtered by it in every query. Values that can be estimated carry `source`
(`reported|wearable|video|ai_estimated`) and `confidence` (0–1).

## Phase 1
| Table | Key fields |
|---|---|
| `users` | email (unique, lowercased), password_hash, is_active |
| `athletes` | user_id (1:1), display_name, date_of_birth, is_minor, primary_sport, handedness (`left|right`), timezone, units (`metric|imperial`) |
| `sessions` | athlete_id, session_date, sport, duration_min?, session_rpe?, surface?, notes?, original_text, parse_run_id?, overall_confidence, source |
| `activities` | session_id, position (order), name_raw, canonical_id?, kind, duration_min?, sets?, reps?, load_kg?, count?, count_unit?, intensity?, rpe?, side?, confidence, source, assumptions (JSON array) |
| `parse_runs` | athlete_id, input_text, model, prompt_version, kb_version, raw_output (JSON), status (`success|failure`), errors (JSON), latency_ms, attempts |
| `corrections` | athlete_id, activity_id, field, before (JSON), after (JSON) |

`activities` columns mirror `ParsedActivity` exactly. If `ParsedActivity` changes, this table and
this doc change in the same PR.

## Phase 2
| `load_estimates` | session_id, kb_version, engine_version, session_rpe_load?, regional (JSON: `RegionalLoadResult`), computed_at |

## Phase 3+
| Table | Purpose |
|---|---|
| `vocabulary_entries` | athlete_id, phrase_normalized, canonical_id, confirmed_at |
| `wellness_checkins` | athlete_id, date, sleep_quality, fatigue, stress, soreness (1–7), note? (private) |
| `soreness_entries` | athlete_id, date, region_id, severity (0–10), kind (`soreness|pain`), note? (private) |
| `matches` | session_id, opponent_level?, score, result, surface, self_rating? |
| `equipment` / `equipment_events` | racket/strings/shoes and restring or replacement dates |
| `grants` | owner athlete_id, grantee user_id, role, data_categories[], granted_by (athlete or guardian), expires_at? |
| `guardianships` | guardian user_id, minor athlete_id, verified_at |

Data categories for grants: `training`, `load`, `wellness`, `soreness`, `journal`, `matches`,
`cycle`. Default: nothing is shared.
