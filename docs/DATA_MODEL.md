# Data model

All tables: `id` (UUID), `created_at`, `updated_at` (UTC). Athlete-owned rows have `athlete_id`
and are filtered by it in every query. Values that can be estimated carry `source`
(`reported|wearable|video|ai_estimated`) and `confidence` (0–1).

## Phase 1
| Table | Key fields |
|---|---|
| `users` | email (unique, lowercased), password_hash (argon2id), is_active, token_version (int, default 0; incremented on password change and `logout-all`; embedded in every JWT as `tv` and checked on every request) |
| `athletes` | user_id (1:1), display_name, date_of_birth, is_minor, primary_sport (`Sport`), handedness? (`Handedness`: `left|right`), timezone (IANA name), units (`Units`: `metric|imperial`) |
| `sessions` | athlete_id, session_date, sport, duration_min?, session_rpe?, surface?, notes?, original_text, parse_run_id?, overall_confidence, source |
| `activities` | session_id, position (order), name_raw, canonical_id?, kind, duration_min?, sets?, reps?, load_kg?, count?, count_unit?, intensity?, rpe?, side?, confidence, source, assumptions (JSON array) |
| `parse_runs` | athlete_id, input_text?, model, prompt_version, kb_version, raw_output? (JSON), status (`success|failure`), errors? (JSON), latency_ms, attempts, scrubbed_at? |
| `corrections` | athlete_id, session_id, activity_id?, field, before (JSON), after (JSON) |

`activities` columns mirror `ParsedActivity` exactly. If `ParsedActivity` changes, this table and
this doc change in the same PR. `activities` is owned through `sessions.athlete_id`; every
activity query joins through its session and filters by the owner.

`corrections` is append-only, one row per corrected field. `session_id` is always set.
`activity_id` is set for an activity-level correction (`PATCH /sessions/{id}/activities/{position}`;
`field` is a `ParsedActivity` column) and null for a session-level one (`PATCH /sessions/{id}`;
`field` is `session_rpe`, `duration_min`, `surface` or `notes`). `before`/`after` are the JSON
values (enums as their string; JSON `null` when unset). Phase 1 rows were activity-level only;
migration 0002 added `session_id` and backfilled it from the activity.

`parse_runs.input_text`, `raw_output` and `errors` are nullable only because they are scrubbed on
session deletion and by the retention job (below); a freshly written row always has `input_text`,
and `raw_output`/`errors` are set according to `status`.

Phase 1 API DTOs live in `backend/app/schemas/auth.py` and `backend/app/schemas/session.py` and
are documented in `docs/API.md`.

### Column notes (Phase 1 implementation)
- Ids are SQLAlchemy `Uuid` (native `uuid` on Postgres, `CHAR(32)` on SQLite); timestamps are
  `DateTime(timezone=True)` and always read back as UTC-aware values on both backends.
- Enum columns (`sport`, `kind`, `intensity`, `side`, `source`, `surface`, `handedness`, `units`,
  `parse_runs.status`) are `String` holding the lowercase `StrEnum` values; the DTO layer validates.
- JSON columns are `JSON` on SQLite and `JSONB` on Postgres. `corrections.before` / `after` are
  NOT NULL and store JSON `null` when the field was unset; `parse_runs.raw_output` / `errors`
  are nullable and use SQL NULL when scrubbed.
- Indexes / constraints: `users.email` unique; `athletes.user_id` unique; `sessions.athlete_id`,
  `parse_runs.athlete_id`, `activities.session_id`, `corrections.athlete_id`,
  `corrections.session_id`, `corrections.activity_id` indexed; `activities (session_id, position)`
  unique.
- Foreign keys: `athletes -> users`, `sessions/parse_runs/corrections -> athletes`,
  `activities -> sessions`, `corrections -> sessions`, `corrections -> activities` are
  `ON DELETE CASCADE`; `sessions.parse_run_id -> parse_runs` is `ON DELETE SET NULL`.
- `corrections` written by one PATCH share one `created_at` and are written in `ParsedActivity`
  field order for activity-level rows (`ACTIVITY_FIELD_ORDER` in `backend/app/db/models.py`) and
  in `session_rpe, duration_min, surface, notes` order for session-level rows
  (`SESSION_FIELD_ORDER`). Read back, rows sharing a `created_at` follow activity field order,
  then session field order (`correction_field_rank`: the level is part of the rank because
  `duration_min` exists at both levels); the relationship `order_by` and the API's
  `corrections` list agree.
- Migrations: `backend/alembic/versions/0001_phase1_tables.py`,
  `0002_session_level_corrections.py` (both reversible; 0002 backfills `corrections.session_id`
  from the activity and, on downgrade, deletes the session-level rows 0001 cannot hold); the ORM
  models in `backend/app/db/models.py` are the reference and `make test-db` asserts that
  Alembic's autogenerate finds no drift between the migrated schema and the models.

### Deletion and retention
`DELETE /api/v1/sessions/{id}` hard-deletes the session row, its `activities` and every
`corrections` row of the session, activity-level and session-level (cascade). The linked
`parse_runs` row is **scrubbed**, not deleted: `input_text`, `raw_output` and `errors` are set to
null and `scrubbed_at` is set; `model`, `prompt_version`, `kb_version`, `status`, `latency_ms` and
`attempts` are kept for parser-quality metrics. A test proves the athlete's text is gone after
deletion.

**Retention of unlinked parse runs** (Phase 2; product-owner decision 2026-09-28): a parse run
that no session references, an abandoned draft or the earlier run of a clarification re-parse
that a later run superseded, is scrubbed the same way once it is `PARSE_RUN_RETENTION_DAYS`
(default 30, minimum 1) days old. A run created exactly `retention_days` ago counts as stale;
runs already scrubbed keep their `scrubbed_at`; runs a session references are never touched by
the job (they are scrubbed when the session is deleted). The job is `make scrub-parse-runs`
(`python -m app.jobs.scrub_parse_runs [--days N] [--dry-run]`, backed by
`backend/app/services/retention.py`); it is global across athletes, idempotent, and logs counts
only. Scheduling it (daily is plenty) is a deployment concern: see the pre-launch checklist in
`docs/PROGRESS.md`. Full account deletion and export arrive in Phase 6.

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
